"""A pasta automática: em Documentos\\Mangá Lab, cada obra da lista tem a sua. O capítulo que ela salva ali entra
sozinho na biblioteca e na fila, e o arquivo vai para "Já no app", dentro da mesma pasta (nada dela é apagado).

Serve CBZ, ZIP, PDF ou uma pasta com as imagens de um capítulo. Imagens soltas na pasta da obra não entram, porque não dá
para saber de que capítulo são. O que ela põe ali e não entra aparece como problema, com o motivo.
"""

import hashlib
import logging
import os
import re
import shutil
import threading
import time
import winreg
import zipfile
from collections import deque
from collections.abc import Iterator
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.arquivos import pasta_do_app, por_no_lugar
from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Obra
from app.pipeline import sites
from app.pipeline.importacao import (
    EXTENSOES_ARQUIVO,
    EXTENSOES_IMAGEM,
    EXTENSOES_PAGINA_SALVA,
    ErroImportacao,
    extrair_paginas,
    ordem_natural,
)
from app.pipeline.lote import planejar
from app.services import configuracoes, fila, lista, meus_sites, tarefas
from app.services.capitulos import NumeroRepetido, formatar_numero, numeros_ocupados, salvar_capitulo
from app.services.exportacao import FICHA, NadaParaExportar, montar_cbz, nome_de_arquivo, preparar

JA_NO_APP = "Já no app"
INTERVALO = 4.0  # segundos entre uma olhada e outra
QUIETO = 8.0  # segundos sem mudar para um arquivo ser dado como inteiro
QUIETA = 60.0  # para uma pasta de imagens, que chegam uma a uma, e um arquivo vazio (o Firefox o cria antes de baixar)
NAO_ABREM = {".rar", ".cbr", ".7z", ".cb7"}
SOLTAS = 3  # imagens: menos que isso pode ser só uma capa que ela guardou
TAMANHO_DO_NOME = 60  # o Windows só aceita caminhos de 260 letras

_mudou_em: dict[Path, tuple[tuple, float]] = {}  # cada capítulo que está nas pastas: como é e desde quando
_problemas: dict[Path, tuple[tuple, int, str | None]] = {}  # os que não entraram: como são, a obra e por quê
_recentes: deque[dict] = deque(maxlen=30)  # o que chegou, do mais novo para o mais antigo
_entraram = 0  # desde que o app abriu (a tela olha este número para saber se algo mudou)
_trava = threading.RLock()
_log = logging.getLogger(__name__)


# ---------- As pastas ----------

def _documentos() -> Path:
    if dados := os.environ.get("TRADUTOR_DATA_DIR"):  # testes: longe dos Documentos dela
        return Path(dados)
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
    ) as chave:
        documentos = winreg.QueryValueEx(chave, "Personal")[0]
    return Path(os.path.expandvars(documentos))


def raiz() -> Path:
    return pasta_do_app(_documentos())


def nome_curto(titulo: str) -> str:
    nome = nome_de_arquivo(titulo)
    if len(nome) > TAMANHO_DO_NOME:
        nome = nome[:TAMANHO_DO_NOME].rsplit(" ", 1)[0].rstrip(" .,;-")
    return nome


def nome_livre(titulo: str, usados: set[str]) -> str:
    nome = nome_curto(titulo)
    livre, vez = nome, 2
    while livre.lower() in usados:
        livre, vez = f"{nome} ({vez})", vez + 1
    return livre


def arrumar_pastas(db: Session) -> None:
    """Cada obra com a sua pasta, com o nome da obra (se ela muda o nome da obra, a pasta muda junto)."""
    pasta_do_app(_documentos(), mudar_o_nome=True)
    usados: set[str] = set()
    for obra in db.scalars(select(Obra).order_by(Obra.id)):
        nome = nome_livre(obra.titulo, usados)
        usados.add(nome.lower())
        pasta = raiz() / nome
        antiga = raiz() / obra.pasta_nome if obra.pasta_nome else pasta
        if antiga != pasta and antiga.is_dir() and not pasta.exists():
            try:
                antiga.rename(pasta)
            except OSError:  # aberta em outro programa: tenta de novo na próxima olhada
                usados.add(antiga.name.lower())
                continue
        pasta.mkdir(parents=True, exist_ok=True)
        obra.pasta_nome = nome
    db.commit()


def pasta_da_obra(db: Session, obra: Obra) -> Path:
    if not obra.pasta_nome or not (raiz() / obra.pasta_nome).is_dir():  # senão, esperaria o fim de uma importação
        with _trava:
            arrumar_pastas(db)
    return raiz() / obra.pasta_nome


def tirar_pasta_vazia(obra: Obra) -> None:
    """A obra foi apagada: a pasta dela sai também, se não tem nada dentro."""
    if obra.pasta_nome:
        try:
            (raiz() / obra.pasta_nome).rmdir()
        except OSError:
            pass


# ---------- O que chegou ----------

def _imagens(pasta: Path) -> list[Path]:
    return [f for f in pasta.iterdir() if f.is_file() and f.suffix.lower() in EXTENSOES_IMAGEM]


def _capitulos_em(pasta: Path, nivel: int = 0) -> Iterator[Path]:
    """Cada item é um capítulo: um arquivo, ou uma pasta com imagens. Uma pasta sem imagens pode ter vários dentro."""
    for item in sorted(pasta.iterdir(), key=lambda i: ordem_natural(i.name)):
        if item.name == JA_NO_APP or item.name.startswith("."):
            continue
        if item.is_dir():
            if _imagens(item):
                yield item
            elif nivel < 2:
                yield from _capitulos_em(item, nivel + 1)
        elif item.suffix.lower() in EXTENSOES_ARQUIVO | {".pdf"} | NAO_ABREM:
            yield item


_DA_PAGINA_SALVA = re.compile(r"_(?:files|arquivos)(?=(?: \(\d+\))?$)")


def _pagina_salva(item: Path) -> list[Path]:
    """Quando ela salva a página inteira do site, o navegador põe "X.html" ao lado da pasta "X_files" (no Firefox,
    "X_arquivos"). Nela está a ordem das imagens."""
    nome = _DA_PAGINA_SALVA.sub("", item.name)
    if nome == item.name:
        return []
    return [f for extensao in EXTENSOES_PAGINA_SALVA if (f := item.with_name(nome + extensao)).is_file()]


def _como_esta(item: Path) -> tuple:
    arquivos = sorted(f for f in item.rglob("*") if f.is_file()) if item.is_dir() else [item]
    return tuple((f.name, (estado := f.stat()).st_size, estado.st_mtime_ns) for f in arquivos)


def _ainda_chega(item: Path, agora: float) -> bool:
    """O arquivo ainda está sendo copiado ou baixado. Ao copiar, o Windows já cria o arquivo com o tamanho final: por isso
    também é preciso que nenhum programa esteja com ele aberto."""
    esta = _como_esta(item)
    antes, desde = _mudou_em.get(item, (None, agora))
    if esta != antes:
        _mudou_em[item] = (esta, agora)
        return True
    if agora - desde < (QUIETA if item.is_dir() or not item.stat().st_size else QUIETO):
        return True
    try:
        item.rename(item)
    except OSError:
        return True
    return False


def olhar(agora: float | None = None) -> None:
    """Uma olhada em todas as pastas. Um capítulo só entra quando nada mais está chegando na pasta da obra: assim os
    números saem na ordem mesmo nos arquivos que não os têm no nome."""
    if not configuracoes.opcao("pasta_automatica"):
        return
    agora = time.monotonic() if agora is None else agora
    with _trava:
        with SessionLocal() as db:
            arrumar_pastas(db)
            obras = [
                (obra.id, raiz() / obra.pasta_nome, numeros_ocupados(obra.capitulos))
                for obra in db.scalars(select(Obra).options(selectinload(Obra.capitulos)))
                if obra.pasta_nome
            ]
        encontrados: set[Path] = set()
        for obra_id, pasta, numeros in obras:
            itens = list(_capitulos_em(pasta))
            encontrados.update(itens)
            if len(_imagens(pasta)) >= SOLTAS:
                encontrados.add(pasta)
                _problemas[pasta] = ((), obra_id, "Tem imagens soltas aqui. Ponha as de cada capítulo numa pasta com o número dele.")
            novos = [i for i in itens if i not in _problemas or _problemas[i][0] != _como_esta(i)]
            if any([_ainda_chega(item, agora) for item in novos]):
                continue
            por_nome: dict[str, list[Path]] = {}
            for item in novos:
                por_nome.setdefault(item.name, []).append(item)
            for capitulo in planejar([item.name for item in novos], numeros):
                _receber(obra_id, pasta, por_nome[capitulo.nome].pop(0), capitulo.numero, capitulo.repetido)
        for sumiu in (_mudou_em.keys() | _problemas.keys()) - encontrados:
            _mudou_em.pop(sumiu, None)
            _problemas.pop(sumiu, None)


def _receber(obra_id: int, pasta: Path, item: Path, numero: float, repetido: bool) -> None:
    global _entraram
    capitulo_id = mensagem = None
    _problemas.pop(item, None)
    if not repetido:
        try:
            capitulo_id = _importar(obra_id, item, numero)
        except NumeroRepetido:
            repetido = True
        except ErroImportacao as erro:
            mensagem = str(erro)
        except Exception:  # noqa: BLE001  (o disco encheu, por exemplo: não pode ficar tentando sem parar)
            _log.exception("Não consegui importar %s", item.name)
            mensagem = "Não consegui abrir este arquivo. Ele pode estar incompleto, ou o disco pode estar cheio."
    _recentes.appendleft(
        {
            "obra_id": obra_id,
            "nome": item.name,
            "numero": numero,
            "capitulo_id": capitulo_id,
            "estado": "problema" if mensagem else "repetido" if repetido else "entrou",
            "quando": datetime.now(),
        }
    )
    if mensagem is None:
        _entraram += capitulo_id is not None
        if _guardar_original(pasta, item):
            return
    _problemas[item] = (_como_esta(item), obra_id, mensagem)  # não tenta de novo enquanto o arquivo for o mesmo


def _importar(obra_id: int, item: Path, numero: float) -> int:
    with tarefas.trabalhando():
        arquivos = [f for f in item.rglob("*") if f.is_file()] if item.is_dir() else [item]
        arquivos += _pagina_salva(item)
        with ExitStack() as abertos:
            extraido = extrair_paginas(
                [(str(f.relative_to(item.parent)), abertos.enter_context(f.open("rb"))) for f in arquivos]
            )
        with SessionLocal() as db:
            obra = db.get(Obra, obra_id)
            if obra is None:
                raise ErroImportacao("A obra desta pasta não está mais no app.")
            obra.idioma_original = obra.idioma_original or lista.idioma_de_costume(db) or "en"
            if not obra.site_url and (veio_de := sites.de_onde_veio(item)):
                meus_sites.por_na_obra(db, obra, sites.pagina_da_obra(veio_de))
            capitulo_id = salvar_capitulo(db, obra_id, numero, None, extraido)
    fila.adicionar([capitulo_id])
    return capitulo_id


def _lugar_livre(pasta: Path, nome: str) -> Path:
    destino, vez = pasta / JA_NO_APP / nome, 2
    primeiro = destino
    while destino.exists():
        destino, vez = primeiro.with_name(f"{primeiro.stem} ({vez}){primeiro.suffix}"), vez + 1
    return destino


def _guardar_original(pasta: Path, item: Path) -> bool:
    destino = _lugar_livre(pasta, item.name)
    salva = _pagina_salva(item)
    try:
        destino.parent.mkdir(exist_ok=True)
        shutil.move(item, destino)
        for pagina in salva:
            shutil.move(pagina, destino.with_name(_DA_PAGINA_SALVA.sub("", destino.name) + pagina.suffix))
    except OSError:
        _log.warning("Não consegui guardar %s em %s", item.name, JA_NO_APP)
        return False
    for acima in item.parents:  # a pasta em que ele veio, se ficou vazia
        if acima == pasta:
            break
        try:
            acima.rmdir()
        except OSError:
            break
    return True


def guardar_copia(capitulo_id: int) -> None:
    """Um capítulo que o próprio app trouxe também fica na pasta da obra, como os que ela põe lá."""
    try:
        with _trava, SessionLocal() as db:
            capitulo = db.get(Capitulo, capitulo_id)
            destino = _lugar_livre(pasta_da_obra(db, capitulo.obra), _nome_da_copia(capitulo))
            destino.parent.mkdir(exist_ok=True)
            destino.write_bytes(montar_cbz(preparar(capitulo)))
    except OSError:  # no app ele já está
        _log.exception("Não consegui guardar a cópia de um capítulo na pasta da obra")


def _nome_da_copia(capitulo: Capitulo) -> str:
    return f"Capítulo {formatar_numero(capitulo.numero)}.cbz"


def trocar_copia(capitulo_id: int) -> None:
    """Um capítulo que o app trouxe perdeu os anúncios: a cópia que está na pasta da obra também perde. O arquivo que ela mesma
    pôs lá não muda."""
    try:
        with _trava, SessionLocal() as db:
            capitulo = db.get(Capitulo, capitulo_id)
            if capitulo is None or not any(p.arquivo_limpo or p.propaganda for p in capitulo.paginas):
                return
            pasta, nome = pasta_da_obra(db, capitulo.obra) / JA_NO_APP, Path(_nome_da_copia(capitulo))
            for copia in [pasta / nome, *pasta.glob(f"{nome.stem} (*{nome.suffix}")]:
                if copia.is_file() and _o_app_guardou(copia, capitulo):
                    nova = copia.with_suffix(".nova")
                    try:
                        nova.write_bytes(montar_cbz(preparar(capitulo)))
                        por_no_lugar(nova, copia)
                    finally:
                        nova.unlink(missing_ok=True)
    except (OSError, zipfile.BadZipFile, NadaParaExportar):
        _log.exception("Não consegui trocar a cópia de um capítulo na pasta da obra")


def _o_app_guardou(copia: Path, capitulo: Capitulo) -> bool:
    """Tem a ficha que o app põe, e as páginas como vieram."""
    vieram = {p.hash_imagem for p in capitulo.paginas}
    with zipfile.ZipFile(copia) as cbz:
        paginas = [nome for nome in cbz.namelist() if nome != FICHA]
        return FICHA in cbz.namelist() and all(hashlib.sha1(cbz.read(nome)).hexdigest() in vieram for nome in paginas)


# ---------- Para a tela ----------

def estado() -> dict:
    with SessionLocal() as db:
        titulos = dict(db.execute(select(Obra.id, Obra.titulo)).all())
    return {
        "pasta": str(raiz()),
        "entraram": _entraram,
        "recentes": [{**r, "obra_titulo": titulos[r["obra_id"]]} for r in list(_recentes) if r["obra_id"] in titulos],
        "problemas": [
            {"obra_id": obra_id, "obra_titulo": titulos[obra_id], "nome": item.name, "mensagem": mensagem}
            for item, (_esta, obra_id, mensagem) in list(_problemas.items())
            if mensagem and obra_id in titulos
        ],
    }


def comecar_a_olhar() -> None:
    if not os.environ.get("TRADUTOR_SEM_AJUSTES"):  # nos testes
        threading.Thread(target=_olhar_sempre, daemon=True).start()


def _olhar_sempre() -> None:
    ultimo = ""
    while True:
        try:
            olhar()
            ultimo = ""
        except Exception as erro:  # noqa: BLE001  (o Windows não deixou mexer na pasta, por exemplo: olha de novo daqui a pouco)
            if repr(erro) != ultimo:  # o mesmo erro a cada olhada encheria o registro
                _log.exception("Falha ao olhar a pasta automática")
            ultimo = repr(erro)
        time.sleep(INTERVALO)

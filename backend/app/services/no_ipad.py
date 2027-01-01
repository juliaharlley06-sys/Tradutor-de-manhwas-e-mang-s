"""Os capítulos prontos vão sozinhos para o iPad: o app os põe em "Tradutor de Manhwas", no iCloud Drive deste computador, e
eles aparecem no app Arquivos do iPad, numa pasta para cada obra.

- Vão os próximos que ela ainda não leu, na ordem da história: o próximo de cada obra, depois o segundo de cada uma, até
  encher o espaço que ela deu. Um capítulo que não está pronto, que pode estar com as páginas fora do lugar ou que falta no
  app segura os seguintes: ela não pode ler o 12 antes do 11.
- As páginas vão em JPEG, que pesa um quarto do que o app guarda, sem diferença que se veja.
- O que ela marca como lido sai de lá, e o app continua com o capítulo. Ele só tira o que ele mesmo pôs.
- O que ela apaga no iPad não volta (a não ser que ela desligue e ligue de novo).
"""

import hashlib
import json
import logging
import os
import shutil
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from math import inf
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.arquivos import por_no_lugar
from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, NoIpad, Obra
from app.services import configuracoes, exportacao, lista, tarefas
from app.services.apagados import DISCO_QUASE_CHEIO
from app.services.capitulos import formatar_numero, paginas_da_historia
from app.services.ordem_paginas import fora_do_lugar
from app.services.pasta_automatica import nome_curto, nome_livre

NOME = "Tradutor de Manhwas"
INTERVALO = 30.0  # segundos entre uma olhada e outra
DEPOIS_DE_UM_ERRO = 600.0
REGRA = 1  # sobe quando muda o jeito de montar os arquivos: os que estão lá são trocados

_trava = threading.Lock()
_acordar = threading.Event()
_apagados_voltam = False
_mandando: dict | None = None  # {"obra_titulo", "numero"}
_mudancas = 0  # desde que o app abriu (a tela olha este número para saber se algo mudou)
_pesam: dict[str, int] = {}  # os que não couberam: a versão do arquivo e quanto ele pesa
_sem_espaco = 0  # quantos esperam ela ler os que estão lá
_problema: str | None = None
_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Vai:
    capitulo_id: int
    arquivo: str  # dentro da pasta
    versao: str
    obra_titulo: str
    numero: float


# ---------- A pasta ----------

def pasta() -> Path | None:
    """None = este computador não tem o iCloud Drive."""
    dados = os.environ.get("TRADUTOR_DATA_DIR")  # testes: longe do iCloud dela
    icloud = (Path(dados) if dados else Path.home()) / "iCloudDrive"
    return icloud / NOME if icloud.is_dir() else None


def _ocupado(raiz: Path) -> int:
    return sum(f.stat().st_size for f in raiz.rglob("*") if f.is_file())


def _como_o_app_pos(raiz: Path, la: NoIpad) -> bool:
    try:
        return (raiz / la.arquivo).stat().st_size == la.tamanho
    except OSError:
        return False


def _tirar(raiz: Path, la: NoIpad) -> None:
    if _como_o_app_pos(raiz, la):
        (raiz / la.arquivo).unlink()
    _tirar_pasta_vazia((raiz / la.arquivo).parent)


def _tirar_pasta_vazia(da_obra: Path) -> None:
    try:
        da_obra.rmdir()
    except OSError:  # ainda tem algo dentro
        pass


# ---------- O que tem de estar lá ----------

def _versao(capitulo: Capitulo, formato: str) -> str:
    """Muda quando uma página é feita de novo, entra, sai ou troca de lugar."""
    paginas = [(p.arquivo, exportacao.arquivo_da_pagina(p), str(p.insercao_feita_em)) for p in paginas_da_historia(capitulo)]
    return hashlib.sha1(json.dumps([REGRA, formato, paginas]).encode()).hexdigest()


def _pode_ir(capitulo: Capitulo) -> bool:
    mexendo = capitulo.fila_ordem is not None or tarefas.capitulo_ocupado(capitulo.id)
    return lista.pronto(capitulo) and not mexendo and not fora_do_lugar(capitulo) and _inteiro(capitulo)


def _inteiro(capitulo: Capitulo) -> bool:
    """Nenhum arquivo sumiu do disco: no iPad, uma página a menos passaria sem ninguém ver."""
    return all((DATA_DIR / exportacao.arquivo_da_pagina(p)).is_file() for p in paginas_da_historia(capitulo))


def _nomes(obras: Sequence[Obra]) -> dict[int, str]:
    """Capítulo → "Obra/Capítulo 12 - Título", ainda sem dizer o formato."""
    nomes, usados = {}, set()
    for obra in obras:
        da_obra = nome_livre(obra.titulo, usados)
        usados.add(da_obra.lower())
        for c in obra.capitulos:
            nomes[c.id] = f"{da_obra}/" + nome_curto(f"Capítulo {formatar_numero(c.numero)}" + (f" - {c.titulo}" if c.titulo else ""))
    return nomes


def _conferir(db: Session, raiz: Path, formato: str) -> list[_Vai]:
    """Tira os que ela já leu, acerta os nomes e devolve os que têm de ir, na ordem."""
    global _mudancas, _apagados_voltam
    apagados_voltam, _apagados_voltam = _apagados_voltam, False
    obras = db.scalars(
        select(Obra).order_by(Obra.id).options(selectinload(Obra.capitulos).selectinload(Capitulo.paginas))
    ).all()
    nomes = _nomes(obras)
    sem_capitulo = {la.arquivo: la for la in db.scalars(select(NoIpad).where(NoIpad.capitulo_id.is_(None)))}
    vao: list[tuple[int, int, _Vai]] = []
    for obra in obras:
        leitura = lista.ler(obra)
        espera = leitura.situacao in ("tempo", "terminei")
        falta = leitura.faltando[0][0] if leitura.faltando else inf
        vez = 0
        for capitulo in obra.capitulos:
            la = capitulo.no_ipad
            arquivo = f"{nomes[capitulo.id]}.{formato}"
            if la is None and arquivo in sem_capitulo:  # saiu do app e voltou, ou ela trouxe outro no lugar
                la = sem_capitulo.pop(arquivo)
                la.capitulo_id = capitulo.id
                capitulo.baixado_em = capitulo.baixado_em or datetime.now()
                if not (raiz / arquivo).exists():
                    la = _esquecer(db, capitulo, la)
            if la is not None:
                la.sumiu = not (raiz / la.arquivo).exists()
                lido = capitulo.numero <= leitura.lido_ate
                if lido or (la.sumiu and apagados_voltam) or not _acertar_nome(db, raiz, la, nomes[capitulo.id]):
                    _tirar(raiz, la)
                    la = _esquecer(db, capitulo, la)
                    _mudancas += 1
            if capitulo.numero <= leitura.lido_ate:
                continue
            vez += 1
            if capitulo.baixado_em is not None and (la is None or la.sumiu):
                continue  # ela mesma o baixou, ou apagou o que o app mandou
            versao = _versao(capitulo, formato)
            if la is None:
                espera = espera or capitulo.numero > falta or not _pode_ir(capitulo)
                vai = not espera
            else:
                vai = la.versao != versao and _como_o_app_pos(raiz, la) and _pode_ir(capitulo)
            if vai:
                vao.append((vez, obra.id, _Vai(capitulo.id, arquivo, versao, obra.titulo, capitulo.numero)))
    db.commit()
    return [vai for *_, vai in sorted(vao, key=lambda v: v[:2])]


def _esquecer(db: Session, capitulo: Capitulo, la: NoIpad) -> None:
    """O arquivo não está mais lá. Se ela ainda não leu o capítulo (ou voltar atrás no que leu), ele vai de novo."""
    db.delete(la)
    capitulo.baixado_em = None
    db.commit()
    db.expire(capitulo, ["no_ipad"])


def _acertar_nome(db: Session, raiz: Path, la: NoIpad, nome: str) -> bool:
    """Se ela mudou o nome da obra ou o número do capítulo, o do arquivo muda junto. False = já há outro com esse nome."""
    atual = Path(la.arquivo)
    novo = Path(f"{nome}{atual.suffix}")  # o formato só muda quando o arquivo é feito de novo
    if la.sumiu or novo == atual:
        return True
    if (raiz / novo).exists():
        return False
    (raiz / novo).parent.mkdir(exist_ok=True)
    (raiz / atual).rename(raiz / novo)
    _tirar_pasta_vazia((raiz / atual).parent)
    la.arquivo = novo.as_posix()
    db.commit()
    return True


# ---------- Mandar ----------

def arrumar() -> None:
    """Uma olhada: a pasta do iPad fica como deve estar."""
    global _mandando, _problema, _sem_espaco
    _acordar.clear()
    raiz, escolhas = pasta(), configuracoes.ipad()
    if raiz is None or escolhas["formato"] is None or not configuracoes.opcao("no_ipad"):
        return
    with _trava:
        try:
            with SessionLocal() as db:
                vao = _conferir(db, raiz, escolhas["formato"])
            for versao in _pesam.keys() - {vai.versao for vai in vao}:
                del _pesam[versao]
            _problema, _sem_espaco = None, 0
            for i, vai in enumerate(vao):
                if _acordar.is_set():  # alguma coisa acabou de mudar: começa de novo
                    return
                if shutil.disk_usage(raiz.parent).free < DISCO_QUASE_CHEIO:
                    _problema = "O disco do computador está quase cheio. Os próximos vão quando tiver espaço."
                    return
                _mandando = {"obra_titulo": vai.obra_titulo, "numero": vai.numero}
                if not _mandar(raiz, vai, escolhas["formato"], escolhas["espaco"]):
                    _sem_espaco = len(vao) - i
                    return
        except Exception:
            _problema = "Não consegui mexer na pasta do iCloud. Vou tentar de novo daqui a pouco."
            raise
        finally:
            _mandando = None


def _mandar(raiz: Path, vai: _Vai, formato: str, espaco: int) -> bool:
    """False = não cabe."""
    global _mudancas
    with SessionLocal() as db:
        capitulo = db.get(Capitulo, vai.capitulo_id)
        if capitulo is None or not _pode_ir(capitulo) or _versao(capitulo, formato) != vai.versao:
            _acordar.set()  # mudou enquanto os outros iam
            return True
        ja_la = capitulo.no_ipad is not None
        livre = espaco - _ocupado(raiz) + (capitulo.no_ipad.tamanho if ja_la else 0)
        if _pesam.get(vai.versao, 0) > livre:
            return False
        conteudo = exportacao.preparar(capitulo)
    destino = raiz / vai.arquivo
    dela = destino.exists() and not ja_la  # ela pôs um com o mesmo nome: o capítulo já está lá
    if not dela:
        dados = exportacao.montar(conteudo, formato, leve=True)
        if len(dados) > livre:
            _pesam[vai.versao] = len(dados)
            return False
        temporario = DATA_DIR / "no-ipad.tmp"  # fora do iCloud, que só vê o arquivo inteiro
        temporario.write_bytes(dados)
        destino.parent.mkdir(parents=True, exist_ok=True)
        por_no_lugar(temporario, destino)
    with SessionLocal() as db:
        capitulo = db.get(Capitulo, vai.capitulo_id)
        if capitulo is None:  # ela o apagou enquanto isso
            if not dela:
                destino.unlink()
            return True
        if la := capitulo.no_ipad:
            if la.arquivo != vai.arquivo:  # o formato mudou
                _tirar(raiz, la)
            db.delete(la)
            db.flush()
        if not dela:
            db.add(NoIpad(arquivo=vai.arquivo, capitulo_id=capitulo.id, tamanho=len(dados), versao=vai.versao))
        capitulo.baixado_em = capitulo.baixado_em or datetime.now()
        db.commit()
    _mudancas += 1
    return True


def olhar_sempre() -> None:
    if os.environ.get("TRADUTOR_SEM_AJUSTES"):  # nos testes
        return
    while True:
        espera = INTERVALO
        try:
            arrumar()
        except Exception:  # noqa: BLE001  (o iCloud estava com o arquivo aberto, por exemplo)
            _log.exception("Falha ao pôr os capítulos na pasta do iPad")
            espera = DEPOIS_DE_UM_ERRO
        _acordar.wait(espera)


# ---------- O que ela escolhe ----------

def mudou(ligou: bool = False) -> None:
    """Ela mudou alguma escolha: olha agora. Quando ela liga de novo, os que ela tinha apagado no iPad voltam."""
    global _apagados_voltam
    _apagados_voltam = _apagados_voltam or ligou
    _acordar.set()


def estado() -> dict:
    raiz = pasta()
    with SessionLocal() as db:
        capitulos = db.scalar(select(func.count()).select_from(NoIpad).where(NoIpad.sumiu.is_(False)))
    return {
        "pasta": str(raiz) if raiz else None,
        **configuracoes.ipad(),
        "capitulos": capitulos,
        "ocupado": _ocupado(raiz) if raiz else 0,
        "mandando": _mandando,
        "sem_espaco": _sem_espaco,
        "mudancas": _mudancas,
        "problema": _problema,
    }

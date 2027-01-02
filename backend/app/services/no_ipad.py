"""Os capítulos prontos vão sozinhos para o iPad: o app os põe em "Mangá Lab", no iCloud Drive deste computador, e eles
aparecem no app Arquivos do iPad, numa pasta para cada obra.

- Vão os próximos que ela ainda não leu, na ordem da história: o próximo de cada obra, depois o segundo de cada uma, até
  encher o espaço que ela deu. Quando chega um que ela vai ler antes, os mais distantes dão o lugar. Um capítulo que não está
  pronto, que pode estar com as páginas fora do lugar ou que falta no app segura os seguintes: ela não pode ler o 12 antes
  do 11.
- Vão poucos de cada vez (`POR_VEZ`): com muitos na pasta, o iCloud os manda fora de ordem, e o 50 chegaria antes do 33.
- As páginas vão em JPEG, que pesa um quarto do que o app guarda, sem diferença que se veja.
- O que ela marca como lido sai de lá, e o app continua com o capítulo. Ele só tira o que ele mesmo pôs.
- O que ela apaga no iPad não volta (a não ser que ela desligue e ligue de novo, ou troque o formato).
- Quem manda é o iCloud: o capítulo só passa a estar com ela quando ele o manda (até lá, está a caminho). E ele para sem dizer
  nada quando a conta pede a senha de novo ou o espaço acaba: o app percebe e avisa.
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
from time import monotonic

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core import icloud
from app.core.arquivos import pasta_do_app, por_no_lugar
from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, NoIpad, Obra
from app.services import configuracoes, exportacao, lista, tarefas
from app.services.apagados import DISCO_QUASE_CHEIO
from app.services.capitulos import formatar_numero, paginas_da_historia
from app.services.ordem_paginas import fora_do_lugar
from app.services.pasta_automatica import nome_curto, nome_livre

INTERVALO = 30.0  # segundos entre uma olhada e outra
DEPOIS_DE_UM_ERRO = 600.0
PARADO = 1200.0  # segundos sem o iCloud mandar nada, com capítulos esperando
POR_VEZ = 3  # quantos o iCloud manda ao mesmo tempo
ICLOUD_PARADO = (
    "O iCloud deste computador parou de mandar. Abra o iCloud, no menu Iniciar, e veja se ele pede a sua senha ou diz que o "
    "espaço acabou."
)
REGRA = 1  # sobe quando muda o jeito de montar os arquivos: os que estão lá são trocados
REGRA_DAS_LARGURAS = 2  # só nos PDF com páginas de larguras diferentes (os outros saíram iguais)

_trava = threading.Lock()
_acordar = threading.Event()
_apagados_voltam = False
_mandando: dict | None = None  # {"obra_titulo", "numero"}
_mudancas = 0  # desde que o app abriu (a tela olha este número para saber se algo mudou)
_pesam: dict[str, int] = {}  # os que ainda não foram: a versão do arquivo e quanto ele pesa
_sem_espaco = 0  # quantos esperam ela ler os que estão lá
_na_vez: set[int] = set()  # os que vão em seguida, quando o iCloud mandar os que estão na pasta
_problema: str | None = None
_subindo: set[str] = set()  # os que o iCloud ainda não mandou, na última olhada
_parado_ha = 0.0
_olhou_em = monotonic()
_log = logging.getLogger(__name__)

# Quem ela vai ler antes: as obras em pausa ficam por último; nas outras, o próximo de cada uma, depois o segundo…
_Vez = tuple[bool, int, int]


@dataclass(frozen=True)
class _Vai:
    vez: _Vez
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
    return pasta_do_app(icloud) if icloud.is_dir() else None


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
    tamanhos = [(p.largura, p.altura) for p in paginas_da_historia(capitulo)]
    desiguais = formato == "pdf" and any(largura != exportacao.largura_das_folhas(tamanhos) for largura, _ in tamanhos)
    regra = REGRA_DAS_LARGURAS if desiguais else REGRA
    return hashlib.sha1(json.dumps([regra, formato, paginas]).encode()).hexdigest()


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


def _conferir(db: Session, raiz: Path, formato: str) -> tuple[list[_Vai], list[tuple[_Vez, int]]]:
    """Tira os que ela já leu e acerta os nomes. Devolve os que têm de ir, na ordem, e os capítulos que já estão lá, a começar
    pelo que ela vai ler por último."""
    global _mudancas, _apagados_voltam
    apagados_voltam, _apagados_voltam = _apagados_voltam, False
    obras = db.scalars(
        select(Obra).order_by(Obra.id).options(selectinload(Obra.capitulos).selectinload(Capitulo.paginas))
    ).all()
    nomes = _nomes(obras)
    sem_capitulo = {la.arquivo: la for la in db.scalars(select(NoIpad).where(NoIpad.capitulo_id.is_(None)))}
    vao: list[_Vai] = []
    estao: list[tuple[_Vez, int]] = []
    for obra in obras:
        leitura = lista.ler(obra)
        espera = em_pausa = leitura.situacao in ("tempo", "terminei")
        falta = leitura.faltando[0][0] if leitura.faltando else inf
        quantos_antes = 0
        for capitulo in obra.capitulos:
            la = capitulo.no_ipad
            arquivo = f"{nomes[capitulo.id]}.{formato}"
            if la is None and arquivo in sem_capitulo:  # saiu do app e voltou, ou ela trouxe outro no lugar
                la = sem_capitulo.pop(arquivo)
                la.capitulo_id = capitulo.id
                if not (raiz / arquivo).exists():
                    la = _esquecer(db, capitulo, la)
            if la is not None:
                la.sumiu = not (raiz / la.arquivo).exists()
                lido = capitulo.numero <= leitura.lido_ate
                outro_formato = not la.arquivo.endswith(f".{formato}")  # o iPad dela pode nem abrir este: saem todos já
                sai = lido or outro_formato or (la.sumiu and apagados_voltam)
                if sai or not _acertar_nome(db, raiz, la, nomes[capitulo.id]):
                    _tirar(raiz, la)
                    la = _esquecer(db, capitulo, la)
                    _mudancas += 1
            if capitulo.numero <= leitura.lido_ate:
                continue
            vez = (em_pausa, quantos_antes, obra.id)
            quantos_antes += 1
            como_o_app_pos = la is not None and _como_o_app_pos(raiz, la)
            if como_o_app_pos:
                estao.append((vez, capitulo.id))
            if capitulo.baixado_em is not None and (la is None or la.sumiu):
                continue  # ela mesma o baixou, ou apagou o que o app mandou
            versao = _versao(capitulo, formato)
            if la is None:
                espera = espera or capitulo.numero > falta or not _pode_ir(capitulo)
                vai = not espera
            else:
                vai = la.versao != versao and como_o_app_pos and _pode_ir(capitulo)
            if vai:
                vao.append(_Vai(vez, capitulo.id, arquivo, versao, obra.titulo, capitulo.numero))
    db.commit()
    return sorted(vao, key=lambda vai: vai.vez), sorted(estao, reverse=True)


def _esquecer(db: Session, capitulo: Capitulo, la: NoIpad) -> None:
    """O arquivo não está mais lá. Se ela ainda não leu o capítulo (ou voltar atrás no que leu), ele vai de novo."""
    db.delete(la)
    capitulo.baixado_em = None
    db.commit()
    db.expire(capitulo, ["no_ipad"])


def _acertar_nome(db: Session, raiz: Path, la: NoIpad, nome: str) -> bool:
    """Se ela mudou o nome da obra ou o número do capítulo, o do arquivo muda junto. False = já há outro com esse nome."""
    atual = Path(la.arquivo)
    novo = Path(f"{nome}{atual.suffix}")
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
        _esperam_a_vez(set())
        return
    with _trava:
        try:
            raiz = pasta_do_app(raiz.parent, mudar_o_nome=True)
            with SessionLocal() as db:
                vao, estao = _conferir(db, raiz, escolhas["formato"])
            _abrir_espaco(raiz, _ocupado(raiz) - escolhas["espaco"], estao)  # ela deu menos espaço do que antes
            for versao in _pesam.keys() - {vai.versao for vai in vao}:
                del _pesam[versao]
            _problema, _sem_espaco = None, 0
            for i, vai in enumerate(vao):
                if _acordar.is_set():  # alguma coisa acabou de mudar: começa de novo
                    return
                if len(_que_nao_subiram(raiz)) >= POR_VEZ:
                    _esperam_a_vez({outro.capitulo_id for outro in vao[i:]})
                    return
                if shutil.disk_usage(raiz.parent).free < DISCO_QUASE_CHEIO:
                    _problema = "O disco do computador está quase cheio. Os próximos vão quando tiver espaço."
                    break
                _mandando = {"obra_titulo": vai.obra_titulo, "numero": vai.numero}
                if not _mandar(raiz, vai, escolhas["formato"], escolhas["espaco"], estao):
                    _sem_espaco = len(vao) - i
                    break
            _esperam_a_vez(set())
        except Exception:
            _problema = "Não consegui mexer na pasta do iCloud. Vou tentar de novo daqui a pouco."
            raise
        finally:
            _mandando = None


def _esperam_a_vez(capitulos: set[int]) -> None:
    global _na_vez, _mudancas
    if capitulos != _na_vez:
        _na_vez = capitulos
        _mudancas += 1


def _abrir_espaco(raiz: Path, falta: int, estao: list[tuple[_Vez, int]], para: _Vez | None = None) -> bool:
    """Tira os que ela vai ler por último, e só os que vêm depois de `para`. False = nem assim cabe (e nenhum sai)."""
    global _mudancas
    saem, olhados = [], 0
    with SessionLocal() as db:
        for vez, capitulo_id in estao:
            if falta <= 0 or (para is not None and vez <= para):
                break
            olhados += 1
            capitulo = db.get(Capitulo, capitulo_id)
            if capitulo and capitulo.no_ipad:  # ela pode tê-lo tirado do app agora
                saem.append(capitulo)
                falta -= capitulo.no_ipad.tamanho
        if falta > 0:
            return False
        del estao[:olhados]
        for capitulo in saem:
            _tirar(raiz, capitulo.no_ipad)
            _esquecer(db, capitulo, capitulo.no_ipad)
            _mudancas += 1
    return True


def _mandar(raiz: Path, vai: _Vai, formato: str, espaco: int, estao: list[tuple[_Vez, int]]) -> bool:
    """False = não cabe."""
    global _mudancas
    with SessionLocal() as db:
        capitulo = db.get(Capitulo, vai.capitulo_id)
        if capitulo is None or not _pode_ir(capitulo) or _versao(capitulo, formato) != vai.versao:
            _acordar.set()  # mudou enquanto os outros iam
            return True
        ja_la = capitulo.no_ipad is not None
        o_de_antes = capitulo.no_ipad.tamanho if ja_la else 0
        conteudo = exportacao.preparar(capitulo)

    def cabe(peso: int) -> bool:
        return _abrir_espaco(raiz, _ocupado(raiz) - o_de_antes + peso - espaco, estao, vai.vez)

    if not cabe(_pesam.get(vai.versao, 0)):
        return False
    destino = raiz / vai.arquivo
    dela = destino.exists() and not ja_la  # ela pôs um com o mesmo nome: o capítulo já está lá
    if not dela:
        dados = exportacao.montar(conteudo, formato, leve=True)
        _pesam[vai.versao] = len(dados)
        if not cabe(len(dados)):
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
            db.delete(la)
            db.flush()
        if dela:
            capitulo.baixado_em = capitulo.baixado_em or datetime.now()
        else:
            db.add(NoIpad(arquivo=vai.arquivo, capitulo_id=capitulo.id, tamanho=len(dados), versao=vai.versao))
        db.commit()
    _mudancas += 1
    return True


def olhar_sempre() -> None:
    if os.environ.get("TRADUTOR_SEM_AJUSTES"):  # nos testes
        return
    while True:
        espera = INTERVALO
        try:
            rever_os_de_antes()
            arrumar()
            ver_o_icloud()
        except Exception:  # noqa: BLE001  (o iCloud estava com o arquivo aberto, por exemplo)
            _log.exception("Falha ao pôr os capítulos na pasta do iPad")
            espera = DEPOIS_DE_UM_ERRO
        _acordar.wait(espera)


# ---------- O iCloud está mandando? ----------

def _que_nao_subiram(raiz: Path) -> set[str]:
    with SessionLocal() as db:
        la = db.scalars(select(NoIpad.arquivo).where(NoIpad.sumiu.is_(False))).all()
    return {arquivo for arquivo in la if not icloud.subiu(raiz / arquivo)}


def rever_os_de_antes() -> None:
    """Uma vez só. A versão de antes punha todos na pasta de uma vez: os que o iCloud ainda não mandou saem de lá, e vão de novo
    na ordem."""
    raiz = pasta()
    if raiz is None or not configuracoes.opcao("no_ipad") or configuracoes.versao_feita("poucos_por_vez") >= 1:
        return
    nao_subiram = _que_nao_subiram(raiz)
    with SessionLocal() as db:
        for capitulo in db.scalars(select(Capitulo).join(NoIpad)).all():
            la = capitulo.no_ipad
            if la.arquivo not in nao_subiram or not _como_o_app_pos(raiz, la):
                continue
            try:
                _tirar(raiz, la)
            except OSError:  # o iCloud está com ele aberto: este fica
                capitulo.baixado_em = None
                db.commit()
            else:
                _esquecer(db, capitulo, la)
    configuracoes.marcar_versao_feita("poucos_por_vez", 1)


def _chegaram() -> bool:
    """Os que ele acabou de mandar passam a estar com ela."""
    with SessionLocal() as db:
        esperando = select(Capitulo).join(NoIpad).where(NoIpad.sumiu.is_(False), Capitulo.baixado_em.is_(None))
        chegaram = [c for c in db.scalars(esperando) if c.no_ipad.arquivo not in _subindo]
        for capitulo in chegaram:
            capitulo.baixado_em = datetime.now()
        db.commit()
    return bool(chegaram)


def anda() -> bool:
    """O que está na pasta vai chegar ao iPad: há iCloud neste computador, e ele não está parado."""
    return pasta() is not None and _parado_ha < PARADO


def a_caminho(capitulo: Capitulo) -> bool:
    """Ela vai achá-lo no iPad sem baixar: o iCloud o está mandando, ou ele espera a vez."""
    na_pasta = capitulo.no_ipad is not None and not capitulo.no_ipad.sumiu
    return capitulo.baixado_em is None and (na_pasta or capitulo.id in _na_vez) and anda()


def ver_o_icloud() -> None:
    """Vê o que ele já mandou, e conta há quanto tempo está parado, com capítulos esperando."""
    global _subindo, _parado_ha, _olhou_em, _mudancas
    raiz, andava = pasta(), anda()
    agora, antes = monotonic(), _subindo
    _subindo = _que_nao_subiram(raiz) if raiz else set()
    if not _subindo or antes - _subindo:
        _parado_ha = 0.0  # não falta nenhum, ou um acabou de subir
    else:
        _parado_ha += min(agora - _olhou_em, 2 * INTERVALO)  # o computador pode ter dormido nesse meio tempo
    _olhou_em = agora
    if (raiz and _chegaram()) or anda() != andava:
        _mudancas += 1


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
        "subindo": len(_que_nao_subiram(raiz)) if raiz else 0,
        "ocupado": _ocupado(raiz) if raiz else 0,
        "mandando": _mandando,
        "na_vez": len(_na_vez),
        "sem_espaco": _sem_espaco,
        "mudancas": _mudancas,
        "problema": _problema or (ICLOUD_PARADO if _parado_ha >= PARADO else None),
    }

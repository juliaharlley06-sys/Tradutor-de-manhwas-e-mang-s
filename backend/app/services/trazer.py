"""A busca de capítulos (pipeline/suwayomi.py). Ela escolhe a obra uma vez, pela capa, e marca os capítulos; o app traz um de
cada vez, em segundo plano.

O que já existe em português só perde os anúncios do grupo de tradução (ja_em_portugues.py) e deixa uma cópia em CBZ na pasta
da obra. O que só existe em inglês entra na fila, para o app traduzir.

O que falta trazer fica no banco (`ATrazer`) e continua quando o app abre de novo. O site só é procurado quando ela pede: o
app não fica olhando lá sozinho. O que havia lá na última vez fica guardado, e a lista de leitura conta com isso.
"""

import json
import logging
import shutil
import threading
import time
from collections import Counter, deque
from collections.abc import Iterable
from datetime import datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.models.tabelas import ATrazer, Capitulo, Obra
from app.pipeline import sites, suwayomi
from app.pipeline.importacao import CapituloExtraido, PaginaExtraida, ler_imagem
from app.pipeline.suwayomi import CapituloLa, NaoAdiantaInsistir, ObraLa, SuwayomiFora
from app.services import apagados, capas, catalogo, fila, lista, pasta_automatica, tarefas
from app.services.capitulos import salvar_capitulo

TENTATIVAS = 3  # por capítulo
ESPERA_DEPOIS_DE_FALHAR = 20.0  # segundos
ENTRE_CAPITULOS = 2.0  # segundos, para não pesar no site
ESPERA_SE_OCUPADO = 2.0  # segundos
OUTRO_IDIOMA = timedelta(days=7)  # de quanto em quanto tempo ver se a obra chegou ao idioma que faltava

_trava = threading.Lock()
_rodando = False
_atual: dict | None = None  # o que está vindo: {"pedido_id", "feitas", "paginas"}
_falhas: dict[int, int] = {}  # quantas vezes cada pedido já falhou
_chegaram: deque[dict] = deque(maxlen=100)  # desde que o app abriu, do mais novo para o mais antigo
_vistos: dict[int, list[CapituloLa]] = {}  # obra → os capítulos que a janela mostrou
_log = logging.getLogger(__name__)


# ---------- Escolher a obra e ver os capítulos ----------

def nome_para_procurar(obra: Obra) -> str:
    """O do catálogo é o que os sites costumam usar; sem ele, o do link do site ou o título que ela deu."""
    no_catalogo = json.loads(obra.catalogo_json or "{}").get("titulo")
    return no_catalogo or (sites.nome_no_link(obra.site_url) if obra.site_url else None) or obra.titulo


def procurar(obra: Obra, nome: str) -> list[list[ObraLa]]:
    """Cada obra com a versão de cada idioma, a em português primeiro. A que mais parece com o nome vem antes."""
    versoes: dict[tuple[str, str], list[tuple[int, ObraLa]]] = {}
    for idioma in lista.idiomas_da_busca(obra):
        for lugar, la in enumerate(suwayomi.procurar(nome, idioma)):
            versoes.setdefault((la.fonte, la.endereco), []).append((lugar, la))
    em_ordem = sorted(versoes.values(), key=lambda achadas: min(lugar for lugar, _la in achadas))
    return [[la for _lugar, la in achadas] for achadas in em_ordem]


def _guardado(obra: Obra, idioma: str) -> dict:
    """{"id", "endereco", "titulo", "fonte", "capitulos": os números que havia lá, "em": quando ela olhou}. Se a obra não existe
    nesse idioma, só o `em`."""
    return json.loads(getattr(obra, lista.BUSCA[idioma]) or "{}")


def _guardar(obra: Obra, idioma: str, la: ObraLa | None, achados: Iterable[CapituloLa] = ()) -> None:
    dados = {"em": datetime.now().isoformat(timespec="seconds")}
    if la is not None:
        dados |= {"id": la.id, "endereco": la.endereco, "titulo": la.titulo, "fonte": la.fonte}
        dados["capitulos"] = [c.numero for c in achados]
    setattr(obra, lista.BUSCA[idioma], json.dumps(dados, ensure_ascii=False))


def escolhida(obra: Obra) -> list[ObraLa]:
    """A versão de cada idioma, a em português primeiro. Vazia: ela ainda não escolheu."""
    return [
        ObraLa(la["id"], la["titulo"], la["endereco"], la["fonte"], idioma)
        for idioma in lista.idiomas_da_busca(obra)
        if (la := _guardado(obra, idioma)).get("id") is not None
    ]


def olhou_em(obra: Obra) -> datetime:
    return max(datetime.fromisoformat(_guardado(obra, la.idioma)["em"]) for la in escolhida(obra))


def escolher(obra: Obra, ids: Iterable[int]) -> list[CapituloLa]:
    """`ids`: o da versão de cada idioma."""
    versoes = [suwayomi.capitulos(id_) for id_ in ids]
    for idioma in lista.BUSCA:
        _guardar(obra, idioma, None)
    if catalogo.arquivo_da_capa(obra.catalogo_id) is None:
        try:
            capas.guardar_original(obra, suwayomi.capa(versoes[0][0].id))
        except SuwayomiFora:
            pass
    return _ver(obra, versoes)


def capitulos(obra: Obra) -> list[CapituloLa]:
    """Os que há no site agora."""
    _procurar_o_outro_idioma(obra)
    return _ver(obra, [suwayomi.capitulos(la.id, la.endereco) for la in escolhida(obra)])


def _procurar_o_outro_idioma(obra: Obra) -> None:
    """Depois que ela a escolheu, a obra pode ter ganhado capítulos no idioma que faltava."""
    versoes = escolhida(obra)
    for idioma in set(lista.idiomas_da_busca(obra)) - {la.idioma for la in versoes}:
        olhado = _guardado(obra, idioma).get("em")
        if olhado and datetime.now() - datetime.fromisoformat(olhado) < OUTRO_IDIOMA:
            continue
        try:
            achadas = suwayomi.procurar(versoes[0].titulo, idioma)
        except SuwayomiFora:
            continue  # fica para a próxima vez
        mesma = (versoes[0].fonte, versoes[0].endereco)
        _guardar(obra, idioma, next((la for la in achadas if (la.fonte, la.endereco) == mesma), None))


def _ver(obra: Obra, versoes: list[tuple[ObraLa, list[CapituloLa]]]) -> list[CapituloLa]:
    """Um capítulo que existe nos dois idiomas vem em português: não precisa traduzir."""
    juntos: dict[float, CapituloLa] = {}
    for la, achados in sorted(versoes, key=lambda versao: versao[0].idioma == "pt"):
        um_de_cada = _um_de_cada(achados)
        _guardar(obra, la.idioma, la, um_de_cada)
        juntos |= {c.numero: c for c in um_de_cada}
    _vistos[obra.id] = vistos = [juntos[numero] for numero in sorted(juntos)]
    lista.viu_na_busca(obra)
    return vistos


def _um_de_cada(achados: Iterable[CapituloLa]) -> list[CapituloLa]:
    """O mesmo capítulo pode estar lá várias vezes, cada uma de um grupo. Fica a do grupo que fez mais capítulos da obra, para
    os nomes não mudarem no meio dela; no empate, a mais nova. Os que não têm número ficam de fora."""
    com_numero = [c for c in achados if c.numero >= 0]
    do_grupo = Counter(c.grupo for c in com_numero)
    melhor = {c.numero: c for c in sorted(com_numero, key=lambda c: (do_grupo[c.grupo], c.quando))}
    return [melhor[numero] for numero in sorted(melhor)]


# ---------- Pedir ----------

def pedir(db: Session, obra: Obra, numeros: set[float]) -> int:
    """Devolve quantos vão ser trazidos. Um que já está no app dá lugar ao que vem do site."""
    la = _vistos.get(obra.id) or capitulos(obra)
    ja_pedidos = {p.numero: p for p in db.scalars(select(ATrazer).where(ATrazer.obra_id == obra.id))}
    quantos = 0
    for c in la:
        if c.numero not in numeros:
            continue
        pedido = ja_pedidos.get(c.numero)
        if pedido is None:
            pedido = ATrazer(obra_id=obra.id, numero=c.numero)
            db.add(pedido)
        pedido.id_la, pedido.endereco, pedido.idioma, pedido.erro = c.id, c.endereco, c.idioma, None
        quantos += 1
    db.commit()
    for capitulo in obra.capitulos:
        if capitulo.numero in numeros and capitulo.fila_ordem is not None:
            fila.remover(capitulo.id)  # o que vem entra no lugar dele
    _garantir_trabalhador()
    return quantos


def desistir(db: Session, obra_id: int) -> None:
    """Ela não quer mais os que faltam desta obra (nem os que deram erro)."""
    db.execute(delete(ATrazer).where(ATrazer.obra_id == obra_id))
    db.commit()


def retomar() -> None:
    """Ao abrir o app: continua o que faltava trazer."""
    _garantir_trabalhador()


def estado() -> dict:
    with _trava:
        atual = dict(_atual) if _atual else {"pedido_id": None}
    with SessionLocal() as db:
        pedidos = db.scalars(select(ATrazer).order_by(ATrazer.id)).all()
        titulos = dict(db.execute(select(Obra.id, Obra.titulo)).all())
    return {
        "instalado": suwayomi.instalado(),
        "pedidos": [
            {
                "obra_id": p.obra_id,
                "numero": p.numero,
                "em_portugues": p.idioma == "pt",
                "estado": "erro" if p.erro else "vindo" if p.id == atual["pedido_id"] else "esperando",
                "feitas": atual["feitas"] if p.id == atual["pedido_id"] else 0,
                "paginas": atual["paginas"] if p.id == atual["pedido_id"] else 0,
                "mensagem": p.erro,
            }
            for p in pedidos
        ],
        "chegaram": [{**c, "obra_titulo": titulos[c["obra_id"]]} for c in list(_chegaram) if c["obra_id"] in titulos],
    }


# ---------- Trazer ----------

def _garantir_trabalhador() -> None:
    global _rodando
    with _trava:
        if _rodando or not suwayomi.instalado():
            return
        _rodando = True
    threading.Thread(target=_trabalhar, daemon=True).start()


def _proximo() -> ATrazer | None:
    with SessionLocal() as db:
        return db.scalar(select(ATrazer).where(ATrazer.erro.is_(None)).order_by(ATrazer.id).limit(1))


def _trabalhar() -> None:
    global _rodando, _atual
    while True:
        with _trava:
            pedido = _proximo()
            if pedido is None:
                _rodando = False
                return
            _atual = {"pedido_id": pedido.id, "feitas": 0, "paginas": 0}
        esperar = ENTRE_CAPITULOS
        try:
            with tarefas.trabalhando():
                _trazer(pedido)
            _falhas.pop(pedido.id, None)
        except NaoAdiantaInsistir as erro:
            _com_erro(str(erro))
        except SuwayomiFora as erro:
            esperar = _falhou(pedido.id, str(erro))
        except Exception:  # noqa: BLE001  (um capítulo com problema não para os outros)
            _log.exception("Não consegui trazer um capítulo")
            esperar = _falhou(pedido.id, "Aconteceu um erro inesperado.")
        finally:
            with _trava:
                _atual = None
        time.sleep(esperar)


def _com_erro(mensagem: str, pedido_id: int | None = None) -> None:
    """Sem `pedido_id`, todos os que esperam."""
    with SessionLocal() as db:
        quais = ATrazer.erro.is_(None) if pedido_id is None else ATrazer.id == pedido_id
        db.execute(update(ATrazer).where(quais).values(erro=mensagem))
        db.commit()


def _falhou(pedido_id: int, mensagem: str) -> float:
    """Devolve quantos segundos esperar antes do próximo."""
    _falhas[pedido_id] = _falhas.get(pedido_id, 0) + 1
    if _falhas[pedido_id] >= TENTATIVAS:
        del _falhas[pedido_id]
        _com_erro(mensagem, pedido_id)
        return ENTRE_CAPITULOS
    return ESPERA_DEPOIS_DE_FALHAR


def _ainda_quer(pedido_id: int) -> bool:
    """Ela pode ter desistido, ou apagado a obra, no meio do caminho."""
    with SessionLocal() as db:
        return db.get(ATrazer, pedido_id) is not None


def _trazer(pedido: ATrazer) -> None:
    if shutil.disk_usage(DATA_DIR).free < apagados.DISCO_QUASE_CHEIO:
        raise NaoAdiantaInsistir("O computador está quase sem espaço. Libere um pouco e peça de novo.")
    paginas = _pegar_paginas(pedido)
    if paginas is None or not _ainda_quer(pedido.id):
        return
    while _ocupado(pedido):
        time.sleep(ESPERA_SE_OCUPADO)
    em_portugues = pedido.idioma == "pt"
    with SessionLocal() as db:
        if not em_portugues:
            db.execute(update(Obra).where(Obra.id == pedido.obra_id, Obra.idioma_original.is_(None)).values(idioma_original="en"))
        capitulo_id = salvar_capitulo(
            db, pedido.obra_id, pedido.numero, None, CapituloExtraido(paginas, {"estado": "certa"}), em_portugues,
            substituir=True,
        )
        if not em_portugues:
            fila.adicionar([capitulo_id])
        db.execute(delete(ATrazer).where(ATrazer.id == pedido.id))
        db.commit()
    _chegaram.appendleft(
        {"obra_id": pedido.obra_id, "numero": pedido.numero, "em_portugues": em_portugues, "quando": datetime.now()}
    )
    if em_portugues:
        pasta_automatica.guardar_copia(capitulo_id)


def _pegar_paginas(pedido: ATrazer) -> list[PaginaExtraida] | None:
    """Todas, ou um erro: um capítulo sem uma página não serve. None = ela desistiu."""
    with suwayomi.programa.ligado():
        rotas = suwayomi.paginas(pedido.id_la, pedido.endereco)
        paginas = []
        try:
            for i, rota in enumerate(rotas, start=1):
                if not _ainda_quer(pedido.id):
                    return None
                pagina = ler_imagem(suwayomi.imagem(rota), f"{i:03d}")
                if pagina is None:
                    raise SuwayomiFora("Uma das páginas chegou estragada.")
                paginas.append(pagina)
                with _trava:
                    _atual.update(feitas=i, paginas=len(rotas))
        finally:
            suwayomi.esquecer_paginas()
    return paginas


def _ocupado(pedido: ATrazer) -> bool:
    """O app está traduzindo agora mesmo o capítulo que este vai substituir."""
    with SessionLocal() as db:
        id_ = db.scalar(select(Capitulo.id).where(Capitulo.obra_id == pedido.obra_id, Capitulo.numero == pedido.numero))
    return id_ is not None and tarefas.capitulo_ocupado(id_)

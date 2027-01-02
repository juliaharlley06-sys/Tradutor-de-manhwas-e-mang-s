"""Os capítulos que já existem em português (pipeline/suwayomi.py). Ela escolhe a obra uma vez, pela capa, e marca os capítulos;
o app traz um de cada vez, em segundo plano. Cada um chega pronto na biblioteca, com uma cópia em CBZ na pasta da obra.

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
from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.models.tabelas import ATrazer, Capitulo, Obra
from app.pipeline import sites, suwayomi
from app.pipeline.importacao import CapituloExtraido, PaginaExtraida, ler_imagem
from app.pipeline.suwayomi import CapituloLa, NaoAdiantaInsistir, SuwayomiFora
from app.services import apagados, fila, lista, pasta_automatica, tarefas
from app.services.capitulos import salvar_capitulo

TENTATIVAS = 3  # por capítulo
ESPERA_DEPOIS_DE_FALHAR = 20.0  # segundos
ENTRE_CAPITULOS = 2.0  # segundos, para não pesar no site
ESPERA_SE_OCUPADO = 2.0  # segundos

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


def escolhida(obra: Obra) -> dict | None:
    """{"id", "endereco", "titulo", "fonte", "capitulos": os números que havia lá, "em": quando ela olhou}"""
    return json.loads(obra.portugues_json) if obra.portugues_json else None


def escolher(obra: Obra, id_la: int) -> list[CapituloLa]:
    la, achados = suwayomi.capitulos(id_la)
    return _ver(obra, {"id": la.id, "endereco": la.endereco, "titulo": la.titulo, "fonte": la.fonte}, achados)


def capitulos(obra: Obra) -> list[CapituloLa]:
    """Os que há no site agora."""
    la = escolhida(obra)
    return _ver(obra, la, suwayomi.capitulos(la["id"], la["endereco"])[1])


def _ver(obra: Obra, la: dict, achados: list[CapituloLa]) -> list[CapituloLa]:
    _vistos[obra.id] = vistos = _um_de_cada(achados)
    agora = {"capitulos": [c.numero for c in vistos], "em": datetime.now().isoformat(timespec="seconds")}
    obra.portugues_json = json.dumps(la | agora, ensure_ascii=False)
    lista.viu_em_portugues(obra)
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
        pedido.id_la, pedido.endereco, pedido.erro = c.id, c.endereco, None
        quantos += 1
    db.commit()
    for capitulo in obra.capitulos:
        if capitulo.numero in numeros and capitulo.fila_ordem is not None:
            fila.remover(capitulo.id)  # não precisa mais traduzir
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
            _log.exception("Não consegui trazer um capítulo em português")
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
    with SessionLocal() as db:
        capitulo_id = salvar_capitulo(
            db, pedido.obra_id, pedido.numero, None, CapituloExtraido(paginas, {"estado": "certa"}), em_portugues=True,
            substituir=True,
        )
        db.execute(delete(ATrazer).where(ATrazer.id == pedido.id))
        db.commit()
    _chegaram.appendleft({"obra_id": pedido.obra_id, "numero": pedido.numero, "quando": datetime.now()})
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

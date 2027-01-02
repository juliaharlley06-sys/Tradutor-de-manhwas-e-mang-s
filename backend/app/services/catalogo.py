"""As obras da lista no catálogo (pipeline/catalogo.py): se terminaram, quantos capítulos já saíram, a light novel de onde
vieram, quem as publica no original e as parecidas.

Ela liga a obra uma vez, clicando na capa certa; daí em diante o app confere sozinho, com o intervalo de `CONFERIR`, e a
lista mostra o que mudou. O que o catálogo respondeu fica em `Obra.catalogo_json`, e as capas em data/catalogo/.
"""

import json
import logging
import os
import threading
import time
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.arquivos import por_no_lugar
from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.models.tabelas import Obra
from app.pipeline import catalogo
from app.pipeline.catalogo import Achada, CatalogoFora, SemEssaObra, Serie
from app.services import configuracoes, lista

CAPAS = DATA_DIR / "catalogo"
CONFERIR = timedelta(hours=12)
CONFERIR_ACABADA = timedelta(days=30)  # às vezes ganha uma temporada nova
INTERVALO = 600.0  # segundos entre uma olhada e outra no que já venceu
PARECIDAS = 3

_capas: dict[int, str] = {}  # de onde baixar a capa das obras que já apareceram
_travas: dict[int, threading.Lock] = defaultdict(threading.Lock)  # a mesma capa não é baixada duas vezes ao mesmo tempo
_log = logging.getLogger(__name__)


def _exigir_ligado() -> None:
    if not configuracoes.opcao("catalogo"):
        raise CatalogoFora("A busca de obras na internet está desligada nas Configurações.")


def _lembrar_capas(achadas: list[Achada]) -> None:
    _capas.update({a.id: a.capa for a in achadas if a.capa})


def procurar(nome: str) -> list[Achada]:
    _exigir_ligado()
    achadas = catalogo.procurar(nome)
    _lembrar_capas(achadas)
    return achadas


def buscar(serie_id: int) -> Serie:
    _exigir_ligado()
    serie = catalogo.buscar(serie_id)
    _lembrar_capas([serie.achada])
    return serie


def buscar_para_ligar(serie_id: int) -> Serie:
    return catalogo.com_a_novel(buscar(serie_id))


# ---------- Ligar uma obra ----------

def _falta_saber(novel: dict | None) -> bool:
    """A obra veio de uma novel, mas o catálogo ainda não disse nada dela."""
    return bool(novel and novel["id"]) and not any(novel[campo] for campo in ("estado", "volumes", "capitulos"))


def _guardar(obra: Obra, serie: Serie) -> None:
    antes = json.loads(obra.catalogo_json or "{}") if obra.catalogo_id == serie.achada.id else {}
    novel = asdict(serie.novel)
    if _falta_saber(novel) and (sabia := antes.get("novel")) and sabia["id"] == novel["id"]:
        novel = sabia  # desta vez ele não respondeu
    obra.catalogo_id = serie.achada.id
    obra.catalogo_em = datetime.now()
    obra.catalogo_json = json.dumps(
        {
            **{nome: valor for nome, valor in antes.items() if nome == "parecidas"},
            "titulo": serie.achada.titulo,
            "url": serie.achada.url,
            "adulta": serie.achada.adulta,
            "completa": serie.situacao.estado in ("completa", "cancelada") if serie.situacao.estado else None,
            **asdict(serie.situacao),
            "idioma": serie.idioma,
            "originais": serie.originais,
            "novel": novel,
            "indicadas": [asdict(i) for i in serie.indicadas],
        },
        ensure_ascii=False,
    )


def ligar(obra: Obra, serie: Serie) -> None:
    _guardar(obra, serie)
    obra.completa = obra.ultimo_lancado = None
    _mudou_o_catalogo(obra)
    _trazer_capa(serie.achada)


def _trazer_capa(achada: Achada) -> None:
    _lembrar_capas([achada])
    try:
        capa(achada.id)
    except CatalogoFora:
        pass  # a obra fica sem ela até a próxima conferida


def desligar(obra: Obra) -> None:
    obra.catalogo_id = obra.catalogo_json = obra.catalogo_em = None
    _mudou_o_catalogo(obra)


def _mudou_o_catalogo(obra: Obra) -> None:
    if lista.ultimo_que_saiu(obra)[1] != "site":  # quando é o site que conta, nada mudou
        lista.nada_e_novidade(obra)


def arquivo_da_capa(serie_id: int | None) -> Path | None:
    """A capa do catálogo, se já foi baixada."""
    arquivo = CAPAS / f"{serie_id}.jpg"
    return arquivo if serie_id is not None and arquivo.is_file() else None


def capa(serie_id: int) -> Path:
    with _travas[serie_id]:
        if pronta := arquivo_da_capa(serie_id):
            return pronta
        if serie_id not in _capas:
            raise CatalogoFora("Esta capa não existe.")
        _exigir_ligado()
        dados = catalogo.baixar_capa(_capas[serie_id])
        CAPAS.mkdir(parents=True, exist_ok=True)
        nova = CAPAS / f"{serie_id}.nova"
        nova.write_bytes(dados)
        por_no_lugar(nova, CAPAS / f"{serie_id}.jpg")
        return CAPAS / f"{serie_id}.jpg"


# ---------- Conferir de tempos em tempos ----------

def _venceu(obra: Obra, agora: datetime) -> bool:
    dados = json.loads(obra.catalogo_json or "{}")
    if obra.catalogo_em is None or "novel" not in dados:  # quem guardou foi uma versão de antes do app, que não a perguntava
        return True
    de_vez_em_quando = dados.get("acabou") and not _falta_saber(dados["novel"])
    return agora - obra.catalogo_em > (CONFERIR_ACABADA if de_vez_em_quando else CONFERIR)


def conferir_lancamentos(agora: datetime | None = None) -> int:
    """Pergunta ao catálogo sobre as obras que não são conferidas há algum tempo. Devolve quantas foram."""
    if not configuracoes.opcao("catalogo"):
        return 0
    agora = agora or datetime.now()
    with SessionLocal() as db:
        venceram = [
            (obra.id, obra.catalogo_id)
            for obra in db.scalars(select(Obra).where(Obra.catalogo_id.is_not(None)))
            if _venceu(obra, agora)
        ]
    for obra_id, serie_id in venceram:
        try:
            serie = catalogo.com_a_novel(catalogo.buscar(serie_id))
        except SemEssaObra:
            serie = None  # fica o que já se sabia
        with SessionLocal() as db:
            obra = db.get(Obra, obra_id)
            if obra is None or obra.catalogo_id != serie_id:
                continue
            if serie is None:
                obra.catalogo_em = agora
                obra.catalogo_json = json.dumps({"novel": None, **json.loads(obra.catalogo_json or "{}")}, ensure_ascii=False)
            else:
                _guardar(obra, serie)
            db.commit()
        if serie is not None:
            _trazer_capa(serie.achada)
    return len(venceram)


def comecar_a_conferir() -> None:
    if not os.environ.get("TRADUTOR_SEM_AJUSTES"):  # nos testes
        threading.Thread(target=_conferir_sempre, daemon=True).start()


def _conferir_sempre() -> None:
    while True:
        try:
            conferir_lancamentos()
        except CatalogoFora:
            pass  # sem internet, por exemplo: fica para a próxima olhada
        except Exception:  # noqa: BLE001
            _log.exception("Falha ao conferir os lançamentos")
        time.sleep(INTERVALO)


# ---------- Parecidas ----------

def parecidas(db: Session, obra: Obra) -> list[Achada]:
    """Até três obras que lembram esta e ainda não estão na lista dela. As adultas só aparecem se esta também for."""
    dados = json.loads(obra.catalogo_json or "{}")
    na_lista = set(db.scalars(select(Obra.catalogo_id).where(Obra.catalogo_id.is_not(None))))
    if "parecidas" not in dados:
        escolhidas: list[Achada] = []
        for indicada in dados.get("indicadas", []):
            if indicada["id"] in na_lista:
                continue
            achada = buscar(indicada["id"]).achada  # a indicação não diz se é adulta, nem se é um livro
            if achada.tipo not in catalogo.NAO_SAO_QUADRINHOS and (dados.get("adulta") or not achada.adulta):
                escolhidas.append(achada)
            if len(escolhidas) == PARECIDAS:
                break
        dados["parecidas"] = [asdict(a) for a in escolhidas]
        obra.catalogo_json = json.dumps(dados, ensure_ascii=False)
        db.commit()
    achadas = [Achada(**a) for a in dados["parecidas"]]
    _lembrar_capas(achadas)
    return [a for a in achadas if a.id not in na_lista]

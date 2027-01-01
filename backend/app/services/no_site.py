"""O que há no site de cada obra (pipeline/no_site.py). O app olha sempre que ela o abre e, com ele aberto, de tempos em
tempos; o que achou fica em `Obra.site_json`, que a lista de leitura usa (`lista.no_site`).

Se o site deixa de responder, continua valendo a última lista que o app viu.
"""

import json
import logging
import os
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.db import SessionLocal
from app.models.tabelas import Obra
from app.pipeline import no_site
from app.pipeline.sites import nome_do_site
from app.services import configuracoes, lista

COM_O_APP_ABERTO = timedelta(hours=6)
AO_ABRIR = timedelta(minutes=10)  # abrir o app várias vezes seguidas não enche o site de pedidos
SEM_LISTA = timedelta(days=7)  # onde o app nunca viu a lista (o site não deixa, por exemplo)
INTERVALO = 600.0  # segundos entre uma olhada e outra no que já venceu
SITES_JUNTOS = 4

_uma_por_vez = threading.Lock()
_trava = threading.Lock()
_em_andamento = 0
_mudancas = 0  # desde que o app abriu (a tela olha este número para saber se algo mudou)
_log = logging.getLogger(__name__)


def _venceu(visto: dict | None, intervalo: timedelta, agora: datetime) -> bool:
    if visto is None:
        return True
    return agora - datetime.fromisoformat(visto["em"]) > (intervalo if visto["capitulos"] else max(intervalo, SEM_LISTA))


def olhar(intervalo: timedelta = COM_O_APP_ABERTO, obra_id: int | None = None) -> None:
    """As obras que não são olhadas há mais tempo que `intervalo`, ou só uma, olhada há pouco ou não."""
    if not configuracoes.opcao("no_site"):
        return
    with _uma_por_vez:
        agora = datetime.now()
        por_site = defaultdict(list)
        with SessionLocal() as db:
            for obra in db.scalars(select(Obra).where(Obra.site_url.is_not(None)).options(selectinload(Obra.capitulos))):
                if obra.id == obra_id or (obra_id is None and _venceu(lista.no_site(obra), intervalo, agora)):
                    ja_tem = frozenset(c.numero for c in obra.capitulos)
                    por_site[nome_do_site(obra.site_url)].append((obra.id, obra.site_url, obra.idioma_original, ja_tem))
        with ThreadPoolExecutor(SITES_JUNTOS) as juntos:
            list(juntos.map(_olhar_um_site, por_site.values()))


def _olhar_um_site(obras: list[tuple[int, str, str | None, frozenset[float]]]) -> None:
    global _mudancas
    for obra_id, url, idioma, ja_tem in obras:
        try:
            achado = no_site.olhar(url, idioma, ja_tem)
        except no_site.SiteFora:
            return  # fica para a próxima olhada
        except Exception:  # noqa: BLE001  (uma página que o app não soube ler não pode atrapalhar as outras)
            _log.exception("Falha ao ler a página de %s", nome_do_site(url))
            continue
        with SessionLocal() as db:
            obra = db.get(Obra, obra_id)
            if obra is not None and obra.site_url == url:
                _guardar(obra, achado)
                db.commit()
        with _trava:
            _mudancas += 1


def _guardar(obra: Obra, achado: no_site.NoSite) -> None:
    quem_contava = lista.ultimo_que_saiu(obra)[1]
    visto = {"url": obra.site_url, "estado": achado.estado, "em": datetime.now().isoformat(timespec="seconds")}
    if achado.estado == "ok":
        visto |= {"capitulos": achado.capitulos, "trancados": achado.trancados, "visto_em": visto["em"]}
    else:
        antes = lista.no_site(obra) or {"capitulos": [], "trancados": [], "visto_em": None}
        visto |= {nome: antes[nome] for nome in ("capitulos", "trancados", "visto_em")}
    obra.site_json = json.dumps(visto)
    if lista.ultimo_que_saiu(obra)[1] != quem_contava:
        lista.nada_e_novidade(obra)


# ---------- Em segundo plano ----------

def _em_segundo_plano(intervalo: timedelta, obra_id: int | None) -> None:
    global _em_andamento
    try:
        olhar(intervalo, obra_id)
    except Exception:  # noqa: BLE001
        _log.exception("Falha ao olhar os sites")
    finally:
        with _trava:
            _em_andamento -= 1


def comecar(intervalo: timedelta = AO_ABRIR, obra_id: int | None = None) -> None:
    """Olha sem fazer ninguém esperar."""
    global _em_andamento
    if os.environ.get("TRADUTOR_SEM_AJUSTES"):  # nos testes
        return
    with _trava:
        _em_andamento += 1
    threading.Thread(target=_em_segundo_plano, args=(intervalo, obra_id), daemon=True).start()


def comecar_a_olhar() -> None:
    comecar()
    if not os.environ.get("TRADUTOR_SEM_AJUSTES"):
        threading.Thread(target=_olhar_sempre, daemon=True).start()


def _olhar_sempre() -> None:
    while True:
        time.sleep(INTERVALO)
        comecar(COM_O_APP_ABERTO)


def estado() -> dict:
    with _trava:
        return {"olhando": _em_andamento > 0, "mudancas": _mudancas}

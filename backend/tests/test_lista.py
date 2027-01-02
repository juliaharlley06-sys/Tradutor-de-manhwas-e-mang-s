"""A lista de leitura e o diário: o que ela baixa, até onde leu e em que dia."""

import json
import shutil
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Capitulo, Diario, Obra
from app.services import copias, diario, lista, tarefas
from tests.test_biblioteca import _png
from tests.test_copias import _capitulo, limpo  # noqa: F401  (cada teste começa com a biblioteca vazia)

HOJE = date.today()
ONTEM = HOJE - timedelta(days=1)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def diario_vazio():
    shutil.rmtree(diario.CAPAS, ignore_errors=True)
    with SessionLocal() as db:
        db.query(Diario).delete()
        db.commit()


def _obra(client, *numeros, titulo="A obra", **campos) -> int:
    obra_id = client.post("/api/obras", json={"titulo": titulo, "idioma_original": "en"}).json()["id"]
    for numero in numeros:
        _capitulo(client, obra_id, numero)
    if campos:
        with SessionLocal() as db:
            for nome, valor in campos.items():
                setattr(db.get(Obra, obra_id), nome, valor)
            db.commit()
    return obra_id


def _leitura(client, obra_id) -> dict:
    return client.get(f"/api/obras/{obra_id}").json()["leitura"]


def _li(client, obra_id, ate) -> dict:
    resposta = client.post(f"/api/obras/{obra_id}/li", json={"ate": ate})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()["leitura"]


def _baixar(client, obra_id, *numeros, dia: date = HOJE) -> None:
    """Baixa como ela baixa, pelo navegador. `dia`: como se tivesse sido nesse dia."""
    ids = {c["numero"]: c["id"] for c in client.get(f"/api/obras/{obra_id}").json()["capitulos"]}
    if dia == HOJE:
        resposta = client.get(f"/api/obras/{obra_id}/exportar", params={"capitulos": [ids[n] for n in numeros]})
        assert resposta.status_code == 200
        return
    with SessionLocal() as db:
        obra = lista.carregar(db, obra_id)
        quais = [c for c in obra.capitulos if c.numero in numeros]
        lista.baixou(db, obra, quais, datetime(dia.year, dia.month, dia.day, 20))
        db.commit()


def _no_diario(dia=None) -> list[tuple]:
    with SessionLocal() as db:
        return [
            (n.dia, json.loads(n.lidos_json), json.loads(n.baixados_json), n.terminou)
            for n in db.scalars(select(Diario).order_by(Diario.dia, Diario.obra_id))
            if dia in (None, n.dia)
        ]


# ---------- Até onde ela leu ----------

def test_comeca_pelo_capitulo_antes_do_primeiro_que_ela_trouxe(client):
    leitura = _leitura(client, _obra(client, 23, 24, 26, 30))
    assert (leitura["situacao"], leitura["lido_ate"], leitura["lido_ate_confirmado"]) == ("lendo", 22, False)
    assert leitura["faltando"] == [{"de": 25, "ate": 25}, {"de": 27, "ate": 29}]
    assert (leitura["ultimo_no_app"], leitura["faltam_ler"], leitura["faltam_no_site"]) == (30, 8, None)
    assert leitura["para_baixar"]["quantos"] == 4


@pytest.mark.parametrize("numeros", [(1, 2, 3), (0, 1, 2), (0.5, 1, 2)])
def test_do_comeco_nada_foi_lido_e_nada_falta(client, numeros):
    leitura = _leitura(client, _obra(client, *numeros))
    assert (leitura["lido_ate"], leitura["faltando"], leitura["para_baixar"]["quantos"]) == (None, [], 3)


def test_capitulo_dividido_em_partes_nao_e_buraco(client):
    assert _leitura(client, _obra(client, 1, 2.1, 2.2, 3))["faltando"] == []


def test_obra_sem_capitulos_e_para_ler_depois(client):
    obra_id = _obra(client)
    assert _leitura(client, obra_id)["situacao"] == "quero_ler"
    _capitulo(client, obra_id, 1)
    assert _leitura(client, obra_id)["situacao"] == "lendo"


def test_ler_tudo_do_app_deixa_em_dia(client):
    obra_id = _obra(client, 1, 2)
    assert _li(client, obra_id, 1)["situacao"] == "lendo"
    leitura = _li(client, obra_id, 2)
    assert (leitura["situacao"], leitura["lido_ate_confirmado"], leitura["para_baixar"]) == ("em_dia", True, None)


def test_obra_nova_ja_comeca_com_o_idioma_de_costume(client):
    nova = lambda **dados: client.post("/api/obras", json={"titulo": "Obra", **dados}).json()["idioma_original"]  # noqa: E731
    assert nova() is None  # a primeira: o app pergunta
    for idioma in ("ja", "en", "en"):
        nova(idioma_original=idioma)
    assert [nova(), nova(idioma_original="ko"), nova(idioma_original=None)] == ["en", "ko", None]


def test_as_estrelas_dela(client):
    obra_id = _obra(client, 1)

    def dar(nota):
        resposta = client.patch(f"/api/obras/{obra_id}", json={"nota": nota})
        return resposta.status_code, resposta.json().get("nota")

    assert client.get(f"/api/obras/{obra_id}").json()["nota"] is None
    assert [dar(nota) for nota in (4, 0, None, 5)] == [(200, 4), (200, 0), (200, None), (200, 5)]
    assert [dar(nota)[0] for nota in (6, -1, 2.5)] == [422, 422, 422]
    client.patch(f"/api/obras/{obra_id}", json={"titulo": "Outro nome"})
    assert client.get("/api/obras").json()[0]["nota"] == 5


def test_dados_escritos_por_ela_quando_o_catalogo_nao_tem_a_obra(client):
    obra_id = _obra(client, 1, 2)
    client.patch(f"/api/obras/{obra_id}", json={"completa": True, "ultimo_lancado": 5})
    leitura = _li(client, obra_id, 2)
    assert (leitura["situacao"], leitura["faltam_no_site"], leitura["faltam_ler"]) == ("lendo", 3, 3)
    assert _li(client, obra_id, 5)["situacao"] == "terminei"
    client.patch(f"/api/obras/{obra_id}", json={"completa": False})
    assert _leitura(client, obra_id)["situacao"] == "em_dia"


def test_capitulo_sem_a_traducao_pronta_ainda_nao_da_para_baixar(client):
    obra_id = _obra(client, 1, 2)
    with SessionLocal() as db:
        db.scalar(select(Capitulo).where(Capitulo.numero == 2)).paginas[1].insercao_desatualizada = True
        db.commit()
    leitura = _leitura(client, obra_id)
    assert (leitura["para_baixar"]["ate"], leitura["em_preparo"]) == (1, 1)


# ---------- A parte da lista que ela escolhe ----------

def test_escolher_a_parte_da_lista_e_voltar_sozinha_quando_ela_le(client):
    obra_id = _obra(client, 1, 2, 3)
    mudada = client.patch(f"/api/obras/{obra_id}", json={"situacao": "tempo"}).json()["leitura"]
    assert (mudada["situacao"], mudada["situacao_escolhida"]) == ("tempo", True)
    assert _li(client, obra_id, 1)["situacao"] == "lendo"

    client.patch(f"/api/obras/{obra_id}", json={"situacao": "quero_ler"})
    _baixar(client, obra_id, 2)
    assert _leitura(client, obra_id)["situacao"] == "lendo"

    client.patch(f"/api/obras/{obra_id}", json={"situacao": "terminei"})
    assert _li(client, obra_id, 2)["situacao"] == "terminei"  # ela disse que terminou: só ela desfaz
    client.patch(f"/api/obras/{obra_id}", json={"situacao": None})
    assert _leitura(client, obra_id)["situacao"] == "lendo"


def test_link_do_site(client):
    obra_id = _obra(client, 1)
    assert client.patch(f"/api/obras/{obra_id}", json={"site_url": "www.site.com/series/a-obra"}).status_code == 200
    leitura = _leitura(client, obra_id)
    assert (leitura["site_url"], leitura["site_nome"]) == ("https://www.site.com/series/a-obra", "site.com")
    for ruim in ("javascript:alert(1)", "a obra", "file:///c:/x"):
        assert client.patch(f"/api/obras/{obra_id}", json={"site_url": ruim}).status_code == 422
    assert _leitura(client, obra_id)["site_nome"] == "site.com"
    client.patch(f"/api/obras/{obra_id}", json={"site_url": ""})
    assert _leitura(client, obra_id)["site_url"] is None


# ---------- O que ela baixa ----------

def test_baixar_deixa_com_ela_e_vai_para_o_diario(client):
    obra_id = _obra(client, 1, 2, 3)
    _baixar(client, obra_id, 1, 2)
    leitura = _leitura(client, obra_id)
    assert (leitura["com_ela"]["quantos"], leitura["com_ela"]["ate"], leitura["para_baixar"]["de"]) == (2, 2, 3)
    assert leitura["lido_ate"] is None  # baixar não é ler
    assert not leitura["perguntar"]  # acabou de baixar
    assert _no_diario() == [(HOJE, [], [1, 2], False)]

    capitulo = leitura["para_baixar"]["ids"][0]
    assert client.get(f"/api/capitulos/{capitulo}/exportar", params={"formato": "pdf"}).status_code == 200
    assert _no_diario() == [(HOJE, [], [1, 2, 3], False)]


def test_baixar_de_novo_nao_muda_nada(client):
    obra_id = _obra(client, 1, 2, 3)
    _li(client, obra_id, 1)
    _baixar(client, obra_id, 2, dia=ONTEM)
    _baixar(client, obra_id, 1, 2)
    assert _no_diario() == [(ONTEM, [], [2], False)]
    assert _leitura(client, obra_id)["perguntar"]


def test_baixar_os_proximos_em_outro_dia_conta_os_de_antes_como_lidos(client):
    obra_id = _obra(client, 1, 2, 3, 4, 5)
    _baixar(client, obra_id, 1, 2, dia=ONTEM)
    assert _leitura(client, obra_id)["perguntar"]
    _baixar(client, obra_id, 3)
    _baixar(client, obra_id, 4)  # no mesmo dia: o 3 continua com ela
    leitura = _leitura(client, obra_id)
    assert (leitura["lido_ate"], leitura["com_ela"]["de"], leitura["com_ela"]["ate"]) == (2, 3, 4)
    assert _no_diario() == [(ONTEM, [1, 2], [1, 2], False), (HOJE, [], [3, 4], False)]


def test_baixar_os_de_antes_depois_nao_conta_nada(client):
    obra_id = _obra(client, 1, 2, 3)
    _baixar(client, obra_id, 3, dia=ONTEM)
    _baixar(client, obra_id, 1)
    assert _leitura(client, obra_id)["lido_ate"] is None


def test_o_resto_conta_no_dia_em_que_ela_disse_ate_onde_leu(client):
    obra_id = _obra(client, 1, 2, 3, 4)
    _baixar(client, obra_id, 1, 2, 3, dia=HOJE - timedelta(days=5))
    with SessionLocal() as db:
        lista.marcar_lido(db, lista.carregar(db, obra_id), 1, HOJE - timedelta(days=2))
        db.commit()
    _baixar(client, obra_id, 4)
    assert _no_diario(HOJE - timedelta(days=2)) == [(HOJE - timedelta(days=2), [1, 2, 3], [], False)]


def test_um_problema_na_lista_nao_impede_o_download(client, monkeypatch):
    obra_id = _obra(client, 1)
    monkeypatch.setattr(lista, "baixou", lambda *_: 1 / 0)
    _baixar(client, obra_id, 1)
    assert _no_diario() == []


def test_ja_leu(client):
    obra_id = _obra(client, 1, 2, 3)
    _baixar(client, obra_id, 1, 2, dia=ONTEM)
    client.post(f"/api/obras/{obra_id}/ainda-nao-li")
    assert not _leitura(client, obra_id)["perguntar"]
    with SessionLocal() as db:
        obra = lista.carregar(db, obra_id)
        assert lista.ler(obra, HOJE + timedelta(days=lista.DIAS_ATE_PERGUNTAR_DE_NOVO)).perguntar
        obra.perguntar_em = None
        db.commit()

    assert not _li(client, obra_id, 1)["perguntar"]  # acabou de responder, mesmo com o 2 ainda com ela
    assert _no_diario(HOJE) == [(HOJE, [1], [], False)]
    client.patch(f"/api/obras/{obra_id}", json={"situacao": "tempo"})
    with SessionLocal() as db:
        assert not lista.ler(lista.carregar(db, obra_id), HOJE + timedelta(days=30)).perguntar


# ---------- O diário ----------

def test_o_que_ela_ja_tinha_lido_antes_da_lista_nao_vai_para_o_diario(client):
    obra_id = _obra(client, 1, 2, 3, 4)
    _li(client, obra_id, 2)
    assert _no_diario() == []
    _li(client, obra_id, 3)
    _li(client, obra_id, 6)  # os dois últimos, no site
    assert _no_diario() == [(HOJE, [3, 4, 5, 6], [], False)]


def test_desfazer_tira_do_diario(client):
    obra_id = _obra(client, 1, 2, 3)
    _baixar(client, obra_id, 1, 2, 3, dia=ONTEM)
    _li(client, obra_id, 2)
    assert _li(client, obra_id, None)["lido_ate"] is None
    assert _no_diario() == [(ONTEM, [], [1, 2, 3], False)]
    _li(client, obra_id, 3)
    _li(client, obra_id, 1)
    assert _no_diario(HOJE) == [(HOJE, [1], [], False)]


def test_o_fim_da_obra_fica_marcado_no_dia(client):
    obra_id = _obra(client, 1, 2, completa=True, ultimo_lancado=2)
    _baixar(client, obra_id, 1, 2)
    assert _li(client, obra_id, 2)["situacao"] == "terminei"
    assert _no_diario() == [(HOJE, [1, 2], [1, 2], True)]
    _li(client, obra_id, 1)
    assert _no_diario() == [(HOJE, [1], [1, 2], False)]

    client.patch(f"/api/obras/{obra_id}", json={"situacao": "terminei"})
    assert _no_diario()[-1][-1]
    client.patch(f"/api/obras/{obra_id}", json={"situacao": "tempo"})
    assert not _no_diario()[-1][-1]


def test_dizer_que_terminou_uma_obra_antiga_nao_inventa_um_dia(client):
    client.patch(f"/api/obras/{_obra(client, 1)}", json={"situacao": "terminei"})
    assert _no_diario() == []


def test_o_mes(client):
    uma, outra = _obra(client, 1, 2, 3, titulo="Uma"), _obra(client, 1, 2, titulo="Outra", completa=True, ultimo_lancado=2)
    with SessionLocal() as db:
        for obra_id, dia, ate in ((uma, "2026-11-30", 1), (uma, "2026-12-01", 2), (uma, "2026-12-31", 3), (outra, "2026-12-31", 2)):
            obra = lista.carregar(db, obra_id)
            obra.lido_ate = lista.lido_ate(obra)
            lista.marcar_lido(db, obra, ate, date.fromisoformat(dia))
        db.commit()
    dezembro = client.get("/api/diario", params={"mes": "2026-12"}).json()
    assert [(n["dia"], n["obra_titulo"], n["lidos"]) for n in dezembro["notas"]] == [
        ("2026-12-01", "Uma", [2]), ("2026-12-31", "Uma", [3]), ("2026-12-31", "Outra", [1, 2]),
    ]
    assert dezembro["resumo"] == {"capitulos": 4, "dias": 2, "obras": 2, "terminadas": 1, "preferida": "Uma"}
    assert dezembro["primeiro_dia"] == "2026-11-30"
    assert client.get("/api/diario", params={"mes": "2027-01"}).json()["notas"] == []
    assert client.get("/api/diario", params={"mes": "2026-13"}).status_code == 422


def test_no_dia_em_que_leu_os_baixados_nao_se_repetem(client):
    obra_id = _obra(client, 1, 2, 3)
    _baixar(client, obra_id, 1, 2, 3)
    _li(client, obra_id, 2)
    nota = client.get("/api/diario", params={"mes": f"{HOJE:%Y-%m}"}).json()["notas"][0]
    assert (nota["lidos"], nota["baixados"]) == ([1, 2], [3])


def test_carimbar_mudar_o_dia_e_apagar(client):
    obra_id = _obra(client, 1, 2, 3)
    _baixar(client, obra_id, 1, dia=ONTEM)
    _li(client, obra_id, 1)
    with SessionLocal() as db:
        de_ontem, de_hoje = db.scalars(select(Diario.id).order_by(Diario.dia))

    carimbada = client.patch(f"/api/diario/{de_hoje}", json={"carimbos": ["amei", "chorei", "amei"]}).json()
    assert carimbada["carimbos"] == ["amei", "chorei"]
    assert client.patch(f"/api/diario/{de_hoje}", json={"carimbos": ["outro"]}).status_code == 422

    junta = client.patch(f"/api/diario/{de_hoje}", json={"dia": str(ONTEM)}).json()
    assert (junta["id"], junta["dia"], junta["lidos"], junta["carimbos"]) == (de_ontem, str(ONTEM), [1], ["amei", "chorei"])
    assert len(_no_diario()) == 1
    antes = str(HOJE - timedelta(days=40))
    assert client.patch(f"/api/diario/{junta['id']}", json={"dia": antes}).json()["dia"] == antes
    assert client.patch(f"/api/diario/{junta['id']}", json={"dia": str(HOJE + timedelta(days=1))}).status_code == 422

    assert client.delete(f"/api/diario/{junta['id']}").status_code == 204
    assert client.delete(f"/api/diario/{junta['id']}").status_code == 404
    assert _leitura(client, obra_id)["lido_ate"] == 1  # a lista não muda


# ---------- Tirar do app ----------

def test_tirar_do_app_um_capitulo_ja_baixado_conta_como_lido(client):
    obra_id = _obra(client, 1, 2, 3)
    _li(client, obra_id, None)
    _baixar(client, obra_id, 1, 2, dia=ONTEM)
    capitulos = client.get(f"/api/obras/{obra_id}").json()["capitulos"]
    client.delete(f"/api/capitulos/{capitulos[0]['id']}")
    leitura = _leitura(client, obra_id)
    assert (leitura["lido_ate"], leitura["faltando"], leitura["com_ela"]["de"]) == (1, [], 2)
    assert _no_diario() == [(ONTEM, [1], [1, 2], False)]


def test_tirar_do_app_um_que_ela_nao_baixou_nao_conta(client):
    obra_id = _obra(client, 1, 2, 3)
    _li(client, obra_id, None)
    _baixar(client, obra_id, 2)
    capitulos = client.get(f"/api/obras/{obra_id}").json()["capitulos"]
    client.delete(f"/api/capitulos/{capitulos[1]['id']}")  # o 1 ela ainda não leu
    assert _leitura(client, obra_id)["lido_ate"] is None
    client.delete(f"/api/capitulos/{capitulos[0]['id']}")
    leitura = _leitura(client, obra_id)
    assert (leitura["lido_ate"], leitura["faltando"]) == (None, [{"de": 1, "ate": 2}])


def test_tirar_os_capitulos_e_manter_na_lista(client):
    obra_id = _obra(client, 11, 12)
    with SessionLocal() as db:
        capitulo = db.scalar(select(Capitulo).where(Capitulo.numero == 11))
        pasta = DATA_DIR / "obras" / str(obra_id) / "capitulos" / str(capitulo.id)
        (pasta / "capa.jpg").write_bytes(b"a capa")
        capitulo.capa_arquivo = (pasta / "capa.jpg").relative_to(DATA_DIR).as_posix()
        db.commit()
    apagado = client.delete(f"/api/obras/{obra_id}", params={"manter_na_lista": True}).json()["apagado_id"]

    obra = client.get(f"/api/obras/{obra_id}").json()
    assert (obra["capitulos"], obra["leitura"]["lido_ate"], obra["leitura"]["situacao"]) == ([], 10, "em_dia")
    assert client.get(obra["capa_url"]).content == b"a capa"

    assert client.post(f"/api/apagados/{apagado}/devolver").status_code == 200
    assert [c["numero"] for c in client.get(f"/api/obras/{obra_id}").json()["capitulos"]] == [11, 12]
    assert client.get("/api/apagados").json() == []


def test_o_diario_continua_quando_a_obra_e_apagada(client):
    obra_id = _obra(client, 1, titulo="A que foi embora")
    with SessionLocal() as db:
        pasta = DATA_DIR / "obras" / str(obra_id)
        (pasta / "capa.png").write_bytes(_png(900, 1200))
        db.get(Obra, obra_id).capa_arquivo = f"obras/{obra_id}/capa.png"
        db.commit()
    _baixar(client, obra_id, 1)
    apagado = client.delete(f"/api/obras/{obra_id}").json()["apagado_id"]

    def nota():
        return client.get("/api/diario", params={"mes": f"{HOJE:%Y-%m}"}).json()["notas"][0]

    assert (nota()["obra_id"], nota()["obra_titulo"], nota()["lidos"]) == (None, "A que foi embora", [1])
    assert nota()["capa_url"] == f"/api/diario/capas/{obra_id}"
    assert client.get(nota()["capa_url"]).headers["content-type"] == "image/jpeg"

    client.post(f"/api/apagados/{apagado}/devolver")
    assert nota()["obra_id"] == obra_id

    client.delete(f"/api/obras/{obra_id}")
    shutil.rmtree(DATA_DIR / "obras" / str(obra_id))  # passou o prazo: o app apagou de vez
    assert _obra(client, titulo="Outra") > obra_id  # não herda o diário dela


# ---------- Cópias de segurança ----------

def test_voltar_para_uma_copia_traz_a_lista_e_o_diario_dela(client):
    obra_id = _obra(client, 1, 2, 3)
    _li(client, obra_id, None)
    with SessionLocal() as db:
        lista.marcar_lido(db, lista.carregar(db, obra_id), 1, ONTEM)
        db.commit()
    copias.fazer("2026-01-01")
    with SessionLocal() as db:
        lista.marcar_lido(db, lista.carregar(db, obra_id), 2, ONTEM)
        db.commit()
    _li(client, obra_id, 3)

    tarefas.executar(tid := tarefas.criar(), lambda _t: copias.voltar(tid, "2026-01-01"))
    assert tarefas.obter(tid)["estado"] == "concluida"
    assert _leitura(client, obra_id)["lido_ate"] == 1
    assert _no_diario() == [(ONTEM, [1], [], False), (HOJE, [3], [], False)]  # o que veio depois continua lá


def test_guardar_capa_so_de_quem_esta_no_diario(client):
    obra_id = _obra(client, 1)
    client.delete(f"/api/obras/{obra_id}")
    assert not diario.capa_guardada(obra_id).exists()

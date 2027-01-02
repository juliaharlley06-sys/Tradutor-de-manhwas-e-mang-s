"""O catálogo de obras (MangaUpdates), sempre de mentira: nenhum teste usa a internet."""

import io
import json
import time
from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Obra
from app.pipeline import catalogo as cliente_do_catalogo
from app.pipeline.catalogo import CatalogoFora, Situacao, situacao, sobre_a_novel
from app.services import catalogo, configuracoes
from tests.test_copias import _capitulo, limpo  # noqa: F401  (cada teste começa com a biblioteca vazia)


def _serie(id_, titulo, status="10 Chapters (Ongoing)", ultimo=10, tipo="Manhwa", generos=(), indicadas=(), **mais):
    return {
        "series_id": id_, "title": titulo, "url": f"https://www.mangaupdates.com/series/{id_}", "type": tipo, "year": "2024",
        "image": {"url": {"original": f"https://cdn.mangaupdates.com/image/{id_}.png"}},
        "genres": [{"genre": g} for g in generos], "status": status, "latest_chapter": ultimo, "completed": False,
        "publishers": [], "category_recommendations": [],
        "recommendations": [
            {"series_id": i, "series_name": f"Obra {i}", "series_url": "", "weight": peso, "series_image": {"url": {}}}
            for i, peso in indicadas
        ],
        **mais,
    }


class CatalogoFalso:
    """Responde como o de verdade. `series` muda durante o teste; `resposta` toma o lugar de todas as outras."""

    def __init__(self):
        self.series = {}
        self.pedidos = []
        self.resposta = None

    def por(self, *series):
        self.series.update({s["series_id"]: s for s in series})

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        self.pedidos.append(pedido)
        if self.resposta is not None:
            if isinstance(self.resposta, Exception):
                raise self.resposta
            return self.resposta
        if pedido.url.host == "cdn.mangaupdates.com":
            png = io.BytesIO()
            Image.new("RGBA", (40, 60), (200, 100, 150, 255)).save(png, format="PNG")
            return httpx.Response(200, content=png.getvalue())
        if pedido.url.path == "/v1/series/search":
            achadas = [s for s in self.series.values() if json.loads(pedido.content)["search"].lower() in s["title"].lower()]
            return httpx.Response(200, json={"results": [{"record": s, "hit_title": s["title"]} for s in achadas]})
        serie = self.series.get(int(pedido.url.path.rsplit("/", 1)[1]))
        return httpx.Response(200, json=serie) if serie else httpx.Response(404)

    def perguntadas(self):
        return [int(p.url.path.rsplit("/", 1)[1]) for p in self.pedidos if p.method == "GET" and p.url.host.startswith("api.")]


@pytest.fixture
def falso(monkeypatch):
    import shutil

    falso = CatalogoFalso()
    monkeypatch.setattr(cliente_do_catalogo, "TRANSPORTE", httpx.MockTransport(falso))
    monkeypatch.setattr(cliente_do_catalogo, "INTERVALO", 0.0)
    monkeypatch.setattr(cliente_do_catalogo, "_proximo_pedido", 0.0)
    shutil.rmtree(catalogo.CAPAS, ignore_errors=True)
    catalogo._capas.clear()
    configuracoes.escolher_opcao("catalogo", True)
    return falso


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _obra(client, *numeros, **dados) -> int:
    obra_id = client.post("/api/obras", json={"titulo": "A obra", "idioma_original": "en", **dados}).json()["id"]
    for numero in numeros:
        _capitulo(client, obra_id, numero)
    return obra_id


def _leitura(client, obra_id) -> dict:
    return client.get(f"/api/obras/{obra_id}").json()["leitura"]


# ---------- O que o catálogo diz ----------

@pytest.mark.parametrize(
    ("texto", "ultimo", "esperado"),  # esperado: no original, até qual saiu em inglês, quantos são no original, acabou
    [
        ("79 Chapters (Ongoing)\n\nS1: 40 Chapters (Complete)", 82, ("em_andamento", 82, 79, False)),
        ("645 Chapters (Ongoing)  \n\n20 Volumes (Complete)", 641, ("em_andamento", 641, 645, False)),
        ("200 Chapters (Complete)", 150, ("completa", 150, 200, False)),  # em inglês ainda falta
        ("200 Chapters + Prologue (Complete)", 199, ("completa", 199, 200, True)),
        ("30 Chapters (Cancelled)", 28, ("cancelada", 28, 30, True)),
        ("S1: 45 Chapters (Complete)\nS2: (Hiatus)", 45, ("em_pausa", 45, 45, False)),
        ("17 Volumes (Completed)", 120, ("completa", 120, None, False)),  # não dá para saber se saiu tudo
        ("17 Volumes (Ongoing)", None, ("em_andamento", None, None, False)),
        ("30 Chapters (Ongoing)", None, ("em_andamento", 30, 30, False)),
        ("", 0, (None, None, None, False)),
        # Na conta da temporada.
        ("652 Chapters (Ongoing)\n\nS1: 78 Chapters\nS2: 337 Chapters\nS3: 235 Chapters", 235, ("em_andamento", 650, 652, False)),
        ("S1: 45 Chapters (Complete)\nS2: 50~ Chapters (Complete)\nEpilogue: 5 Chapters (Complete)", 3, ("completa", 98, 100, True)),
        ("200 Chapters (Ongoing)\n\nS1: 110 Chapters (1-110)\nS2: 90 Chapters (111-200)", 80, ("em_andamento", 80, 200, False)),
        ("S1: 311 Chapters (1-311)\nS2: 6 Chapters (312\\~) (Ongoing)", 317, ("em_andamento", 317, 317, False)),
        # A história extra continua, depois do fim; o "ongoing" dos volumes não conta.
        ("247 Chapters + Review (Complete)\n\nS4: 69 Chapters (179-247) + Review\nSS: 10 Chapters (Ongoing) (248-257)", 250, ("em_andamento", 250, 257, False)),
        ("247 Chapters (Complete)\n\n**Print:**\n\n12 Volumes (ongoing)", 247, ("completa", 247, 247, True)),
        ("12 Chapters (1998-2001) (Complete)", 12, ("completa", 12, 12, True)),  # anos
    ],
)
def test_situacao_no_original_e_em_ingles(texto, ultimo, esperado):
    assert situacao(texto, ultimo, False) == Situacao(*esperado)


@pytest.mark.parametrize(
    ("texto", "ultimo", "esperado"),
    [
        ("", 40, ("completa", 40, None, True)),
        ("8 Volumes (Complete)", 194, ("completa", 194, None, True)),
        ("124 Chapters (102 Main Story + 22 Side Story; Complete)  \n10 Volumes (Complete)", 87, ("completa", 124, 124, True)),
        ("200 Chapters + Prologue (Complete)\n\nS1: 110 Chapters (1-110)", 1, ("completa", 200, 200, True)),
        ("247 Chapters (Complete)\n\nSS: 10 Chapters (Ongoing) (248-257)", 1, ("em_andamento", 257, 257, False)),
    ],
)
def test_toda_em_ingles(texto, ultimo, esperado):
    """O último que saiu às vezes é o de uma edição nova."""
    assert situacao(texto, ultimo, True) == Situacao(*esperado)


@pytest.mark.parametrize(
    ("texto", "esperado"),  # esperado: o estado, os volumes e, sem eles, os capítulos
    [
        ("14 Volumes (13 Volumes + 1 SS Volume; Complete)", ("completa", 14, None)),
        ("270 WN Chapters (Complete)  \n14 Volumes (Complete)  \n8 Kanzenban Volumes (Ongoing)", ("completa", 14, None)),
        ("10 Web Volumes (Complete)  \n16 Volumes (Ongoing)", ("em_andamento", 16, None)),
        ("551 WN Chapters (Complete)  \n23 Digital Volumes (Complete)  \n20 Physical Volumes (Complete)", ("completa", 20, None)),
        ("18 Volumes (Digital; Complete)  \n10 Volumes (Physical; Ongoing)", ("em_andamento", 10, None)),
        ("205 WN Chapters (Hiatus)  \n7 Volumes", ("em_pausa", 7, None)),
        ("12 Web Volumes (Ongoing)", ("em_andamento", 12, None)),
        ("1916 Chapters (Ongoing)", ("em_andamento", None, 1916)),
        ("165 Chapters + 54 Side Stories (Complete)", ("completa", None, 165)),
        ("88 WN Chapters (Cancelled)", ("cancelada", None, 88)),
        ("", (None, None, None)),
    ],
)
def test_a_novel_em_volumes_ou_em_capitulos(texto, esperado):
    assert sobre_a_novel(texto) == esperado


def _relacao(id_, nome, relacao):
    return {"related_series_id": id_, "related_series_name": nome, "relation_type": relacao}


def _categoria(nome, a_favor=5, contra=0):
    return {"category": nome, "votes_plus": a_favor, "votes_minus": contra}


@pytest.mark.parametrize(
    ("relacoes", "categorias", "veio", "de"),
    [
        ([_relacao(70, "Glass Flower (Novel)", "Adapted From")], [], True, 70),
        ([_relacao(70, "Glass Flower\xa0(Novel)", "Main Story")], [_categoria("Based on a Novel")], True, 70),
        ([_relacao(69, "Glass Flower", "Adapted From"), _relacao(70, "Glass Flower (Novel)", "Adapted From")], [], True, 70),
        ([], [_categoria("Based on a Webnovel")], True, None),
        ([], [_categoria("Based on a Japanese Novel")], True, None),
        # A novel é que veio da obra.
        ([_relacao(70, "Glass Flower: Winter (Novel)", "Side Story"), _relacao(71, "Glass Flower 2 (Novel)", "Main Story")], [], False, None),
        ([_relacao(69, "Glass Flower", "Adapted From")], [_categoria("Based on a Manga")], False, None),
        ([], [_categoria("Blood-Based Powers"), _categoria("Based on a Novel", 1, 6)], False, None),
    ],
)
def test_de_que_novel_a_obra_veio(falso, relacoes, categorias, veio, de):
    falso.por(_serie(7, "Glass Flower", related_series=relacoes, categories=categorias))
    novel = cliente_do_catalogo.buscar(7).novel
    assert (novel.veio, novel.id) == (veio, de)


@pytest.mark.parametrize(
    ("tipo", "publicacoes", "empresas", "esperado"),
    [
        ("Manga", [("Revista A", "Editora"), ("Revista B", "Editora"), ("Aplicativo", None)], [], ["Editora (Revista A, Revista B)", "Aplicativo"]),
        ("Manhwa", [("Site A", "Empresa"), ("site a", "Empresa"), ("Site B", "Outra")], [("Estúdio", "Original", "")], ["site a", "Site B"]),
        ("Manhwa", [], [("A", "Original", None), ("B", "English", ""), ("C", "Original", "Defunct"), ("D", "Original", "Expired")], ["A"]),
        ("Manhua", [], [(n, "Original", "") for n in "ABCDEF"], ["A", "B", "C", "D"]),
        ("Manhua", None, [], []),
    ],
)
def test_quem_publica_no_original(falso, tipo, publicacoes, empresas, esperado):
    falso.por(_serie(
        7, "Glass Flower", tipo=tipo,
        publications=publicacoes and [{"publication_name": p, "publisher_name": e} for p, e in publicacoes],
        publishers=[{"publisher_name": n, "type": t, "notes": o} for n, t, o in empresas],
    ))
    assert cliente_do_catalogo.buscar(7).originais == esperado


def test_procurar_so_quadrinhos_e_so_o_nome_sai_do_computador(client, falso):
    falso.por(_serie(1, "Flor de Vidro"), _serie(2, "Flor de Vidro (Novel)", tipo="Novel"), _serie(3, "Flor de Vidro 2", generos=["Adult"]))
    achadas = client.get("/api/catalogo/procurar", params={"nome": " flor de vidro "}).json()
    assert [(a["serie_id"], a["adulta"]) for a in achadas] == [(1, False), (3, True)]
    pedido = falso.pedidos[0]
    assert json.loads(pedido.content) == {"search": "flor de vidro", "perpage": 15}
    assert pedido.headers["user-agent"] == "leitor-pessoal/0.1"
    assert "cookie" not in pedido.headers and "referer" not in pedido.headers


def test_capa_guardada_em_jpeg(client, falso):
    falso.por(_serie(1, "Flor de Vidro"))
    assert client.get("/api/catalogo/1/capa").status_code == 404  # só as de uma busca
    capa = client.get("/api/catalogo/procurar", params={"nome": "flor"}).json()[0]["capa_url"]
    for _vez in range(2):
        resposta = client.get(capa)
        assert resposta.status_code == 200 and resposta.content.startswith(b"\xff\xd8")
    assert sum(p.url.host == "cdn.mangaupdates.com" for p in falso.pedidos) == 1


def test_as_capas_nao_esperam_uma_pela_outra(falso, monkeypatch):
    monkeypatch.setattr(cliente_do_catalogo, "INTERVALO", 0.3)  # é só para as buscas
    inicio = time.monotonic()
    for n in range(6):
        cliente_do_catalogo.baixar_capa(f"https://cdn.mangaupdates.com/image/{n}.png")
    assert time.monotonic() - inicio < 0.9


def test_capa_de_outro_endereco_e_recusada(falso):
    for url in ("https://site.com/image/1.png", "https://evilmangaupdates.com/1.png", "http://127.0.0.1:8000/api/obras"):
        with pytest.raises(CatalogoFora):
            cliente_do_catalogo.baixar_capa(url)
    assert falso.pedidos == []


def test_sem_internet_desligado_e_mandando_esperar(client, falso):
    def procurar():
        resposta = client.get("/api/catalogo/procurar", params={"nome": "flor"})
        return resposta.status_code, resposta.json()["detail"]

    falso.resposta = httpx.ConnectError("sem internet")
    assert procurar() == (503, "Não consegui falar com o catálogo. Confira a internet e tente de novo.")
    falso.resposta = httpx.Response(500)
    assert procurar()[0] == 503
    falso.resposta = httpx.Response(429, headers={"Retry-After": "120"})
    assert procurar()[0] == 503
    antes = len(falso.pedidos)
    falso.resposta = None
    assert "esperar" in procurar()[1]  # nem pergunta
    client.patch("/api/configuracoes", json={"catalogo": False})
    assert "Configurações" in procurar()[1]
    assert len(falso.pedidos) == antes


# ---------- Ligar uma obra ----------

def test_ligar_diz_quanto_falta(client, falso):
    falso.por(_serie(7, "Glass Flower", "30 Chapters (Ongoing)", 30, publishers=[
        {"publisher_name": "Inglesa", "type": "English", "notes": "30 Chapters"},
        {"publisher_name": "Coreana", "type": "Original", "notes": None},
    ]))
    obra_id = _obra(client, 1, 2)
    client.patch(f"/api/obras/{obra_id}", json={"completa": True, "ultimo_lancado": 2})
    leitura = client.put(f"/api/obras/{obra_id}/catalogo", json={"serie_id": 7}).json()["leitura"]
    assert (leitura["completa"], leitura["ultimo_lancado"], leitura["faltam_no_site"], leitura["faltam_ler"]) == (False, 30, 28, 30)
    assert leitura["catalogo"] == {
        "titulo": "Glass Flower", "url": "https://www.mangaupdates.com/series/7", "estado": "em_andamento",
        "idioma": "ko", "originais": ["Coreana"], "novel": {"veio": False, "estado": None, "volumes": None, "capitulos": None},
    }
    assert leitura["novidade"] is None  # o que já tinha saído não é novidade
    capa = client.get(f"/api/obras/{obra_id}").json()["capa_url"]
    assert client.get(capa).content == client.get("/api/catalogo/7/capa").content, "a original, e não uma página dela"

    leitura = client.delete(f"/api/obras/{obra_id}/catalogo").json()["leitura"]
    assert (leitura["catalogo"], leitura["ultimo_lancado"], leitura["completa"]) == (None, None, None)


def _com_novel(**mais):
    return _serie(7, "Glass Flower", related_series=[_relacao(70, "Glass Flower (Novel)", "Adapted From")], **mais)


def test_a_novel_de_onde_a_obra_veio(client, falso):
    falso.por(_com_novel(), _serie(70, "Glass Flower (Novel)", "3 Volumes (Ongoing)", tipo="Novel"))
    obra_id = _obra(client, serie_id=7)

    def novel():
        return _leitura(client, obra_id)["catalogo"]["novel"]

    assert novel() == {"veio": True, "estado": "em_andamento", "volumes": 3, "capitulos": None}
    falso.por(_serie(70, "Glass Flower (Novel)", "5 Volumes (Complete)", tipo="Novel"))
    _passou(obra_id, timedelta(hours=13))
    catalogo.conferir_lancamentos()
    assert novel() == {"veio": True, "estado": "completa", "volumes": 5, "capitulos": None}
    del falso.series[70]  # o catálogo não respondeu: fica o que já se sabia
    _passou(obra_id, timedelta(hours=13))
    assert catalogo.conferir_lancamentos() == 1
    assert novel()["volumes"] == 5


def test_sem_resposta_sobre_a_novel_a_obra_e_ligada_do_mesmo_jeito(client, falso):
    falso.por(_com_novel(status="10 Chapters (Complete)"))
    obra_id = _obra(client, serie_id=7)
    assert _leitura(client, obra_id)["catalogo"]["novel"] == {"veio": True, "estado": None, "volumes": None, "capitulos": None}
    falso.por(_serie(70, "Glass Flower (Novel)", "40 Chapters (Ongoing)", tipo="Novel"))
    _passou(obra_id, timedelta(hours=13))  # a obra acabou, mas falta saber da novel: não espera um mês
    assert catalogo.conferir_lancamentos() == 1
    assert _leitura(client, obra_id)["catalogo"]["novel"]["capitulos"] == 40


def test_o_que_a_versao_de_antes_guardou_e_conferido_de_novo(client, falso):
    falso.por(_serie(7, "Glass Flower", publishers=[{"publisher_name": "Coreana", "type": "Original", "notes": None}]), _serie(8, "Paper Moon"))
    obras = [_obra(client, serie_id=7), _obra(client, serie_id=8)]
    with SessionLocal() as db:
        for obra in db.query(Obra):
            dados = json.loads(obra.catalogo_json)
            obra.catalogo_json = json.dumps({n: v for n, v in dados.items() if n not in ("idioma", "originais", "novel")} | {"oficiais": ["X"]})
        db.commit()
    no_catalogo = _leitura(client, obras[0])["catalogo"]
    assert (no_catalogo["originais"], no_catalogo["novel"], no_catalogo["idioma"]) == ([], None, None)
    del falso.series[8]  # saiu do catálogo: não pergunta de novo a cada olhada
    assert [catalogo.conferir_lancamentos() for _vez in range(2)] == [2, 0]
    no_catalogo = _leitura(client, obras[0])["catalogo"]
    assert (no_catalogo["originais"], no_catalogo["novel"]["veio"], no_catalogo["idioma"]) == (["Coreana"], False, "ko")


def test_terminou_no_original_mas_em_ingles_ainda_falta(client, falso):
    falso.por(_serie(7, "Glass Flower", "8 Chapters (Complete)", 4))
    obra_id = _obra(client, 1, 2, 3, 4)
    client.put(f"/api/obras/{obra_id}/catalogo", json={"serie_id": 7})
    leitura = client.post(f"/api/obras/{obra_id}/li", json={"ate": 4}).json()["leitura"]
    assert (leitura["situacao"], leitura["completa"]) == ("em_dia", True)
    assert (leitura["ultimo_lancado"], leitura["total_no_original"], leitura["faltam_no_site"]) == (4, 8, 0)
    for numero in (5, 6, 7, 8):  # o site dela já tem todos
        _capitulo(client, obra_id, numero)
    leitura = client.post(f"/api/obras/{obra_id}/li", json={"ate": 8}).json()["leitura"]
    assert (leitura["situacao"], leitura["total_no_original"]) == ("terminei", None)


def test_o_site_dela_pode_estar_na_frente_do_catalogo(client, falso):
    falso.por(_serie(7, "Glass Flower", ultimo=1))
    obra_id = _obra(client, 1, 2.5)
    client.put(f"/api/obras/{obra_id}/catalogo", json={"serie_id": 7})
    leitura = _leitura(client, obra_id)
    assert (leitura["ultimo_lancado"], leitura["faltam_no_site"]) == (2.5, 0)


def test_criar_a_partir_do_catalogo(client, falso):
    falso.por(_serie(7, "Glass Flower"))
    obra = client.post("/api/obras", json={"titulo": "Flor de Vidro", "serie_id": 7}).json()
    assert (obra["titulo"], obra["leitura"]["situacao"]) == ("Flor de Vidro", "quero_ler")
    assert client.get(obra["capa_url"]).content == client.get("/api/catalogo/7/capa").content

    quantas = len(client.get("/api/obras").json())
    falso.resposta = httpx.ConnectError("sem internet")
    assert client.post("/api/obras", json={"titulo": "Outra", "serie_id": 8}).status_code == 503
    assert len(client.get("/api/obras").json()) == quantas  # não fica uma obra pela metade


def test_sem_a_capa_a_obra_e_ligada_do_mesmo_jeito(client, falso):
    falso.por(_serie(7, "Glass Flower", image={"url": {"original": None}}))
    obra = client.post("/api/obras", json={"titulo": "Flor de Vidro", "serie_id": 7}).json()
    assert (obra["capa_url"], obra["leitura"]["catalogo"]["titulo"]) == (None, "Glass Flower")
    falso.por(_serie(7, "Glass Flower"))  # agora ela vem
    _passou(obra["id"], timedelta(hours=13))
    catalogo.conferir_lancamentos()
    assert client.get(client.get(f"/api/obras/{obra['id']}").json()["capa_url"]).status_code == 200


# ---------- Capítulos novos ----------

def _passou(obra_id, tempo):
    with SessionLocal() as db:
        db.get(Obra, obra_id).catalogo_em -= tempo
        db.commit()


def test_capitulo_novo(client, falso):
    falso.por(_serie(7, "Glass Flower", ultimo=2))
    obra_id = _obra(client, 1, 2)
    client.put(f"/api/obras/{obra_id}/catalogo", json={"serie_id": 7})
    falso.por(_serie(7, "Glass Flower", ultimo=4))
    assert catalogo.conferir_lancamentos() == 0  # acabou de conferir
    _passou(obra_id, timedelta(hours=13))
    assert catalogo.conferir_lancamentos() == 1
    assert catalogo.conferir_lancamentos() == 0
    assert _leitura(client, obra_id)["novidade"] == {"de": 3, "ate": 4}

    client.patch(f"/api/obras/{obra_id}", json={"situacao": "tempo"})
    assert _leitura(client, obra_id)["novidade"] is None  # deu um tempo: o Mochi não avisa
    client.patch(f"/api/obras/{obra_id}", json={"situacao": None})

    _capitulo(client, obra_id, 3)
    assert _leitura(client, obra_id)["novidade"] == {"de": 4, "ate": 4}
    assert client.post(f"/api/obras/{obra_id}/novidade-vista").json()["leitura"]["novidade"] is None
    falso.por(_serie(7, "Glass Flower", ultimo=5))
    _passou(obra_id, timedelta(hours=13))
    catalogo.conferir_lancamentos()
    assert _leitura(client, obra_id)["novidade"] == {"de": 5, "ate": 5}
    for numero in (4, 5):
        _capitulo(client, obra_id, numero)
    assert _leitura(client, obra_id)["novidade"] is None  # já trouxe


def test_obra_terminada_e_conferida_de_mes_em_mes(client, falso):
    falso.por(_serie(7, "Glass Flower", "2 Chapters (Complete)", 2))
    obra_id = _obra(client, 1, 2)
    client.put(f"/api/obras/{obra_id}/catalogo", json={"serie_id": 7})
    client.post(f"/api/obras/{obra_id}/li", json={"ate": 2})
    assert _leitura(client, obra_id)["situacao"] == "terminei"
    _passou(obra_id, timedelta(days=2))
    assert catalogo.conferir_lancamentos() == 0
    falso.por(_serie(7, "Glass Flower", "S1: 2 Chapters (Complete)\nS2: (Ongoing)", 3))  # ganhou outra temporada
    _passou(obra_id, timedelta(days=29))
    assert catalogo.conferir_lancamentos() == 1
    leitura = _leitura(client, obra_id)
    assert (leitura["situacao"], leitura["novidade"]) == ("lendo", {"de": 3, "ate": 3})


def test_obra_que_saiu_do_catalogo_nao_trava_as_outras(client, falso):
    falso.por(_serie(7, "Glass Flower", ultimo=2), _serie(8, "Paper Moon", ultimo=2))
    obras = [_obra(client, 1, 2), _obra(client, 1, 2)]
    for obra_id, serie in zip(obras, (7, 8), strict=True):
        client.put(f"/api/obras/{obra_id}/catalogo", json={"serie_id": serie})
        _passou(obra_id, timedelta(days=1))
    del falso.series[7]
    falso.por(_serie(8, "Paper Moon", ultimo=3))
    assert catalogo.conferir_lancamentos() == 2
    assert [_leitura(client, o)["ultimo_lancado"] for o in obras] == [2, 3]
    assert catalogo.conferir_lancamentos(datetime.now()) == 0


def test_sem_internet_fica_para_a_proxima(client, falso):
    falso.por(_serie(7, "Glass Flower"))
    obra_id = _obra(client, 1)
    client.put(f"/api/obras/{obra_id}/catalogo", json={"serie_id": 7})
    _passou(obra_id, timedelta(days=1))
    falso.resposta = httpx.ConnectError("sem internet")
    with pytest.raises(CatalogoFora):
        catalogo.conferir_lancamentos()
    falso.resposta = None
    client.patch("/api/configuracoes", json={"catalogo": False})
    assert catalogo.conferir_lancamentos() == 0
    client.patch("/api/configuracoes", json={"catalogo": True})
    assert catalogo.conferir_lancamentos() == 1


# ---------- Parecidas ----------

def test_parecidas(client, falso):
    falso.por(
        _serie(7, "Glass Flower", indicadas=[(10, 1), (11, 9), (12, 8), (13, 7), (14, 6), (15, 5), (16, 4)]),
        _serie(10, "Dez"), _serie(11, "Onze", tipo="Novel"), _serie(12, "Doze"), _serie(13, "Treze", generos=["Smut"]),
        _serie(14, "Catorze"), _serie(15, "Quinze"), _serie(16, "Dezesseis"),
    )
    obra_id = _obra(client, serie_id=7)
    _obra(client, serie_id=12)  # já está na lista dela
    falso.pedidos.clear()

    def parecidas():
        return [a["titulo"] for a in client.get(f"/api/obras/{obra_id}/parecidas").json()]

    assert parecidas() == ["Catorze", "Quinze", "Dezesseis"]  # da mais indicada para a menos
    assert falso.perguntadas() == [11, 13, 14, 15, 16]
    assert client.get("/api/catalogo/14/capa").status_code == 200
    falso.pedidos.clear()
    _obra(client, serie_id=15)
    _passou(obra_id, timedelta(days=1))
    catalogo.conferir_lancamentos()
    assert parecidas() == ["Catorze", "Dezesseis"]
    assert 14 not in falso.perguntadas()  # as escolhidas ficam guardadas


def test_parecidas_de_uma_obra_adulta_e_sem_indicacoes(client, falso):
    falso.por(_serie(7, "Glass Flower", generos=["Adult"], indicadas=[(13, 1)]), _serie(13, "Treze", generos=["Smut"]))
    assert client.get(f"/api/obras/{_obra(client, serie_id=7)}/parecidas").json()[0]["titulo"] == "Treze"
    assert client.get(f"/api/obras/{_obra(client, 1)}/parecidas").json() == []


# ---------- O link do site ----------

@pytest.mark.parametrize(
    ("link", "obra", "nome"),
    [
        ("https://site.com/series/glass-flower/chapter-12", "https://site.com/series/glass-flower", "glass flower"),
        ("https://site.com/manga/glass-flower/12/?page=3#p", "https://site.com/manga/glass-flower", "glass flower"),
        ("https://site.com/manga/glass_flower-3f9a1c/ch_12-5", "https://site.com/manga/glass_flower-3f9a1c", "glass flower"),
        ("https://site.com/series/12345/chapter-2", "https://site.com/series/12345", None),
        ("https://site.com/glass-flower-chapter-12/", "https://site.com/", "glass flower"),
        ("https://site.com/glass-flower", "https://site.com/glass-flower", "glass flower"),
        ("https://cdn.site.com/glass-flower/12/01.jpg", None, None),
        ("nada", None, None),
    ],
)
def test_pagina_da_obra_e_nome_no_link(link, obra, nome):
    from app.pipeline import sites

    assert sites.pagina_da_obra(link) == obra
    if obra:
        assert sites.nome_no_link(link) == nome


@pytest.mark.parametrize(
    ("link", "esperado"),
    [
        ("site.com/series/glass-flower/chapter-12/", "https://site.com/series/glass-flower"),
        ("https://site.com/series/12345/cap%C3%ADtulo-2?estilo=lista", "https://site.com/series/12345"),
        ("https://site.com/manga/12345", "https://site.com/manga/12345"),
        ("https://site.com/glass-flower-chapter-12/", "https://site.com/glass-flower-chapter-12/"),
        ("https://site.com/series/glass-flower/?ordem=nova", "https://site.com/series/glass-flower/?ordem=nova"),
        ("https://site.com", "https://site.com"),
        ("glass flower", None),
    ],
)
def test_link_colado_com_um_capitulo_aberto(link, esperado):
    from app.pipeline import sites

    assert sites.colado(link) == esperado


def test_nome_para_procurar(client):
    obra_id = _obra(client)
    assert client.get(f"/api/obras/{obra_id}/nome-para-procurar").json() == {"nome": "A obra"}
    client.patch(f"/api/obras/{obra_id}", json={"site_url": "site.com/series/glass-flower"})
    assert client.get(f"/api/obras/{obra_id}/nome-para-procurar").json() == {"nome": "glass flower"}

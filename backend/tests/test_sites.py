"""Os sites de onde ela pega capítulos, sempre de mentira: nenhum teste usa a internet."""

import json
from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Obra, Site
from app.pipeline import no_site as leitor
from app.pipeline.no_site import NoSite, SiteFora, ler_lista, olhar
from app.services import configuracoes, lista, meus_sites, no_site
from tests.test_copias import limpo  # noqa: F401  (cada teste começa com a biblioteca vazia)
from tests.test_lista import _leitura, _li, _obra

LINK = "https://site-a.org/series/the-paper-garden"


class Internet:
    """Os sites de mentira: o que cada endereço responde. O que não está aqui não existe (404)."""

    def __init__(self):
        self.paginas: dict[str, httpx.Response | Exception | str] = {}
        self.pedidos: list[str] = []

    def por(self, url: str, resposta) -> None:
        self.paginas[url] = resposta

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        url = str(pedido.url)
        self.pedidos.append(url if pedido.method == "GET" else f"{pedido.method} {url}")
        resposta = self.paginas.get(self.pedidos[-1], httpx.Response(404))
        if isinstance(resposta, Exception):
            raise resposta
        return httpx.Response(200, html=resposta) if isinstance(resposta, str) else resposta

    def abertas(self) -> list[str]:
        return [p for p in self.pedidos if not p.endswith("/robots.txt")]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def internet(client, monkeypatch):
    falsa = Internet()
    monkeypatch.setattr(leitor, "TRANSPORTE", httpx.MockTransport(falsa))
    monkeypatch.setattr(leitor, "INTERVALO", 0.0)
    for guardado in (leitor._robots, leitor._proximo_pedido):
        guardado.clear()
    configuracoes.escolher_opcao("no_site", True)
    with SessionLocal() as db:
        db.query(Site).delete()
        db.commit()
    return falsa


def _pagina(*capitulos, trancados=(), nome="the-paper-garden", mais="") -> str:
    """A página de uma obra, com o nome dela no endereço de cada capítulo."""
    linhas = "".join(
        f'<div class="row"><img src="/c.webp"><div><a href="/series/{nome}/chapter/{n}"><span>Chapter <!-- -->{n}</span></a>'
        f'{"<span>Locked,</span><i data-icon=lock></i>100" if n in trancados else ""}</div><small>2 days ago</small></div>'
        for n in capitulos
    )
    return f'<main><a href="/series/{nome}/chapter/{capitulos[0]}">Start Reading</a><div class="list">{linhas}</div></main>{mais}'


def _por_texto(*capitulos) -> str:
    """Aqui o endereço não diz nada, e a página mostra também os capítulos de outras obras."""
    linhas = "".join(f'<a href="/read/{9000 + i}"><b>{i:02}</b> CHAPTER <b>Chapter {n}</b> 1 month ago</a>' for i, n in enumerate(capitulos))
    outras = "".join(
        f'<article><h3>Other {a}</h3><div class="cards"><a href="/read/{a}">Ch. {a}</a><a href="/read/{a}0">Ch. {b} END</a></div></article>'
        for a, b in ((58, 57.1), (30, 29), (225, 224), (29, 28), (2, 1))
    )
    return f'<main><a href="/read/9000">Read first chapter</a><section><div class="list">{linhas}</div></section><section>{outras}</section></main>'


# ---------- Ler a página ----------

def test_lista_com_o_nome_da_obra_no_endereco():
    mais = '<aside><a href="/series/another-one/chapter/88">Chapter 88</a></aside>'
    assert ler_lista(_pagina(1, 2, 3, 4.5, 5, mais=mais), LINK) == NoSite("ok", (1, 2, 3, 4.5, 5))


def test_capitulo_trancado_nao_conta_como_lancado():
    assert ler_lista(_pagina(1, 2, 3, 4, trancados=(3, 4)), LINK) == NoSite("ok", (1, 2), (3, 4))
    # Se todos têm a marca, ela não quer dizer isso.
    assert ler_lista(_pagina(1, 2, trancados=(1, 2)), LINK) == NoSite("ok", (1, 2))


@pytest.mark.parametrize("capitulos", [(1,), (2, 1), (4, 3, 2, 1), tuple(range(34, 0, -1)), tuple(range(20, 9, -1))])
def test_lista_em_que_so_o_texto_diz_o_capitulo(capitulos):
    """A página mostra os de outras obras também, e a lista certa é a de números seguidos."""
    assert ler_lista(_por_texto(*capitulos), "https://site-b.com/title/the-paper-garden") == NoSite("ok", tuple(sorted(capitulos)))


def test_lista_no_programa_da_pagina():
    texto = r'<div id="app"></div><script>{"list":["\/series\/the-paper-garden\/chapter-11","\/series\/the-paper-garden\/chapter-12-5"]}</script>'
    assert ler_lista(texto, LINK) == NoSite("ok", (11, 12.5))


def test_so_o_primeiro_e_o_ultimo():
    texto = f'<a href="{LINK}/chapter-1/">Read First</a><a href="{LINK}/chapter-84/">Read Last</a>'
    outras = "".join(f'<a href="/series/other-{n}/">Chapter {n}</a>' for n in (57, 58))
    assert ler_lista(texto + f"<aside>{outras}</aside>", LINK) == NoSite("ok", (1, 84))


@pytest.mark.parametrize(
    ("html", "url", "ja_tem"),
    [
        ("<p>nada</p>", LINK, ()),
        (_pagina(1, 2, 3), "https://site-a.org/", ()),  # a página do site, e não da obra
        ('<a href="/read/1">Chapter 58</a><a href="/read/2">Chapter 30</a>', LINK, ()),
        ('<a href="/read/1">Chapter 1</a><a href="/read/2">Chapter 2</a>', LINK, (5, 6, 7, 8)),  # não são os que ela pegou ali
    ],
)
def test_na_duvida_o_app_diz_que_nao_achou(html, url, ja_tem):
    assert ler_lista(html, url, frozenset(ja_tem)) == NoSite("sem_lista")


# ---------- Abrir a página ----------

def test_um_pedido_se_apresentando_e_seguindo_o_robots(internet):
    internet.por("https://site-a.org/robots.txt", httpx.Response(200, text="User-agent: *\nDisallow: /admin\nDisallow: /*?q="))
    internet.por(LINK, _pagina(1, 2, 3))
    assert olhar(LINK) == olhar(LINK) == NoSite("ok", (1, 2, 3))
    assert internet.pedidos == ["https://site-a.org/robots.txt", LINK, LINK]  # o robots.txt fica guardado
    assert leitor.CABECALHOS["User-Agent"] == "leitor-pessoal/0.1"


@pytest.mark.parametrize(
    ("robots", "deixa"),
    [
        ("", True),
        ("User-agent: *\nDisallow:", True),
        ("User-agent: *\nDisallow: /", False),
        ("User-agent: *\nDisallow: /\nAllow: /series/", True),  # vale a regra mais comprida
        ("User-agent: *\nDisallow: /*/the-paper", False),
        ("User-agent: *\nDisallow: /series/the-paper$", True),
        ("User-agent: outro\nDisallow: /", True),
        ("User-agent: outro\nUser-agent: Leitor-Pessoal # eu\nDisallow: /series\n\nUser-agent: *\nDisallow:", False),
        ("User-agent: *\nDisallow: /\n\nUser-agent: leitor-pessoal\nDisallow:", True),
    ],
)
def test_robots(internet, robots, deixa):
    internet.por("https://site-a.org/robots.txt", httpx.Response(200, text=robots))
    internet.por(LINK, _pagina(1, 2, 3))
    assert olhar(LINK).estado == ("ok" if deixa else "nao_deixa")
    assert internet.abertas() == ([LINK] if deixa else [])


@pytest.mark.parametrize(("robots", "estado"), [("", "ok"), ("User-agent: *\nDisallow: /series/", "nao_deixa")])
def test_no_endereco_novo_valem_as_regras_dele(internet, robots, estado):
    novo = "https://site-novo.com/series/the-paper-garden"
    internet.por(LINK, httpx.Response(301, headers={"location": novo}))
    internet.por("https://site-novo.com/robots.txt", httpx.Response(200, text=robots))
    internet.por(novo, _pagina(1, 2, 3))
    assert olhar(LINK).estado == estado
    assert internet.abertas() == ([LINK, novo] if estado == "ok" else [LINK])


def test_robots_pede_para_ir_devagar():
    assert leitor._ler_robots("User-agent: *\nCrawl-delay: 7").intervalo == 7
    assert leitor._ler_robots("User-agent: *\nCrawl-delay: 9000").intervalo == leitor.INTERVALO_MAXIMO


@pytest.mark.parametrize(
    ("resposta", "estado"),
    [
        (httpx.Response(403), "nao_deixa"),
        (httpx.Response(503, headers={"cf-mitigated": "challenge"}), "nao_deixa"),
        (httpx.Response(404), "sumiu"),
        (httpx.Response(302, headers={"location": "https://site-a.org/"}), "sumiu"),
        (httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"}), "sem_lista"),
    ],
)
def test_quando_nao_da_para_ver_a_lista(internet, resposta, estado):
    internet.por(LINK, resposta)
    internet.por("https://site-a.org/", "<p>inicial</p>")
    assert olhar(LINK) == NoSite(estado)


@pytest.mark.parametrize("resposta", [httpx.ConnectError("sem internet"), httpx.Response(500), httpx.Response(429)])
def test_site_fora_do_ar(internet, resposta):
    internet.por(LINK, resposta)
    with pytest.raises(SiteFora):
        olhar(LINK)


def test_endereco_que_da_voltas(internet):
    internet.por(LINK, httpx.Response(302, headers={"location": LINK}))
    with pytest.raises(SiteFora):
        olhar(LINK)
    assert len(internet.abertas()) == leitor.DESVIOS


def test_o_robots_bloqueado_ja_e_a_resposta(internet):
    internet.por("https://site-a.org/robots.txt", httpx.Response(403))
    assert olhar(LINK) == NoSite("nao_deixa")
    assert internet.abertas() == []


def test_lista_que_chega_depois(internet):
    internet.por(LINK + "/", '<div id="manga-chapters-holder" data-id="1"></div>')
    internet.por(f"POST {LINK}/ajax/chapters/", f'<ul><li><a href="{LINK}/chapter-2/">Chapter 2</a></li><li><a href="{LINK}/chapter-1/">Chapter 1</a></li></ul>')
    assert olhar(LINK + "/") == NoSite("ok", (1, 2))


def test_mangadex_tem_um_endereco_para_programas(internet):
    serie = "0a1b2c3d-1111-2222-3333-444455556666"
    volumes = {
        "1": {"chapters": {"1": {"chapter": "1"}, "5.5": {"chapter": "5.5", "isUnavailable": False}}},
        "none": {"chapters": [{"chapter": "none"}, {"chapter": "7"}, {"chapter": "8", "isUnavailable": True}]},
    }
    api = f"https://api.mangadex.org/manga/{serie}/aggregate?translatedLanguage[]="
    internet.por(f"{api}en", httpx.Response(200, json={"volumes": volumes}))
    internet.por(f"{api}ja", httpx.Response(200, json={"volumes": []}))
    link = f"https://mangadex.org/title/{serie}/the-paper-garden"
    assert olhar(link, "en") == olhar(link) == NoSite("ok", (1, 5.5, 7))
    assert olhar(link, "ja") == NoSite("sem_lista")


# ---------- Quanto falta ----------

def _com_link(client, *capitulos, link=LINK, **campos) -> int:
    obra_id = _obra(client, *capitulos, **campos)
    assert client.patch(f"/api/obras/{obra_id}", json={"site_url": link}).status_code == 200
    return obra_id


def _olhar_daqui_a(tempo: timedelta, intervalo=no_site.COM_O_APP_ABERTO) -> None:
    """Como se a última olhada tivesse sido há esse tempo."""
    with SessionLocal() as db:
        for obra in db.query(Obra).filter(Obra.site_json.is_not(None)):
            visto = json.loads(obra.site_json)
            visto["em"] = (datetime.fromisoformat(visto["em"]) - tempo).isoformat()
            obra.site_json = json.dumps(visto)
        db.commit()
    no_site.olhar(intervalo)


def test_quanto_falta_pelo_site(client, internet):
    internet.por(LINK, _pagina(*range(1, 11), 10.5, 11, 12, trancados=(12,)))
    obra_id = _com_link(client, 8, 9)
    antes = _leitura(client, obra_id)
    assert (antes["ultimo_de"], antes["faltam_no_site"], antes["no_site"]) == (None, None, None)

    no_site.olhar()
    leitura = _leitura(client, obra_id)
    assert (leitura["ultimo_de"], leitura["ultimo_lancado"], leitura["faltam_no_site"]) == ("site", 11, 3)  # 10, 10.5 e 11
    assert leitura["trancados"] == [12]
    assert (leitura["no_site"]["estado"], leitura["no_site"]["ultimo"]) == ("ok", 11)
    assert leitura["novidade"] is None  # o que já estava lá não é novidade


def test_saiu_capitulo_novo(client, internet):
    internet.por(LINK, _pagina(1, 2, 3, 4, trancados=(4,)))
    obra_id = _com_link(client, 1, 2, 3)
    no_site.olhar()
    assert _li(client, obra_id, 3)["situacao"] == "em_dia"

    internet.por(LINK, _pagina(1, 2, 3, 4, 5.5))  # o 4 deixou de ser pago
    _olhar_daqui_a(timedelta(hours=1))
    assert _leitura(client, obra_id)["novidade"] is None  # com o app aberto, olha de 6 em 6 horas
    _olhar_daqui_a(timedelta(minutes=11), no_site.AO_ABRIR)
    leitura = _leitura(client, obra_id)
    assert (leitura["situacao"], leitura["novidade"]) == ("lendo", {"de": 4, "ate": 5.5})
    client.post(f"/api/obras/{obra_id}/novidade-vista")
    assert _leitura(client, obra_id)["novidade"] is None


def test_abrir_o_app_varias_vezes_seguidas_nao_enche_o_site_de_pedidos(client, internet):
    internet.por(LINK, _pagina(1, 2, 3))
    _com_link(client, 1)
    for _ in range(3):
        no_site.olhar(no_site.AO_ABRIR)
    assert internet.abertas() == [LINK]


def test_site_que_nao_deixa_e_perguntado_de_semana_em_semana(client, internet):
    internet.por(LINK, httpx.Response(403))
    obra_id = _com_link(client, 1, ultimo_lancado=9.0)
    no_site.olhar()
    leitura = _leitura(client, obra_id)
    assert leitura["no_site"]["estado"] == "nao_deixa"
    assert (leitura["ultimo_de"], leitura["faltam_no_site"], leitura["novidade"]) == ("ela", 8, None)
    _olhar_daqui_a(timedelta(days=2), no_site.AO_ABRIR)
    assert len(internet.abertas()) == 1
    _olhar_daqui_a(timedelta(days=6), no_site.AO_ABRIR)
    assert len(internet.abertas()) == 2


def test_se_o_site_deixa_de_responder_vale_a_ultima_lista(client, internet):
    internet.por(LINK, _pagina(1, 2, 3))
    obra_id = _com_link(client, 1)
    no_site.olhar()
    for resposta, estado in ((httpx.ConnectError("caiu"), "ok"), (httpx.Response(403), "nao_deixa"), (httpx.Response(404), "sumiu")):
        internet.por(LINK, resposta)
        _olhar_daqui_a(timedelta(hours=7))
        leitura = _leitura(client, obra_id)
        assert (leitura["ultimo_de"], leitura["faltam_no_site"], leitura["no_site"]["estado"]) == ("site", 2, estado)
        assert leitura["no_site"]["visto_em"]


def test_outro_link_comeca_do_zero(client, internet):
    internet.por(LINK, _pagina(1, 2, 3))
    obra_id = _com_link(client, 1)
    no_site.olhar()
    novo = "https://site-b.com/title/the-paper-garden"
    internet.por(novo, _por_texto(5, 4, 3, 2, 1))
    assert client.patch(f"/api/obras/{obra_id}", json={"site_url": novo}).json()["leitura"]["no_site"] is None
    no_site.olhar()
    leitura = _leitura(client, obra_id)
    assert (leitura["faltam_no_site"], leitura["novidade"]) == (4, None)


def test_numero_que_o_site_tambem_nao_tem_nao_falta(client, internet):
    internet.por(LINK, _pagina(1, 2, 3, 5, 6, 7, 8))
    obra_id = _com_link(client, 1, 2, 5, 8)
    assert _leitura(client, obra_id)["faltando"] == [{"de": 3, "ate": 4}, {"de": 6, "ate": 7}]
    no_site.olhar()
    assert _leitura(client, obra_id)["faltando"] == [{"de": 3, "ate": 3}, {"de": 6, "ate": 7}]


def test_pagina_que_so_mostra_o_primeiro_e_o_ultimo(client, internet):
    internet.por(LINK, f'<a href="{LINK}/chapter-1/">Read First</a><a href="{LINK}/chapter-84/">Read Last</a>')
    obra_id = _com_link(client, 80, 82)
    no_site.olhar()
    leitura = _leitura(client, obra_id)
    assert (leitura["faltam_no_site"], leitura["faltando"]) == (2, [{"de": 81, "ate": 81}])


def test_o_site_vale_mais_do_que_o_catalogo(client, internet):
    """No catálogo ela terminou, com todos em inglês; no site dela ainda faltam capítulos."""
    internet.por(LINK, _pagina(*range(1, 31)))
    catalogo = {"ultimo": 50.0, "total": None, "acabou": True, "completa": True, "titulo": "", "url": "", "estado": "completa", "oficiais": []}
    obra_id = _com_link(client, 30, catalogo_id=7, catalogo_json=json.dumps(catalogo), novidade_vista=50.0)
    assert _leitura(client, obra_id)["faltam_no_site"] == 20
    no_site.olhar()
    leitura = _li(client, obra_id, 30)
    assert (leitura["ultimo_de"], leitura["faltam_no_site"], leitura["situacao"]) == ("site", 0, "em_dia")
    assert (leitura["completa"], leitura["total_no_original"]) == (True, 50)

    internet.por(LINK, _pagina(*range(1, 32)))  # a novidade é a do site, mesmo com o catálogo já em 50
    _olhar_daqui_a(timedelta(hours=7))
    assert _leitura(client, obra_id)["novidade"] == {"de": 31, "ate": 31}


def test_o_que_ela_mesma_diz_nao_e_novidade(client):
    obra_id = _obra(client, 1)
    for ultimo in (5, 9):
        leitura = client.patch(f"/api/obras/{obra_id}", json={"ultimo_lancado": ultimo}).json()["leitura"]
        assert (leitura["ultimo_de"], leitura["faltam_no_site"], leitura["novidade"]) == ("ela", ultimo - 1, None)


def test_o_que_ela_conta_vale_ate_o_catalogo_saber_de_outro(client):
    """O catálogo conta capítulos que o site dela ainda não tem."""
    catalogo = {"ultimo": 90.0, "acabou": False, "completa": False, "titulo": "", "url": "", "estado": "em_andamento", "oficiais": []}
    obra_id = _obra(client, 80, catalogo_id=7, catalogo_json=json.dumps(catalogo))
    leitura = client.patch(f"/api/obras/{obra_id}", json={"ultimo_lancado": 82}).json()["leitura"]
    assert (leitura["ultimo_de"], leitura["faltam_no_site"], leitura["novidade"]) == ("ela", 2, None)

    with SessionLocal() as db:
        db.get(Obra, obra_id).catalogo_json = json.dumps(catalogo | {"ultimo": 91.0})
        db.commit()
    leitura = _leitura(client, obra_id)
    assert (leitura["ultimo_de"], leitura["faltam_no_site"], leitura["novidade"]) == ("catalogo", 11, {"de": 91, "ate": 91})


def test_desligado_nao_olha(client, internet):
    _com_link(client, 1)
    client.patch("/api/configuracoes", json={"no_site": False})
    no_site.olhar()
    assert internet.pedidos == []


def test_um_site_com_problema_nao_atrapalha_os_outros(client, internet, monkeypatch):
    outro = "https://site-c.net/manga/another-garden"
    internet.por(LINK, _pagina(1, 2))
    internet.por(outro, _pagina(1, 2, 3, nome="another-garden"))
    com_problema, boa = _com_link(client, 1), _com_link(client, 1, link=outro)
    de_verdade = leitor.ler_lista
    monkeypatch.setattr(leitor, "ler_lista", lambda html, url, ja_tem: 1 / 0 if url == LINK else de_verdade(html, url, ja_tem))
    no_site.olhar()
    assert _leitura(client, com_problema)["no_site"] is None
    assert _leitura(client, boa)["faltam_no_site"] == 2


# ---------- A lista de sites ----------

def _sites(client) -> dict[str, list[str]]:
    return {s["nome"]: [o["titulo"] for o in s["obras"]] for s in client.get("/api/sites").json()}


def test_o_site_do_link_entra_sozinho_e_nao_se_repete(client):
    _com_link(client, 1, titulo="Uma")
    _com_link(client, 1, titulo="Duas", link="www.site-a.org/series/another-garden/chapter-3")
    _com_link(client, 1, titulo="Outra", link="https://m.site-b.com/title/x")
    assert _sites(client) == {"site-a.org": ["Duas", "Uma"], "site-b.com": ["Outra"]}
    assert client.get("/api/sites").json()[0]["url"] == "https://site-a.org/"


def test_acrescentar_mudar_e_tirar(client):
    novo = client.post("/api/sites", json={"url": "www.site-c.net", "nome": " Jardim "}).json()
    assert (novo["nome"], novo["dominio"], novo["url"], novo["obras"], novo["estado"]) == ("Jardim", "site-c.net", "https://www.site-c.net", [], None)
    repetido = client.post("/api/sites", json={"url": "https://site-c.net/manga"})
    assert (repetido.status_code, repetido.json()["detail"]) == (409, "O Jardim já está na sua lista.")
    assert client.post("/api/sites", json={"url": "isto não é"}).status_code == 422

    outro = client.post("/api/sites", json={"url": "site-d.net"}).json()
    assert client.patch(f"/api/sites/{outro['id']}", json={"url": "site-c.net"}).status_code == 409
    assert client.patch(f"/api/sites/{outro['id']}", json={"nome": "D"}).json()["nome"] == "D"
    assert client.patch(f"/api/sites/{outro['id']}", json={"nome": " "}).json()["nome"] == "site-d.net"
    assert client.delete(f"/api/sites/{outro['id']}").status_code == 204
    assert client.delete(f"/api/sites/{outro['id']}").status_code == 404
    assert list(_sites(client)) == ["Jardim"]


def test_o_site_mudou_de_endereco(client):
    """Mudando na lista, o link das obras muda junto."""
    obra_id = _com_link(client, 1, titulo="Uma")
    site = client.get("/api/sites").json()[0]
    mudado = client.patch(f"/api/sites/{site['id']}", json={"url": "http://site-novo.to/home"}).json()
    assert (mudado["nome"], mudado["obras"][0]["url"]) == ("site-novo.to", "http://site-novo.to/series/the-paper-garden")
    assert _leitura(client, obra_id)["site_nome"] == "site-novo.to"


def test_o_nome_que_ela_deu_aparece_na_obra_e_tirar_o_site_nao_mexe_nela(client):
    obra_id = _com_link(client, 1)
    site = client.get("/api/sites").json()[0]
    client.patch(f"/api/sites/{site['id']}", json={"nome": "Jardim"})
    assert _leitura(client, obra_id)["site_nome"] == "Jardim"
    client.delete(f"/api/sites/{site['id']}")
    leitura = _leitura(client, obra_id)
    assert (leitura["site_nome"], leitura["site_url"]) == ("site-a.org", LINK)
    assert client.get("/api/sites").json() == []


def test_a_lista_diz_se_o_app_ve_os_capitulos(client, internet):
    internet.por(LINK, _pagina(1, 2))
    internet.por("https://site-c.net/manga/x-y", httpx.Response(403))
    _com_link(client, 1)
    _com_link(client, 1, link="https://site-c.net/manga/x-y")
    no_site.olhar()
    assert {s["dominio"]: s["estado"] for s in client.get("/api/sites").json()} == {"site-a.org": "ok", "site-c.net": "nao_deixa"}


def test_os_sites_de_antes_entram_uma_vez_so(client):
    _obra(client, 1, site_url=LINK)
    configuracoes.marcar_versao_feita("sites", 0)
    meus_sites.comecar_a_lista()
    site = client.get("/api/sites").json()[0]
    assert site["dominio"] == "site-a.org"
    client.delete(f"/api/sites/{site['id']}")
    meus_sites.comecar_a_lista()
    assert client.get("/api/sites").json() == []


def test_quem_abre_o_app_manda_olhar(client, monkeypatch):
    chamadas = []
    monkeypatch.setattr(no_site, "comecar", lambda *a, **k: chamadas.append((a, k)))
    assert client.post("/api/no-site").json()["olhando"] is False
    assert chamadas == [((), {})]
    obra_id = _com_link(client, 1)
    assert chamadas[-1] == ((), {"obra_id": obra_id})


def test_lista_de_leitura_sem_o_site(client):
    """A obra que nunca teve link continua como era."""
    obra_id = _obra(client, 1, 2)
    with SessionLocal() as db:
        assert lista.no_site(db.get(Obra, obra_id)) is None
    assert _leitura(client, obra_id)["ultimo_lancado"] is None

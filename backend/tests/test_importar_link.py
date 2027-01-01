import io
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.pipeline import download_url
from app.pipeline.importacao import ErroImportacao


def _png(largura: int, altura: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (largura, altura), (250, 210, 225)).save(buffer, format="PNG")
    return buffer.getvalue()


PAGINA_HTML = """
<html><body>
  <img src="/logo.png" alt="logo">
  <img src="/anuncio.png">
  <div class="leitor">
    <img src="data:image/gif;base64,R0lGOD" data-src="https://cdn.exemplo.com/cap/p1.png">
    <img data-lazy-src="/cap/p2.png">
    <img src="cap/p3.png">
    <img src="/cap/p3.png">
  </div>
  <img src="/avatar.png">
</body></html>
"""

IMAGENS = {
    "https://cdn.exemplo.com/cap/p1.png": _png(800, 1200),
    "https://site.exemplo.com/cap/p2.png": _png(800, 1100),
    "https://site.exemplo.com/leitor/cap/p3.png": _png(800, 150),  # pedaço curto da tira: deve ficar
    "https://site.exemplo.com/cap/p3.png": _png(800, 1000),
    "https://site.exemplo.com/logo.png": _png(200, 60),
    "https://site.exemplo.com/anuncio.png": _png(728, 90),
    "https://site.exemplo.com/avatar.png": _png(64, 64),
}


def _site_falso(requisicoes: list[httpx.Request]):
    def responder(request: httpx.Request) -> httpx.Response:
        requisicoes.append(request)
        url = str(request.url)
        if url == "https://site.exemplo.com/leitor/capitulo-1":
            return httpx.Response(200, text=PAGINA_HTML, headers={"content-type": "text/html; charset=utf-8"})
        if url == "https://site.exemplo.com/bloqueado":
            return httpx.Response(403)
        if url == "https://site.exemplo.com/vazio":
            return httpx.Response(200, text="<html><p>sem imagens</p></html>", headers={"content-type": "text/html"})
        if url in IMAGENS:
            return httpx.Response(200, content=IMAGENS[url], headers={"content-type": "image/png"})
        return httpx.Response(404)

    return httpx.MockTransport(responder)


@pytest.fixture
def requisicoes(monkeypatch):
    lista: list[httpx.Request] = []
    monkeypatch.setattr(download_url, "TRANSPORTE", _site_falso(lista))
    return lista


def _sem_progresso(*_args):
    pass


def test_encontra_imagens_na_ordem_da_pagina():
    urls = download_url.imagens_da_pagina(PAGINA_HTML, "https://site.exemplo.com/leitor/capitulo-1")
    assert urls == [
        "https://site.exemplo.com/logo.png",
        "https://site.exemplo.com/anuncio.png",
        "https://cdn.exemplo.com/cap/p1.png",
        "https://site.exemplo.com/cap/p2.png",
        "https://site.exemplo.com/leitor/cap/p3.png",
        "https://site.exemplo.com/cap/p3.png",
        "https://site.exemplo.com/avatar.png",
    ]


def test_baixa_paginas_de_um_link_e_descarta_logos_e_anuncios(requisicoes):
    extraido, aviso = download_url.baixar_paginas(["https://site.exemplo.com/leitor/capitulo-1"], _sem_progresso)
    assert [(p.largura, p.altura) for p in extraido.paginas] == [(800, 1200), (800, 1100), (800, 150), (800, 1000)]
    assert extraido.ordem == {"estado": "certa"}  # é a da página do site
    assert aviso is None
    # As imagens são pedidas com a página do capítulo como origem (muitos sites exigem isso).
    pedidos_de_imagem = [r for r in requisicoes if r.url.path.endswith(".png")]
    assert all(r.headers.get("referer") == "https://site.exemplo.com/leitor/capitulo-1" for r in pedidos_de_imagem)


def test_links_diretos_das_imagens_mantem_a_ordem(requisicoes):
    extraido, _ = download_url.baixar_paginas(
        ["https://site.exemplo.com/cap/p2.png", "https://cdn.exemplo.com/cap/p1.png"], _sem_progresso
    )
    assert [p.altura for p in extraido.paginas] == [1100, 1200]


@pytest.mark.parametrize(
    ("urls", "trecho"),
    [
        (["https://site.exemplo.com/bloqueado"], "não deixou"),
        (["https://site.exemplo.com/vazio"], "Não encontrei imagens"),
        (["https://site.exemplo.com/nao-existe"], "404"),
        (["isto nao e link"], "não parece um link"),
        (["https://site.exemplo.com/cap/p2.png", "https://site.exemplo.com/leitor/capitulo-1"], "não é uma imagem"),
    ],
)
def test_erros_com_mensagem_amigavel(requisicoes, urls, trecho):
    with pytest.raises(ErroImportacao, match=trecho):
        download_url.baixar_paginas(urls, _sem_progresso)


def _esperar_tarefa(client, tarefa_id: str) -> dict:
    for _ in range(100):
        tarefa = client.get(f"/api/tarefas/{tarefa_id}").json()
        if tarefa["estado"] != "em_andamento":
            return tarefa
        time.sleep(0.05)
    raise AssertionError("a tarefa não terminou")


def test_importar_por_link_pela_api(requisicoes):
    with TestClient(app) as client:
        obra_id = client.post("/api/obras", json={"titulo": "Obra por link"}).json()["id"]

        resposta = client.post(
            f"/api/obras/{obra_id}/capitulos/url",
            json={"urls": ["  https://site.exemplo.com/leitor/capitulo-1  ", ""], "titulo": "Pelo link"},
        )
        assert resposta.status_code == 202, resposta.text
        tarefa = _esperar_tarefa(client, resposta.json()["tarefa_id"])
        assert tarefa["estado"] == "concluida", tarefa
        assert (tarefa["feito"], tarefa["total"]) == (4, 4)

        capitulo = client.get(f"/api/capitulos/{tarefa['capitulo_id']}").json()
        assert capitulo["numero"] == 1
        assert capitulo["titulo"] == "Pelo link"
        assert len(capitulo["paginas"]) == 4

        # Número repetido é recusado na hora.
        repetido = client.post(
            f"/api/obras/{obra_id}/capitulos/url",
            json={"urls": ["https://site.exemplo.com/leitor/capitulo-1"], "numero": 1},
        )
        assert repetido.status_code == 409

        # Site que bloqueia: a tarefa termina com erro amigável e nenhum capítulo é criado.
        bloqueado = client.post(
            f"/api/obras/{obra_id}/capitulos/url", json={"urls": ["https://site.exemplo.com/bloqueado"]}
        ).json()
        tarefa = _esperar_tarefa(client, bloqueado["tarefa_id"])
        assert tarefa["estado"] == "erro"
        assert "não deixou" in tarefa["erro"]
        assert client.get(f"/api/obras/{obra_id}").json()["total_capitulos"] == 1

        assert client.get("/api/tarefas/nao-existe").status_code == 404

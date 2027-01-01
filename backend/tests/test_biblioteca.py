import io
import zipfile

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Capitulo
from app.pipeline.importacao import ordem_natural
from app.services.propaganda import marcar_propaganda


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _png(largura: int, altura: int, cor=(255, 200, 220)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (largura, altura), cor).save(buffer, format="PNG")
    return buffer.getvalue()


def _jpg(largura: int, altura: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (largura, altura), (200, 220, 255)).save(buffer, format="JPEG")
    return buffer.getvalue()


def _criar_obra(client, titulo="Obra de teste") -> int:
    resposta = client.post("/api/obras", json={"titulo": titulo})
    assert resposta.status_code == 201
    return resposta.json()["id"]


def test_ordem_natural():
    nomes = ["10.png", "2.png", "1.png", "pagina_11.jpg", "pagina_9.jpg"]
    assert sorted(nomes, key=ordem_natural) == ["1.png", "2.png", "10.png", "pagina_9.jpg", "pagina_11.jpg"]


def test_importar_cbz_preserva_ordem_e_qualidade(client):
    obra_id = _criar_obra(client)
    # As páginas têm larguras diferentes para conferirmos a ordem: 1, 2 e 10.
    imagens = {"cap/10.png": _png(110, 50), "cap/2.png": _png(102, 50), "cap/1.png": _png(101, 50)}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zip_:
        for nome, dados in imagens.items():
            zip_.writestr(nome, dados)
        zip_.writestr("__MACOSX/._1.png", b"lixo")
        zip_.writestr("leia-me.txt", b"nao e imagem")

    resposta = client.post(
        f"/api/obras/{obra_id}/capitulos",
        files={"arquivos": ("capitulo.cbz", buffer.getvalue(), "application/zip")},
    )
    assert resposta.status_code == 201, resposta.text
    capitulo = resposta.json()
    assert capitulo["numero"] == 1
    assert capitulo["total_paginas"] == 3

    detalhe = client.get(f"/api/capitulos/{capitulo['id']}").json()
    assert [p["largura"] for p in detalhe["paginas"]] == [101, 102, 110]
    assert [p["ordem"] for p in detalhe["paginas"]] == [1, 2, 3]

    # A imagem servida é idêntica à original (mesmos bytes).
    imagem = client.get(detalhe["paginas"][0]["imagem_url"])
    assert imagem.status_code == 200
    assert imagem.content == imagens["cap/1.png"]


def test_importar_imagens_soltas_de_pasta(client):
    obra_id = _criar_obra(client)
    resposta = client.post(
        f"/api/obras/{obra_id}/capitulos",
        data={"numero": "5", "titulo": "  O começo  "},
        files=[
            ("arquivos", ("pasta/3.jpg", _jpg(30, 40), "image/jpeg")),
            ("arquivos", ("pasta/1.png", _png(10, 40), "image/png")),
            ("arquivos", ("pasta/2.png", _png(20, 40), "image/png")),
        ],
    )
    assert resposta.status_code == 201, resposta.text
    capitulo = resposta.json()
    assert capitulo["numero"] == 5
    assert capitulo["titulo"] == "O começo"
    detalhe = client.get(f"/api/capitulos/{capitulo['id']}").json()
    assert [p["largura"] for p in detalhe["paginas"]] == [10, 20, 30]


def test_importar_pdf(client):
    obra_id = _criar_obra(client)
    documento = pymupdf.open()
    for _ in range(2):
        pagina = documento.new_page(width=200, height=300)
        pagina.insert_image(pagina.rect, stream=_png(400, 600))
    documento.new_page(width=200, height=300).insert_text((20, 50), "Página só com texto")
    dados_pdf = documento.tobytes()

    resposta = client.post(
        f"/api/obras/{obra_id}/capitulos",
        files={"arquivos": ("capitulo.pdf", dados_pdf, "application/pdf")},
    )
    assert resposta.status_code == 201, resposta.text
    detalhe = client.get(f"/api/capitulos/{resposta.json()['id']}").json()
    assert len(detalhe["paginas"]) == 3
    # Páginas que são uma imagem inteira mantêm a resolução original.
    assert (detalhe["paginas"][0]["largura"], detalhe["paginas"][0]["altura"]) == (400, 600)


def test_capitulos_numeracao_navegacao_e_capa(client):
    obra_id = _criar_obra(client, "Navegação")
    envio = lambda numero=None: client.post(  # noqa: E731
        f"/api/obras/{obra_id}/capitulos",
        data={} if numero is None else {"numero": numero},
        files={"arquivos": ("1.png", _png(10, 10), "image/png")},
    )
    c1 = envio().json()
    c2 = envio().json()
    assert (c1["numero"], c2["numero"]) == (1, 2)
    assert envio("2").status_code == 409  # número repetido

    c15 = envio("1.5").json()
    obra = client.get(f"/api/obras/{obra_id}").json()
    assert [c["numero"] for c in obra["capitulos"]] == [1, 1.5, 2]
    assert obra["capa_url"] == c1["capa_url"]

    meio = client.get(f"/api/capitulos/{c15['id']}").json()
    assert meio["capitulo_anterior_id"] == c1["id"]
    assert meio["proximo_capitulo_id"] == c2["id"]
    assert meio["obra_titulo"] == "Navegação"

    # Corrigir o número de um capítulo importado errado (e dar um título).
    assert client.patch(f"/api/capitulos/{c15['id']}", json={"numero": 2}).status_code == 409
    resposta = client.patch(f"/api/capitulos/{c15['id']}", json={"numero": 3, "titulo": "  O fim  "})
    assert resposta.status_code == 200, resposta.text
    assert (resposta.json()["numero"], resposta.json()["titulo"]) == (3, "O fim")
    obra = client.get(f"/api/obras/{obra_id}").json()
    assert [c["numero"] for c in obra["capitulos"]] == [1, 2, 3]
    assert client.patch(f"/api/capitulos/{c15['id']}", json={"titulo": ""}).json()["titulo"] is None
    assert client.patch("/api/capitulos/999999", json={"numero": 5}).status_code == 404


def test_mudar_paginas_de_lugar(client):
    obra_id = _criar_obra(client, "Embaralhada")
    imagens = [_png(largura, 300) for largura in (101, 102, 103)]
    # A página 1 veio duas vezes: a cópia sai do capítulo.
    arquivos = [("arquivos", (f"{n}.png", dados, "image/png")) for n, dados in enumerate([*imagens, imagens[0]], 1)]
    capitulo = client.post(f"/api/obras/{obra_id}/capitulos", files=arquivos).json()["id"]
    assert marcar_propaganda(obra_id) == 1
    um, dois, tres = (p["id"] for p in client.get(f"/api/capitulos/{capitulo}").json()["paginas"])

    resposta = client.put(f"/api/capitulos/{capitulo}/paginas", json={"pagina_ids": [dois, tres, um]})
    assert resposta.status_code == 200, resposta.text
    assert [p["largura"] for p in resposta.json()["paginas"]] == [102, 103, 101]
    assert resposta.json() == client.get(f"/api/capitulos/{capitulo}").json()
    # Só as que aparecem trocam de lugar entre si, e a que foi para o fim não some por causa da cópia dela.
    with SessionLocal() as db:
        lugares = {p.ordem: p.largura for p in db.get(Capitulo, capitulo).paginas if not p.propaganda}
    assert lugares == {1: 102, 2: 103, 3: 101}
    client.put(f"/api/capitulos/{capitulo}/paginas", json={"pagina_ids": [tres, dois, um]})
    with SessionLocal() as db:  # a cópia, que já saiu, fica antes da página
        copia = next(p for p in db.get(Capitulo, capitulo).paginas if p.propaganda)
        copia.ordem = 0
        db.commit()
    assert marcar_propaganda(obra_id) == 0
    assert [p["id"] for p in client.get(f"/api/capitulos/{capitulo}").json()["paginas"]] == [tres, dois, um]

    for errada in ([um, dois], [um, dois, dois], [um, dois, tres, copia.id]):
        assert client.put(f"/api/capitulos/{capitulo}/paginas", json={"pagina_ids": errada}).status_code == 409
    assert client.put("/api/capitulos/999999/paginas", json={"pagina_ids": []}).status_code == 404


def test_miniatura_da_pagina(client):
    obra_id = _criar_obra(client, "Miniaturas")
    arquivos = [("arquivos", ("1.jpg", _jpg(1200, 1800), "image/jpeg")), ("arquivos", ("2.png", _png(700, 9000), "image/png"))]
    capitulo = client.post(f"/api/obras/{obra_id}/capitulos", files=arquivos).json()["id"]
    for pagina in client.get(f"/api/capitulos/{capitulo}").json()["paginas"]:
        resposta = client.get(pagina["miniatura_url"])
        assert resposta.headers["content-type"] == "image/jpeg"
        assert Image.open(io.BytesIO(resposta.content)).size == (240, 360)  # da tira, só o começo
    assert client.get("/api/paginas/999999/miniatura").status_code == 404


def test_arquivo_invalido_retorna_mensagem_amigavel(client):
    obra_id = _criar_obra(client)
    resposta = client.post(
        f"/api/obras/{obra_id}/capitulos",
        files={"arquivos": ("notas.txt", b"oi", "text/plain")},
    )
    assert resposta.status_code == 422
    assert "Nenhuma página" in resposta.json()["detail"]

    resposta = client.post(
        f"/api/obras/{obra_id}/capitulos",
        files={"arquivos": ("quebrado.cbz", b"isto nao e zip", "application/zip")},
    )
    assert resposta.status_code == 422
    assert "incompleto" in resposta.json()["detail"]
    assert client.get(f"/api/obras/{obra_id}").json()["total_capitulos"] == 0


def test_listar_renomear_e_apagar(client):
    obra_id = _criar_obra(client, "Para apagar")
    capitulo = client.post(
        f"/api/obras/{obra_id}/capitulos",
        files={"arquivos": ("1.png", _png(10, 10), "image/png")},
    ).json()
    pasta = DATA_DIR / "obras" / str(obra_id)
    assert pasta.is_dir()

    assert client.patch(f"/api/obras/{obra_id}", json={"titulo": "Novo nome"}).json()["titulo"] == "Novo nome"
    assert any(o["id"] == obra_id for o in client.get("/api/obras").json())

    assert client.delete(f"/api/capitulos/{capitulo['id']}").status_code == 200
    assert client.get(f"/api/capitulos/{capitulo['id']}").status_code == 404

    assert client.delete(f"/api/obras/{obra_id}").status_code == 200
    assert client.get(f"/api/obras/{obra_id}").status_code == 404
    assert pasta.is_dir()  # as imagens ficam guardadas por um tempo (ver test_copias.py)


def test_importar_webp_e_servir_com_tipo_certo(client):
    obra_id = _criar_obra(client, "WEBP")
    buffer = io.BytesIO()
    Image.new("RGB", (60, 80), (250, 210, 225)).save(buffer, format="WEBP")
    resposta = client.post(
        f"/api/obras/{obra_id}/capitulos",
        files={"arquivos": ("pagina.webp", buffer.getvalue(), "image/webp")},
    )
    assert resposta.status_code == 201, resposta.text
    imagem = client.get(resposta.json()["capa_url"])
    assert imagem.headers["content-type"] == "image/webp"
    assert imagem.content == buffer.getvalue()

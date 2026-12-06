"""Capas: a automática de cada capítulo (rosto ou parte mais desenhada) e a escolhida para a obra."""

import io

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Capitulo
from app.pipeline import capas as pipeline_capas
from app.services import capas


@pytest.fixture(autouse=True)
def sem_detector_de_verdade(monkeypatch):
    """Nos testes nada é baixado: sem detector, ou com rostos fingidos."""
    monkeypatch.setattr(pipeline_capas, "_detector", lambda: None)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _tira() -> np.ndarray:
    """Tira de manhwa: dois quadrinhos coloridos separados por uma calha branca."""
    imagem = Image.new("RGB", (600, 2000), (255, 255, 255))
    desenho = ImageDraw.Draw(imagem)
    desenho.rectangle((20, 100, 580, 900), fill=(120, 160, 200))  # quadrinho 1
    desenho.rectangle((20, 1100, 580, 1900), fill=(200, 140, 120))  # quadrinho 2
    return np.asarray(imagem)


def test_quadro_em_volta_acha_as_calhas():
    tira = _tira()
    x0, y0, x1, y1 = pipeline_capas.quadro_em_volta(tira, (250, 1400, 330, 1480))
    assert abs(y0 - 1100) <= 2 and abs(y1 - 1901) <= 2
    assert abs(x0 - 20) <= 2 and abs(x1 - 581) <= 2


def test_recorte_do_rosto_fica_no_quadrinho_e_foge_do_texto():
    tira = _tira()
    rosto = (260, 1300, 340, 1380)
    caixa, texto, dentro = pipeline_capas.recorte_do_rosto(rosto, tira, [])
    x0, y0, x1, y1 = caixa
    assert x0 <= rosto[0] and y0 <= rosto[1] and x1 >= rosto[2] and y1 >= rosto[3]  # o rosto inteiro
    assert abs((y1 - y0) / (x1 - x0) - 4 / 3) < 0.02  # formato 3:4
    assert y0 >= 1098 and y1 <= 1903 and dentro > 0.99 and texto == 0  # não pega o quadrinho de cima

    # Um balão logo acima do rosto: o recorte desce para fugir dele.
    balao = (20, 1100, 580, 1290)
    com_balao, texto, _dentro = pipeline_capas.recorte_do_rosto(rosto, tira, [balao])
    assert com_balao[1] > y0 and texto < pipeline_capas._sobreposicao(caixa, [balao])


def test_escolhe_o_maior_rosto_e_sem_rosto_a_parte_mais_desenhada(tmp_path, monkeypatch):
    lisa = Image.new("RGB", (600, 1600), (255, 255, 255))
    desenhada = lisa.copy()
    ImageDraw.Draw(desenhada).rectangle((0, 900, 600, 1600), fill=(230, 60, 120))
    for i in range(0, 600, 12):  # linhas de desenho
        ImageDraw.Draw(desenhada).line((i, 900, 600 - i, 1600), fill=(40, 20, 30), width=2)
    lisa.save(tmp_path / "1.png")
    desenhada.save(tmp_path / "2.png")
    paginas = [(tmp_path / "1.png", []), (tmp_path / "2.png", [])]

    escolha = pipeline_capas.escolher_capa(paginas)
    assert escolha is not None and not escolha.rosto and escolha.indice == 1
    assert escolha.caixa[3] > 900  # a parte desenhada, não o branco do alto

    rostos = {id_: r for id_, r in enumerate([[(100, 100, 160, 160)], [(200, 1000, 400, 1200)]])}
    chamadas = iter(range(2))
    monkeypatch.setattr(pipeline_capas, "rostos", lambda _rgb: rostos[next(chamadas)])
    escolha = pipeline_capas.escolher_capa(paginas)
    assert escolha.rosto and escolha.indice == 1  # o rosto maior

    pipeline_capas.gravar_capa(tmp_path / "2.png", escolha.caixa, tmp_path / "capa.jpg")
    with Image.open(tmp_path / "capa.jpg") as capa:
        assert capa.size == (pipeline_capas.LARGURA, pipeline_capas.ALTURA)


def _png(cor, tamanho=(300, 400)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", tamanho, cor).save(buffer, format="PNG")
    return buffer.getvalue()


def _importar(client, obra_id, numero, paginas):
    resposta = client.post(
        f"/api/obras/{obra_id}/capitulos",
        data={"numero": str(numero)},
        files=[("arquivos", (f"{i}.png", dados, "image/png")) for i, dados in enumerate(paginas, start=1)],
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def test_capa_automatica_do_capitulo_sem_propaganda(client):
    obra_id = client.post("/api/obras", json={"titulo": "Capas automáticas"}).json()["id"]
    propaganda = _png((10, 200, 10))  # a mesma página em 3 capítulos
    capitulos = [_importar(client, obra_id, n, [propaganda, _png((200, 30 * n, 90))]) for n in (1, 2, 3)]
    assert capitulos[0]["capa_url"].startswith("/api/paginas/")  # antes da capa ficar pronta

    for capitulo in capitulos:
        assert capitulo["id"] in capas.capitulos_sem_capa()
        assert capas.gerar_capa(capitulo["id"])
    assert not set(c["id"] for c in capitulos) & set(capas.capitulos_sem_capa())

    obra = client.get(f"/api/obras/{obra_id}").json()
    primeiro = obra["capitulos"][0]
    assert primeiro["capa_url"].startswith(f"/api/capitulos/{primeiro['id']}/capa?v=")
    assert obra["capa_url"] == primeiro["capa_url"] and not obra["capa_personalizada"]
    resposta = client.get(primeiro["capa_url"])
    assert resposta.status_code == 200 and resposta.headers["content-type"] == "image/jpeg"
    with Image.open(io.BytesIO(resposta.content)) as capa:
        r, g, _b = capa.convert("RGB").getpixel((capa.width // 2, capa.height // 2))
        assert r > 150 and g < 100  # a página da história, não a propaganda verde

    with SessionLocal() as db:
        capitulo = db.get(Capitulo, primeiro["id"])
        assert (DATA_DIR / capitulo.capa_arquivo).is_file()
        capitulo.capa_regra = 0  # regra antiga: entra na lista para fazer de novo
        db.commit()
    assert primeiro["id"] in capas.capitulos_sem_capa()


def test_capa_escolhida_para_a_obra(client):
    obra_id = client.post("/api/obras", json={"titulo": "Capa própria"}).json()["id"]
    _importar(client, obra_id, 1, [_png((200, 200, 200))])
    automatica = client.get(f"/api/obras/{obra_id}").json()["capa_url"]

    dados = _png((250, 180, 200), (600, 800))
    resposta = client.post(f"/api/obras/{obra_id}/capa", files={"arquivo": ("capa.png", dados, "image/png")})
    assert resposta.status_code == 200, resposta.text
    obra = resposta.json()
    assert obra["capa_personalizada"] and obra["capa_url"].startswith(f"/api/obras/{obra_id}/capa?v=")
    assert client.get(obra["capa_url"]).content == dados  # os bytes como vieram
    assert client.get("/api/obras").json()[0]["capa_url"] == obra["capa_url"]

    falsa = client.post(f"/api/obras/{obra_id}/capa", files={"arquivo": ("capa.png", b"nada", "image/png")})
    assert falsa.status_code == 422

    obra = client.delete(f"/api/obras/{obra_id}/capa").json()
    assert not obra["capa_personalizada"] and obra["capa_url"] == automatica
    assert client.get(f"/api/obras/{obra_id}/capa").status_code == 404

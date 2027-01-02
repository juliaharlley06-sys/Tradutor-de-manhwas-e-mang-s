"""Capas: a automática de cada capítulo (rosto ou parte mais desenhada) e a da obra (a escolhida ou a original)."""

import io

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Capitulo, Obra
from app.pipeline import capas as pipeline_capas
from app.pipeline.capas import Medidas
from app.services import capas, catalogo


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
    x0, y0, x1, y1 = pipeline_capas.quadro_em_volta(Medidas(_tira()), (250, 1400, 330, 1480))
    assert abs(y0 - 1100) <= 2 and abs(y1 - 1901) <= 2
    assert abs(x0 - 20) <= 2 and abs(x1 - 581) <= 2


def test_num_manga_o_quadrinho_termina_nas_bordas_mesmo_inclinadas():
    """Os quadrinhos encostam uns nos outros, sem uma calha de um lado ao outro da página."""
    imagem = Image.new("RGB", (900, 1300), (225, 225, 225))
    desenho = ImageDraw.Draw(imagem)
    desenho.line((0, 420, 899, 500), fill=(10, 10, 10), width=5)  # o quadro de cima termina inclinado
    desenho.line((560, 470, 600, 1299), fill=(10, 10, 10), width=5)  # e o do lado, também
    desenho.line((60, 900, 160, 905), fill=(10, 10, 10), width=3)  # um traço do desenho, curto
    rosto = (250, 600, 430, 780)
    x0, y0, x1, y1 = pipeline_capas.quadro_em_volta(Medidas(np.asarray(imagem)), rosto)
    assert 440 <= y0 <= 470 and 560 <= x1 <= 585, "até onde as bordas passam ao longo do rosto"
    assert (x0, y1) == (0, 1300)


def test_recorte_do_rosto_fica_no_quadrinho_e_foge_do_texto():
    tira = Medidas(_tira())
    rosto = (260, 1300, 340, 1380)
    quadro = pipeline_capas.quadro_em_volta(tira, rosto)
    caixa, texto, dentro = pipeline_capas.recorte_do_rosto(rosto, tira, quadro, [])
    x0, y0, x1, y1 = caixa
    assert x0 <= rosto[0] and y0 <= rosto[1] and x1 >= rosto[2] and y1 >= rosto[3]  # o rosto inteiro
    assert abs((y1 - y0) / (x1 - x0) - 4 / 3) < 0.02  # formato 3:4
    assert y0 >= 1098 and y1 <= 1903 and dentro > 0.99 and texto == 0  # não pega o quadrinho de cima

    # Um balão logo acima do rosto: o recorte desce para fugir dele.
    balao = (20, 1100, 580, 1290)
    com_balao, texto, _dentro = pipeline_capas.recorte_do_rosto(rosto, tira, quadro, [balao])
    assert com_balao[1] > y0 and texto < pipeline_capas._sobreposicao(caixa, [balao])

    # Mais perto, o recorte é menor e continua com o rosto inteiro.
    x0, y0, x1, y1 = pipeline_capas.recorte_do_rosto(rosto, tira, quadro, [], vezes=1.9)[0]
    assert x1 - x0 < caixa[2] - caixa[0] and x0 <= rosto[0] and y0 <= rosto[1] and x1 >= rosto[2] and y1 >= rosto[3]


def _rostos_de_mentira(monkeypatch, *das_paginas):
    """Para cada página, na ordem, os rostos que o detector acha: (caixa, certeza)."""
    vez = iter(das_paginas)
    monkeypatch.setattr(pipeline_capas, "rostos", lambda _rgb: next(vez))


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

    _rostos_de_mentira(monkeypatch, [((100, 100, 160, 160), 0.8)], [((200, 1000, 400, 1200), 0.8)])
    escolha = pipeline_capas.escolher_capa(paginas)
    assert escolha.rosto and escolha.indice == 1  # o rosto maior

    pipeline_capas.gravar_capa(tmp_path / "2.png", escolha.caixa, tmp_path / "capa.jpg")
    with Image.open(tmp_path / "capa.jpg") as capa:
        assert capa.size == (pipeline_capas.LARGURA, pipeline_capas.ALTURA)


def test_prefere_um_rosto_claro_e_certo_a_um_maior_na_sombra_ou_duvidoso(tmp_path, monkeypatch):
    def pagina(nome, pele):
        ruido = np.random.default_rng(1).integers(-25, 26, (1200, 900, 1))  # um desenho, e não uma cor lisa
        imagem = Image.fromarray(np.clip(ruido + 120, 0, 255).astype(np.uint8).repeat(3, axis=2))
        ImageDraw.Draw(imagem).rectangle((300, 400, 600, 700), fill=(pele,) * 3)
        imagem.save(tmp_path / nome)
        return tmp_path / nome, []

    paginas = [pagina("1.png", 30), pagina("2.png", 200), pagina("3.png", 200)]
    grande, menor = (300, 400, 600, 700), (350, 420, 550, 620)
    _rostos_de_mentira(monkeypatch, [(grande, 0.9)], [(menor, 0.9)], [(grande, 0.55)])
    assert pipeline_capas.escolher_capa(paginas).indice == 1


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
    resposta = client.get(primeiro["capa_url"])
    assert resposta.status_code == 200 and resposta.headers["content-type"] == "image/jpeg"
    # Sem a original, a obra fica com a do primeiro capítulo.
    assert obra["capa_url"].startswith(f"/api/obras/{obra_id}/capa?v=") and not obra["capa_personalizada"]
    assert client.get(obra["capa_url"]).content == resposta.content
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


def test_a_capa_da_obra_e_a_original_mesmo_com_capitulos(client, monkeypatch, tmp_path):
    obra_id = client.post("/api/obras", json={"titulo": "Com a original"}).json()["id"]
    capitulo = _importar(client, obra_id, 1, [_png((200, 60, 90))])
    assert capas.gerar_capa(capitulo["id"])

    def capa():
        return client.get(client.get(f"/api/obras/{obra_id}").json()["capa_url"]).content

    do_capitulo = capa()
    assert do_capitulo == client.get(f"/api/capitulos/{capitulo['id']}/capa").content

    with SessionLocal() as db:
        obra = db.get(Obra, obra_id)
        capas.guardar_original(obra, b"isto nao e uma imagem")
        assert capas.original(obra) is None and capa() == do_capitulo
        capas.guardar_original(obra, _png((20, 90, 200), (1500, 2000)))  # a do lugar de onde vêm os capítulos
        with Image.open(capas.original(obra)) as imagem:
            assert imagem.size == (900, 1200)
        do_lugar = capa()
        assert do_lugar == capas.original(obra).read_bytes()

    monkeypatch.setattr(catalogo, "CAPAS", tmp_path)
    (tmp_path / "77.jpg").write_bytes(b"a do catalogo")
    with SessionLocal() as db:
        db.get(Obra, obra_id).catalogo_id = 77
        db.commit()
    assert capa() == b"a do catalogo"

    dela = _png((250, 180, 200), (600, 800))
    client.post(f"/api/obras/{obra_id}/capa", files={"arquivo": ("capa.png", dela, "image/png")})
    assert capa() == dela, "a que ela escolheu vale mais do que todas"
    client.delete(f"/api/obras/{obra_id}/capa")
    assert capa() == b"a do catalogo"

    # Sem os capítulos, a obra continua com a original (sem guardar outra cópia dela).
    client.delete(f"/api/obras/{obra_id}", params={"manter_na_lista": True})
    assert capa() == b"a do catalogo" and not client.get(f"/api/obras/{obra_id}").json()["capa_personalizada"]

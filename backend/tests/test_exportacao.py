"""Exportação em CBZ e PDF: páginas da história, na ordem, na versão mais pronta, sem perder qualidade."""

import io
import zipfile
from datetime import datetime

import pymupdf
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Capitulo


def _imagem(cor, tamanho=(80, 120), formato="PNG"):
    buffer = io.BytesIO()
    Image.new("RGB", tamanho, cor).save(buffer, format=formato)
    return buffer.getvalue()


def _criar_obra(client, titulo="Exportável: A/B"):
    return client.post("/api/obras", json={"titulo": titulo, "idioma_original": "en"}).json()["id"]


def _importar(client, obra_id, numero, paginas):
    arquivos = [("arquivos", (nome, dados, "image/png")) for nome, dados in paginas]
    resposta = client.post(f"/api/obras/{obra_id}/capitulos", files=arquivos, data={"numero": str(numero)})
    assert resposta.status_code in (200, 201), resposta.text
    return resposta.json()["id"]


def _preparar_capitulo(capitulo_id):
    """Página 1 com a tradução colocada, página 2 só limpa, página 3 original, página 4 propaganda."""
    with SessionLocal() as db:
        paginas = db.get(Capitulo, capitulo_id).paginas
        pasta = DATA_DIR / "obras" / "teste-exportacao"
        pasta.mkdir(parents=True, exist_ok=True)
        traduzida = pasta / f"{capitulo_id}-traduzida.png"
        traduzida.write_bytes(_imagem((0, 200, 0)))
        limpa = pasta / f"{capitulo_id}-limpa.png"
        limpa.write_bytes(_imagem((0, 0, 200)))
        agora = datetime.now()
        paginas[0].limpeza_feita_em = agora
        paginas[0].insercao_feita_em = agora
        paginas[0].arquivo_traduzido = str(traduzida.relative_to(DATA_DIR))
        paginas[1].limpeza_feita_em = agora
        paginas[1].arquivo_limpo = str(limpa.relative_to(DATA_DIR))
        paginas[3].propaganda = True
        db.commit()


def _cor_no_meio(dados):
    with Image.open(io.BytesIO(dados)) as imagem:
        return imagem.convert("RGB").getpixel((imagem.width // 2, imagem.height // 2))


def test_exporta_cbz_com_a_versao_mais_pronta_e_sem_propaganda():
    with TestClient(app) as client:
        obra_id = _criar_obra(client)
        capitulo_id = _importar(client, obra_id, 7, [
            ("1.png", _imagem((200, 0, 0))),
            ("2.png", _imagem((200, 0, 0))),
            ("3.png", _imagem((90, 90, 90))),
            ("4.png", _imagem((255, 0, 255))),
        ])
        _preparar_capitulo(capitulo_id)

        resposta = client.get(f"/api/capitulos/{capitulo_id}/exportar?formato=cbz")
        assert resposta.status_code == 200
        assert "attachment" in resposta.headers["content-disposition"]
        # Nome com acentos (e sem os caracteres que o Windows recusa, como ":" e "/").
        assert "filename*=UTF-8''Export%C3%A1vel%20A%20B%20-%20Cap%C3%ADtulo%207.cbz" in resposta.headers["content-disposition"]
        with zipfile.ZipFile(io.BytesIO(resposta.content)) as cbz:
            nomes = cbz.namelist()
            assert nomes == ["001.png", "002.png", "003.png", "ComicInfo.xml"]
            assert _cor_no_meio(cbz.read("001.png")) == (0, 200, 0)  # com a tradução
            assert _cor_no_meio(cbz.read("002.png")) == (0, 0, 200)  # limpa
            assert _cor_no_meio(cbz.read("003.png")) == (90, 90, 90)  # original
            ficha = cbz.read("ComicInfo.xml").decode("utf-8")
            assert "<Number>7</Number>" in ficha and "<PageCount>3</PageCount>" in ficha


def test_exporta_pdf_com_uma_folha_por_pagina():
    with TestClient(app) as client:
        obra_id = _criar_obra(client, "PDF")
        capitulo_id = _importar(client, obra_id, 1, [
            ("1.png", _imagem((10, 10, 10), (800, 1200))),
            ("2.webp", _imagem((20, 20, 20), (700, 1000), "WEBP")),
            ("3.png", _imagem((30, 30, 30), (720, 20000))),  # tira longa de manhwa
        ])
        resposta = client.get(f"/api/capitulos/{capitulo_id}/exportar?formato=pdf")
        assert resposta.status_code == 200
        assert resposta.headers["content-type"] == "application/pdf"
        with pymupdf.open(stream=resposta.content, filetype="pdf") as pdf:
            assert pdf.page_count == 3
            assert len({round(folha.rect.width, 2) for folha in pdf}) == 1  # no iPad, nenhuma aparece menor que as outras
            assert [round(folha.rect.height / folha.rect.width, 2) for folha in pdf] == [1.5, 1.43, 27.78]
            assert 14399 < pdf[2].rect.height <= 14400.01
            imagem = pdf.extract_image(pdf[2].get_images()[0][0])
            assert (imagem["width"], imagem["height"]) == (720, 20000)  # a resolução continua inteira


def test_exporta_varios_capitulos_num_zip():
    with TestClient(app) as client:
        obra_id = _criar_obra(client, "Várias")
        ids = [_importar(client, obra_id, n, [("1.png", _imagem((n, n, n)))]) for n in (3, 1, 2)]
        resposta = client.get(f"/api/obras/{obra_id}/exportar", params={"formato": "cbz"})
        assert resposta.status_code == 200
        assert resposta.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(resposta.content)) as pacote:
            assert pacote.namelist() == [
                "Várias/Várias - Capítulo 1.cbz",
                "Várias/Várias - Capítulo 2.cbz",
                "Várias/Várias - Capítulo 3.cbz",
            ]
            with zipfile.ZipFile(io.BytesIO(pacote.read("Várias/Várias - Capítulo 2.cbz"))) as cbz:
                assert _cor_no_meio(cbz.read("001.png")) == (2, 2, 2)

        # Só os escolhidos; um só vira o arquivo dele direto.
        resposta = client.get(f"/api/obras/{obra_id}/exportar", params={"formato": "pdf", "capitulos": [ids[0]]})
        assert resposta.headers["content-type"] == "application/pdf"
        outra = _criar_obra(client, "Outra")
        resposta = client.get(f"/api/obras/{outra}/exportar", params={"capitulos": [ids[0]]})
        assert resposta.status_code == 404
        assert client.get(f"/api/obras/{outra}/exportar").status_code == 422

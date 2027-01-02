"""Testes do anúncio que o grupo de tradução põe na página (pipeline/anuncios.py)."""

import io
import json
import time
from datetime import datetime

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Bloco, Pagina
from app.pipeline.limpeza import AreaDeTexto, limpar_pagina
from app.pipeline.marcas import forca_do_anuncio
from app.services import configuracoes, manutencao

LARGURA = 400
DESENHO = np.random.default_rng(1).integers(60, 220, (1, LARGURA, 3), np.uint8)
PROPAGANDA = np.random.default_rng(2).integers(0, 90, (1, LARGURA, 3), np.uint8)
PROPAGANDA[:, :60] = PROPAGANDA[:, -60:] = 4  # letras e desenhos sobre preto, que não vão até as beiras
CORES = {"branco": 255, "preto": 4, "laranja": (217, 82, 3), "desenho": DESENHO, "anuncio": PROPAGANDA}


def _tira(*pedacos: tuple[str, int]) -> np.ndarray:
    """Uma tira feita de pedaços (o que é, quantas linhas)."""
    pixels = np.zeros((sum(linhas for _, linhas in pedacos), LARGURA, 3), np.uint8)
    y = 0
    for o_que, linhas in pedacos:
        pixels[y : y + linhas] = CORES[o_que]
        y += linhas
    return pixels


def _texto(topo: int, fundo: int, anuncio: int = 2, letras: int = 30) -> AreaDeTexto:
    return AreaDeTexto(60, topo, 280, fundo - topo, marca_dagua=True, letras=letras, anuncio=anuncio)


def _limpar(tmp_path, pixels, areas, **opcoes):
    Image.fromarray(pixels).save(tmp_path / "tira.png")
    resultado = limpar_pagina(tmp_path / "tira.png", areas, usar_lama=False, **opcoes)
    return [(f.topo, f.fundo) for f in resultado.faixas], np.array(resultado.imagem)


@pytest.mark.parametrize(
    ("texto", "forca"),
    [
        ("READ MORE CHAPTERS ON EXEMPLO.ORG", 2),
        ("CHAPTER 15 IS NOW AVAILABLE AND YOU CAN READ IT ONLY IN EXEMPLO.ORG", 2),
        ("READ AT EXEMPLO.ORG FOR THE FASTEST RELEASES", 2),
        ("WE ARE HIRING", 2),
        ("READ AT EXEMPLO.ORG TO SUPPORT US!", 1),
        ("VISIT OUR WEBSITE: EXEMPLO.ORG", 0),
    ],
)
def test_a_forca_do_anuncio(texto, forca):
    assert forca_do_anuncio(texto) == forca


@pytest.mark.parametrize("espaco", ["branco", "preto"])
def test_a_faixa_entre_dois_espacos_some_na_cor_deles(tmp_path, espaco):
    pixels = _tira((espaco, 40), ("desenho", 300), (espaco, 60), ("anuncio", 220), (espaco, 60), ("desenho", 200))
    faixas, limpa = _limpar(tmp_path, pixels, [_texto(470, 520), _texto(560, 580, anuncio=0)])
    assert len(faixas) == 1
    assert (np.abs(limpa[340:680].astype(int) - CORES[espaco]) <= 1).all()
    assert (limpa[:340] == pixels[:340]).all() and (limpa[680:] == pixels[680:]).all()


def test_a_faixa_grudada_nos_quadros_some_sem_levar_nada_deles(tmp_path):
    pixels = _tira(("branco", 30), ("desenho", 500), ("anuncio", 220), ("desenho", 300), ("branco", 30))
    faixas, limpa = _limpar(tmp_path, pixels, [_texto(590, 700)])
    assert faixas == [(530, 750)]
    assert (limpa[530:750] == 255).all()
    assert (limpa[:530] == pixels[:530]).all() and (limpa[750:] == pixels[750:]).all()


def test_do_quadro_com_o_anuncio_por_cima_some_so_o_texto(tmp_path):
    """Um quadro sem falas, com "leia no nosso site" no meio: antes, o quadro inteiro virava um vazio branco."""
    pixels = _tira(("branco", 40), ("desenho", 480), ("branco", 40))
    pixels[300:340, 100:300] = 0  # as letras
    faixas, limpa = _limpar(tmp_path, pixels, [AreaDeTexto(100, 300, 200, 40, marca_dagua=True, letras=27, anuncio=1)])
    assert faixas == []
    assert (limpa[40:260] == pixels[40:260]).all() and (limpa[380:] == pixels[380:]).all()
    assert (limpa[300:340, 100:300].mean(axis=(1, 2)) > 60).all()  # o desenho continua por baixo


def test_a_linha_de_anuncio_no_espaco_entre_os_quadros_some(tmp_path):
    pixels = _tira(("desenho", 300), ("branco", 120), ("desenho", 300))
    pixels[340:380, 100:300] = 0
    _, limpa = _limpar(tmp_path, pixels, [AreaDeTexto(100, 340, 200, 40, marca_dagua=True, letras=27, anuncio=1)])
    assert (limpa[300:420] == 255).all()
    assert (limpa[:300] == pixels[:300]).all() and (limpa[420:] == pixels[420:]).all()


def test_as_margens_de_dentro_e_a_barra_do_fim_vao_junto(tmp_path):
    """Um anúncio preto, com espaços lisos entre os textos, um desenho sem texto embaixo e uma barra laranja no fim."""
    pixels = _tira(
        ("desenho", 200), ("branco", 80),
        ("preto", 20), ("anuncio", 60), ("preto", 14), ("anuncio", 190), ("preto", 14), ("anuncio", 150), ("laranja", 30),
        ("branco", 80), ("desenho", 200),
    )
    textos = [_texto(305, 355), *(_texto(y, y + 40, anuncio=0, letras=12) for y in range(380, 560, 60))]
    faixas, limpa = _limpar(tmp_path, pixels, textos)
    assert faixas == [(280, 758)]
    assert (limpa[200:838] == 255).all()


def test_dois_anuncios_grudados(tmp_path):
    outro = np.random.default_rng(3).integers(90, 250, (1, LARGURA, 3), np.uint8)
    pixels = _tira(("branco", 60), ("anuncio", 220), ("anuncio", 240), ("branco", 60))
    pixels[280:520] = outro
    faixas, limpa = _limpar(tmp_path, pixels, [_texto(100, 240), _texto(330, 480)])
    assert faixas == [(60, 280), (280, 520)]
    assert (limpa == 255).all()


def test_fala_dentro_da_faixa_protege_o_quadro(tmp_path):
    pixels = _tira(("branco", 40), ("desenho", 500), ("branco", 40))
    fala = AreaDeTexto(80, 460, 200, 40, letras=40)
    faixas, limpa = _limpar(tmp_path, pixels, [_texto(80, 380), fala])
    assert faixas == []
    # A fala que não é para apagar (o capítulo já está em português) protege do mesmo jeito, e fica inteira.
    faixas, limpa = _limpar(tmp_path, pixels, [_texto(80, 380)], falas=[fala])
    assert faixas == []
    assert (limpa[460:500, 80:280] == pixels[460:500, 80:280]).all()


# ---------- O selo ----------

def _quadro(pagina: np.ndarray, topo: int, fundo: int) -> None:
    """Um quadro com desenho e a linha preta em volta."""
    pagina[topo:fundo, 20:380] = 0
    pagina[topo + 4 : fundo - 4, 24:376] = DESENHO[:, 24:376]


def _selo(pagina: np.ndarray, x: int, y: int, raio: int = 26) -> AreaDeTexto:
    """Uma barrinha cinza de 260 x 53, com o desenho redondo do grupo numa ponta. Devolve o texto dela."""
    pagina[y : y + 53, x + 26 : x + 260] = np.linspace(150, 200, 234)[:, None]
    cv2.circle(pagina, (x + raio, y + 26), raio, (155, 155, 155), -1)
    cv2.circle(pagina, (x + raio, y + 26), raio - 8, (255, 255, 255), 3)
    cv2.putText(pagina, "LEIA PRIMEIRO EM:", (x + 62, y + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
    cv2.putText(pagina, "EXEMPLO.ORG", (x + 80, y + 44), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (90, 90, 90), 2)
    return AreaDeTexto(x + 60, y + 8, 170, 40, marca_dagua=True, letras=26)


def _achados(tmp_path, pagina, areas, **opcoes):
    Image.fromarray(pagina).save(tmp_path / "pagina.png")
    resultado = limpar_pagina(tmp_path / "pagina.png", areas, usar_lama=False, **opcoes)
    return resultado.selos, np.array(resultado.imagem)


@pytest.mark.parametrize(
    ("x", "y", "raio", "de_baixo"),
    [
        (70, 240, 26, 360),  # solto entre dois quadros
        (70, 200, 26, 360),  # encostado na linha do quadro de cima
        (140, 202, 26, 257),  # espremido entre os dois, na ponta da página
        (70, 240, 34, 360),  # o desenho do grupo passa da barra
    ],
)
def test_o_selo_no_espaco_entre_os_quadros_some_inteiro(tmp_path, x, y, raio, de_baixo):
    pagina = np.full((600, LARGURA, 3), 255, np.uint8)
    _quadro(pagina, 20, 200)
    _quadro(pagina, de_baixo, 580)
    sem_ele = pagina.copy()
    texto = _selo(pagina, x, y, raio)
    numero = AreaDeTexto(x + 259, y, 20, 26, letras=2)  # o número da página, lido coladinho
    selos, limpa = _achados(tmp_path, pagina, [texto], falas=[numero])
    assert len(selos) == 1
    assert (limpa == sem_ele).all()


def test_o_que_nao_e_selo_perde_so_o_texto(tmp_path):
    def pagina():
        nova = np.full((600, LARGURA, 3), 255, np.uint8)
        _quadro(nova, 20, 320)
        return nova

    por_cima = pagina()  # a barrinha em cima do desenho: embaixo dela não há espaço nenhum
    assert _achados(tmp_path, por_cima, [_selo(por_cima, 70, 150)])[0] == []

    quadrinho = pagina()  # um quadrinho da história, com o endereço por cima
    _quadro(quadrinho, 400, 480)
    endereco = AreaDeTexto(60, 420, 200, 42, marca_dagua=True, letras=11)
    selos, limpa = _achados(tmp_path, quadrinho, [endereco])
    assert selos == []
    assert (limpa[400:480, 300:] == quadrinho[400:480, 300:]).all()

    vazio = pagina()  # o mesmo, com o fundo liso e branco
    vazio[400:480, 20:380] = 0
    vazio[404:476, 24:376] = 255
    assert _achados(tmp_path, vazio, [endereco])[0] == []

    com_fala = pagina()
    texto = _selo(com_fala, 70, 400)
    fala = AreaDeTexto(135, 425, 120, 20, letras=14)
    assert _achados(tmp_path, com_fala, [texto], falas=[fala])[0] == []
    assert len(_achados(tmp_path, com_fala, [texto])[0]) == 1


def test_texto_em_pe_ou_na_beirada_da_pagina(tmp_path):
    pagina = np.full((600, LARGURA, 3), 255, np.uint8)
    em_pe = AreaDeTexto(20, 40, 24, 300, marca_dagua=True, letras=12)
    na_beirada = AreaDeTexto(-4, 578, 220, 30, marca_dagua=True, letras=12)
    no_canto = AreaDeTexto(390, -3, 30, 12, marca_dagua=True, letras=3)
    assert _achados(tmp_path, pagina, [em_pe, na_beirada, no_canto])[0] == []


# ---------- No capítulo ----------

def _bloco(pagina_id, ordem, texto, topo, fundo, **mais):
    linhas = json.dumps([{"texto": texto, "confianca": 1, "caixa": [[60, topo], [340, topo], [340, fundo], [60, fundo]]}])
    return Bloco(pagina_id=pagina_id, ordem=ordem, x=60, y=topo, largura=280, altura=fundo - topo, texto_original=texto,
                 confianca=0.98, linhas_json=linhas, **mais)


@pytest.fixture
def capitulo():
    """Uma página lida, com um quadro, e embaixo a faixa de agradecimento do grupo."""
    pixels = _tira(("branco", 40), ("desenho", 400), ("branco", 60), ("anuncio", 260), ("branco", 20))
    buffer = io.BytesIO()
    Image.fromarray(pixels).save(buffer, format="PNG")
    with TestClient(app) as client:
        obra = client.post("/api/obras", json={"titulo": "Com anúncio", "idioma_original": "en"}).json()["id"]
        cap = client.post(f"/api/obras/{obra}/capitulos", files=[("arquivos", ("1.png", buffer.getvalue(), "image/png"))]).json()
        pagina_id = client.get(f"/api/capitulos/{cap['id']}").json()["paginas"][0]["id"]
        with SessionLocal() as db:
            db.add(_bloco(pagina_id, 1, "Thank you!", 520, 545, traducao="Obrigado!"))
            db.add(_bloco(pagina_id, 2, "FOR READING EXEMPLO SCANS TRANSLATION. JOIN OUR DISCORD FOR REAL-TIME UPDATES", 560, 700))
            db.get(Pagina, pagina_id).ocr_feito_em = datetime.now()
            db.commit()
        yield client, cap["id"], pagina_id, pixels


def _rodar(client, rota):
    tarefa = client.post(rota, json={}).json()["tarefa_id"]
    for _ in range(300):
        estado = client.get(f"/api/tarefas/{tarefa}").json()
        if estado["estado"] != "em_andamento":
            assert estado["estado"] == "concluida", estado
            return estado
        time.sleep(0.02)
    raise AssertionError("a tarefa não terminou")


def test_nada_e_escrito_onde_estava_o_anuncio(capitulo, monkeypatch):
    """"Obrigado!" não é mais uma fala solta numa página branca."""
    monkeypatch.setattr("app.pipeline.limpeza.reconstrutor.baixar", lambda avisar: None)
    monkeypatch.setattr("app.pipeline.limpeza.reconstrutor.carregar", lambda: None)
    client, cap, pagina_id, _ = capitulo
    assert "1 anúncio do grupo de tradução" in _rodar(client, f"/api/capitulos/{cap}/limpar")["etapa"]
    _rodar(client, f"/api/capitulos/{cap}/colocar-traducao")
    pagina = client.get(f"/api/capitulos/{cap}").json()["paginas"][0]
    assert [b["marca_dagua"] for b in pagina["blocos"]] == [True, True]
    with SessionLocal() as db:
        pagina = db.get(Pagina, pagina_id)
        assert pagina.arquivo_traduzido is None
        assert (np.array(Image.open(DATA_DIR / pagina.arquivo_limpo))[440:] == 255).all()


def test_ao_abrir_so_as_paginas_que_mudariam_sao_limpas_de_novo(capitulo):
    _, cap, pagina_id, pixels = capitulo
    pixels[455:485, 60:340] = 0  # uma fala no espaço branco: ela some sempre, e não conta
    with SessionLocal() as db:
        db.add(_bloco(pagina_id, 3, "To be continued…", 455, 485, traducao="Continua…"))
        Image.fromarray(pixels).save(DATA_DIR / db.get(Pagina, pagina_id).arquivo)
        db.commit()

    def ja_limpa(topo, fundo):
        """A página como uma versão antiga a deixou: apagada de `topo` a `fundo`."""
        antes = pixels.copy()
        antes[topo:fundo] = antes[455:485] = 255
        with SessionLocal() as db:
            pagina = db.get(Pagina, pagina_id)
            pagina.arquivo_limpo, pagina.limpeza_feita_em = pagina.arquivo.replace("originais", "limpas"), datetime.now()
            pagina.limpeza_desatualizada = False
            (DATA_DIR / pagina.arquivo_limpo).parent.mkdir(exist_ok=True)
            Image.fromarray(antes).save(DATA_DIR / pagina.arquivo_limpo)
            db.commit()
        configuracoes.marcar_versao_feita("anuncios", 0)
        refazer = manutencao.rever_anuncios()
        with SessionLocal() as db:
            return cap in refazer, db.get(Pagina, pagina_id).limpeza_desatualizada

    assert ja_limpa(500, 760) == (False, False)  # já está como hoje
    assert ja_limpa(500, 500) == (True, True)  # o anúncio tinha ficado
    assert ja_limpa(40, 760) == (True, True)  # o quadro tinha ido junto
    assert manutencao.rever_anuncios() == []  # só uma vez

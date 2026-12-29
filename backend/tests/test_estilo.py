"""Estilo do texto original (cor, degradê, contorno, itálico) e a tradução escrita no mesmo estilo."""

from datetime import datetime

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Obra, Pagina
from app.pipeline import estilo
from app.pipeline.insercao import FONTES, PRETO, BRANCO, TextoParaColocar, colocar_na_pagina, visual_do_original
from app.pipeline.marcas import e_marca_dagua
from app.services import configuracoes
from app.services.manutencao import REGRA_INSERCAO, rever_insercao_antiga

FUNDO = (250, 250, 250)


def _paginas(texto="HELLO THERE", cor=(150, 30, 90), contorno=None, fonte="normal", degrade=None, fundo=FUNDO):
    """Página limpa (só o fundo) e a original (com o texto). Devolve (original, limpa, caixas das linhas)."""
    limpa = Image.new("RGB", (420, 200), fundo)
    original = limpa.copy()
    letra = ImageFont.truetype(str(FONTES[fonte]), 44)
    desenho = ImageDraw.Draw(original)
    linhas = []
    for numero, linha in enumerate(texto.split("\n")):
        y = 40 + numero * 52
        desenho.text((30, y), linha, font=letra, fill=cor, stroke_width=4 if contorno else 0, stroke_fill=contorno)
        caixa = desenho.textbbox((30, y), linha, font=letra, stroke_width=4 if contorno else 0)
        linhas.append(caixa)
    if degrade is not None:
        # Pinta as letras com um degradê do alto ao pé do texto.
        arr = np.array(original)
        letras = np.abs(arr.astype(int) - np.array(fundo)).max(axis=2) > 40
        topo, pe = linhas[0][1], linhas[-1][3]
        for y in range(topo, pe):
            t = (y - topo) / max(1, pe - topo)
            cor_y = (np.array(degrade[0]) * (1 - t) + np.array(degrade[1]) * t).astype(np.uint8)
            arr[y][letras[y]] = cor_y
        original = Image.fromarray(arr)
    return np.asarray(original), np.asarray(limpa), linhas


def _caixa(linhas):
    return (min(l[0] for l in linhas), min(l[1] for l in linhas), max(l[2] for l in linhas), max(l[3] for l in linhas))


def test_cor_das_letras_do_original():
    original, limpa, linhas = _paginas(cor=(150, 30, 90))
    medido = estilo.estilo_do_original(original, limpa, _caixa(linhas), linhas)
    assert medido is not None
    assert estilo._distancia(medido.cor, (150, 30, 90)) < 25
    assert medido.contorno is None and not medido.italico and medido.cor_cima is None


def test_preto_comum_sem_contorno_falso():
    """O antisserrilhado (cinza entre a letra e o fundo) não pode virar "contorno"."""
    original, limpa, linhas = _paginas(cor=(0, 0, 0))
    medido = estilo.estilo_do_original(original, limpa, _caixa(linhas), linhas)
    assert medido is not None and medido.contorno is None
    assert visual_do_original(medido, FUNDO, False).cor == PRETO


def test_contorno_do_original():
    original, limpa, linhas = _paginas(cor=(255, 255, 255), contorno=(20, 20, 120), fundo=(120, 160, 200))
    medido = estilo.estilo_do_original(original, limpa, _caixa(linhas), linhas)
    assert medido is not None and medido.contorno is not None
    assert estilo._distancia(medido.contorno, (20, 20, 120)) < 40
    assert medido.contorno_relativo > 0.04


@pytest.mark.parametrize("letra, borda", [(PRETO, BRANCO), (BRANCO, PRETO)])
def test_letra_e_contorno_nao_saem_trocados(letra, borda):
    """Numa letra fina, há tanto contorno quanto miolo: a letra é a cor que quase não encosta no fundo."""
    fundo = (150, 150, 150)
    limpa = Image.new("RGB", (420, 120), fundo)
    original = limpa.copy()
    fonte, desenho = ImageFont.truetype(str(FONTES["normal"]), 30), ImageDraw.Draw(original)
    desenho.text((40, 40), "TREMBLE", font=fonte, fill=letra, stroke_width=3, stroke_fill=borda)
    linhas = [desenho.textbbox((40, 40), "TREMBLE", font=fonte, stroke_width=3)]
    medido = estilo.estilo_do_original(np.asarray(original), np.asarray(limpa), _caixa(linhas), linhas)
    visual = visual_do_original(medido, fundo, False)
    assert (visual.cor, visual.contorno) == (letra, borda)


def test_letra_branca_com_sombra_preta_nao_sai_invertida():
    """A sombra larga e borrada enche os vãos entre as letras: o ponto mais "por dentro" da mancha é ela."""
    fundo = Image.new("RGB", (420, 120), (115, 83, 181))
    letra = ImageFont.truetype(str(FONTES["normal"]), 26)
    sombra = Image.new("L", fundo.size, 0)
    ImageDraw.Draw(sombra).text((30, 40), "SUCH A SWEET SISTER", font=letra, fill=255, stroke_width=4, stroke_fill=255)
    original = Image.composite(Image.new("RGB", fundo.size, (0, 0, 0)), fundo, sombra.filter(ImageFilter.GaussianBlur(2)))
    desenho = ImageDraw.Draw(original)
    desenho.text((30, 40), "SUCH A SWEET SISTER", font=letra, fill=(255, 255, 255))
    linhas = [desenho.textbbox((30, 40), "SUCH A SWEET SISTER", font=letra, stroke_width=4)]
    medido = estilo.estilo_do_original(np.asarray(original), np.asarray(fundo), _caixa(linhas), linhas)
    visual = visual_do_original(medido, (115, 83, 181), False)
    assert visual.cor == BRANCO and visual.contorno == PRETO


def test_italico_do_original():
    original, limpa, linhas = _paginas(texto="HILT HELLO\nWORLD LINE", cor=(0, 0, 0), fonte="italico")
    medido = estilo.estilo_do_original(original, limpa, _caixa(linhas), linhas)
    assert medido is not None and medido.inclinacao > 0.1
    reto = estilo.estilo_do_original(*_paginas(texto="HILT HELLO\nWORLD LINE", cor=(0, 0, 0))[:2], _caixa(linhas), linhas)
    assert reto is not None and not reto.italico


def test_degrade_do_original():
    original, limpa, linhas = _paginas(texto="EVER SINCE\nTHE DAY", degrade=((120, 90, 40), (20, 20, 15)))
    medido = estilo.estilo_do_original(original, limpa, _caixa(linhas), linhas)
    assert medido is not None and medido.cor_cima is not None
    assert estilo._distancia(medido.cor_cima, (120, 90, 40)) < 40
    assert estilo._distancia(medido.cor_baixo, (20, 20, 15)) < 40


def test_sem_diferenca_entre_as_imagens_nao_tem_estilo():
    _original, limpa, linhas = _paginas()
    assert estilo.estilo_do_original(limpa, limpa, _caixa(linhas), linhas) is None


def test_cor_dificil_de_ler_fica_mais_forte_ou_segura():
    medido = estilo.Estilo((120, 220, 130), None, None, None, 0.0, False, True, 0.1, 0.36, 1.2)  # verde claro
    visual = visual_do_original(medido, FUNDO, False)
    r, g, b = visual.cor
    assert g > r + 30 and g > b + 30  # continua verde
    assert 3 <= estilo.contraste(visual.cor, FUNDO) < 4.5  # só o bastante para ler
    assert visual.fonte == "italico"
    no_escuro = estilo.Estilo((90, 20, 60), None, None, None, 0.0, False, False, 0.1, 0.0, 1.0)
    assert estilo.contraste(visual_do_original(no_escuro, (30, 20, 40), False).cor, (30, 20, 40)) >= 3
    sem_cor = estilo.Estilo((90, 90, 90), None, None, None, 0.0, False, True, 0.1, 0.36, 1.2)
    visual = visual_do_original(sem_cor, (60, 60, 60), False)
    assert visual.cor == BRANCO and not visual.do_original  # cinza no fundo escuro: estilo seguro
    colorida = estilo.Estilo((150, 30, 90), None, None, None, 0.0, False, False, 0.1, 0.0, 1.0)
    visual = visual_do_original(colorida, FUNDO, False)
    assert visual.cor == (150, 30, 90) and visual.do_original
    cinza = estilo.Estilo((40, 40, 40), None, None, None, 0.0, False, False, 0.1, 0.0, 1.0)
    assert visual_do_original(cinza, FUNDO, False).cor == PRETO  # cinza vira preto puro (mais nítido)
    branca = estilo.Estilo((250, 250, 250), None, None, (10, 10, 10), 0.08, False, False, 0.1, 0.0, 1.0)
    visual = visual_do_original(branca, (240, 240, 240), False)
    assert visual.cor == BRANCO and visual.contorno == PRETO  # branca com contorno preto, como o original


def test_traducao_sai_na_cor_do_original(tmp_path):
    original, limpa, linhas = _paginas(texto="HELLO\nTHERE", cor=(150, 30, 90))
    Image.fromarray(original).save(tmp_path / "original.png")
    Image.fromarray(limpa).save(tmp_path / "limpa.png")
    x0, y0, x1, y1 = _caixa(linhas)
    caixas_ocr = [[[l[0], l[1]], [l[2], l[1]], [l[2], l[3]], [l[0], l[3]]] for l in linhas]
    texto = TextoParaColocar(x0, y0, x1 - x0, y1 - y0, "OLÁ\nPESSOAL", caixas_ocr)
    resultado = colocar_na_pagina(tmp_path / "limpa.png", [texto], original=tmp_path / "original.png")
    assert resultado.colocacoes[0].estilo_do_original
    pixels = np.asarray(resultado.imagem).reshape(-1, 3).astype(int)
    letras = pixels[np.abs(pixels - np.array(FUNDO)).max(axis=1) > 100]
    assert len(letras) > 100
    assert estilo._distancia(np.median(letras, axis=0), (150, 30, 90)) < 30

    # Sem a original, o estilo é o seguro (preto no fundo claro).
    seguro = colocar_na_pagina(tmp_path / "limpa.png", [texto])
    assert not seguro.colocacoes[0].estilo_do_original
    pixels = np.asarray(seguro.imagem).reshape(-1, 3).astype(int)
    letras = pixels[np.abs(pixels - np.array(FUNDO)).max(axis=1) > 100]
    assert np.median(letras, axis=0).max() < 40


@pytest.mark.parametrize("texto", ["VISIT QUR WEBSITE :", "VISIT GUR WEBSITE:", "VISIT OUR WEBSITE"])
def test_marca_dagua_lida_com_erro(texto):
    assert e_marca_dagua(texto)


def test_paginas_prontas_sao_escritas_de_novo_com_o_estilo():
    from app.core.db import Base, engine, migrar

    Base.metadata.create_all(engine)  # quando este arquivo roda sozinho
    migrar()
    with SessionLocal() as db:
        obra = Obra(titulo="Estilo novo", idioma_original="en")
        db.add(obra)
        db.flush()
        capitulo = Capitulo(obra_id=obra.id, numero=1)
        db.add(capitulo)
        db.flush()
        agora = datetime.now()
        pronta = Pagina(capitulo_id=capitulo.id, ordem=1, arquivo="x.png", largura=10, altura=10,
                        insercao_feita_em=agora, arquivo_traduzido="t.png")
        propaganda = Pagina(capitulo_id=capitulo.id, ordem=2, arquivo="y.png", largura=10, altura=10,
                            insercao_feita_em=agora, arquivo_traduzido="u.png", propaganda=True)
        db.add_all([pronta, propaganda])
        db.commit()
        capitulo_id, ids = capitulo.id, (pronta.id, propaganda.id)

    configuracoes._gravar({})
    assert capitulo_id in rever_insercao_antiga()
    with SessionLocal() as db:
        assert db.get(Pagina, ids[0]).insercao_desatualizada
        assert not db.get(Pagina, ids[1]).insercao_desatualizada
    assert configuracoes.versao_feita("insercao") == REGRA_INSERCAO
    assert rever_insercao_antiga() == []  # uma vez só
    configuracoes._gravar({})

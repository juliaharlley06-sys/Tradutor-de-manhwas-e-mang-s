"""Testes de colocar a tradução nos balões."""

import cv2
import numpy as np
import pytest
from PIL import Image

from app.pipeline import insercao
from app.pipeline.insercao import TextoParaColocar, colocar_na_pagina, encaixar, largura_do_texto, quebrar_linhas
from app.pipeline.limpeza import sera_apagado
from app.pipeline.marcas import e_marca_dagua


def test_quebrar_linhas_respeita_a_largura_e_as_quebras_digitadas():
    linhas, cortou = quebrar_linhas("NÃO IMPORTA QUEM SEJA O MEU ADVERSÁRIO", 20, 160)
    assert not cortou and len(linhas) > 1
    assert all(largura_do_texto(l, 20) <= 160 for l in linhas)
    assert " ".join(linhas) == "NÃO IMPORTA QUEM SEJA O MEU ADVERSÁRIO"

    linhas, _ = quebrar_linhas("Oi!\nTudo bem?", 20, 1000)
    assert linhas == ["Oi!", "Tudo bem?"]

    linhas, cortou = quebrar_linhas("Inconstitucionalissimamente", 20, 60)
    assert cortou and all(l.endswith("-") for l in linhas[:-1])
    assert "".join(l.rstrip("-") for l in linhas) == "Inconstitucionalissimamente"


def test_encaixar_usa_a_maior_letra_que_cabe_e_equilibra_as_linhas():
    tamanho, linhas, coube = encaixar("OI!", 300, 200, maior_letra=30)
    assert (tamanho, linhas, coube) == (30, ["OI!"], True)  # não passa do tamanho do original

    tamanho, linhas, coube = encaixar("PARECE QUE ELE NÃO FOI ESTÚPIDO O SUFICIENTE", 200, 200, maior_letra=40)
    assert coube and 11 <= tamanho <= 40
    larguras = [largura_do_texto(l, tamanho) for l in linhas]
    assert max(larguras) <= 200
    assert min(larguras) >= max(larguras) * 0.4  # sem uma linha comprida e outra com uma palavra só

    tamanho, _linhas, coube = encaixar("UM TEXTO ENORME " * 20, 60, 30, maior_letra=30)
    assert not coube and tamanho == insercao.MENOR_LETRA


def _pagina_com_balao(tmp_path, fundo=(110, 110, 110)):
    """Página cinza com um balão branco (elipse) de contorno preto."""
    imagem = np.full((500, 400, 3), fundo, np.uint8)
    cv2.ellipse(imagem, (200, 250), (150, 110), 0, 0, 360, (255, 255, 255), -1)
    cv2.ellipse(imagem, (200, 250), (150, 110), 0, 0, 360, (0, 0, 0), 3)
    caminho = tmp_path / "limpa.png"
    Image.fromarray(imagem).save(caminho)
    return caminho, imagem


def test_texto_fica_dentro_do_balao(tmp_path):
    caminho, antes = _pagina_com_balao(tmp_path)
    linhas = [[[150, 230], [250, 230], [250, 250], [150, 250]], [[160, 252], [240, 252], [240, 272], [160, 272]]]
    texto = TextoParaColocar(150, 230, 100, 42, "AFINAL DE CONTAS, VOCÊ É UM PRÍNCIPE.", linhas)
    resultado = colocar_na_pagina(caminho, [texto])

    depois = np.asarray(resultado.imagem)
    mudou = np.any(depois != antes, axis=2)
    assert mudou.sum() > 200  # escreveu alguma coisa
    dentro = np.zeros(mudou.shape, np.uint8)
    cv2.ellipse(dentro, (200, 250), (146, 106), 0, 0, 360, 1, -1)
    assert not (mudou & (dentro == 0)).any()  # nada fora do balão
    colocacao = resultado.colocacoes[0]
    assert colocacao.coube and not colocacao.contorno
    # O balão é bem maior que o texto original: a caixa cresceu e a letra ficou no tamanho do original.
    assert colocacao.caixa[2] - colocacao.caixa[0] > 100
    assert colocacao.tamanho == 23  # 20 px de linha no original
    assert (depois[mudou].mean(axis=1) < 128).sum() > 100  # letra escura no balão claro


def test_dois_textos_no_mesmo_balao_nao_se_encostam(tmp_path):
    caminho, _ = _pagina_com_balao(tmp_path)
    textos = [
        TextoParaColocar(140, 190, 120, 30, "PRIMEIRO TEXTO DO BALÃO"),
        TextoParaColocar(140, 280, 120, 30, "SEGUNDO TEXTO DO BALÃO"),
    ]
    a, b = (c.area_do_texto for c in colocar_na_pagina(caminho, textos).colocacoes)
    assert a[3] <= b[1] or b[3] <= a[1] or a[2] <= b[0] or b[2] <= a[0]


def test_texto_sobre_desenho_ganha_contorno(tmp_path):
    gerador = np.random.default_rng(1)
    imagem = gerador.integers(0, 255, (300, 300, 3), dtype=np.uint8)
    caminho = tmp_path / "desenho.png"
    Image.fromarray(imagem).save(caminho)
    resultado = colocar_na_pagina(caminho, [TextoParaColocar(50, 100, 200, 60, "Estou ferido...")])
    assert resultado.colocacoes[0].contorno


def test_simbolos_sem_letra_na_fonte_usam_a_reserva_ou_somem():
    trechos = insercao._trechos("Oppa~♥")
    assert trechos[0] == ("Oppa~", 0)
    if insercao._caminho_reserva() is not None:
        assert trechos[1] == ("♥", 1)
    else:
        assert len(trechos) == 1


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("VISIT OUR WEBSITE:", True),
        ("EZMANGA.ORG", True),
        ("Translated by Moon Scans", True),
        ("VISIT OUR WESSITS", True),
        ("ISIT DUR WEBSITE", True),
        ("IS IT OUR FAULT?", False),
        ("OUR WESTERN BORDER", False),
        ("NÃO IMPORTA O QUE FOR PRECISO.", False),
        ("I'M SICK...", False),
        ("Join us!", False),
        ("Read it on the way.", False),
        ("RAW MEAT", False),
        ("There is discord among the nobles.", False),
        ("I read chapter one", False),
        ("TL: Fulano", True),
        ("PROOFREADERS", True),
        ("SUPPORT US BY READING ON OUR WEBSITE", True),
    ],
)
def test_marca_dagua_e_apagada_no_automatico(texto, esperado):
    assert e_marca_dagua(texto) is esperado
    if esperado:
        # Apagada mesmo se a leitura foi duvidosa (confiança baixa).
        assert sera_apagado(None, texto, 0.5, False)
        assert not sera_apagado(False, texto, 0.99, False)  # a escolha da usuária vale mais


def test_pedacos_soltos_do_site_do_capitulo():
    from app.pipeline.marcas import sites_nos_textos

    sites = sites_nos_textos(["VISIT OUR WEBSITE: EZMANGA.ORG", "DISCORD.GG/MOONTEAM", "HELLO"])
    assert sites == {"ezmanga", "moonteam"}
    assert e_marca_dagua("NGA EZMANGA", sites) and e_marca_dagua("MANGA", sites)
    assert not e_marca_dagua("NGA EZMANGA")  # sem saber o nome do site, não dá para saber
    assert not e_marca_dagua("THE MANGA WAS GOOD", sites)  # frase de verdade
    assert sera_apagado(None, "MANGA", 0.5, False, sites)

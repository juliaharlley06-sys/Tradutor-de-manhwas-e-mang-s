"""Testes de colocar a tradução nos balões."""

from dataclasses import replace

import cv2
import numpy as np
import pytest
from PIL import Image

from app.pipeline import insercao
from app.pipeline.insercao import (
    TextoParaColocar,
    colocar_na_pagina,
    encaixar,
    inclinacao_das_linhas,
    largura_do_texto,
    quebrar_linhas,
)
from app.pipeline.limpeza import AreaDeTexto, sera_apagado
from app.pipeline.marcas import e_marca_dagua
from app.pipeline.ocr import Linha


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


def test_palavra_comprida_num_balao_estreito():
    assert insercao._entre_silabas("PROVAVELMENTE...") == [3, 5, 8, 11]  # PRO-VA-VEL-MEN-TE
    assert insercao._entre_silabas("trabalho") == [3, 5] and insercao._entre_silabas("AMIGO!") == [3]
    # O nome é dividido no hífen que já tem, e a palavra comprida entre sílabas, em vez de a letra ficar minúscula.
    assert encaixar("ME-MEBUKI-SAN...", 110, 90, 30)[1] == ["ME-MEBUKI-", "SAN..."]
    tamanho, linhas, coube = encaixar("PROVAVELMENTE", 70, 120, 30)
    assert coube and tamanho >= 14 and linhas == ["PROVAVEL-", "MENTE"]
    # Se a letra já fica boa de ler, a palavra continua inteira.
    assert encaixar("PROVAVELMENTE", 160, 120, 30)[1] == ["PROVAVELMENTE"]


def test_falas_com_a_mesma_letra_no_original_saem_parecidas(tmp_path):
    caminho = tmp_path / "p.png"
    Image.new("RGB", (900, 1200), (255, 255, 255)).save(caminho)
    comprida = "UMA FALA BEM COMPRIDA QUE SÓ CABE NO QUADRO COM A LETRA MENOR DO QUE A DO ORIGINAL"
    textos = [
        TextoParaColocar(60, y, 150, 60, texto, [[[60, y + n], [210, y + n], [210, y + n + 28], [60, y + n + 28]] for n in (0, 32)])
        for y, texto in ((60, comprida), (260, comprida), (460, comprida), (700, "TALVEZ..."))
    ]
    outras = [(230, 0, 900, 1200), (0, 0, 40, 1200), *((0, y, 900, y + 10) for y in (30, 150, 230, 350, 430, 550))]
    tamanhos = [c.tamanho for c in colocar_na_pagina(caminho, textos, outras).colocacoes]
    assert max(tamanhos[:3]) < 28 and tamanhos[3] <= insercao.MAIOR_QUE_AS_VIZINHAS * np.median(tamanhos)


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


# ---------- Textos inclinados e vizinhos ----------

def _girada(cx, cy, largura, altura, graus):
    """Os quatro cantos de uma linha girada em volta do centro, como o leitor devolve."""
    angulo = np.radians(graus)
    giro = np.array([[np.cos(angulo), -np.sin(angulo)], [np.sin(angulo), np.cos(angulo)]])
    cantos = np.array([[-largura, -altura], [largura, -altura], [largura, altura], [-largura, altura]]) / 2
    return (cantos @ giro.T + (cx, cy)).tolist()


def _texto(traducao, *caixas):
    xs, ys = np.array(caixas).reshape(-1, 2).T
    x, y = int(xs.min()), int(ys.min())
    inclinacao = inclinacao_das_linhas([Linha("SOUND", 1.0, c) for c in caixas])
    return TextoParaColocar(x, y, int(xs.max()) - x, int(ys.max()) - y, traducao, list(caixas), inclinacao=inclinacao)


def _escrito(resultado, antes):
    """Os pontos (x, y) que mudaram na página."""
    ys, xs = np.nonzero(np.any(np.asarray(resultado.imagem) != antes, axis=2))
    return np.column_stack([xs, ys]).astype(np.float32)


def _angulo_do(pontos):
    (_, _), (largura, altura), angulo = cv2.minAreaRect(pontos)
    return (angulo if largura >= altura else angulo - 90) % 180


def test_inclinacao_do_original():
    def medida(*linhas):
        return round(inclinacao_das_linhas([Linha(texto, 1.0, _girada(200, 200, *medidas)) for texto, *medidas in linhas]))

    assert medida(("GIVE IT BACK!", 200, 30, 8)) == 8 and medida(("GIVE IT BACK!", 200, 30, -20)) == -20
    assert medida(("GIVE IT BACK!", 200, 30, 4)) == 0  # pode ser só a caixa da leitura
    assert medida(("RUB", 50, 30, 8)) == 0 and medida(("RUB", 50, 30, 15)) == 15  # palavra curta: a caixa balança mais
    assert medida(("GIVE IT", 200, 30, 12), ("BACK!", 50, 30, 40)) == 12  # as compridas é que dizem
    assert medida(("?!", 90, 30, 30)) == 0
    em_pe = [[180, 100], [220, 100], [220, 300], [180, 300]]
    assert inclinacao_das_linhas([Linha("SLURP", 1.0, em_pe)]) == 90  # descendo a página
    assert inclinacao_das_linhas([Linha("SLURP", 1.0, em_pe[2:] + em_pe[:2])]) == -90  # subindo
    assert inclinacao_das_linhas([Linha("どこへ行くの", 1.0, em_pe)]) == 0  # coluna de letras direitas


@pytest.mark.parametrize("graus", [20, -35, -90])
def test_som_inclinado_sai_com_a_inclinacao_do_original(tmp_path, graus):
    limpa = np.full((500, 500, 3), 255, np.uint8)
    Image.fromarray(limpa).save(tmp_path / "limpa.png")
    resultado = colocar_na_pagina(tmp_path / "limpa.png", [_texto("TREMENDO", _girada(250, 250, 200, 40, graus))])
    [colocacao] = resultado.colocacoes
    assert colocacao.inclinacao == pytest.approx(graus, abs=0.1)
    assert colocacao.linhas == ["TREMENDO"] and colocacao.tamanho >= 36
    pontos = _escrito(resultado, limpa)
    assert abs((_angulo_do(pontos) - graus + 90) % 180 - 90) < 3
    assert np.abs(pontos.mean(axis=0) - 250).max() < 8  # no lugar do original


def test_letra_inclinada_nao_sai_da_pagina(tmp_path):
    """Som curto no desenho, junto da beirada: a palavra mais comprida passaria dela."""
    desenho = np.random.default_rng(1).integers(0, 255, (400, 300, 3), dtype=np.uint8)
    Image.fromarray(desenho).save(tmp_path / "limpa.png")
    som = _texto("CARANGUEJO", _girada(42, 60, 80, 30, 20))
    [colocacao] = colocar_na_pagina(tmp_path / "limpa.png", [som]).colocacoes
    letras = insercao._Quadro(som, 300, 400).para_a_pagina(insercao._cantos(colocacao.area_do_texto))
    assert colocacao.linhas == ["CARANGUEJO"] and np.ptp(letras[:, 0]) > 2 * 42 + 10  # centrada no som, sairia da página
    assert letras.min() >= -1.5 and letras[:, 0].max() <= 301.5


def test_caixa_e_cortada_onde_o_vizinho_comeca():
    vizinho = insercao._cantos((180, 0, 400, 100))
    assert insercao._sem_invadir((0, 0, 200, 100), [vizinho]) == (0, 0, 180, 100)
    assert insercao._sem_invadir((0, 0, 200, 100), [insercao._cantos((0, 90, 200, 300))]) == (0, 0, 200, 90)
    # Um texto dentro do outro: não há como separar.
    assert insercao._sem_invadir((100, 20, 200, 80), [insercao._cantos((0, 0, 400, 100))]) == (100, 20, 200, 80)
    # O retângulo em volta do vizinho inclinado passa por cima desta caixa, mas ele não.
    inclinado = np.array(_girada(200, 200, 300, 30, 45))
    assert insercao._sem_invadir((200, 60, 300, 160), [inclinado]) == (200, 60, 300, 160)


def test_vizinhos_nao_ficam_um_em_cima_do_outro(tmp_path):
    """Uma fala reta com um som inclinado encostado, e o som com a tradução bem mais comprida."""
    limpa = np.full((500, 700, 3), 255, np.uint8)
    Image.fromarray(limpa).save(tmp_path / "limpa.png")
    som = _girada(400, 230, 130, 40, -30)
    fala = [[[150, y], [340, y], [340, y + 28], [150, y + 28]] for y in (200, 232, 264)]
    textos = [_texto("NÃO ME DEIXE ESPERANDO AQUI FORA", *fala), _texto("ESTREMECENDO", som)]
    juntos = colocar_na_pagina(tmp_path / "limpa.png", textos)
    cada_um = []
    for indice in (0, 1):
        colocacao = juntos.colocacoes[indice]
        area = insercao._cantos(insercao._area_das_letras(colocacao.caixa, colocacao.tamanho, colocacao.linhas, 0, colocacao.fonte))
        if indice == 1:
            area = insercao._Quadro(textos[1], 700, 500).para_a_pagina(area)
        cada_um.append(area.astype(np.float32))
    assert juntos.colocacoes[0].inclinacao == 0 and juntos.colocacoes[1].inclinacao == pytest.approx(-30, abs=0.1)
    assert cv2.intersectConvexConvex(*cada_um)[0] == 0


def test_palavra_mais_comprida_que_a_original_sai_inteira(tmp_path):
    """"RUB" → "ESFREGANDO": solta no branco, cresce para os lados; num balão, só até a borda dele."""
    Image.new("RGB", (600, 400), "white").save(tmp_path / "branca.png")
    rub = [[270, 180], [330, 180], [330, 212], [270, 212]]
    [solta] = colocar_na_pagina(tmp_path / "branca.png", [_texto("ESFREGANDO", rub)]).colocacoes
    assert solta.linhas == ["ESFREGANDO"] and solta.tamanho >= insercao.LETRA_BOA_DE_LER

    balao = np.full((400, 600, 3), 90, np.uint8)
    cv2.ellipse(balao, (300, 196), (48, 40), 0, 0, 360, (255, 255, 255), -1)
    Image.fromarray(balao).save(tmp_path / "balao.png")
    resultado = colocar_na_pagina(tmp_path / "balao.png", [_texto("ESFREGANDO", rub)])
    pontos = _escrito(resultado, balao)
    assert pontos[:, 0].min() >= 252 and pontos[:, 0].max() <= 348


def test_risco_perto_nao_encolhe_a_letra(tmp_path):
    """Um traço do desenho atravessa a área do som: as caixas livres ao lado dele são pequenas, mas o original ocupava a
    área toda."""
    pagina = np.full((400, 700, 3), 255, np.uint8)
    pagina[:, 268:271] = 0
    Image.fromarray(pagina).save(tmp_path / "riscada.png")
    som = [[220, 180], [460, 180], [460, 230], [220, 230]]
    [colocacao] = colocar_na_pagina(tmp_path / "riscada.png", [_texto("COF COF COF", som)]).colocacoes
    assert colocacao.linhas == ["COF COF COF"] and colocacao.tamanho >= 34


def test_palavra_sai_de_cima_da_borda_do_quadro(tmp_path):
    """"SO IS" → "TAMBÉM É.": a palavra mais comprida ia parar em cima da borda ao lado."""
    pagina = np.full((300, 500, 3), 255, np.uint8)
    pagina[:, 330:335] = 0
    Image.fromarray(pagina).save(tmp_path / "quadro.png")
    linhas = [[[270, 100], [321, 100], [321, 126], [270, 126]], [[270, 122], [323, 122], [323, 151], [270, 151]]]
    resultado = colocar_na_pagina(tmp_path / "quadro.png", [_texto("TAMBÉM É.", *linhas)])
    [colocacao] = resultado.colocacoes
    assert colocacao.linhas == ["TAMBÉM", "É."] and colocacao.tamanho == 20
    x0, _, x1, _ = insercao._area_das_letras(colocacao.caixa, colocacao.tamanho, colocacao.linhas)
    assert 240 < x0 and x1 <= 330


def _balao_estreito(meia_largura):
    """Balão de lados retos, com 240 px de altura e a borda preta, no meio de uma página cinza de 400 x 400."""
    pagina = np.full((400, 400, 3), 120, np.uint8)
    cv2.rectangle(pagina, (200 - meia_largura - 4, 76), (199 + meia_largura + 4, 323), (0, 0, 0), -1)
    pagina[80:320, 200 - meia_largura : 200 + meia_largura] = 255
    return pagina


def test_letras_nao_ficam_em_cima_da_borda_do_balao(tmp_path):
    """O original ia de borda a borda: a palavra em português ocupava a mesma área e cobria a borda."""
    pagina = _balao_estreito(41)
    Image.fromarray(pagina).save(tmp_path / "limpa.png")
    texto = _texto("OLHA!", [[154, 172], [247, 172], [247, 228], [154, 228]])
    resultado = colocar_na_pagina(tmp_path / "limpa.png", [texto])
    assert resultado.colocacoes[0].linhas == ["OLHA!"] and resultado.colocacoes[0].tamanho >= 24
    pontos = _escrito(resultado, pagina)
    assert pontos[:, 0].min() >= 161 and pontos[:, 0].max() <= 238

    # Sem uma folguinha, a palavra que cabe justa ficaria colada nos dois lados.
    pagina = _balao_estreito(42)
    Image.fromarray(pagina).save(tmp_path / "limpa.png")
    texto = _texto("SÉRIO?!", [[158, 172], [242, 172], [242, 228], [158, 228]])
    pontos = _escrito(colocar_na_pagina(tmp_path / "limpa.png", [texto]), pagina)
    assert pontos[:, 0].min() >= 160 and pontos[:, 0].max() <= 239


def test_pontinhos_no_balao_nao_diminuem_a_letra(tmp_path):
    """Sujeira da imagem e retícula clara: bem menores que uma letra, não são desenho para desviar."""
    linhas = [[[150, y], [250, y], [250, y + 28], [150, y + 28]] for y in (150, 182, 214)]
    pagina = _balao_estreito(70)
    tamanhos = []
    for passo in (0, 18):
        if passo:
            pagina[90:312:passo, 140:262:passo] = pagina[91:312:passo, 140:262:passo] = 60
        Image.fromarray(pagina).save(tmp_path / "limpa.png")
        tamanhos.append(colocar_na_pagina(tmp_path / "limpa.png", [_texto("ESTÁ TUDO BEM COM VOCÊ?", *linhas)]).colocacoes[0].tamanho)
    assert tamanhos[0] == tamanhos[1]


@pytest.mark.parametrize("graus", [0, -20])
def test_som_em_cima_do_desenho_nao_cruza_a_borda_do_quadro(tmp_path, graus):
    pagina = np.full((400, 600, 3), 255, np.uint8)
    pagina[60:340, 150:400] = np.random.default_rng(3).integers(60, 200, (280, 250, 1))
    pagina[60:340, 150:155] = pagina[60:340, 396:402] = 0
    Image.fromarray(pagina).save(tmp_path / "limpa.png")
    resultado = colocar_na_pagina(tmp_path / "limpa.png", [_texto("ESTREMECE", _girada(350, 200, 84, 34, graus))])
    assert resultado.colocacoes[0].linhas == ["ESTREMECE"] and resultado.colocacoes[0].tamanho >= 18
    assert _escrito(resultado, pagina)[:, 0].max() <= 396


def test_riscos_compridos_sao_so_as_bordas_dos_quadros():
    pagina = np.full((600, 800, 3), 255, np.uint8)
    pagina[100:500, 300:305] = 0  # borda em pé
    pagina[500:504, 100:700] = 0  # borda deitada
    pagina[20:90, 600:700] = 0  # mancha preta
    pagina[200:230, 50:53] = 0  # traço curto
    cv2.line(pagina, (400, 120), (700, 420), (0, 0, 0), 3)  # traço do desenho
    achados = sorted(insercao._caixa_em_volta(risco) for risco in insercao.riscos_compridos(pagina))
    assert achados == [(100, 500, 700, 504), (300, 100, 305, 504)]


def test_palavra_partida_so_com_uma_letra_bem_maior(tmp_path):
    """Num balão baixo "BEIJO" cabe inteira um pouco menor; "SIGNIFICA?" cobriria a borda, e aí é melhor partir."""
    pagina = np.full((300, 300, 3), 120, np.uint8)
    cv2.ellipse(pagina, (150, 150), (23, 38), 0, 0, 360, (255, 255, 255), -1)
    Image.fromarray(pagina).save(tmp_path / "limpa.png")
    [beijo] = colocar_na_pagina(tmp_path / "limpa.png", [_texto("BEIJO", [[133, 137], [167, 137], [167, 163], [133, 163]])]).colocacoes
    assert beijo.linhas == ["BEIJO"]

    pagina = _balao_estreito(34)
    Image.fromarray(pagina).save(tmp_path / "limpa.png")
    resultado = colocar_na_pagina(
        tmp_path / "limpa.png", [_texto("ISSO SIGNIFICA?", *([[160, y], [240, y], [240, y + 22], [160, y + 22]] for y in (130, 156)))]
    )
    assert resultado.colocacoes[0].linhas == ["ISSO", "SIGNI-", "FICA?"]
    pontos = _escrito(resultado, pagina)
    assert pontos[:, 0].min() >= 166 and pontos[:, 0].max() < 234


def test_texto_que_nao_muda_fica_com_a_letra_do_artista(tmp_path):
    """"AHH!" → "AHH!": volta a letra original, sem pedaços do texto vizinho nem da marca d'água apagados."""
    limpa = np.full((300, 400, 3), 255, np.uint8)
    original = limpa.copy()
    cv2.putText(original, "AHH!", (60, 100), cv2.FONT_HERSHEY_TRIPLEX, 1.4, (200, 30, 60), 3)
    grito = original.copy()
    cv2.putText(original, "HELLO", (60, 135), cv2.FONT_HERSHEY_TRIPLEX, 1.0, (0, 0, 0), 2)
    cv2.rectangle(original, (178, 60), (260, 110), (255, 120, 0), -1)  # marca d'água logo ao lado
    Image.fromarray(limpa).save(tmp_path / "limpa.png")
    Image.fromarray(original).save(tmp_path / "original.png")

    textos = [
        TextoParaColocar(55, 65, 115, 38, "AHH!", igual=True),
        TextoParaColocar(55, 112, 110, 25, "OLÁ"),
    ]
    marca = AreaDeTexto(178, 60, 83, 51, marca_dagua=True)
    resultado = colocar_na_pagina(tmp_path / "limpa.png", textos, (), tmp_path / "original.png", [marca])
    depois = np.asarray(resultado.imagem)
    assert [c.linhas for c in resultado.colocacoes] == [["OLÁ"]]  # só esse foi escrito
    letras = np.s_[65:103, 55:170]
    assert (depois[letras] == grito[letras]).all()
    assert not (depois == (255, 120, 0)).all(axis=2).any()

    # Sem a página original não há letra para devolver: escreve.
    assert len(colocar_na_pagina(tmp_path / "limpa.png", textos).colocacoes) == 2


GRANDE_E_TORTO = AreaDeTexto(110, 60, 220, 140, [[[130, 60], [330, 100], [310, 200], [110, 160]]])
PEQUENO = AreaDeTexto(176, 108, 64, 32)


@pytest.mark.parametrize(
    "que_volta, apagado, letra_volta",
    [
        (PEQUENO, GRANDE_E_TORTO, True),  # o "AH!" do balãozinho sumia da página
        (GRANDE_E_TORTO, PEQUENO, False),  # a fala que estava dentro de um som voltava em inglês
        (PEQUENO, replace(GRANDE_E_TORTO, marca_dagua=True), False),
    ],
)
def test_letra_que_esta_nas_duas_areas_e_do_texto_menor(que_volta, apagado, letra_volta):
    limpa = np.full((300, 400, 3), 255, np.uint8)
    original = limpa.copy()
    cv2.putText(original, "AH!", (180, 135), cv2.FONT_HERSHEY_DUPLEX, 0.9, (0, 0, 0), 2)
    depois = limpa.copy()
    texto = TextoParaColocar(que_volta.x, que_volta.y, que_volta.largura, que_volta.altura, "AH!", que_volta.linhas, igual=True)
    insercao._devolver_letras(depois, original, [texto], [apagado])
    assert (depois == (original if letra_volta else limpa)).all()


def test_mesmo_texto_compara_so_as_letras():
    assert insercao.mesmo_texto("UGH.!", "Ugh...!")
    assert insercao.mesmo_texto("?!", "?!")
    assert insercao.mesmo_texto("MEBUKI- SAN!", "MEBUKI-SAN!")
    assert not insercao.mesmo_texto("MARQUES", "MARQUÊS")
    assert not insercao.mesmo_texto("HUH?", "HÃ?")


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


def test_site_mal_lido_e_reconhecido():
    sites = frozenset({"ezmanga"})
    for texto in ("E1MANGAORG", "EMANGWORG", "EZMANGO", "EZMANSA.C", "ORG", "lORG"):
        assert e_marca_dagua(texto, sites), texto
        assert not e_marca_dagua(texto), texto  # obra sem site conhecido
    for fala in ("MANGO", "MANAGE!", "ORANGE...", "HUMAN?", "AMAZING", "HERMAN GANG", "ORGANIZE"):
        assert not e_marca_dagua(fala, sites), fala


def test_pedacos_soltos_do_site_do_capitulo():
    from app.pipeline.marcas import sites_nos_textos

    sites = sites_nos_textos(["VISIT OUR WEBSITE: EZMANGA.ORG", "DISCORD.GG/MOONTEAM", "HELLO"])
    assert sites == {"ezmanga", "moonteam"}
    assert e_marca_dagua("NGA EZMANGA", sites) and e_marca_dagua("MANGA", sites)
    assert not e_marca_dagua("NGA EZMANGA")  # sem saber o nome do site, não dá para saber
    assert not e_marca_dagua("THE MANGA WAS GOOD", sites)  # frase de verdade
    assert sera_apagado(None, "MANGA", 0.5, False, sites)

"""Onde está o anúncio do grupo de tradução dentro de uma página da história.

O grupo anuncia de três jeitos, e eles pedem coisas diferentes:

- **cola uma faixa pronta** entre os quadros ("leia mais capítulos em…", "estamos contratando"): ela some inteira, com
  os desenhos que vieram nela;
- **cola um selo** no espaço entre os quadros, nas páginas de mangá (uma barrinha lisa, com o desenho e o endereço do
  grupo): some inteiro também;
- **escreve por cima de um quadro** ("leia no nosso site"): some só o texto. Pintar o quadro apagaria a história.

A faixa colada começa e acaba numa emenda (de uma linha para a outra muda a largura toda) ou num espaço liso, e os textos
do grupo ocupam boa parte da altura dela. Num quadro da história, eles são uma linhazinha. O selo é pouco maior que o
texto, e em volta dele não há desenho nenhum: um quadrinho da história com o endereço por cima não pode passar por selo.
"""

from collections.abc import Iterator
from dataclasses import dataclass

import cv2
import numpy as np

LINHA_LISA = 24  # variação de cor, até isso, numa linha da imagem de uma cor só
QUASE_LISA = 140
LINHAS_DO_ESPACO = 6  # linhas lisas seguidas que separam um quadro do outro
MESMA_COR = 30
EMENDA = 0.85  # parte da largura que muda de cor de uma linha para a outra
# Alturas, em larguras da página:
MAIS_ALTA = 4.0  # dois ou três anúncios grudados
BAIXA = 0.8
MARGEM_DE_DENTRO = 0.06  # o anúncio também tem espaços lisos, mas menores que os de entre os quadros
MARGEM_ATE_A_EMENDA = 0.3
BARRA = 0.15  # a barra de uma cor que às vezes vem entre a emenda e o fim do anúncio
SOBRA = 0.1  # pedaço de anúncio que fica entre duas faixas
JUNTOS = 0.25  # textos do grupo perto assim contam como um só
SOBREPOSTO = 0.03  # a caixa de um texto pode passar um pouco da emenda
# Quanto da altura da faixa os textos do grupo têm de ocupar:
DO_GRUPO = 0.5
DO_GRUPO_BAIXA = 0.25
POR_CIMA = 0.7
# E quanto do selo (o resto é a margem e o desenho do grupo):
ALTURA_NO_SELO = 0.4
LARGURA_NO_SELO = 0.45
TRACO = 90  # até esta cor, pode ser a linha preta em volta de um quadro
GROSSURA_DO_TRACO = 10
SO_ESPACO = 0.97  # a imagem comprimida deixa uma sujeirinha


@dataclass(frozen=True)
class TextoNaPagina:
    topo: int
    fundo: int
    letras: int
    do_grupo: bool = False
    anuncio: int = 0  # ver `marcas.forca_do_anuncio`
    esquerda: int = 0
    direita: int = 0


@dataclass(frozen=True)
class Faixa:
    """Da linha `topo` até a `fundo` (sem ela), na largura toda da página."""

    topo: int
    fundo: int
    cor: tuple[int, int, int]  # a do espaço em volta: com ela a faixa some

    def tem(self, topo: int, fundo: int) -> bool:
        return self.topo <= (topo + fundo) / 2 < self.fundo


@dataclass(frozen=True)
class Selo:
    esquerda: int
    topo: int
    direita: int
    fundo: int
    cor: tuple[int, int, int]  # a do espaço em volta

    def tem(self, esquerda: int, topo: int, direita: int, fundo: int) -> bool:
        no_meio = self.esquerda <= (esquerda + direita) / 2 < self.direita
        return no_meio and self.topo <= (topo + fundo) / 2 < self.fundo


@dataclass(frozen=True)
class Linhas:
    """As medidas de cada linha da imagem, de que as regras precisam."""

    largura: int
    variacao: np.ndarray  # entre o ponto mais claro e o mais escuro da linha
    cor: np.ndarray  # (linhas, 3): a cor dela, se for lisa
    mudanca: np.ndarray  # parte da largura que muda de cor entre a linha de cima e a de baixo

    @classmethod
    def da_imagem(cls, pixels: np.ndarray) -> "Linhas":
        largura = pixels.shape[1]
        mudanca = np.zeros(len(pixels))
        for inicio in range(1, len(pixels) - 1, 1024):  # aos poucos: uma tira tem milhares de linhas
            fim = min(inicio + 1024, len(pixels) - 1)
            mudanca[inicio:fim] = _mudanca(pixels[inicio - 1 : fim + 1])
        return cls(largura, *variacao_e_cor(pixels), mudanca)

    def __len__(self) -> int:
        return len(self.variacao)


def _parte(pixels: np.ndarray, menor: np.ndarray, maior: np.ndarray) -> np.ndarray:
    """Que parte de cada linha tem a cor entre essas duas."""
    dentro = cv2.inRange(pixels, tuple(map(float, menor)), tuple(map(float, maior)))
    return cv2.reduce(dentro, 1, cv2.REDUCE_SUM, dtype=cv2.CV_32S)[:, 0] / (255 * pixels.shape[1])


def _mudanca(pixels: np.ndarray) -> np.ndarray:
    """Que parte da largura muda de cor entre a linha de cima e a de baixo (a primeira e a última não têm as duas)."""
    return 1 - _parte(cv2.absdiff(pixels[:-2], pixels[2:]), np.zeros(3), np.full(3, LINHA_LISA))


def variacao_e_cor(pixels: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    maior = cv2.reduce(pixels, 1, cv2.REDUCE_MAX)[:, 0].astype(np.int16)
    menor = cv2.reduce(pixels, 1, cv2.REDUCE_MIN)[:, 0].astype(np.int16)
    return (maior - menor).max(axis=1), (maior + menor) // 2


def _so_os_seguidos(linhas: np.ndarray) -> np.ndarray:
    """Só os trechos com `LINHAS_DO_ESPACO` linhas seguidas ou mais (uma ou duas são a borda de um quadro)."""
    coluna = linhas.astype(np.uint8)[:, None]
    return cv2.morphologyEx(coluna, cv2.MORPH_OPEN, np.ones((LINHAS_DO_ESPACO, 1), np.uint8), borderValue=0)[:, 0] > 0


def _cor_do_fundo(linhas: Linhas, textos: list[TextoNaPagina]) -> np.ndarray:
    """A cor mais comum dos espaços lisos (em geral, o branco entre os quadros), sem contar os de perto dos textos do
    grupo: um anúncio tem muitos, pretos ou da cor da barra dele."""
    for perto in (1.0, 0.3, 0):
        lisas = _so_os_seguidos(linhas.variacao <= LINHA_LISA)
        for texto in textos:
            if texto.do_grupo and perto:
                folga = round((perto if texto.anuncio else 0.3) * linhas.largura)
                lisas[max(0, texto.topo - folga) : texto.fundo + folga] = False
        if lisas.any():
            cores = linhas.cor[lisas]
            grupos, quantos = np.unique(cores // 16, axis=0, return_counts=True)
            return np.median(cores[(cores // 16 == grupos[quantos.argmax()]).all(axis=1)], axis=0)
    return np.array([255, 255, 255])


def _espacos(linhas: Linhas, fundo: np.ndarray) -> np.ndarray:
    """Linhas que podem ser o espaço entre dois quadros: lisas, da cor do fundo da página, pretas ou brancas."""
    da_cor = [(np.abs(linhas.cor - cor) <= MESMA_COR).all(axis=1) for cor in (fundo, 0, 255)]
    return (linhas.variacao <= LINHA_LISA) & np.any(da_cor, axis=0)


def _bordas(linhas: Linhas, espacos: np.ndarray, de: int, passo: int) -> list[int]:
    """Onde a faixa pode acabar, andando a partir da linha `de` para cima (`passo` = -1) ou para baixo (1): a da mais
    distante para a mais próxima. Ela acaba numa emenda, num espaço ou na ponta da página. Um espaço pequeno pode ser a
    margem de dentro do anúncio: vale também a emenda do outro lado dele, ou o que vier depois."""
    alcance = round(MAIS_ALTA * linhas.largura)
    limite = max(-1, de - alcance) if passo < 0 else min(len(linhas), de + alcance)
    acima = passo < 0
    bordas: list[int] = []
    y, seguidas = de, 0
    while y != limite:
        if linhas.mudanca[y] >= EMENDA:
            bordas.append(_depois_da_emenda(linhas, y, passo) + acima)
            return bordas[::-1]
        seguidas = seguidas + 1 if espacos[y] else 0
        if seguidas == LINHAS_DO_ESPACO:
            comeco = y - passo * (LINHAS_DO_ESPACO - 1)
            bordas.append(comeco + acima)
            while y != limite and espacos[y] and linhas.mudanca[y] < EMENDA:
                y += passo
            na_emenda = y != limite and linhas.mudanca[y] >= EMENDA
            if abs(y - comeco) > (MARGEM_ATE_A_EMENDA if na_emenda else MARGEM_DE_DENTRO) * linhas.largura:
                return bordas[::-1]
            seguidas = 0
            continue
        y += passo
    if limite in (-1, len(linhas)):
        bordas.append(limite + acima)
    return bordas[::-1]


def _depois_da_emenda(linhas: Linhas, y: int, passo: int) -> int:
    """A emenda pega duas linhas ou mais (a imagem comprimida a borra um pouco): a última delas."""
    for _ in range(LINHAS_DO_ESPACO):
        if not (0 <= y + passo < len(linhas) and linhas.mudanca[y + passo] >= EMENDA):
            break
        y += passo
    return y


def _ocupado(textos: list[TextoNaPagina], topo: int, fundo: int, juntar: float) -> int:
    """Quantas linhas da faixa têm texto do grupo (contando os vãos pequenos entre um e outro)."""
    total, fim = 0, None
    for texto in sorted(textos, key=lambda t: t.topo):
        de, ate = max(topo, texto.topo), min(fundo, texto.fundo)
        if fim is not None and de - fim <= juntar:
            de = fim
        total += max(0, ate - de)
        fim = ate if fim is None else max(fim, ate)
    return total


def _e_do_grupo(linhas: Linhas, textos: list[TextoNaPagina], topo: int, fundo: int) -> bool:
    """A faixa é um anúncio pronto, e não um quadro da história com o anúncio por cima?"""
    altura = fundo - topo
    dentro = [t for t in textos if topo <= (t.topo + t.fundo) / 2 < fundo]
    dele = [t for t in dentro if t.do_grupo]
    historia = [t for t in dentro if not t.do_grupo]
    if altura <= 0 or altura > MAIS_ALTA * linhas.largura or not dele:
        return False
    parte = _ocupado(dele, topo, fundo, JUNTOS * linhas.largura) / altura
    if max(t.anuncio for t in dele) < 2:
        return parte >= POR_CIMA and not historia
    if altura <= BAIXA * linhas.largura and parte >= DO_GRUPO_BAIXA:
        # "Obrigado!" no alto da faixa de agradecimento, ou um letreiro dela mal lido.
        return 5 * sum(t.letras for t in historia) <= sum(t.letras for t in dele)
    return parte >= DO_GRUPO and not historia


def _com_a_barra(linhas: Linhas, espacos: np.ndarray, borda: int, passo: int) -> int:
    """O anúncio às vezes acaba numa barra de uma cor só, depois de uma emenda. O desenho de um quadro varia muito mais."""
    acima = passo < 0
    y = borda - acima
    while 0 <= y < len(linhas) and not espacos[y]:
        longe = abs(y - borda)
        if longe > LINHAS_DO_ESPACO and linhas.mudanca[y] >= EMENDA:
            return _depois_da_emenda(linhas, y, passo) + acima
        if longe > BARRA * linhas.largura or (longe > LINHAS_DO_ESPACO and linhas.variacao[y] > QUASE_LISA):
            return borda
        y += passo
    return y + acima


def faixas(linhas: Linhas, textos: list[TextoNaPagina]) -> Iterator[Faixa]:
    """As faixas de anúncio coladas na página, de cima para baixo."""
    cor_da_pagina = _cor_do_fundo(linhas, textos)
    espacos = _espacos(linhas, cor_da_pagina)
    entre_quadros = _so_os_seguidos(espacos)
    folga = round(SOBREPOSTO * linhas.largura)
    ate, cor = 0, cor_da_pagina
    for anuncio in sorted((t for t in textos if t.anuncio), key=lambda t: t.topo):
        meio = min(len(linhas) - 1, (anuncio.topo + anuncio.fundo) // 2)
        if meio < ate:
            continue  # já está na faixa anterior
        acima = _bordas(linhas, espacos, min(meio, anuncio.topo + folga), -1)
        abaixo = _bordas(linhas, espacos, max(meio, min(len(linhas) - 1, anuncio.fundo - folga)), 1)
        achada = next(((a, b) for a in acima for b in abaixo if _e_do_grupo(linhas, textos, a, b)), None)
        if achada is None:
            continue
        topo, fundo = _com_a_barra(linhas, espacos, achada[0], -1), _com_a_barra(linhas, espacos, achada[1], 1)
        if ate and topo - ate <= SOBRA * linhas.largura and not any(ate <= t.topo < topo for t in textos if not t.do_grupo):
            topo = ate  # grudada na anterior: a mesma cor
        else:
            perto = [*range(topo - 1, max(-1, topo - 1 - folga), -1), *range(fundo, min(len(linhas), fundo + folga))]
            cor = next((linhas.cor[y] for y in perto if entre_quadros[y]), cor_da_pagina)
        ate = fundo
        yield Faixa(topo, fundo, tuple(int(c) for c in cor))


# ---------- O selo ----------

def _da_cor(linhas: np.ndarray, cor: np.ndarray) -> np.ndarray:
    """Que parte de cada linha é dessa cor."""
    return _parte(linhas, cor - LINHA_LISA, cor + LINHA_LISA)


def _fim_do_selo(linhas: np.ndarray, de: int, passo: int, alcance: int, cor: np.ndarray, reta: bool) -> int | None:
    """A última linha do selo, andando a partir da linha `de`, que está dentro dele. Depois dela vem o espaço entre os
    quadros, a linha em volta de um deles ou a ponta da página. None = vem um desenho, ou o selo não acaba ali perto.

    `reta`: a borda tem de ser uma emenda. O desenho do grupo pode ser redondo, e passar da barra: aí o selo só acaba onde
    começa o espaço. Com a imagem deitada, as linhas são as colunas dela."""
    ultima = de + passo * (alcance + GROSSURA_DO_TRACO + LINHAS_DO_ESPACO)
    quais = [y for y in range(de, ultima, passo) if 0 <= y < len(linhas)]
    if len(quais) < 3:
        return quais[-1] if quais else None
    trecho = np.ascontiguousarray(linhas[quais])
    espaco = _da_cor(trecho, cor)
    traco = _parte(trecho, np.zeros(3), np.full(3, TRACO)) >= 0.75  # a linha de um quadro pode ter falhas
    muda = np.pad(_mudanca(trecho), 1)

    def acaba_antes_de(i: int) -> bool:
        fino = traco[i] and not traco[i : i + GROSSURA_DO_TRACO + 1].all()  # um desenho escuro continua
        return espaco[i] >= SO_ESPACO or fino

    seguidas = 0
    for i in range(min(alcance, len(quais))):
        seguidas = seguidas + 1 if espaco[i] >= SO_ESPACO else 0
        if seguidas == LINHAS_DO_ESPACO:
            return None if reta else quais[i] - passo * LINHAS_DO_ESPACO
        if muda[i] >= EMENDA and not seguidas:
            fim = next((j for j in range(i + 1, i + 5) if j >= len(quais) or acaba_antes_de(j)), None)
            if reta or fim is not None:
                return None if fim is None else quais[fim - 1]
    return quais[-1] if len(quais) < alcance else None


def _perto(textos: list[TextoNaPagina], texto: TextoNaPagina) -> list[TextoNaPagina]:
    """Os textos do grupo que estão junto deste ("Leia em:" numa linha, o endereço na outra)."""
    juntos, folga = [texto], texto.fundo - texto.topo
    for t in sorted(textos, key=lambda t: abs(t.topo - texto.topo)):
        encosta = any(
            t.topo - j.fundo <= folga and j.topo - t.fundo <= folga and t.esquerda < j.direita and t.direita > j.esquerda
            for j in juntos
        )
        if t.do_grupo and t is not texto and encosta:
            juntos.append(t)
    return juntos


def _selo(pixels: np.ndarray, textos: list[TextoNaPagina], texto: TextoNaPagina, cor: np.ndarray) -> Selo | None:
    """O selo em que está o texto, se em volta dele só houver espaço dessa cor, linha de quadro ou ponta da página."""
    juntos = _perto(textos, texto)
    x0, x1 = max(0, min(t.esquerda for t in juntos)), min(pixels.shape[1], max(t.direita for t in juntos))
    y0, y1 = max(0, min(t.topo for t in juntos)), min(len(pixels), max(t.fundo for t in juntos))
    dentro = max(2, (y1 - y0) // 10)  # a caixa do texto pode passar um pouco do selo, e a linha de um quadro entrar nele
    if min(x1 - x0, y1 - y0) <= 4 * dentro:  # um texto em pé
        return None
    deitada = pixels.transpose(1, 0, 2)
    alto, largo = round((y1 - y0) / ALTURA_NO_SELO), round(min((x1 - x0) / LARGURA_NO_SELO, 0.9 * pixels.shape[1]))

    def pontas(linhas: np.ndarray, antes: int, depois: int, cabe: int, reta: bool = False) -> tuple[int, int] | None:
        """A primeira linha do selo e a de depois da última."""
        primeira = _fim_do_selo(linhas, antes + dentro, -1, cabe, cor, reta)
        ultima = _fim_do_selo(linhas, depois - 1 - dentro, 1, cabe, cor, reta)
        achou = primeira is not None and ultima is not None and ultima + 1 - primeira <= cabe
        return (primeira, ultima + 1) if achou else None

    de_pe = pontas(pixels[:, x0 + dentro : x1 - dentro], y0, y1, alto, reta=True)
    if de_pe is None:
        return None
    barra = pixels[[de_pe[0] + 2, de_pe[1] - 3], x0 + dentro : x1 - dentro]  # acima e abaixo das letras: o fundo dele
    lisa = np.abs(np.diff(barra.astype(np.int16), axis=1)).max(axis=2) <= LINHA_LISA / 2
    if lisa.mean() < 0.95 or _da_cor(np.ascontiguousarray(barra), cor).max() > 0.1:
        return None
    dos_lados = (x0, x1)
    for _ in range(3):  # com o desenho do grupo, o selo fica mais largo, e às vezes mais alto
        antes = (de_pe, dos_lados)
        dos_lados = pontas(deitada[:, de_pe[0] + dentro : de_pe[1] - dentro], *dos_lados, largo)
        de_pe = dos_lados and pontas(pixels[:, dos_lados[0] + dentro : dos_lados[1] - dentro], *de_pe, alto)
        if de_pe is None:
            return None
        if (de_pe, dos_lados) == antes:
            break
    (topo, fundo), (esquerda, direita) = de_pe, dos_lados

    for t in textos:
        entra = min(t.direita, direita) - max(t.esquerda, esquerda), min(t.fundo, fundo) - max(t.topo, topo)
        toca = min(entra) > dentro  # a caixa do texto do lado pode encostar
        cabe = t.esquerda >= esquerda and t.direita <= direita and t.topo >= topo and t.fundo <= fundo
        # O desenho do grupo pode ter sido lido como uma letra ou duas. Mais que isso é da história.
        if toca and not t.do_grupo and not (cabe and t.letras <= 2):
            return None

    colunas, linhas = np.s_[esquerda + dentro : direita - dentro], np.s_[topo + dentro : fundo - dentro]
    em_volta = [
        deitada[max(0, esquerda - LINHAS_DO_ESPACO) : esquerda, linhas],
        pixels[max(0, topo - LINHAS_DO_ESPACO) : topo, colunas],
        deitada[direita : direita + LINHAS_DO_ESPACO, linhas],
        pixels[fundo : fundo + LINHAS_DO_ESPACO, colunas],
    ]
    so_espaco = [len(lado) > 0 and _da_cor(np.ascontiguousarray(lado), cor).min() >= SO_ESPACO for lado in em_volta]
    na_ponta = sum(len(lado) == 0 for lado in em_volta)
    if not any(so_espaco) or sum(so_espaco) + na_ponta < 2:
        return None
    pontos = np.concatenate([lado.reshape(-1, 3) for lado, solto in zip(em_volta, so_espaco) if solto])
    cor = tuple(int(c) for c in np.median(pontos, axis=0))
    mais = [min(2, len(lado)) if solto else 0 for lado, solto in zip(em_volta, so_espaco)]  # a beirada do desenho
    return Selo(esquerda - mais[0], topo - mais[1], direita + mais[2], fundo + mais[3], cor)


def selos(pixels: np.ndarray, linhas: Linhas, textos: list[TextoNaPagina]) -> list[Selo]:
    """Os selos colados na página (`textos`: todos os que não estão numa faixa, com os que ficam no desenho). Qualquer texto
    do grupo pode estar num: o endereço sozinho, por exemplo."""
    cores = [np.array(cor) for cor in dict.fromkeys([tuple(_cor_do_fundo(linhas, textos)), (255,) * 3, (0,) * 3])]
    achados: list[Selo] = []
    for t in textos:
        if t.do_grupo and not any(selo.tem(t.esquerda, t.topo, t.direita, t.fundo) for selo in achados):
            achado = next(filter(None, (_selo(pixels, textos, t, cor) for cor in cores)), None)
            achados += [achado] if achado else []
    return achados

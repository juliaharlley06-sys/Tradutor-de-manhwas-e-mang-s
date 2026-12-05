"""Colocar a tradução nas páginas (o "letreiramento").

Para cada texto traduzido (e apagado na limpeza):
1. acha o espaço livre do balão na imagem limpa: a região da cor do fundo ligada à área do texto
   original. O retângulo do texto original cresce dentro dessa região, sem invadir outros textos;
2. escolhe o maior tamanho de letra que cabe (no máximo, perto do tamanho do texto original) e
   quebra as linhas de forma equilibrada, sem cortar palavras sempre que possível;
3. escreve centralizado: preto no fundo claro, branco no escuro. Sobre desenho (fundo que não é
   liso), a letra ganha um contorno para continuar legível.

A imagem limpa nunca é alterada: o resultado é salvo em outro arquivo.
"""

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PASTA_FONTES = Path(__file__).resolve().parents[1] / "assets" / "fontes"
FONTE = PASTA_FONTES / "ComicNeue-Bold.ttf"  # licença SIL OFL 1.1 (ComicNeue-OFL.txt)
# Para símbolos que a fonte principal não tem (♥ ★ ♪), usa uma fonte do sistema, se houver.
FONTES_RESERVA = [
    Path("C:/Windows/Fonts/seguisym.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/System/Library/Fonts/Apple Symbols.ttf"),
]

ESPACAMENTO = 1.1  # distância entre linhas, em relação ao tamanho da letra
MENOR_LETRA = 11  # px; menor que isso fica difícil de ler
TOLERANCIA_COR = 28  # diferença de cor aceita para considerar "mesmo fundo"
FUNDO_LISO = 0.85  # fração da área do texto com a cor do fundo para tratar como balão liso


@dataclass
class TextoParaColocar:
    """Um texto traduzido e a área onde estava o original (pixels da página)."""

    x: int
    y: int
    largura: int
    altura: int
    texto: str
    linhas: list[list[list[float]]] = field(default_factory=list)  # caixas das linhas do OCR
    vertical: bool = False  # o original era escrito na vertical (japonês, chinês)

    @classmethod
    def do_bloco(
        cls, x: int, y: int, largura: int, altura: int, texto: str, linhas_json: str, vertical: bool = False
    ) -> "TextoParaColocar":
        try:
            linhas = [l["caixa"] for l in json.loads(linhas_json or "[]") if l.get("caixa")]
        except (json.JSONDecodeError, TypeError, KeyError, AttributeError):
            linhas = []
        return cls(x, y, largura, altura, texto, linhas, vertical)


@dataclass
class Colocacao:
    """Onde e como um texto foi escrito."""

    caixa: tuple[int, int, int, int]  # espaço usado: x0, y0, x1, y1 (x1 e y1 exclusivos)
    tamanho: int
    linhas: list[str]
    coube: bool  # False = nem no menor tamanho coube direito (vale conferir)
    contorno: bool  # escrito sobre desenho, com contorno

    @property
    def area_do_texto(self) -> tuple[int, int, int, int]:
        """Onde as letras ficaram de fato, com um respiro (para os textos não se encostarem)."""
        return _area_das_letras(self.caixa, self.tamanho, self.linhas, max(2, round(self.tamanho * 0.2)))


def _area_das_letras(
    caixa: tuple[int, int, int, int], tamanho: int, linhas: list[str], folga: int = 0
) -> tuple[int, int, int, int]:
    """Retângulo das letras centralizadas na caixa (x1 e y1 exclusivos), alargado por `folga`."""
    largura = max(largura_do_texto(l, tamanho) for l in linhas)
    altura = _altura_das_linhas(len(linhas), tamanho)
    cx, cy = (caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2
    return (
        int(cx - largura / 2) - folga,
        int(cy - altura / 2) - folga,
        int(cx + largura / 2) + folga + 1,
        int(cy + altura / 2) + folga + 1,
    )


@dataclass
class ResultadoInsercao:
    imagem: Image.Image
    colocacoes: list[Colocacao]

    @property
    def apertados(self) -> int:
        return sum(1 for c in self.colocacoes if not c.coube)


# ---------- Fontes ----------

@lru_cache(maxsize=1)
def _caminho_reserva() -> Path | None:
    return next((p for p in FONTES_RESERVA if p.is_file()), None)


@lru_cache(maxsize=256)
def _fontes(tamanho: int) -> tuple[ImageFont.FreeTypeFont, ImageFont.FreeTypeFont | None]:
    principal = ImageFont.truetype(str(FONTE), tamanho)
    reserva = _caminho_reserva()
    return principal, ImageFont.truetype(str(reserva), tamanho) if reserva else None


def _desenho_do_glifo(fonte: ImageFont.FreeTypeFont, caractere: str) -> tuple:
    mascara = fonte.getmask(caractere)
    return mascara.size, bytes(mascara)


@lru_cache(maxsize=4096)
def _qual_fonte(caractere: str) -> int | None:
    """0 = a principal tem o caractere; 1 = só a reserva; None = nenhuma (é omitido)."""
    if caractere.isspace():
        return 0
    for indice, fonte in enumerate(_fontes(40)):
        if fonte is not None and _desenho_do_glifo(fonte, caractere) != _desenho_do_glifo(fonte, "\ue000"):
            return indice
    return None


def _trechos(linha: str) -> list[tuple[str, int]]:
    """Divide a linha em pedaços seguidos que usam a mesma fonte."""
    trechos: list[tuple[str, int]] = []
    for caractere in linha:
        qual = _qual_fonte(caractere)
        if qual is None:
            continue
        if trechos and trechos[-1][1] == qual:
            trechos[-1] = (trechos[-1][0] + caractere, qual)
        else:
            trechos.append((caractere, qual))
    return trechos


def largura_do_texto(linha: str, tamanho: int) -> float:
    fontes = _fontes(tamanho)
    return sum(fontes[qual].getlength(pedaco) for pedaco, qual in _trechos(linha))


def _altura_das_linhas(quantidade: int, tamanho: int) -> int:
    subida, descida = _fontes(tamanho)[0].getmetrics()
    return round(tamanho * ESPACAMENTO) * (quantidade - 1) + subida + descida


# ---------- Quebra de linhas e tamanho ----------

def quebrar_linhas(texto: str, tamanho: int, largura_max: float) -> tuple[list[str], bool]:
    """Quebra o texto em linhas de até `largura_max` px. Devolve (linhas, cortou_palavra).

    Respeita as quebras de linha que a usuária digitou. Uma palavra que não cabe sozinha na
    largura é cortada com hífen (e `cortou_palavra` fica True).
    """
    linhas: list[str] = []
    cortou = False
    for paragrafo in texto.split("\n"):
        atual = ""
        for palavra in paragrafo.split():
            tentativa = f"{atual} {palavra}" if atual else palavra
            if largura_do_texto(tentativa, tamanho) <= largura_max:
                atual = tentativa
                continue
            if atual:
                linhas.append(atual)
            while len(palavra) > 1 and largura_do_texto(palavra, tamanho) > largura_max:
                cortou = True
                corte = 1
                while corte + 1 < len(palavra) and largura_do_texto(palavra[: corte + 1] + "-", tamanho) <= largura_max:
                    corte += 1
                linhas.append(palavra[:corte] + "-")
                palavra = palavra[corte:]
            atual = palavra
        if atual:
            linhas.append(atual)
    return linhas, cortou


def _equilibrar(texto: str, tamanho: int, largura: int, quantidade: int) -> list[str]:
    """Com a mesma quantidade de linhas, usa a menor largura possível: linhas de tamanhos
    parecidos ficam mais bonitas no balão do que uma linha longa e outra com uma palavra só."""
    menor, maior = 1, largura
    while menor < maior:
        meio = (menor + maior) // 2
        linhas, cortou = quebrar_linhas(texto, tamanho, meio)
        if len(linhas) <= quantidade and not cortou:
            maior = meio
        else:
            menor = meio + 1
    return quebrar_linhas(texto, tamanho, maior)[0]


def encaixar(texto: str, largura: int, altura: int, maior_letra: int) -> tuple[int, list[str], bool]:
    """Maior tamanho de letra (até `maior_letra`) em que o texto cabe na caixa.

    Devolve (tamanho, linhas, coube). Se nem no menor tamanho couber, usa o menor e coube=False.
    """
    maior_letra = max(maior_letra, MENOR_LETRA)

    def cabe(tamanho: int) -> bool:
        linhas, cortou = quebrar_linhas(texto, tamanho, largura)
        return not cortou and _altura_das_linhas(len(linhas), tamanho) <= altura

    menor, maior, escolhido = MENOR_LETRA, maior_letra, None
    while menor <= maior:
        meio = (menor + maior) // 2
        if cabe(meio):
            escolhido, menor = meio, meio + 1
        else:
            maior = meio - 1
    if escolhido is None:
        return MENOR_LETRA, quebrar_linhas(texto, MENOR_LETRA, largura)[0], False
    quantidade = len(quebrar_linhas(texto, escolhido, largura)[0])
    return escolhido, _equilibrar(texto, escolhido, largura, quantidade), True


def tamanho_do_original(texto: TextoParaColocar) -> float:
    """Espessura típica das linhas do texto original (altura das linhas; largura, se vertical)."""
    if not texto.linhas:
        return min(texto.largura, texto.altura) / 2
    espessuras = []
    for caixa in texto.linhas:
        xs = [p[0] for p in caixa]
        ys = [p[1] for p in caixa]
        espessuras.append(min(max(xs) - min(xs), max(ys) - min(ys)))
    return float(np.median(espessuras))


# ---------- Espaço do balão ----------

class _Livre:
    """Mapa do que está livre na janela, com soma acumulada para medir retângulos rápido."""

    def __init__(self, livre: np.ndarray) -> None:
        self.altura, self.largura = livre.shape
        self._soma = cv2.integral(livre.astype(np.uint8))

    def fracao(self, x0: int, y0: int, x1: int, y1: int) -> float:
        if x0 < 0 or y0 < 0 or x1 > self.largura or y1 > self.altura or x1 <= x0 or y1 <= y0:
            return 0.0
        s = self._soma
        total = s[y1, x1] - s[y0, x1] - s[y1, x0] + s[y0, x0]
        return float(total) / ((x1 - x0) * (y1 - y0))


def _crescer(livre: _Livre, caixa: tuple[int, int, int, int], passo: int) -> tuple[int, int, int, int]:
    """Aumenta a caixa para os lados enquanto a faixa nova estiver livre."""
    x0, y0, x1, y1 = caixa
    mudou = True
    while mudou:
        mudou = False
        for nova, faixa in (
            ((x0 - passo, y0, x1, y1), (x0 - passo, y0, x0, y1)),
            ((x0, y0, x1 + passo, y1), (x1, y0, x1 + passo, y1)),
            ((x0, y0 - passo, x1, y1), (x0, y0 - passo, x1, y0)),
            ((x0, y0, x1, y1 + passo), (x0, y1, x1, y1 + passo)),
        ):
            if livre.fracao(*faixa) >= 0.97:
                x0, y0, x1, y1 = nova
                mudou = True
    return x0, y0, x1, y1


def _com_proporcao(livre: _Livre, centro: tuple[float, float], proporcao: float, passo: int) -> tuple[int, int, int, int] | None:
    """Maior retângulo livre centrado em `centro` com largura/altura = `proporcao`."""
    cx, cy = centro
    melhor = None
    meia_altura = passo
    while True:
        meia_largura = meia_altura * proporcao
        caixa = (round(cx - meia_largura), round(cy - meia_altura), round(cx + meia_largura), round(cy + meia_altura))
        if livre.fracao(*caixa) < 0.97:
            return melhor
        melhor = caixa
        meia_altura += passo


@dataclass
class Espaco:
    """Onde dá para escrever um texto."""

    candidatas: list[tuple[int, int, int, int]]  # caixas x0,y0,x1,y1 na página (mais larga, mais alta…)
    liso: bool  # balão (ou fundo) liso; False = sobre desenho
    cor: np.ndarray  # cor do fundo, RGB
    livre: _Livre | None = None  # o que está livre em volta (só nos balões lisos)
    origem: tuple[int, int] = (0, 0)  # canto da janela de `livre` na página

    def fracao_livre(self, caixa: tuple[int, int, int, int]) -> float:
        if self.livre is None:
            return 1.0
        ox, oy = self.origem
        return self.livre.fracao(caixa[0] - ox, caixa[1] - oy, caixa[2] - ox, caixa[3] - oy)


def espaco_do_balao(
    fundo: np.ndarray, texto: TextoParaColocar, ocupados: list[tuple[int, int, int, int]]
) -> Espaco:
    """Onde dá para escrever o texto. Num balão há várias caixas candidatas: quem escolhe é
    `colocar_na_pagina`, conforme o texto. `ocupados` são áreas que não podem ser invadidas.
    """
    altura_pag, largura_pag = fundo.shape[:2]
    bx0, by0 = max(0, texto.x), max(0, texto.y)
    bx1, by1 = min(largura_pag, texto.x + texto.largura), min(altura_pag, texto.y + texto.altura)
    # Janela bem maior que o texto: para saber se o fundo é um balão fechado ou continua.
    folga = int(max(texto.largura, texto.altura) * 2.5) + 40
    jx0, jy0 = max(0, bx0 - folga), max(0, by0 - folga)
    jx1, jy1 = min(largura_pag, bx1 + folga), min(altura_pag, by1 + folga)
    janela = fundo[jy0:jy1, jx0:jx1].astype(np.int16)
    caixa = (bx0 - jx0, by0 - jy0, bx1 - jx0, by1 - jy0)  # caixa do original, na janela
    area = janela[caixa[1] : caixa[3], caixa[0] : caixa[2]].reshape(-1, 3)
    cor = np.median(area, axis=0)

    parecido = np.all(np.abs(janela - cor) <= TOLERANCIA_COR, axis=2)
    dentro = parecido[caixa[1] : caixa[3], caixa[0] : caixa[2]]
    if dentro.mean() < FUNDO_LISO:
        # Texto sobre desenho: fica na área do original, um pouco maior.
        margem_x, margem_y = round(texto.largura * 0.08), round(texto.altura * 0.08)
        final = (
            max(0, bx0 - margem_x),
            max(0, by0 - margem_y),
            min(largura_pag, bx1 + margem_x),
            min(altura_pag, by1 + margem_y),
        )
        return Espaco([final], False, cor)

    _quantos, rotulos = cv2.connectedComponents(parecido.astype(np.uint8), connectivity=4)
    rotulos_dentro = rotulos[caixa[1] : caixa[3], caixa[0] : caixa[2]][dentro]
    rotulo = np.bincount(rotulos_dentro).argmax()
    regiao = (rotulos == rotulo).astype(np.uint8)

    aberta = regiao[0].any() or regiao[-1].any() or regiao[:, 0].any() or regiao[:, -1].any()
    if aberta:
        # Fundo que continua (ex.: texto solto no branco entre os quadros): cresce pouco.
        limite = np.zeros_like(regiao)
        mx, my = round(texto.largura * 0.2), round(texto.altura * 0.2)
        limite[max(0, caixa[1] - my) : caixa[3] + my, max(0, caixa[0] - mx) : caixa[2] + mx] = 1
        regiao &= limite
    for ox0, oy0, ox1, oy1 in ocupados:
        regiao[max(0, oy0 - jy0) : max(0, oy1 - jy0), max(0, ox0 - jx0) : max(0, ox1 - jx0)] = 0

    livre = _Livre(regiao)
    passo = max(1, round(min(texto.largura, texto.altura) * 0.04))
    candidatas = [_crescer(livre, caixa, passo)]
    centro = ((caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2)
    for proporcao in (0.6, 1.0, 1.6, 2.5, 4.0):
        if (candidata := _com_proporcao(livre, centro, proporcao, passo)) is not None:
            candidatas.append(candidata)

    finais = []
    for indice, (gx0, gy0, gx1, gy1) in enumerate(candidatas):
        # Um respiro da borda do balão (na primeira, sem ficar menor que a área do original).
        margem = max(2, round(min(gx1 - gx0, gy1 - gy0) * 0.07))
        if indice == 0:
            gx0, gy0 = min(caixa[0], gx0 + margem), min(caixa[1], gy0 + margem)
            gx1, gy1 = max(caixa[2], gx1 - margem), max(caixa[3], gy1 - margem)
        else:
            gx0, gy0, gx1, gy1 = gx0 + margem, gy0 + margem, gx1 - margem, gy1 - margem
        if gx1 - gx0 >= 8 and gy1 - gy0 >= 8:
            finais.append((gx0 + jx0, gy0 + jy0, gx1 + jx0, gy1 + jy0))
    return Espaco(finais, True, cor, livre, (jx0, jy0))


# ---------- Página ----------

def _luminancia(cor: np.ndarray) -> float:
    return float(0.299 * cor[0] + 0.587 * cor[1] + 0.114 * cor[2])


def _melhor_arranjo(
    texto: TextoParaColocar, espaco: Espaco, maior: int
) -> tuple[tuple[int, int, int, int], int, list[str], bool]:
    """Escolhe entre as caixas candidatas pesando duas coisas: letra grande e o texto com um formato
    parecido com o do original (quem fez o balão já pensou no espaço). Uma letra um pouco menor
    com o formato certo fica melhor do que uma coluna estreita de letras grandes."""
    # Texto vertical (japonês/chinês) não serve de modelo: em português fica na horizontal.
    formato_original = 0.0 if texto.vertical else np.log(max(texto.largura, 1) / max(texto.altura, 1))
    arranjos = []
    for caixa in espaco.candidatas:
        tamanho, linhas, coube = encaixar(texto.texto.strip(), caixa[2] - caixa[0], caixa[3] - caixa[1], maior)
        largura = max(largura_do_texto(l, tamanho) for l in linhas)
        formato = np.log(max(largura, 1) / _altura_das_linhas(len(linhas), tamanho))
        # Melhor ainda se as letras ficam no espaço livre de verdade (sem encostar em linhas do balão).
        dentro = espaco.fracao_livre(_area_das_letras(caixa, tamanho, linhas)) >= 0.998
        arranjos.append((caixa, tamanho, linhas, coube, dentro, abs(formato - formato_original)))
    que_cabem = [a for a in arranjos if a[3] and a[4]] or [a for a in arranjos if a[3]]
    if not que_cabem:  # nada coube direito: fica a caixa maior
        caixa, tamanho, linhas, coube, *_ = max(arranjos, key=lambda a: (a[0][2] - a[0][0]) * (a[0][3] - a[0][1]))
        return caixa, tamanho, linhas, coube
    caixa, tamanho, linhas, coube, *_ = max(que_cabem, key=lambda a: a[1] * np.exp(-0.5 * a[5]))
    return caixa, tamanho, linhas, coube


def _escrever(desenho: ImageDraw.ImageDraw, colocacao: Colocacao, cor: tuple, contorno: tuple | None) -> None:
    tamanho = colocacao.tamanho
    fontes = _fontes(tamanho)
    subida, _descida = fontes[0].getmetrics()
    espessura = max(2, round(tamanho * 0.12)) if contorno else 0
    x0, y0, x1, y1 = colocacao.caixa
    topo = (y0 + y1) / 2 - _altura_das_linhas(len(colocacao.linhas), tamanho) / 2
    for numero, linha in enumerate(colocacao.linhas):
        linha_base = topo + subida + numero * round(tamanho * ESPACAMENTO)
        x = (x0 + x1) / 2 - largura_do_texto(linha, tamanho) / 2
        for pedaco, qual in _trechos(linha):
            fonte = fontes[qual]
            desenho.text(
                (x, linha_base), pedaco, font=fonte, fill=cor, anchor="ls",
                stroke_width=espessura, stroke_fill=contorno,
            )
            x += fonte.getlength(pedaco)


def colocar_na_pagina(
    caminho: Path, textos: list[TextoParaColocar], outras_areas: list[tuple[int, int, int, int]] = ()
) -> ResultadoInsercao:
    """Escreve os textos na imagem (já limpa) e devolve a imagem nova.

    `outras_areas` (x0,y0,x1,y1) são textos que continuam no desenho: não são invadidos.
    """
    with Image.open(caminho) as aberta:
        imagem = aberta.convert("RGB")
    fundo = np.asarray(imagem)
    altura_pag, largura_pag = fundo.shape[:2]
    desenho = ImageDraw.Draw(imagem)
    caixas_originais = [(t.x, t.y, t.x + t.largura, t.y + t.altura) for t in textos]
    colocadas: list[tuple[int, int, int, int]] = []
    colocacoes: list[Colocacao] = []

    for indice, texto in enumerate(textos):
        texto_limpo = texto.texto.strip()
        if not texto_limpo or texto.largura < 2 or texto.altura < 2:
            continue
        ocupados = [c for i, c in enumerate(caixas_originais) if i != indice] + list(outras_areas) + colocadas
        espaco = espaco_do_balao(fundo, texto, ocupados)
        maior = int(min(tamanho_do_original(texto) * 1.15, largura_pag * 0.08))
        caixa, tamanho, linhas, coube = _melhor_arranjo(texto, espaco, maior)
        if espaco.liso:
            claro = _luminancia(espaco.cor) >= 128
            cor, contorno = ((0, 0, 0) if claro else (255, 255, 255)), None
        else:
            area = fundo[caixa[1] : caixa[3], caixa[0] : caixa[2]].reshape(-1, 3)
            claro = _luminancia(area.mean(axis=0)) >= 128
            cor, contorno = ((0, 0, 0), (255, 255, 255)) if claro else ((255, 255, 255), (0, 0, 0))
        colocacao = Colocacao(caixa, tamanho, linhas, coube, contorno is not None)
        _escrever(desenho, colocacao, cor, contorno)
        colocacoes.append(colocacao)
        colocadas.append(colocacao.area_do_texto)

    return ResultadoInsercao(imagem, colocacoes)

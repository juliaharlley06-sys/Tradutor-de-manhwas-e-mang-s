"""Colocar a tradução nas páginas (o "letreiramento").

Para cada texto traduzido (e apagado na limpeza):
1. acha o espaço livre do balão na imagem limpa: a região da cor do fundo ligada à área do texto
   original. O retângulo do texto original cresce dentro dessa região, sem invadir outros textos;
2. escolhe o maior tamanho de letra que cabe (no máximo, perto do tamanho do texto original) e
   quebra as linhas de forma equilibrada, sem cortar palavras sempre que possível;
3. escreve centralizado, no estilo do original (`pipeline/estilo.py`): a mesma cor (ou degradê),
   o contorno, o itálico e a letra grossa. O app confere sozinho: se a cor ficaria difícil de ler
   ou se a letra grossa não cabe, usa o estilo seguro (preto no fundo claro, branco no escuro;
   sobre desenho, com contorno da cor oposta);
4. se o original é inclinado (um som na diagonal, um grito torto), a tradução sai com a mesma inclinação.

Se a tradução é igual ao original (um nome, "AHH!", "?!"), volta a letra do próprio artista.
A imagem limpa nunca é alterada: o resultado é salvo em outro arquivo.
"""

import json
import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.pipeline import estilo
from app.pipeline.limpeza import FOLGA_MARCA_DAGUA, AreaDeTexto, espessura_das_linhas, mascara_da_area
from app.pipeline.ocr import Linha

PASTA_FONTES = Path(__file__).resolve().parents[1] / "assets" / "fontes"
# Uma fonte para cada estilo do original (todas com licença SIL OFL 1.1, que fica ao lado).
FONTES = {
    "normal": PASTA_FONTES / "ComicNeue-Bold.ttf",
    "italico": PASTA_FONTES / "ComicNeue-BoldItalic.ttf",
    "grossa": PASTA_FONTES / "Bangers-Regular.ttf",  # gritos e efeitos
}
FONTE = FONTES["normal"]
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
MENOR_SOBRA = 0.3  # da área de um texto, quanto tem de sobrar depois de tirar o que é dos vizinhos
MENOR_INCLINACAO = 6.0  # graus; com menos, não dá para saber se o original é torto ou se a caixa da leitura é que está
MENOR_INCLINACAO_CURTA = 10.0  # numa palavra curta a caixa balança mais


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
    igual: bool = False  # a tradução é igual ao original (ver `mesmo_texto`)
    inclinacao: float = 0.0  # do original, em graus (positiva: desce para a direita); 0 = reto
    girado: bool = False  # está num `_Quadro`

    @classmethod
    def do_bloco(
        cls, x: int, y: int, largura: int, altura: int, texto: str, linhas_json: str, vertical: bool = False,
        igual: bool = False,
    ) -> "TextoParaColocar":
        try:
            linhas = [Linha(l.get("texto") or "", 1.0, l["caixa"]) for l in json.loads(linhas_json or "[]") if l.get("caixa")]
        except (json.JSONDecodeError, TypeError, KeyError, AttributeError):
            linhas = []
        return cls(x, y, largura, altura, texto, [l.caixa for l in linhas], vertical, igual, inclinacao_das_linhas(linhas))

    @property
    def area(self) -> tuple[int, int, int, int]:
        return self.x, self.y, self.x + self.largura, self.y + self.altura


def inclinacao_das_linhas(linhas: list[Linha]) -> float:
    """A do meio, entre as linhas compridas (ou, se não há nenhuma, entre as palavras curtas)."""
    palavras = [(l.direcao, math.dist(*l.caixa[:2]), math.dist(*l.caixa[1:3])) for l in linhas if sum(map(str.isalpha, l.texto)) >= 3]
    compridas = sorted(direcao for direcao, *lados in palavras if max(lados) >= 2 * min(lados))
    medidas = compridas or sorted(direcao for direcao, *_ in palavras)
    inclinacao = medidas[len(medidas) // 2] if medidas else 0.0
    return inclinacao if abs(inclinacao) >= (MENOR_INCLINACAO if compridas else MENOR_INCLINACAO_CURTA) else 0.0


@dataclass
class Colocacao:
    """Onde e como um texto foi escrito. Num texto inclinado, as medidas são do quadro girado (ver `_Quadro`)."""

    caixa: tuple[int, int, int, int]  # espaço usado: x0, y0, x1, y1 (x1 e y1 exclusivos)
    tamanho: int
    linhas: list[str]
    coube: bool  # False = nem no menor tamanho coube direito (vale conferir)
    contorno: bool  # escrito com contorno (sobre desenho ou porque o original tinha)
    fonte: str = "normal"  # chave de FONTES
    estilo_do_original: bool = False  # cor/contorno/itálico vieram do original
    inclinacao: float = 0.0  # em graus

    @property
    def area_do_texto(self) -> tuple[int, int, int, int]:
        """Onde as letras ficaram de fato, com um respiro (para os textos não se encostarem)."""
        return _area_das_letras(self.caixa, self.tamanho, self.linhas, max(2, round(self.tamanho * 0.2)), self.fonte)


def _area_das_letras(
    caixa: tuple[int, int, int, int], tamanho: int, linhas: list[str], folga: int = 0, fonte: str = "normal"
) -> tuple[int, int, int, int]:
    """Retângulo das letras centralizadas na caixa (x1 e y1 exclusivos), alargado por `folga`."""
    largura = max(largura_do_texto(l, tamanho, fonte) for l in linhas)
    altura = _altura_das_linhas(len(linhas), tamanho, fonte)
    cx, cy = (caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2
    return (
        int(cx - largura / 2) - folga,
        int(cy - altura / 2) - folga,
        int(cx + largura / 2) + folga + 1,
        int(cy + altura / 2) + folga + 1,
    )


def _linhas_escritas(
    caixa: tuple[int, int, int, int], tamanho: int, linhas: list[str], fonte: str = "normal"
) -> list[tuple[int, int, int, int]]:
    """O retângulo da tinta de cada linha (ver `_escrever`)."""
    principal = _fontes(tamanho, fonte)[0]
    meio = (caixa[0] + caixa[2]) / 2
    base = (caixa[1] + caixa[3]) / 2 - _altura_das_linhas(len(linhas), tamanho, fonte) / 2 + principal.getmetrics()[0]
    retangulos = []
    for numero, linha in enumerate(linhas):
        metade = largura_do_texto(linha, tamanho, fonte) / 2
        _, alto, _, baixo = principal.getbbox(linha, anchor="ls")
        y = base + numero * round(tamanho * ESPACAMENTO)
        retangulos.append((math.floor(meio - metade), math.floor(y + alto), math.ceil(meio + metade), math.ceil(y + baixo)))
    return retangulos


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


@lru_cache(maxsize=512)
def _fontes(tamanho: int, fonte: str = "normal") -> tuple[ImageFont.FreeTypeFont, ImageFont.FreeTypeFont | None]:
    principal = ImageFont.truetype(str(FONTES[fonte]), tamanho)
    reserva = _caminho_reserva()
    return principal, ImageFont.truetype(str(reserva), tamanho) if reserva else None


def _desenho_do_glifo(fonte: ImageFont.FreeTypeFont, caractere: str) -> tuple:
    mascara = fonte.getmask(caractere)
    return mascara.size, bytes(mascara)


# Um "não caractere" do Unicode: nenhuma fonte o tem, então sai o desenho de "letra que falta" (o
# quadradinho). Não pode ser de uso privado (U+E000): a Segoe UI Symbol tem desenhos ali, e aí toda
# letra que faltava (o japonês da capa) parecia existir e saía como quadradinho.
_CARACTERE_QUE_FALTA = "\U0010ffff"


@lru_cache(maxsize=8192)
def _qual_fonte(caractere: str, fonte: str = "normal") -> int | None:
    """0 = a principal tem o caractere; 1 = só a reserva; None = nenhuma (é omitido)."""
    if caractere.isspace():
        return 0
    for indice, opcao in enumerate(_fontes(40, fonte)):
        if opcao is not None and _desenho_do_glifo(opcao, caractere) != _desenho_do_glifo(
            opcao, _CARACTERE_QUE_FALTA
        ):
            return indice
    return None


def _trechos(linha: str, fonte: str = "normal") -> list[tuple[str, int]]:
    """Divide a linha em pedaços seguidos que usam a mesma fonte."""
    trechos: list[tuple[str, int]] = []
    for caractere in linha:
        qual = _qual_fonte(caractere, fonte)
        if qual is None:
            continue
        if trechos and trechos[-1][1] == qual:
            trechos[-1] = (trechos[-1][0] + caractere, qual)
        else:
            trechos.append((caractere, qual))
    return trechos


@lru_cache(maxsize=65536)  # as mesmas palavras são medidas de novo em cada caixa candidata
def largura_do_texto(linha: str, tamanho: int, fonte: str = "normal") -> float:
    fontes = _fontes(tamanho, fonte)
    return sum(fontes[qual].getlength(pedaco) for pedaco, qual in _trechos(linha, fonte))


def _altura_das_linhas(quantidade: int, tamanho: int, fonte: str = "normal") -> int:
    subida, descida = _fontes(tamanho, fonte)[0].getmetrics()
    return round(tamanho * ESPACAMENTO) * (quantidade - 1) + subida + descida


# ---------- Quebra de linhas e tamanho ----------

# Onde uma palavra larga demais foi cortada, do melhor para o pior: em lugar nenhum, num hífen que ela já tem
# ("MEBUKI-SAN"), entre sílabas ("PROVAVEL-MENTE"), em qualquer letra (só quando nem a menor letra cabe).
INTEIRA, NO_HIFEN, NA_SILABA, EM_QUALQUER_LETRA = range(4)
# Cortar só vale se a letra crescer pelo menos isso; entre sílabas, só se ela ia ficar menor que `LETRA_BOA_DE_LER`.
GANHO_DO_CORTE = {NO_HIFEN: 1.15, NA_SILABA: 1.35}
LETRA_BOA_DE_LER = 18
GANHO_DA_PROPRIA = 1.15  # quanto a letra tem de crescer para o texto ficar na área do original, e não na caixa livre
MAIOR_QUE_AS_VIZINHAS = 1.25  # até quanto a letra de uma fala passa da letra típica das parecidas na página
_VOGAIS = "aeiouáéíóúâêôãõàü"
_CONSOANTES_JUNTAS = {"ch", "lh", "nh", *(c + "r" for c in "bcdfgptv"), *(c + "l" for c in "bcfgpt")}


def _entre_silabas(palavra: str) -> list[int]:
    """Onde a palavra pode ser dividida em português, com 2+ letras de cada lado: "pro-va-vel-men-te"."""
    minuscula = palavra.lower()
    vogais = [i for i, letra in enumerate(minuscula) if letra in _VOGAIS]
    cortes = []
    for antes, depois in zip(vogais, vogais[1:], strict=False):
        consoantes = minuscula[antes + 1 : depois]
        if not consoantes.isalpha():  # vogais seguidas, ou pontuação no meio
            continue
        corte = depois - (2 if consoantes[-2:] in _CONSOANTES_JUNTAS else 1)
        if min(sum(map(str.isalpha, lado)) for lado in (palavra[:corte], palavra[corte:])) >= 2:
            cortes.append(corte)
    return cortes


def _cortar(palavra: str, cabe: Callable[[str], bool]) -> tuple[str, str, int]:
    """Divide a palavra que não cabe na linha: (começo, com o hífen; resto; onde cortou)."""
    hifens = [m.end() for m in re.finditer(r"(?<=\w\w\w)-(?=\w\w)", palavra)]
    for corte in reversed(hifens):
        if cabe(palavra[:corte]):
            return palavra[:corte], palavra[corte:], NO_HIFEN
    for corte in reversed(_entre_silabas(palavra)):
        if cabe(palavra[:corte] + "-"):
            return palavra[:corte] + "-", palavra[corte:], NA_SILABA
    corte = 1
    while corte + 1 < len(palavra) and cabe(palavra[: corte + 1] + "-"):
        corte += 1
    return palavra[:corte] + "-", palavra[corte:], EM_QUALQUER_LETRA


def quebrar_linhas(texto: str, tamanho: int, largura_max: float, fonte: str = "normal") -> tuple[list[str], int]:
    """Quebra o texto em linhas de até `largura_max` px. Devolve (linhas, onde cortou palavra; 0 = nenhuma).

    Respeita as quebras de linha que a usuária digitou. Só é cortada a palavra que não cabe sozinha na largura.
    """
    linhas: list[str] = []
    cortou = INTEIRA
    for paragrafo in texto.split("\n"):
        atual = ""
        for palavra in paragrafo.split():
            tentativa = f"{atual} {palavra}" if atual else palavra
            if largura_do_texto(tentativa, tamanho, fonte) <= largura_max:
                atual = tentativa
                continue
            if atual:
                linhas.append(atual)
            em_silabas = 0
            while len(palavra) > 1 and largura_do_texto(palavra, tamanho, fonte) > largura_max:
                comeco, palavra, onde = _cortar(palavra, lambda p: largura_do_texto(p, tamanho, fonte) <= largura_max)
                linhas.append(comeco)
                em_silabas += onde == NA_SILABA
                cortou = max(cortou, onde if em_silabas < 2 else EM_QUALQUER_LETRA)  # em três pedaços não dá para ler
            atual = palavra
        if atual:
            linhas.append(atual)
    return linhas, cortou


def _equilibrar(texto: str, tamanho: int, largura: int, quantidade: int, fonte: str = "normal") -> list[str]:
    """Com a mesma quantidade de linhas, usa a menor largura possível: linhas de tamanhos
    parecidos ficam mais bonitas no balão do que uma linha longa e outra com uma palavra só."""
    menor, maior = 1, largura
    while menor < maior:
        meio = (menor + maior) // 2
        linhas, cortou = quebrar_linhas(texto, tamanho, meio, fonte)
        if len(linhas) <= quantidade and not cortou:
            maior = meio
        else:
            menor = meio + 1
    return quebrar_linhas(texto, tamanho, maior, fonte)[0]


def encaixar(
    texto: str, largura: int, altura: int, maior_letra: int, fonte: str = "normal"
) -> tuple[int, list[str], bool]:
    """Maior tamanho de letra (até `maior_letra`) em que o texto cabe na caixa.

    Uma palavra comprida num balão estreito deixaria a letra minúscula: aí ela é dividida, se a letra crescer
    bastante com isso. Devolve (tamanho, linhas, coube). Se nem no menor tamanho couber, usa o menor e coube=False.
    """
    maior_letra = max(maior_letra, MENOR_LETRA)

    def maior_que_cabe(corte: int) -> int:
        menor, maior, escolhido = MENOR_LETRA, maior_letra, 0
        while menor <= maior:
            meio = (menor + maior) // 2
            linhas, cortou = quebrar_linhas(texto, meio, largura, fonte)
            if cortou <= corte and _altura_das_linhas(len(linhas), meio, fonte) <= altura:
                escolhido, menor = meio, meio + 1
            else:
                maior = meio - 1
        return escolhido

    escolhido, corte = maior_que_cabe(INTEIRA), INTEIRA
    for onde, ganho in GANHO_DO_CORTE.items():
        if escolhido * ganho <= maior_letra and ("-" in texto if onde == NO_HIFEN else escolhido < LETRA_BOA_DE_LER):
            tentativa = maior_que_cabe(onde)
            if tentativa and tentativa >= escolhido * ganho:
                escolhido, corte = tentativa, onde
    if not escolhido:
        return MENOR_LETRA, quebrar_linhas(texto, MENOR_LETRA, largura, fonte)[0], False
    linhas = quebrar_linhas(texto, escolhido, largura, fonte)[0]
    return escolhido, linhas if corte else _equilibrar(texto, escolhido, largura, len(linhas), fonte), True


def tamanho_do_original(texto: TextoParaColocar) -> float:
    """Espessura típica das linhas do texto original (altura das linhas; largura, se vertical)."""
    if not texto.linhas:
        return min(texto.largura, texto.altura) / 2
    return espessura_das_linhas(texto.linhas)


# ---------- Espaço do balão ----------

class _Livre:
    """Mapa do que está livre na janela, com soma acumulada para medir retângulos rápido."""

    def __init__(self, livre: np.ndarray) -> None:
        self.altura, self.largura = livre.shape
        self._soma = cv2.integral(livre.astype(np.uint8))

    def fracao(self, x0: int, y0: int, x1: int, y1: int) -> float:
        if x0 < 0 or y0 < 0 or x1 > self.largura or y1 > self.altura or x1 <= x0 or y1 <= y0:
            return 0.0
        return 1 - self.ocupados(x0, y0, x1, y1) / ((x1 - x0) * (y1 - y0))

    def ocupados(self, x0: int, y0: int, x1: int, y1: int) -> int:
        """Quantos pontos do retângulo não estão livres (fora da janela, nenhum está)."""
        s = self._soma
        dx0, dx1 = (min(max(x, 0), self.largura) for x in (x0, x1))
        dy0, dy1 = (min(max(y, 0), self.altura) for y in (y0, y1))
        return (x1 - x0) * (y1 - y0) - int(s[dy1, dx1] - s[dy0, dx1] - s[dy1, dx0] + s[dy0, dx0])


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
    propria: tuple[int, int, int, int]  # a área do original, sem o que é de outro texto
    livre: _Livre | None = None  # o que está livre em volta (só nos balões lisos)
    origem: tuple[int, int] = (0, 0)  # canto da janela de `livre` na página
    aberto: bool = False  # liso, mas não é um balão: o fundo continua (texto solto no branco)
    em_volta: _Livre | None = None  # como `livre`, sem o limite de quanto o texto cresce num fundo aberto

    def fracao_livre(self, caixa: tuple[int, int, int, int]) -> float:
        if self.livre is None:
            return 1.0
        ox, oy = self.origem
        return self.livre.fracao(caixa[0] - ox, caixa[1] - oy, caixa[2] - ox, caixa[3] - oy)


Cantos = np.ndarray  # os quatro cantos (x, y) de uma área da página


def _cantos(area: tuple[float, float, float, float]) -> Cantos:
    x0, y0, x1, y1 = area
    return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float)


def _caixa_em_volta(cantos: Cantos) -> tuple[int, int, int, int]:
    (x0, y0), (x1, y1) = cantos.min(axis=0), cantos.max(axis=0)
    return math.floor(x0), math.floor(y0), math.ceil(x1), math.ceil(y1)


def _sem_invadir(caixa: tuple[int, int, int, int], ocupados: list[Cantos]) -> tuple[int, int, int, int]:
    """A parte da caixa em que não há outro texto: ela é cortada onde cada vizinho começa, do lado em que perde menos.
    Se quase nada sobraria (um texto dentro do outro), fica inteira."""
    def tamanho(c: tuple[int, int, int, int]) -> int:
        return max(0, c[2] - c[0]) * max(0, c[3] - c[1])

    cortada = caixa
    for outro in ocupados:
        area, comum = cv2.intersectConvexConvex(_cantos(cortada).astype(np.float32), outro.astype(np.float32))
        if area > 0:
            x0, y0, x1, y1 = cortada
            vx0, vy0, vx1, vy1 = _caixa_em_volta(comum.reshape(-1, 2))
            cortada = max((vx1, y0, x1, y1), (x0, vy1, x1, y1), (x0, y0, vx0, y1), (x0, y0, x1, vy0), key=tamanho)
    return cortada if tamanho(cortada) >= MENOR_SOBRA * tamanho(caixa) else caixa


def _ocupar(mapa: np.ndarray, cantos: Cantos) -> None:
    """Marca com 0 os pontos de uma área, reta ou inclinada."""
    x0, y0, x1, y1 = _caixa_em_volta(cantos)
    if np.abs(cantos - _cantos((x0, y0, x1, y1))).max() < 1:
        mapa[max(0, y0) : max(0, y1), max(0, x0) : max(0, x1)] = 0
    else:
        cv2.fillConvexPoly(mapa, np.round(cantos).astype(np.int32), 0)


def _sem_pontinhos(regiao: np.ndarray, letra: float) -> np.ndarray:
    """Pontos soltos bem menores que uma letra (retícula, sujeira da imagem) não atrapalham o texto; riscos, sim."""
    quantos, marcas, medidas, _ = cv2.connectedComponentsWithStats(1 - regiao, connectivity=8)
    pequenos = medidas[:, cv2.CC_STAT_AREA] <= (0.2 * letra) ** 2
    pequenos[0] = False
    return regiao | pequenos[marcas].astype(np.uint8)


def riscos_compridos(pagina: np.ndarray) -> list[Cantos]:
    """As bordas dos quadros: riscos escuros, finos, retos e compridos."""
    escuro = (cv2.cvtColor(pagina, cv2.COLOR_RGB2GRAY) < 100).astype(np.uint8)
    comprido, grosso = max(60, round(0.1 * min(pagina.shape[:2]))) | 1, 15
    achados = []
    for vira in (lambda lados: lados, lambda lados: lados[::-1]):
        reto = cv2.morphologyEx(escuro, cv2.MORPH_OPEN, np.ones(vira((1, comprido)), np.uint8))
        area_escura = cv2.morphologyEx(reto, cv2.MORPH_OPEN, np.ones(vira((grosso, 1)), np.uint8))
        medidas = cv2.connectedComponentsWithStats(reto & (1 - area_escura), connectivity=8)[2]
        achados += [_cantos((x, y, x + l, y + a)) for x, y, l, a, _ in medidas[1:].tolist() if min(l, a) < 2 * grosso <= max(l, a)]
    return achados


def _cruza(risco: Cantos, caixa: tuple[int, int, int, int]) -> bool:
    """O risco passa pelo meio da caixa (não só na beirada)?"""
    x0, y0, x1, y1 = caixa
    dx, dy = 0.15 * (x1 - x0), 0.15 * (y1 - y0)
    meio = _cantos((x0 + dx, y0 + dy, x1 - dx, y1 - dy))
    return cv2.intersectConvexConvex(meio.astype(np.float32), risco.astype(np.float32))[0] > 0


def folga_da_janela(largura: float, altura: float) -> int:
    """Janela bem maior que o texto: para saber se o fundo é um balão fechado ou continua."""
    return int(max(largura, altura) * 2.5) + 40


def _para_a_palavra(texto: TextoParaColocar, ate: float) -> int:
    """Quanto crescer de cada lado para a palavra mais comprida sair inteira e legível, até `ate` vezes a largura do
    original: "RUB" é bem mais curto que "ESFREGA", e um som desenhado partido ("ES-FREGA") fica feio."""
    letra = round(max(LETRA_BOA_DE_LER, 0.6 * tamanho_do_original(texto)))
    comprida = max((largura_do_texto(palavra, letra) for palavra in texto.texto.split()), default=0)
    return max(0, round(min(1.1 * comprida, ate * texto.largura) - texto.largura) // 2)


def espaco_do_balao(
    fundo: np.ndarray, texto: TextoParaColocar, ocupados: list[Cantos], riscos: list[Cantos] = ()
) -> Espaco:
    """Onde dá para escrever o texto. Num balão há várias caixas candidatas: quem escolhe é
    `colocar_na_pagina`, conforme o texto. `ocupados` são áreas que não podem ser invadidas; `riscos`, as bordas
    dos quadros (ver `riscos_compridos`).
    """
    altura_pag, largura_pag = fundo.shape[:2]
    bx0, by0 = max(0, texto.x), max(0, texto.y)
    bx1, by1 = min(largura_pag, texto.x + texto.largura), min(altura_pag, texto.y + texto.altura)
    folga = folga_da_janela(texto.largura, texto.altura)
    jx0, jy0 = max(0, bx0 - folga), max(0, by0 - folga)
    jx1, jy1 = min(largura_pag, bx1 + folga), min(altura_pag, by1 + folga)
    janela = fundo[jy0:jy1, jx0:jx1]
    caixa = (bx0 - jx0, by0 - jy0, bx1 - jx0, by1 - jy0)  # caixa do original, na janela
    area = janela[caixa[1] : caixa[3], caixa[0] : caixa[2]].reshape(-1, 3)
    cor = np.median(area, axis=0)

    parecido = cv2.inRange(janela, np.ceil(cor - TOLERANCIA_COR), np.floor(cor + TOLERANCIA_COR)) > 0
    dentro = parecido[caixa[1] : caixa[3], caixa[0] : caixa[2]]
    propria = px0, py0, px1, py1 = _sem_invadir((bx0, by0, bx1, by1), ocupados)
    # A área de um texto girado é justa: sem lugar para mais uma linha, a tradução comprida sairia miúda.
    mais_uma_linha = round(0.6 * tamanho_do_original(texto)) if texto.girado else 0
    if dentro.mean() < FUNDO_LISO:
        # Texto sobre desenho: fica na área do original, um pouco maior.
        margem_x, margem_y = round(texto.largura * 0.08), round(texto.altura * 0.08)
        margens = [
            (margem_x, margem_y), (margem_x, max(margem_y, mais_uma_linha)),
            (max(margem_x, _para_a_palavra(texto, 1.6)), margem_y),
        ]
        # A borda do quadro que o original não cruzava, a tradução também não cruza.
        barreiras = [*ocupados, *(risco for risco in riscos if not _cruza(risco, propria))]
        finais = [
            _sem_invadir((max(0, px0 - mx), max(0, py0 - my), min(largura_pag, px1 + mx), min(altura_pag, py1 + my)), barreiras)
            for mx, my in dict.fromkeys(margens)
        ]
        return Espaco(finais, False, cor, propria)

    _quantos, rotulos = cv2.connectedComponents(parecido.astype(np.uint8), connectivity=4)
    rotulos_dentro = rotulos[caixa[1] : caixa[3], caixa[0] : caixa[2]][dentro]
    rotulo = np.bincount(rotulos_dentro).argmax()
    regiao = _sem_pontinhos((rotulos == rotulo).astype(np.uint8), tamanho_do_original(texto))

    aberta = bool(regiao[0].any() or regiao[-1].any() or regiao[:, 0].any() or regiao[:, -1].any())
    for cantos in ocupados:
        _ocupar(regiao, cantos - (jx0, jy0))
    em_volta = _Livre(regiao)
    para_a_palavra = _para_a_palavra(texto, 2.5) if aberta else 0
    if aberta:
        # Fundo que continua (ex.: texto solto no branco entre os quadros): cresce pouco.
        limite = np.zeros_like(regiao)
        mx, my = max(round(texto.largura * 0.2), para_a_palavra), max(round(texto.altura * 0.2), mais_uma_linha)
        limite[max(0, caixa[1] - my) : caixa[3] + my, max(0, caixa[0] - mx) : caixa[2] + mx] = 1
        regiao &= limite

    livre = _Livre(regiao) if aberta else em_volta
    caixa = (px0 - jx0, py0 - jy0, px1 - jx0, py1 - jy0)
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
    if para_a_palavra:
        finais.append(_sem_invadir((max(0, px0 - para_a_palavra), py0, min(largura_pag, px1 + para_a_palavra), py1), ocupados))
    return Espaco(finais, True, cor, propria, livre, (jx0, jy0), aberta, em_volta)


# ---------- Estilo ----------

Cor = tuple[int, int, int]
PRETO: Cor = (0, 0, 0)
BRANCO: Cor = (255, 255, 255)
CONTRASTE_MINIMO = 3.0  # abaixo disso a cor do original ficaria difícil de ler (ver `_mais_forte`)


@dataclass
class Visual:
    """Como as letras de um texto são pintadas."""

    fonte: str = "normal"
    cor: Cor = PRETO
    cor_baixo: Cor | None = None  # degradê do alto (`cor`) até o pé do texto
    contorno: Cor | None = None
    espessura_contorno: float = 0.0  # em relação ao tamanho da letra (0 = padrão)
    inclinacao_extra: float = 0.0  # inclinação a mais que a da fonte itálica, para ficar como o original
    do_original: bool = False


def _luminancia(cor: np.ndarray) -> float:
    return float(0.299 * cor[0] + 0.587 * cor[1] + 0.114 * cor[2])


def _visual_seguro(fundo_claro: bool, sobre_desenho: bool) -> Visual:
    """Preto no fundo claro, branco no escuro; sobre desenho, com contorno da cor oposta."""
    cor, oposta = (PRETO, BRANCO) if fundo_claro else (BRANCO, PRETO)
    return Visual(cor=cor, contorno=oposta if sobre_desenho else None)


def _caixas_das_linhas(texto: "TextoParaColocar") -> list[tuple[int, int, int, int]]:
    caixas = []
    for caixa in texto.linhas:
        xs = [p[0] for p in caixa]
        ys = [p[1] for p in caixa]
        caixas.append((int(min(xs)), int(min(ys)), int(max(xs)) + 1, int(max(ys)) + 1))
    return caixas


def _mais_forte(cor: Cor, contra: Cor) -> Cor:
    """A cor do original, escurecida (ou clareada) só até dar para ler sobre `contra`: verde claro no branco
    vira um verde mais escuro, não preto."""
    alvo = 0 if _luminancia(np.array(contra)) >= 128 else 255
    misturas = [tuple(round(c + (alvo - c) * parte / 10) for c in cor) for parte in range(11)]
    return next((m for m in misturas if estilo.contraste(m, contra) >= CONTRASTE_MINIMO), cor)


def visual_do_original(
    estilo_original: estilo.Estilo | None, cor_fundo: Cor, sobre_desenho: bool
) -> Visual:
    """Traduz o estilo medido no original em cores e fonte, conferindo se continua legível.

    - Cor sem cor (preto/branco/cinza) vira preto ou branco puros, que ficam mais nítidos.
    - Cor ou degradê com cor: usados como estão, se tiverem contraste com o fundo (ou com o contorno); senão,
      a mesma cor mais forte.
    - Contorno do original: usado com a espessura parecida.
    - Itálico e letra grossa: fontes próprias.
    Se algo ficaria difícil de ler, volta para o estilo seguro (sem perder o itálico/grossa)."""
    seguro = _visual_seguro(_luminancia(np.array(cor_fundo)) >= 128, sobre_desenho)
    if estilo_original is None:
        return seguro
    fonte = "grossa" if estilo_original.grossa else "italico" if estilo_original.italico else "normal"

    def ajustada(cor: Cor) -> Cor:
        if estilo.colorida(cor):
            return cor
        return PRETO if _luminancia(np.array(cor)) < 128 else BRANCO

    if estilo_original.cor_cima is not None and estilo_original.cor_baixo is not None:
        cores = [ajustada(estilo_original.cor_cima), ajustada(estilo_original.cor_baixo)]
    else:
        cores = [ajustada(estilo_original.cor)]
    contorno = ajustada(estilo_original.contorno) if estilo_original.contorno is not None else None
    contra = contorno or cor_fundo
    cores = [_mais_forte(c, contra) if estilo.colorida(c) else c for c in cores]
    if any(estilo.contraste(c, contra) < CONTRASTE_MINIMO for c in cores):
        seguro.fonte = fonte
        return seguro
    if contorno is None and sobre_desenho:
        # O original não tinha contorno, mas aqui a letra fica sobre o desenho: ganha um, da cor
        # oposta, para continuar legível.
        contorno = BRANCO if _luminancia(np.array(cores[0])) < 128 else PRETO
    extra = 0.0
    if fonte == "italico":
        extra = float(np.clip(estilo_original.inclinacao - inclinacao_da_fonte("italico"), 0.0, 0.3))
    return Visual(
        fonte=fonte,
        cor=cores[0],
        cor_baixo=cores[1] if len(cores) > 1 else None,
        contorno=contorno,
        espessura_contorno=min(0.2, estilo_original.contorno_relativo) if estilo_original.contorno else 0.0,
        inclinacao_extra=extra,
        do_original=True,
    )


# ---------- Página ----------

def _dentro_do_original(letras: tuple[int, int, int, int], texto: TextoParaColocar) -> bool:
    folga = max(2, round(min(texto.largura, texto.altura) * 0.05))
    return (
        letras[0] >= texto.x - folga
        and letras[1] >= texto.y - folga
        and letras[2] <= texto.x + texto.largura + folga
        and letras[3] <= texto.y + texto.altura + folga
    )


def _melhor_arranjo(
    texto: TextoParaColocar, espaco: Espaco, maior: int, fonte: str = "normal"
) -> tuple[tuple[int, int, int, int], int, list[str], bool]:
    """Escolhe entre as caixas candidatas pesando duas coisas: letra grande e o texto com um formato
    parecido com o do original (quem fez o balão já pensou no espaço). Uma letra um pouco menor
    com o formato certo fica melhor do que uma coluna estreita de letras grandes."""
    # Texto vertical (japonês/chinês) não serve de modelo: em português fica na horizontal.
    formato_original = 0.0 if texto.vertical else np.log(max(texto.largura, 1) / max(texto.altura, 1))

    def arranjo(caixa: tuple[int, int, int, int]) -> tuple:
        tamanho, linhas, coube = encaixar(texto.texto.strip(), caixa[2] - caixa[0], caixa[3] - caixa[1], maior, fonte)
        largura = max(largura_do_texto(l, tamanho, fonte) for l in linhas)
        formato = np.log(max(largura, 1) / _altura_das_linhas(len(linhas), tamanho, fonte))
        # Melhor ainda se as letras ficam no espaço livre de verdade (sem encostar em linhas do balão)
        # ou dentro da área do próprio texto original (ali sempre coube texto, mesmo com linhas de
        # movimento ou desenho fino em volta).
        letras = _area_das_letras(caixa, tamanho, linhas, 0, fonte)
        dentro = espaco.fracao_livre(letras) >= 0.998 or _dentro_do_original(letras, texto)
        return caixa, tamanho, linhas, coube, dentro, tamanho * np.exp(-0.5 * abs(formato - formato_original))

    def quase_livre(a: tuple) -> bool:
        return espaco.fracao_livre(_area_das_letras(a[0], a[1], a[2], 0, fonte)) >= 0.9

    def inteiro(a: tuple) -> bool:
        return "".join(a[2]).replace(" ", "") == "".join(texto.texto.split())

    arranjos = [arranjo(caixa) for caixa in espaco.candidatas]
    que_cabem = [a for a in arranjos if a[3] and a[4]] or [a for a in arranjos if a[3]]
    divididas = [a for a in que_cabem if not inteiro(a)]
    # Palavra dividida em sílabas, só se nenhuma caixa dá uma letra boa de ler com as palavras inteiras, e se a letra
    # cresce bastante com isso (a mesma conta de `encaixar`, agora entre uma caixa e outra).
    if maior_inteira := max((a[1] for a in que_cabem if inteiro(a)), default=0):
        minimo = LETRA_BOA_DE_LER if maior_inteira >= LETRA_BOA_DE_LER else 0
        dividida = math.inf if minimo else GANHO_DO_CORTE[NA_SILABA] * maior_inteira
        que_cabem = [a for a in que_cabem if a[1] >= (minimo if inteiro(a) else dividida)]
    if que_cabem:
        escolhido = max(que_cabem, key=lambda a: a[5])
        if espaco.aberto and not (inteiro(escolhido) and escolhido[1] >= LETRA_BOA_DE_LER):
            # Melhor a palavra inteira e maior, mesmo que precise andar ou diminuir um pouco para sair de cima de um
            # risco do desenho.
            inteiras = [a for a in arranjos if a[3] and a[1] >= LETRA_BOA_DE_LER and inteiro(a) and quase_livre(a)]
            if inteiras:
                inteira, risco = _desviar(espaco, *max(inteiras, key=lambda a: a[5])[:4], fonte, MENORES_NO_BALAO)
                melhora = not inteiro(escolhido) or inteira[1] > escolhido[1]
                if melhora and risco <= min(RISCO_ACEITO, _desviar(espaco, *escolhido[:4], fonte)[1] + 0.1):
                    return inteira
    else:  # nada coube direito: fica a caixa maior
        escolhido = max(arranjos, key=lambda a: (a[0][2] - a[0][0]) * (a[0][3] - a[0][1]))
    if espaco.liso:
        # Com um traço perto, as caixas livres podem ser bem menores que o lugar que o original ocupava.
        propria = arranjo(espaco.propria)
        if propria[3] and propria[1] >= GANHO_DA_PROPRIA * escolhido[1] and (inteiro(propria) or not inteiro(escolhido)):
            escolhido = propria
    menores = MENORES_NO_ABERTO if espaco.aberto else MENORES_NO_BALAO
    final, risco = _desviar(espaco, *escolhido[:4], fonte, menores)
    if divididas and inteiro(escolhido) and risco > RISCO_ACEITO:
        # A palavra inteira ficaria em cima da borda do balão: aí é melhor dividir.
        dividida, risco = _desviar(espaco, *max(divididas, key=lambda a: a[5])[:4], fonte, menores)
        if risco <= RISCO_ACEITO:
            return dividida
    return final


# Quanto a letra pode diminuir para sair de cima de um risco. Para fora do balão é pior: ali vale diminuir mais.
MENORES_NO_ABERTO = (1.0, 0.92, 0.85)
MENORES_NO_BALAO = (1.0, 0.92, 0.85, 0.78, 0.7)
RISCO_ACEITO = 0.5


def _desviar(
    espaco: Espaco, caixa: tuple[int, int, int, int], tamanho: int, linhas: list[str], coube: bool, fonte: str,
    menores: Sequence[float] = MENORES_NO_ABERTO,
) -> tuple[tuple[tuple[int, int, int, int], int, list[str], bool], float]:
    """Letras em cima de um risco (a borda do quadro, a do balão), ou coladas nele, andam para o lado ou diminuem um
    pouco, se assim ficam no espaço livre: a palavra em português costuma ser mais comprida que a do original.

    Devolve também o quanto ainda ficou em cima de um risco (os pontos dele, em relação ao tamanho da letra)."""
    if espaco.em_volta is None or not coube:
        return (caixa, tamanho, linhas, coube), 0.0
    ox, oy = espaco.origem
    melhor = None
    for menor in menores:
        letra = round(menor * tamanho)
        if menor < 1 and letra < 0.8 * LETRA_BOA_DE_LER:
            break
        respiro = max(2, round(0.07 * letra))
        escritas = [
            (x0 - ox - respiro, y0 - oy - respiro, x1 - ox + respiro, y1 - oy + respiro)
            for x0, y0, x1, y1 in _linhas_escritas(caixa, letra, linhas, fonte)
        ]
        largura = max(x1 - x0 for x0, _, x1, _ in escritas)
        for passo_x in range(-4, 5):
            for passo_y in range(-4, 5):
                custo = abs(passo_x) / 4 + abs(passo_y) / 4 + 4 * (1 - menor)
                if melhor is not None and custo >= melhor[0]:
                    continue
                dx, dy = round(passo_x * 0.05 * largura), round(passo_y * 0.1 * letra)
                pontos = sum(espaco.em_volta.ocupados(x0 + dx, y0 + dy, x1 + dx, y1 + dy) for x0, y0, x1, y1 in escritas)
                risco = pontos / letra
                if risco and menor < 1:  # diminuir, só se resolver
                    continue
                custo += min(4, 1.5 * risco)
                if melhor is None or custo < melhor[0]:
                    melhor = custo, dx, dy, letra, risco
    _, dx, dy, letra, risco = melhor
    x0, y0, x1, y1 = caixa
    return ((x0 + dx, y0 + dy, x1 + dx, y1 + dy), letra, linhas, coube), risco


@lru_cache(maxsize=8)
def inclinacao_da_fonte(fonte: str) -> float:
    """Quanto a própria fonte já inclina (medido do mesmo jeito que o original)."""
    tamanho = 60
    letras = "HILNTH IHNLT"
    principal = _fontes(tamanho, fonte)[0]
    largura = int(principal.getlength(letras)) + 40
    tela = Image.new("L", (largura, tamanho * 2), 0)
    ImageDraw.Draw(tela).text((20, tamanho * 1.5), letras, font=principal, fill=255, anchor="ls")
    forma = np.asarray(tela) > 128
    ys = np.nonzero(forma.any(axis=1))[0]
    caixa_linha = (0, int(ys.min()), largura, int(ys.max()) + 1)
    return estilo._inclinacao(forma, [caixa_linha])[0]


def _escrever(imagem: Image.Image, colocacao: Colocacao, visual: Visual, escala: int = 1) -> None:
    """Pinta as letras linha por linha: contorno por baixo, depois o miolo (cor única ou degradê).
    No itálico, cada linha ainda pode ser inclinada um pouco mais, para ficar como o original.
    `escala`: a colocação veio ampliada tantas vezes (ver `_Quadro.escrever`)."""
    tamanho, fonte_chave = colocacao.tamanho, colocacao.fonte
    fontes = _fontes(tamanho, fonte_chave)
    subida, descida = fontes[0].getmetrics()
    if visual.contorno is None:
        espessura = 0
    elif visual.espessura_contorno:
        espessura = max(2 * escala, round(tamanho * visual.espessura_contorno))
    else:
        espessura = max(2 * escala, round(tamanho * 0.12))
    x0, y0, x1, y1 = colocacao.caixa
    altura_total = _altura_das_linhas(len(colocacao.linhas), tamanho, fonte_chave)
    topo = (y0 + y1) / 2 - altura_total / 2
    inclinacao = visual.inclinacao_extra
    folga = espessura + int(np.ceil(inclinacao * (subida + descida))) + 3

    for numero, linha in enumerate(colocacao.linhas):
        largura_linha = largura_do_texto(linha, tamanho, fonte_chave)
        linha_base = topo + subida + numero * round(tamanho * ESPACAMENTO)
        esquerda = (x0 + x1) / 2 - largura_linha / 2
        # Tela só da linha (transparente), colada depois na página.
        ox, oy = int(np.floor(esquerda)) - folga, int(np.floor(linha_base - subida)) - folga
        tela = Image.new("RGBA", (int(np.ceil(largura_linha)) + 2 * folga + 2, subida + descida + 2 * folga + 2), (0, 0, 0, 0))
        desenho = ImageDraw.Draw(tela)
        pedacos = []
        x = esquerda - ox
        for pedaco, qual in _trechos(linha, fonte_chave):
            pedacos.append(((x, linha_base - oy), pedaco, fontes[qual]))
            x += fontes[qual].getlength(pedaco)
        if visual.cor_baixo is None:
            for ponto, pedaco, fonte in pedacos:
                desenho.text(ponto, pedaco, font=fonte, fill=visual.cor + (255,), anchor="ls",
                             stroke_width=espessura, stroke_fill=(visual.contorno + (255,)) if visual.contorno else None)
        else:
            if espessura:
                for ponto, pedaco, fonte in pedacos:
                    desenho.text(ponto, pedaco, font=fonte, fill=visual.contorno + (255,), anchor="ls",
                                 stroke_width=espessura, stroke_fill=visual.contorno + (255,))
            mascara = Image.new("L", tela.size, 0)
            desenho_mascara = ImageDraw.Draw(mascara)
            for ponto, pedaco, fonte in pedacos:
                desenho_mascara.text(ponto, pedaco, font=fonte, fill=255, anchor="ls")
            # Degradê do alto ao pé do texto todo (não de cada linha).
            ys = (np.arange(tela.size[1]) + oy - topo) / max(1, altura_total)
            t = np.clip(ys, 0, 1)[:, None]
            cima, baixo = np.array(visual.cor, float), np.array(visual.cor_baixo, float)
            faixa = (cima * (1 - t) + baixo * t).round().astype(np.uint8)
            degrade = Image.fromarray(np.repeat(faixa[:, None, :], tela.size[0], axis=1), "RGB").convert("RGBA")
            tela.paste(degrade, (0, 0), mascara)
        if inclinacao > 0:
            meio = (linha_base - oy) - (subida - descida) / 2
            tela = tela.transform(
                tela.size, Image.Transform.AFFINE, (1, inclinacao, -inclinacao * meio, 0, 1, 0),
                resample=Image.Resampling.BICUBIC,
            )
        if imagem.mode == "RGBA":  # camada transparente
            imagem.alpha_composite(tela, (max(0, ox), max(0, oy)), (max(0, -ox), max(0, -oy)))
        else:
            imagem.paste(tela, (ox, oy), tela)


# ---------- Textos inclinados ----------

class _Quadro:
    """O pedaço da página em volta de um texto inclinado, girado até ele ficar na horizontal: ali o espaço, a letra
    e o estilo são escolhidos como em qualquer texto, e no fim as letras voltam giradas para a página."""

    def __init__(self, texto: TextoParaColocar, largura_pag: int, altura_pag: int) -> None:
        angulo = math.radians(texto.inclinacao)
        self._giro = np.array([[math.cos(angulo), math.sin(angulo)], [-math.sin(angulo), math.cos(angulo)]])
        linhas = np.array(texto.linhas, float) @ self._giro.T
        inicio, fim = linhas.min(axis=(0, 1)), linhas.max(axis=(0, 1))
        folga = folga_da_janela(*(fim - inicio))
        pagina = _cantos((0, 0, largura_pag, altura_pag)) @ self._giro.T
        self._origem = np.floor(np.maximum(inicio - folga, pagina.min(axis=0)))
        self._tamanho = tuple(int(v) for v in np.ceil(np.minimum(fim + folga, pagina.max(axis=0)) - self._origem))
        self._pagina = (largura_pag, altura_pag)
        linhas -= self._origem
        x0, y0, x1, y1 = _caixa_em_volta(linhas.reshape(-1, 2))
        self.texto = replace(
            texto, x=x0, y=y0, largura=x1 - x0, altura=y1 - y0, linhas=linhas.tolist(), vertical=False, inclinacao=0.0,
            girado=True,
        )

    def para_o_quadro(self, cantos: Cantos) -> Cantos:
        return cantos @ self._giro.T - self._origem

    def para_a_pagina(self, cantos: Cantos) -> Cantos:
        return (cantos + self._origem) @ self._giro

    def dentro_da_pagina(self, colocacao: Colocacao) -> Colocacao:
        """As letras que passariam da beirada da página voltam para dentro."""
        x0, y0, x1, y1 = _caixa_em_volta(self.para_a_pagina(_cantos(colocacao.area_do_texto)))
        largura_pag, altura_pag = self._pagina
        volta = [max(0, -x0) - max(0, x1 - largura_pag), max(0, -y0) - max(0, y1 - altura_pag)]
        dx, dy = (round(v) for v in self._giro @ volta)
        cx0, cy0, cx1, cy1 = colocacao.caixa
        return replace(colocacao, caixa=(cx0 + dx, cy0 + dy, cx1 + dx, cy1 + dy))

    def girar(self, pagina: np.ndarray, borda: Sequence[int]) -> np.ndarray:
        """A parte da página que aparece no quadro; fora da página, a cor `borda`."""
        largura_pag, altura_pag = self._pagina
        x0, y0, x1, y1 = _caixa_em_volta(self.para_a_pagina(_cantos((0, 0, *self._tamanho))))
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(largura_pag, x1), min(altura_pag, y1)
        deslocamento = self._giro @ [x0, y0] - self._origem
        return cv2.warpAffine(
            pagina[y0:y1, x0:x1], np.column_stack([self._giro, deslocamento]), self._tamanho,
            flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=[int(c) for c in borda],
        )

    def escrever(self, imagem: Image.Image, colocacao: Colocacao, visual: Visual) -> None:
        """As letras são desenhadas retas, no dobro do tamanho, giradas e só então reduzidas: continuam nítidas."""
        ampliar = 2
        folga = round(0.5 * colocacao.tamanho) + 4
        x0, y0, x1, y1 = colocacao.area_do_texto
        x0, y0, x1, y1 = x0 - folga, y0 - folga, x1 + folga, y1 + folga
        reta = Image.new("RGBA", ((x1 - x0) * ampliar, (y1 - y0) * ampliar), (0, 0, 0, 0))
        cx0, cy0, cx1, cy1 = colocacao.caixa
        caixa = tuple(ampliar * v for v in (cx0 - x0, cy0 - y0, cx1 - x0, cy1 - y0))
        _escrever(reta, replace(colocacao, tamanho=ampliar * colocacao.tamanho, caixa=caixa), visual, ampliar)
        px0, py0, px1, py1 = _caixa_em_volta(self.para_a_pagina(_cantos((x0, y0, x1, y1))))
        # Do ponto da página (ampliada) para o ponto da camada reta (ampliada).
        inicio = ampliar * (self._giro @ [px0, py0] - self._origem - [x0, y0])
        (a, b), (d, e) = self._giro
        girada = reta.transform(
            (ampliar * (px1 - px0), ampliar * (py1 - py0)), Image.Transform.AFFINE,
            (a, b, inicio[0], d, e, inicio[1]), resample=Image.Resampling.BICUBIC,
        ).resize((px1 - px0, py1 - py0), Image.Resampling.LANCZOS)
        imagem.paste(girada, (px0, py0), girada)


# ---------- Textos que não mudam ----------

def mesmo_texto(original: str, traducao: str) -> bool:
    """Só as letras contam: a pontuação a leitura erra ("UGH...!" lido como "UGH.!")."""
    antes, depois = ("".join(c for c in t.casefold() if c.isalnum()) for t in (original, traducao))
    return antes == depois


def _devolver_letras(
    pagina: np.ndarray, original: np.ndarray, iguais: Sequence[TextoParaColocar], apagadas: Sequence[AreaDeTexto]
) -> None:
    """Põe de volta na página a letra do artista, sem trazer junto pedaços dos textos vizinhos e das marcas
    d'água que foram apagados (`apagadas`).

    A área de um som grande e torto pode passar por cima de um balãozinho ("AH!"): a letra que está inteira dentro das
    duas é do texto menor."""

    def tamanho_da_linha(area: AreaDeTexto) -> float:
        return float(np.mean([cv2.contourArea(np.array(l, np.float32)) for l in area.linhas] or [area.largura * area.altura]))

    for texto in iguais:
        x0, y0 = max(0, texto.x - 50), max(0, texto.y - 50)
        recorte = pagina[y0 : texto.y + texto.altura + 50, x0 : texto.x + texto.largura + 50]
        altura, largura = recorte.shape[:2]
        antes = original[y0 : y0 + altura, x0 : x0 + largura]

        def mascara(area: AreaDeTexto, folga: float) -> np.ndarray:
            linhas = [[[x - x0, y - y0] for x, y in caixa] for caixa in area.linhas]
            return mascara_da_area(replace(area, x=area.x - x0, y=area.y - y0, linhas=linhas), largura, altura, folga)

        propria = AreaDeTexto(texto.x, texto.y, texto.largura, texto.altura, texto.linhas)
        justa, com_folga = mascara(propria, 0) > 0, mascara(propria, 0.3) > 0
        dentro = mascara(propria, 0.15) > 0
        for area in apagadas:
            if area.x < x0 + largura and x0 < area.x + area.largura and area.y < y0 + altura and y0 < area.y + area.altura:
                do_vizinho = mascara(area, 0) > 0
                justa &= ~do_vizinho
                com_folga &= mascara(area, FOLGA_MARCA_DAGUA if area.marca_dagua else 0.3) == 0
                if area.marca_dagua or tamanho_da_linha(area) < tamanho_da_linha(propria):
                    dentro &= ~do_vizinho
        tinta = np.abs(antes.astype(np.int16) - recorte).max(axis=2) > 40
        _, qual = cv2.connectedComponents(tinta.astype(np.uint8))
        inteiras = tinta & ~np.isin(qual, qual[~dentro])
        volta = justa | com_folga | (cv2.dilate(inteiras.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & dentro
        recorte[volta] = antes[volta]


def _igualar_letras(arranjadas: list[tuple[TextoParaColocar, Visual, Colocacao]]) -> None:
    """Falas que têm a mesma letra no original saem com letras parecidas: a curta ("Talvez…") cresceria até o
    limite, enquanto a comprida ao lado diminui para caber."""
    originais = [(tamanho_do_original(texto), texto.texto.isupper()) for texto, *_ in arranjadas]
    tamanhos = np.array([colocacao.tamanho for *_, colocacao in arranjadas])
    for (texto, visual, colocacao), (altura, maiusculas) in zip(arranjadas, originais, strict=True):
        parecidas = tamanhos[[outra[1] == maiusculas and 0.8 <= outra[0] / altura <= 1.25 for outra in originais]]
        limite = int(MAIOR_QUE_AS_VIZINHAS * np.median(parecidas))
        if len(parecidas) >= 3 and colocacao.coube and colocacao.tamanho > limite:
            x0, y0, x1, y1 = colocacao.caixa
            colocacao.tamanho, colocacao.linhas, colocacao.coube = encaixar(
                texto.texto.strip(), x1 - x0, y1 - y0, limite, visual.fonte
            )


def _arranjar(
    texto: TextoParaColocar, fundo: np.ndarray, original: np.ndarray | None, ocupados: list[Cantos], riscos: list[Cantos],
    maior_letra: float,
) -> tuple[Visual, Colocacao]:
    """O lugar, o tamanho, as linhas e as cores de um texto na página limpa (`fundo`)."""
    espaco = espaco_do_balao(fundo, texto, ocupados, riscos)
    # A linha com minúsculas é alta por causa das hastes ("l", "p"): com a mesma conta, a letra sairia maior.
    proporcao = 1.15 if texto.texto.strip().isupper() else 0.95
    maior = int(min(tamanho_do_original(texto) * proporcao, maior_letra))

    medido = None
    if original is not None and not texto.vertical:
        medido = estilo.estilo_do_original(original, fundo, texto.area, _caixas_das_linhas(texto))
    if espaco.liso:
        cor_fundo = tuple(int(c) for c in espaco.cor)
    else:
        cx0, cy0, cx1, cy1 = espaco.candidatas[0]
        cor_fundo = tuple(int(c) for c in fundo[cy0:cy1, cx0:cx1].reshape(-1, 3).mean(axis=0))
    visual = visual_do_original(medido, cor_fundo, not espaco.liso)

    caixa, tamanho, linhas, coube = _melhor_arranjo(texto, espaco, maior, visual.fonte)
    if not coube and visual.fonte != "normal":
        # A fonte do estilo não coube: tenta a padrão antes de aceitar o texto apertado.
        tentativa = _melhor_arranjo(texto, espaco, maior, "normal")
        if tentativa[3]:
            caixa, tamanho, linhas, coube = tentativa
            visual.fonte = "normal"
    if not espaco.liso and not visual.do_original:
        # Sobre desenho, o claro/escuro vale para onde as letras ficaram de fato.
        area = fundo[caixa[1] : caixa[3], caixa[0] : caixa[2]].reshape(-1, 3)
        fonte_escolhida = visual.fonte
        visual = _visual_seguro(_luminancia(area.mean(axis=0)) >= 128, True)
        visual.fonte = fonte_escolhida
    return visual, Colocacao(caixa, tamanho, linhas, coube, visual.contorno is not None, visual.fonte, visual.do_original)


def _arranjar_girado(
    quadro: _Quadro, fundo: np.ndarray, original: np.ndarray | None, ocupados: list[Cantos], riscos: list[Cantos],
    maior_letra: float,
) -> tuple[Visual, Colocacao]:
    # Fora da página não há espaço livre: ali vai uma cor bem diferente da do fundo do texto.
    x0, y0, x1, y1 = _caixa_em_volta(quadro.para_a_pagina(_cantos(quadro.texto.area)))
    cor = np.median(fundo[max(0, y0) : y1, max(0, x0) : x1].reshape(-1, 3), axis=0)
    borda = [0 if c >= 128 else 255 for c in cor]
    visual, colocacao = _arranjar(
        quadro.texto, quadro.girar(fundo, borda), None if original is None else quadro.girar(original, borda),
        [quadro.para_o_quadro(c) for c in ocupados], [quadro.para_o_quadro(c) for c in riscos], maior_letra,
    )
    return visual, quadro.dentro_da_pagina(colocacao)


def colocar_na_pagina(
    caminho: Path,
    textos: list[TextoParaColocar],
    outras_areas: Sequence[tuple[int, int, int, int]] = (),
    original: Path | None = None,
    marcas: Sequence[AreaDeTexto] = (),
) -> ResultadoInsercao:
    """Escreve os textos na imagem (já limpa) e devolve a imagem nova.

    `outras_areas` (x0,y0,x1,y1) são textos que continuam no desenho: não são invadidos.
    `original`: a página antes da limpeza; com ela, cada texto sai no estilo do original, e os que não mudam
    ficam com a letra do artista. `marcas`: marcas d'água e créditos que a limpeza apagou.
    """
    with Image.open(caminho) as aberta:
        fundo = np.array(aberta.convert("RGB"))
    altura_pag, largura_pag = fundo.shape[:2]
    paginas_originais = None
    if original is not None and Path(original) != Path(caminho) and Path(original).is_file():
        with Image.open(original) as aberta:
            if aberta.size == (largura_pag, altura_pag):
                paginas_originais = np.asarray(aberta.convert("RGB"))
    if paginas_originais is not None:
        iguais = [t for t in textos if t.igual]
        textos = [t for t in textos if not t.igual]
        apagadas = [AreaDeTexto(t.x, t.y, t.largura, t.altura, t.linhas) for t in textos]
        _devolver_letras(fundo, paginas_originais, iguais, [*apagadas, *marcas])
        outras_areas = [*outras_areas, *(t.area for t in iguais)]
    imagem = Image.fromarray(fundo)
    maior_letra = largura_pag * 0.08
    quadros = [_Quadro(t, largura_pag, altura_pag) if t.inclinacao and t.linhas else None for t in textos]
    # Num texto inclinado, linha por linha: na caixa em volta sobram cantos que são do vizinho.
    areas_originais = [
        [_cantos(t.area)] if q is None else [np.array(linha, float) for linha in t.linhas] for t, q in zip(textos, quadros)
    ]
    outras = [_cantos(area) for area in outras_areas]
    riscos = riscos_compridos(fundo) if textos else []
    colocadas: list[Cantos] = []
    arranjadas: list[tuple[TextoParaColocar, Visual, Colocacao]] = []
    quadros_arranjados: list[_Quadro | None] = []

    for indice, (texto, quadro) in enumerate(zip(textos, quadros)):
        if not texto.texto.strip() or texto.largura < 2 or texto.altura < 2:
            continue
        ocupados = [c for i, areas in enumerate(areas_originais) if i != indice for c in areas] + outras + colocadas
        if quadro is None:
            visual, colocacao = _arranjar(texto, fundo, paginas_originais, ocupados, riscos, maior_letra)
            colocadas.append(_cantos(colocacao.area_do_texto))
        else:
            visual, colocacao = _arranjar_girado(quadro, fundo, paginas_originais, ocupados, riscos, maior_letra)
            colocacao.inclinacao = texto.inclinacao
            colocadas.append(quadro.para_a_pagina(_cantos(colocacao.area_do_texto)))
        arranjadas.append((texto if quadro is None else quadro.texto, visual, colocacao))
        quadros_arranjados.append(quadro)

    _igualar_letras(arranjadas)
    for (_, visual, colocacao), quadro in zip(arranjadas, quadros_arranjados):
        if quadro is None:
            _escrever(imagem, colocacao, visual)
        else:
            quadro.escrever(imagem, colocacao, visual)
    return ResultadoInsercao(imagem, [colocacao for *_, colocacao in arranjadas])

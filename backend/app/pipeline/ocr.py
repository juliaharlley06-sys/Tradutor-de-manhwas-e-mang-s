"""Reconhecimento de texto (OCR) das páginas.

Usa o RapidOCR (modelos PP-OCR em ONNX, leves para rodar na CPU):
- Detecção: PP-OCRv6 (serve para todos os idiomas).
- Leitura: PP-OCRv6 para japonês, chinês e inglês; PP-OCRv5 coreano para coreano.

O OCR encontra *linhas* de texto; aqui elas são agrupadas em *blocos* (um balão ou uma
área de texto) e colocadas na ordem de leitura.

Os modelos são baixados da internet na primeira vez que cada idioma é usado.
"""

import math
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from PIL import Image

from app.pipeline.importacao import ErroImportacao
from app.pipeline.ordem_leitura import ordenar

IDIOMAS = {
    "ja": "japonês",
    "ko": "coreano",
    "zh": "chinês",
    "en": "inglês",
}

# Idiomas escritos sem espaço entre as palavras.
_SEM_ESPACO = {"ja", "zh"}

# Páginas muito altas (tiras de manhwa) são lidas em pedaços sobrepostos.
_SOBREPOSICAO = 0.15
_CONFIANCA_MINIMA = 0.5


@dataclass
class Linha:
    texto: str
    confianca: float
    # Quatro cantos [[x, y], ...] no sistema de coordenadas da página inteira.
    caixa: list[list[float]]

    @property
    def x0(self) -> float:
        return min(p[0] for p in self.caixa)

    @property
    def y0(self) -> float:
        return min(p[1] for p in self.caixa)

    @property
    def x1(self) -> float:
        return max(p[0] for p in self.caixa)

    @property
    def y1(self) -> float:
        return max(p[1] for p in self.caixa)

    @property
    def largura(self) -> float:
        return self.x1 - self.x0

    @property
    def altura(self) -> float:
        return self.y1 - self.y0

    @property
    def vertical(self) -> bool:
        return self.altura > 1.5 * self.largura and len(self.texto) > 1

    @property
    def espessura(self) -> float:
        """Altura da letra: a menor dimensão da linha."""
        return min(self.largura, self.altura)

    @property
    def inclinacao(self) -> float:
        """Em graus, pelo lado de cima da caixa."""
        (x0, y0), (x1, y1) = self.caixa[0], self.caixa[1]
        return math.degrees(math.atan2(y1 - y0, x1 - x0))

    @property
    def mede_inclinacao(self) -> bool:
        """Numa palavra curta a inclinação da caixa é quase sorteada."""
        comprimento, altura = math.dist(*self.caixa[:2]), math.dist(*self.caixa[1:3])
        return comprimento >= 2 * altura and sum(map(str.isalpha, self.texto)) >= 3


@dataclass
class BlocoDetectado:
    x: int
    y: int
    largura: int
    altura: int
    texto: str
    confianca: float
    vertical: bool
    linhas: list[Linha] = field(default_factory=list)


# ---------- Agrupamento e ordem (sem dependência do modelo, fácil de testar) ----------

def _se_tocam(a: Linha, b: Linha) -> bool:
    """Duas linhas pertencem ao mesmo bloco se estão próximas e têm letras de tamanho parecido."""
    ea, eb = a.espessura, b.espessura
    if max(ea, eb) > 1.6 * min(ea, eb):
        return False
    margem = 0.7 * min(ea, eb)
    return not (
        a.x1 + margem < b.x0 or b.x1 + margem < a.x0 or a.y1 + margem < b.y0 or b.y1 + margem < a.y0
    )


def agrupar_em_blocos(linhas: list[Linha], idioma: str) -> list[BlocoDetectado]:
    """Junta linhas próximas em blocos e devolve os blocos na ordem de leitura."""
    pai = list(range(len(linhas)))

    def raiz(i: int) -> int:
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i

    for i in range(len(linhas)):
        for j in range(i + 1, len(linhas)):
            if _se_tocam(linhas[i], linhas[j]):
                pai[raiz(i)] = raiz(j)

    grupos: dict[int, list[Linha]] = {}
    for i, linha in enumerate(linhas):
        grupos.setdefault(raiz(i), []).append(linha)

    blocos = [_montar_bloco(parte, idioma) for grupo in grupos.values() for parte in separar_baloes(grupo)]
    return ordenar(blocos, da_direita=idioma == "ja")


# ---------- Balões encostados ----------
# Dois balões vizinhos ficam a poucos pixels um do outro (às vezes grudados, ou são os dois lados de um
# balão só), e em cima da fala há sons desenhados. Pela distância, as linhas viravam um bloco só, e o
# texto saía misturado ("You Sus- should picious probably be people?"). O que os separa é que num balão
# o texto fica empilhado: as linhas têm a mesma inclinação, o mesmo eixo e quase toda a largura em comum.
# Limites medidos nos 8.480 blocos de 2+ linhas da biblioteca (dez/2026), olhando os casos duvidosos na página.
# Os blocos já lidos antes disso são separados ao abrir o app (manutencao.rever_textos_lidos).

OUTRA_INCLINACAO = 12.0  # graus
POUCA_LARGURA_EM_COMUM = 0.45  # da largura do grupo mais estreito
OUTRO_EIXO = 2.2  # distância entre os meios, em alturas de letra

_SO_PONTUACAO = re.compile(r"[\s.,!?…~♥♡★☆♪-]*")


def separar_baloes(linhas: list[Linha]) -> list[list[Linha]]:
    """Separa um grupo de linhas próximas em textos, um por balão."""
    for dividir in (_por_inclinacao, _dividir_em_duas_colunas, _em_diagonal):
        partes = dividir(linhas)
        if partes is not None:
            return [texto for parte in partes for texto in separar_baloes(parte)]
    return [linhas]


def _por_inclinacao(linhas: list[Linha]) -> tuple[list[Linha], list[Linha]] | None:
    """Um salto na inclinação das linhas: um som desenhado em cima da fala, ou um balão torto ao lado de outro."""
    medidas = sorted(l.inclinacao for l in linhas if l.mede_inclinacao)
    salto, limite = max(((b - a, (a + b) / 2) for a, b in zip(medidas, medidas[1:])), default=(0.0, 0.0))
    if salto < OUTRA_INCLINACAO:
        return None
    return [l for l in linhas if l.inclinacao < limite], [l for l in linhas if l.inclinacao >= limite]


def _em_diagonal(linhas: list[Linha]) -> tuple[list[Linha], list[Linha]] | None:
    """Dois grupos quase sem largura em comum (balões em diagonal, um som ao lado da fala), ou um embaixo do
    outro, cada um centralizado num eixo bem longe do outro (texto solto no pé de um balão)."""
    if len(linhas) < 2 or any(l.vertical for l in linhas):
        return None
    faixas = _endireitar(linhas)
    por_altura = _divisoes(sorted(faixas, key=lambda f: f.y))
    melhor = min(
        (*_divisoes(sorted(faixas, key=lambda f: f.x0)), *_divisoes(sorted(faixas, key=lambda f: f.x1)), *por_altura),
        key=lambda d: _largura_em_comum(*d),
    )
    if _largura_em_comum(*melhor) > POUCA_LARGURA_EM_COMUM:
        espessura = sorted(l.espessura for l in linhas)[len(linhas) // 2]
        melhor = max(por_altura, key=lambda d: _distancia_dos_eixos(*d, espessura))
        if _distancia_dos_eixos(*melhor, espessura) < OUTRO_EIXO:
            return None
    um, outro = ([f.linha for f in parte] for parte in melhor)
    if any(all(_SO_PONTUACAO.fullmatch(l.texto) for l in parte) for parte in (um, outro)):
        return None  # "WHAT" + "?!" é uma fala só
    return um, outro


class _Faixa(NamedTuple):
    """Uma linha vista com o texto na horizontal: de x0 a x1, com o meio na altura y."""

    x0: float
    x1: float
    y: float
    linha: Linha


def _endireitar(linhas: list[Linha]) -> list[_Faixa]:
    inclinacoes = sorted(l.inclinacao for l in linhas if l.mede_inclinacao)
    angulo = math.radians(inclinacoes[len(inclinacoes) // 2]) if inclinacoes else 0.0
    cos, sen = math.cos(angulo), math.sin(angulo)
    faixas = []
    for linha in linhas:
        xs = [x * cos + y * sen for x, y in linha.caixa]
        ys = [y * cos - x * sen for x, y in linha.caixa]
        faixas.append(_Faixa(min(xs), max(xs), (min(ys) + max(ys)) / 2, linha))
    return faixas


def _divisoes(em_ordem: list[_Faixa]) -> list[tuple[list[_Faixa], list[_Faixa]]]:
    return [(em_ordem[:i], em_ordem[i:]) for i in range(1, len(em_ordem))]


def _largura_em_comum(a: list[_Faixa], b: list[_Faixa]) -> float:
    """Parte da largura do grupo mais estreito que o outro também ocupa (negativa: há um vão entre eles)."""
    (a0, a1), (b0, b1) = ((min(f.x0 for f in g), max(f.x1 for f in g)) for g in (a, b))
    return (min(a1, b1) - max(a0, b0)) / max(1.0, min(a1 - a0, b1 - b0))


def _distancia_dos_eixos(a: list[_Faixa], b: list[_Faixa], espessura: float) -> float:
    """Distância entre os meios de dois grupos centralizados, em alturas de letra. 0 se algum não é centralizado
    ou se os dois começam (ou terminam) no mesmo lugar: aí é um texto só, alinhado de um lado."""

    def meio(valores: list[float]) -> float:
        return sorted(valores)[len(valores) // 2]

    eixos = []
    for grupo in (a, b):
        meios = [(f.x0 + f.x1) / 2 for f in grupo]
        eixos.append(meio(meios))
        if max(abs(m - eixos[-1]) for m in meios) > 0.35 * espessura:
            return 0.0
    for lado in ("x0", "x1"):
        if abs(meio([getattr(f, lado) for f in a]) - meio([getattr(f, lado) for f in b])) < 0.8 * espessura:
            return 0.0
    return abs(eixos[0] - eixos[1]) / espessura


def _dividir_em_duas_colunas(linhas: list[Linha]) -> tuple[list[Linha], list[Linha]] | None:
    """Duas colunas de pelo menos 2 linhas cada, lado a lado (mesma altura na página), sem largura
    em comum. Uma linha que o OCR leu atravessando os dois balões ("away such a you wore", quando
    as frases ficam na mesma altura) é cortada no espaço entre as palavras mais perto do vão."""
    if len(linhas) < 4 or sum(1 for l in linhas if l.vertical) > len(linhas) / 2:
        return None
    espessura = sorted(l.espessura for l in linhas)[len(linhas) // 2]
    folga = 0.25 * espessura
    melhor: tuple[int, float, float, list[Linha], list[Linha], list[Linha]] | None = None
    for limite in sorted({l.x1 for l in linhas}):
        esquerda = [l for l in linhas if l.x1 <= limite + folga]
        corte_esq = max(l.x1 for l in esquerda)
        resto = [l for l in linhas if l.x1 > limite + folga]
        direita = [l for l in resto if l.x0 >= corte_esq - folga]
        meio = [l for l in resto if l.x0 < corte_esq - folga]
        if len(esquerda) < 2 or len(direita) < 2:
            continue
        corte_dir = min(l.x0 for l in direita)
        if not _lado_a_lado(esquerda, direita):
            continue
        # Balões em diagonal: a linha comprida do pé (ou do topo) de um balão passa por baixo do
        # outro, mas fica fora da altura dele. Vai para o lado onde está o meio dela.
        sobra = []
        for linha in meio:
            centro = (linha.x0 + linha.x1) / 2
            if centro > corte_esq and _fora_da_altura(linha, esquerda, folga):
                direita.append(linha)
            elif centro < corte_dir and _fora_da_altura(linha, direita, folga):
                esquerda.append(linha)
            else:
                sobra.append(linha)
        meio = sobra
        if meio:
            # Só com um vão de verdade entre as colunas, e cada linha do meio passando de um lado
            # ao outro do vão (senão não é o caso dos balões grudados).
            if corte_dir - corte_esq < 0.5 * espessura or len(meio) > (len(esquerda) + len(direita)) / 2:
                continue
            if any(l.x0 >= corte_esq or l.x1 <= corte_dir for l in meio):
                continue
        # Melhor: sem linha para cortar e com o maior vão entre as colunas.
        nota = (0 if meio else 1, corte_dir - corte_esq)
        if melhor is None or nota > melhor[:2]:
            melhor = (*nota, (corte_esq + corte_dir) / 2, esquerda, direita, meio)
    if melhor is None:
        return None
    _, _, corte, esquerda, direita, meio = melhor
    for linha in meio:
        pedacos = _cortar_linha(linha, corte)
        if pedacos is None:
            return None
        esquerda.append(pedacos[0])
        direita.append(pedacos[1])
    return esquerda, direita


def _lado_a_lado(a: list[Linha], b: list[Linha]) -> bool:
    """As duas colunas ocupam a mesma altura da página (pelo menos metade da menor)."""
    ay0, ay1 = min(l.y0 for l in a), max(l.y1 for l in a)
    by0, by1 = min(l.y0 for l in b), max(l.y1 for l in b)
    return min(ay1, by1) - max(ay0, by0) >= 0.5 * min(ay1 - ay0, by1 - by0)


def _fora_da_altura(linha: Linha, coluna: list[Linha], folga: float) -> bool:
    """A linha fica toda abaixo ou toda acima da coluna."""
    return linha.y0 >= max(l.y1 for l in coluna) - folga or linha.y1 <= min(l.y0 for l in coluna) + folga


def _cortar_linha(linha: Linha, x: float) -> tuple[Linha, Linha] | None:
    """Corta uma linha horizontal em x, no espaço entre palavras mais perto da posição
    proporcional (as letras têm larguras parecidas). None se não houver espaço por perto."""
    texto = linha.texto
    posicao = (x - linha.x0) / linha.largura * len(texto)
    espacos = [i for i, c in enumerate(texto) if c == " "]
    if not espacos:
        return None
    i = min(espacos, key=lambda e: abs(e - posicao))
    if abs(i - posicao) > max(2.0, 0.15 * len(texto)):
        return None
    antes, depois = texto[:i].strip(), texto[i + 1 :].strip()
    if not antes or not depois:
        return None
    y0, y1 = linha.y0, linha.y1
    return (
        Linha(antes, linha.confianca, [[linha.x0, y0], [x, y0], [x, y1], [linha.x0, y1]]),
        Linha(depois, linha.confianca, [[x, y0], [linha.x1, y0], [linha.x1, y1], [x, y1]]),
    )


def _montar_bloco(linhas: list[Linha], idioma: str) -> BlocoDetectado:
    verticais = sum(1 for l in linhas if l.vertical)
    vertical = verticais > len(linhas) / 2
    if vertical:
        # Colunas verticais (japonês/chinês) são lidas da direita para a esquerda.
        linhas = sorted(linhas, key=lambda l: -(l.x0 + l.x1) / 2)
    else:
        linhas = sorted(linhas, key=lambda l: ((l.y0 + l.y1) / 2, l.x0))
    separador = "" if idioma in _SEM_ESPACO else " "
    x0 = min(l.x0 for l in linhas)
    y0 = min(l.y0 for l in linhas)
    x1 = max(l.x1 for l in linhas)
    y1 = max(l.y1 for l in linhas)
    return BlocoDetectado(
        x=int(x0),
        y=int(y0),
        largura=int(round(x1 - x0)),
        altura=int(round(y1 - y0)),
        texto=separador.join(l.texto for l in linhas),
        confianca=round(min(l.confianca for l in linhas), 3),
        vertical=vertical,
        linhas=linhas,
    )


def _sobreposicao_relativa(a: Linha, b: Linha) -> float:
    """Quanto da menor linha está dentro da outra (0 a 1)."""
    largura = min(a.x1, b.x1) - max(a.x0, b.x0)
    altura = min(a.y1, b.y1) - max(a.y0, b.y0)
    if largura <= 0 or altura <= 0:
        return 0.0
    menor = min(a.largura * a.altura, b.largura * b.altura) or 1
    return largura * altura / menor


def remover_repetidas(linhas: list[Linha]) -> list[Linha]:
    """Nas faixas sobrepostas dos pedaços, a mesma linha aparece duas vezes: fica a maior."""
    escolhidas: list[Linha] = []
    for linha in sorted(linhas, key=lambda l: -(l.largura * l.altura)):
        if all(_sobreposicao_relativa(linha, outra) < 0.5 for outra in escolhidas):
            escolhidas.append(linha)
    return escolhidas


def faixas_de_leitura(largura: int, altura: int) -> list[tuple[int, int]]:
    """Divide páginas muito altas em faixas sobrepostas (topo, base)."""
    altura_faixa = max(2 * largura, 1600)
    if altura <= altura_faixa * 1.15:
        return [(0, altura)]
    passo = int(altura_faixa * (1 - _SOBREPOSICAO))
    faixas = []
    topo = 0
    while True:
        base = min(topo + altura_faixa, altura)
        faixas.append((topo, base))
        if base >= altura:
            return faixas
        topo += passo


# ---------- Motor de OCR ----------

class LeitorDeTexto:
    """Mantém um motor do RapidOCR carregado por vez (economiza memória) e
    garante que só uma leitura rode por vez."""

    def __init__(self) -> None:
        self.trava = threading.Lock()
        self._idioma_carregado: str | None = None
        self._motor = None

    def _obter_motor(self, idioma: str):
        if idioma not in IDIOMAS:
            raise ErroImportacao(f"Idioma não suportado: {idioma}.")
        if self._idioma_carregado == idioma and self._motor is not None:
            return self._motor

        from rapidocr import RapidOCR
        from rapidocr.utils.typings import LangDet, LangRec, ModelType, OCRVersion

        reconhecimento = {
            "ja": (LangRec.JAPAN, OCRVersion.PPOCRV6, ModelType.SMALL),
            "zh": (LangRec.CH, OCRVersion.PPOCRV6, ModelType.SMALL),
            "en": (LangRec.EN, OCRVersion.PPOCRV6, ModelType.SMALL),
            "ko": (LangRec.KOREAN, OCRVersion.PPOCRV5, ModelType.MOBILE),
        }[idioma]
        self._motor = None  # libera o motor anterior antes de carregar outro
        try:
            self._motor = RapidOCR(
                params={
                    "Global.log_level": "error",
                    # Texto de mangá nunca vem de cabeça para baixo; o classificador de
                    # rotação errava em frases curtas.
                    "Global.use_cls": False,
                    "Global.max_side_len": 4000,
                    "Global.text_score": _CONFIANCA_MINIMA,
                    "Det.lang_type": LangDet.CH,
                    "Det.ocr_version": OCRVersion.PPOCRV6,
                    "Det.model_type": ModelType.SMALL,
                    "Rec.lang_type": reconhecimento[0],
                    "Rec.ocr_version": reconhecimento[1],
                    "Rec.model_type": reconhecimento[2],
                }
            )
        except Exception as erro:
            raise ErroImportacao(
                "Não consegui preparar o leitor de texto. Na primeira vez ele precisa de internet "
                "para baixar os modelos."
            ) from erro
        self._idioma_carregado = idioma
        return self._motor

    def preparar(self, idioma: str) -> None:
        """Carrega (e baixa, se preciso) o motor do idioma. Chamar com a trava adquirida."""
        self._obter_motor(idioma)

    def _ler_linhas(self, imagem: Image.Image, idioma: str, deslocamento=(0, 0)) -> list[Linha]:
        resultado = self._obter_motor(idioma)(imagem)
        if resultado.boxes is None or not resultado.txts:
            return []
        dx, dy = deslocamento
        linhas = []
        for caixa, texto, confianca in zip(resultado.boxes, resultado.txts, resultado.scores):
            texto = (texto or "").strip()
            if not texto or confianca < _CONFIANCA_MINIMA:
                continue
            linhas.append(
                Linha(
                    texto=texto,
                    confianca=float(confianca),
                    caixa=[[float(x) + dx, float(y) + dy] for x, y in caixa],
                )
            )
        return linhas

    def ler_pagina(self, caminho: Path, idioma: str) -> list[BlocoDetectado]:
        """Lê uma página inteira. Chamar com a trava adquirida."""
        with Image.open(caminho) as original:
            imagem = original.convert("RGB")
        largura, altura = imagem.size
        linhas: list[Linha] = []
        faixas = faixas_de_leitura(largura, altura)
        for topo, base in faixas:
            pedaco = imagem.crop((0, topo, largura, base))
            linhas.extend(self._ler_linhas(pedaco, idioma, (0, topo)))
        if len(faixas) > 1:
            linhas = remover_repetidas(linhas)
        return agrupar_em_blocos(linhas, idioma)

    def ler_regiao(
        self, caminho: Path, idioma: str, x: int, y: int, largura: int, altura: int
    ) -> BlocoDetectado:
        """Lê só uma área escolhida pela usuária; tudo vira um bloco só. Chamar com a trava."""
        with Image.open(caminho) as original:
            imagem = original.convert("RGB")
        margem = 6
        caixa = (
            max(0, x - margem),
            max(0, y - margem),
            min(imagem.width, x + largura + margem),
            min(imagem.height, y + altura + margem),
        )
        linhas = self._ler_linhas(imagem.crop(caixa), idioma, (caixa[0], caixa[1]))
        if linhas:
            bloco = _montar_bloco(linhas, idioma)
            texto, confianca, vertical = bloco.texto, bloco.confianca, bloco.vertical
        else:
            texto, confianca, vertical = "", 0.0, altura > 1.5 * largura
        # A área desenhada pela usuária é mantida como está.
        return BlocoDetectado(x, y, largura, altura, texto, confianca, vertical, linhas)


leitor = LeitorDeTexto()

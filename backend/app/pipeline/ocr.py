"""Reconhecimento de texto (OCR) das páginas.

Usa o RapidOCR (modelos PP-OCR em ONNX, leves para rodar na CPU):
- Detecção: PP-OCRv6 (serve para todos os idiomas).
- Leitura: PP-OCRv6 para japonês, chinês e inglês; PP-OCRv5 coreano para coreano.

O OCR encontra *linhas* de texto; aqui elas são agrupadas em *blocos* (um balão ou uma
área de texto) e colocadas na ordem de leitura.

Os modelos são baixados da internet na primeira vez que cada idioma é usado.
"""

import functools
import threading
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from app.pipeline.importacao import ErroImportacao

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

    blocos = [_montar_bloco(grupo, idioma) for grupo in grupos.values()]
    return ordenar_blocos(blocos, idioma)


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


def ordenar_blocos(blocos: list[BlocoDetectado], idioma: str) -> list[BlocoDetectado]:
    """De cima para baixo; blocos lado a lado seguem a direção de leitura
    (direita→esquerda no mangá japonês, esquerda→direita nos demais)."""

    def comparar(a: BlocoDetectado, b: BlocoDetectado) -> float:
        sobreposicao = min(a.y + a.altura, b.y + b.altura) - max(a.y, b.y)
        if sobreposicao > 0.5 * min(a.altura, b.altura):
            if idioma == "ja":
                return (b.x + b.largura) - (a.x + a.largura)
            return a.x - b.x
        return a.y - b.y

    return sorted(blocos, key=functools.cmp_to_key(comparar))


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

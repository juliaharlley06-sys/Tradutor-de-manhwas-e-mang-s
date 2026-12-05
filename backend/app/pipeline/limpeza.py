"""Limpeza das páginas: apaga o texto original e reconstrói o fundo.

Para cada área de texto:
1. monta a máscara a partir das linhas lidas pelo OCR (ou do retângulo do bloco), um pouco alargada
   para pegar a borda suave das letras;
2. olha o "anel" de pixels em volta da máscara. Se o fundo for liso (o branco de um balão), pinta
   a máscara com essa cor: rápido e sem nenhum borrão;
3. se não for liso (texto sobre desenho, retícula, degradê), usa o LaMa treinado em mangá/anime
   (ONNX na CPU) só num recorte em volta do texto, e cola de volta só os pixels da máscara.

A imagem original nunca é alterada: o resultado é salvo em outro arquivo.
"""

import json
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from app.core.config import MODELOS_DIR
from app.pipeline.importacao import ErroImportacao
from app.pipeline.marcas import e_marca_dagua

REPOSITORIO = "ogkalu/lama-manga-onnx-dynamic"
REVISAO = "ee4ed4a8447b6730fc41d34f90876b6c48af925a"  # versão fixa, conferida (licença Apache 2.0)
ARQUIVO = "lama-manga-dynamic.onnx"
PASTA = MODELOS_DIR / "lama-manga-onnx-dynamic"
TAMANHO_DOWNLOAD = "200 MB"

MAIOR_LADO_LAMA = 1024  # recortes maiores são reduzidos antes do LaMa (memória e tempo)
TOLERANCIA_FUNDO_LISO = 18  # diferença de cor aceita no anel para considerar o fundo liso


@dataclass
class AreaDeTexto:
    """Uma área a apagar: as linhas do OCR (4 cantos cada) ou só o retângulo."""

    x: int
    y: int
    largura: int
    altura: int
    linhas: list[list[list[float]]] = field(default_factory=list)

    @classmethod
    def do_bloco(cls, x: int, y: int, largura: int, altura: int, linhas_json: str) -> "AreaDeTexto":
        try:
            linhas = [l["caixa"] for l in json.loads(linhas_json or "[]") if l.get("caixa")]
        except (json.JSONDecodeError, TypeError, KeyError):
            linhas = []
        return cls(x, y, largura, altura, linhas)


@dataclass
class ResultadoLimpeza:
    imagem: Image.Image
    lisas: int = 0  # áreas pintadas com a cor do fundo
    reconstruidas: int = 0  # áreas reconstruídas pelo LaMa


def esta_baixado() -> bool:
    return (PASTA / ARQUIVO).exists()


# ---------- O que apagar ----------

_PONTUACAO_DE_FALA = set(".!?…。！？、,~―—")


def parece_desenho(texto: str, confianca: float, editado: bool) -> bool:
    """O OCR às vezes lê pedaços do desenho como texto ("公", "ju", "****", "000").
    Esses não são apagados automaticamente, para não mexer na arte."""
    if editado:  # criado ou corrigido pela usuária: é texto de verdade
        return False
    texto = texto.strip()
    if not texto or confianca < 0.7:
        return True
    letras = sum(c.isalpha() for c in texto)
    digitos = sum(c.isdigit() for c in texto)
    tem_pontuacao = any(c in _PONTUACAO_DE_FALA for c in texto)
    if letras == 0:
        # "..." e "?!" são falas de verdade; números e símbolos soltos costumam ser desenho.
        return digitos > 0 or not tem_pontuacao
    return letras <= 2 and not tem_pontuacao


def sera_apagado(apagar: bool | None, texto: str, confianca: float, editado: bool) -> bool:
    """A escolha da usuária vale mais. No automático, ficam no desenho os pedaços do desenho lidos
    por engano e as marcas d'água / créditos (que não são traduzidos)."""
    if apagar is not None:
        return apagar
    return not parece_desenho(texto, confianca, editado) and not e_marca_dagua(texto)


# ---------- Máscara ----------

def _altura_tipica(area: AreaDeTexto) -> float:
    if not area.linhas:
        return min(area.altura, area.largura) / 2
    alturas = []
    for caixa in area.linhas:
        xs = [p[0] for p in caixa]
        ys = [p[1] for p in caixa]
        alturas.append(min(max(xs) - min(xs), max(ys) - min(ys)))  # linhas verticais também
    return float(np.median(alturas))


def mascara_da_area(area: AreaDeTexto, largura: int, altura: int, folga: float = 0.15) -> np.ndarray:
    """Máscara (uint8, 255 = apagar) do tamanho da página.

    `folga` alarga a máscara em proporção à altura das letras: o OCR marca a linha bem justa,
    e a borda das letras é suave (ou tem contorno grosso).
    """
    mascara = np.zeros((altura, largura), np.uint8)
    if area.linhas:
        for caixa in area.linhas:
            cv2.fillPoly(mascara, [np.round(np.array(caixa)).astype(np.int32)], 255)
    else:
        cv2.rectangle(mascara, (area.x, area.y), (area.x + area.largura - 1, area.y + area.altura - 1), 255, -1)
    raio = int(max(2, min(24, round(_altura_tipica(area) * folga))))
    nucleo = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * raio + 1, 2 * raio + 1))
    return cv2.dilate(mascara, nucleo)


def _anel(mascara: np.ndarray, raio: int) -> np.ndarray:
    nucleo = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * raio + 1, 2 * raio + 1))
    return cv2.dilate(mascara, nucleo) & ~mascara


def _acertar_cor(novo: np.ndarray, original: np.ndarray, mascara: np.ndarray) -> np.ndarray:
    """Corrige a diferença de tom da reconstrução comparando com o anel em volta da máscara
    (evita o "retângulo mais claro" em fundos com degradê ou textura fina)."""
    anel = _anel(mascara, 6) > 0
    if anel.sum() < 20:
        return novo
    diferenca = original[anel].astype(np.float32).mean(axis=0) - novo[anel].astype(np.float32).mean(axis=0)
    return np.clip(novo.astype(np.float32) + diferenca, 0, 255).astype(np.uint8)


def _caixa_da_mascara(mascara: np.ndarray) -> tuple[int, int, int, int] | None:
    ys, xs = np.nonzero(mascara)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


# ---------- Fundo liso ----------

def cor_do_fundo_liso(pixels: np.ndarray, mascara: np.ndarray) -> np.ndarray | None:
    """Se o anel em volta da máscara for de uma cor só, devolve essa cor; senão, None."""
    anel = _anel(mascara, max(4, int(min(mascara.shape) * 0.02)))
    cores = pixels[anel > 0]
    if len(cores) < 20:
        return None
    mediana = np.median(cores, axis=0)
    distancia = np.abs(cores.astype(np.int16) - mediana.astype(np.int16)).max(axis=1)
    if np.mean(distancia <= TOLERANCIA_FUNDO_LISO) >= 0.97:
        return mediana.astype(np.uint8)
    return None


def preencher_fundo_liso(recorte: np.ndarray, mascara: np.ndarray) -> np.ndarray:
    """Preenche a máscara com um degradê suave calculado a partir do anel em volta
    (superfície de 2º grau por canal). Acompanha o leve degradê dos balões sem manchas."""
    anel = _anel(mascara, max(4, int(min(mascara.shape) * 0.02))) > 0
    ys, xs = np.nonzero(anel)
    cores = recorte[anel].astype(np.float32)
    mediana = np.median(cores, axis=0)
    confiaveis = np.abs(cores - mediana).max(axis=1) <= TOLERANCIA_FUNDO_LISO  # ignora sujeira no anel
    xs, ys, cores = xs[confiaveis], ys[confiaveis], cores[confiaveis]
    escala = float(max(mascara.shape))

    def termos(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        x, y = x / escala, y / escala
        return np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], axis=1)

    coeficientes, *_ = np.linalg.lstsq(termos(xs.astype(np.float32), ys.astype(np.float32)), cores, rcond=None)
    my, mx = np.nonzero(mascara)
    novo = recorte.copy()
    valores = termos(mx.astype(np.float32), my.astype(np.float32)) @ coeficientes
    novo[my, mx] = np.clip(np.round(valores), 0, 255).astype(np.uint8)
    return novo


# ---------- LaMa ----------

class Reconstrutor:
    def __init__(self) -> None:
        self.trava = threading.Lock()
        self._sessao = None

    def baixar(self, ao_avisar: Callable[[str], None] = lambda _m: None) -> None:
        if esta_baixado():
            return
        ao_avisar(f"Baixando o modelo de limpeza (só na primeira vez, cerca de {TAMANHO_DOWNLOAD})…")
        try:
            from huggingface_hub import snapshot_download

            snapshot_download(repo_id=REPOSITORIO, revision=REVISAO, local_dir=PASTA, allow_patterns=[ARQUIVO])
        except Exception as erro:  # noqa: BLE001
            raise ErroImportacao(
                "Não consegui baixar o modelo de limpeza. Confira a internet e tente de novo."
            ) from erro

    def carregar(self) -> None:
        if self._sessao is None:
            import onnxruntime as ort

            self._sessao = ort.InferenceSession(str(PASTA / ARQUIVO), providers=["CPUExecutionProvider"])

    def descarregar(self) -> None:
        self._sessao = None

    def reconstruir(self, recorte: np.ndarray, mascara: np.ndarray) -> np.ndarray:
        """recorte: RGB uint8 (h, w, 3); mascara: uint8 (h, w). Devolve o recorte reconstruído."""
        altura, largura = mascara.shape
        escala = min(1.0, MAIOR_LADO_LAMA / max(altura, largura))
        if escala < 1:
            novo = (max(8, round(largura * escala)), max(8, round(altura * escala)))
            imagem = cv2.resize(recorte, novo, interpolation=cv2.INTER_AREA)
            masc = cv2.resize(mascara, novo, interpolation=cv2.INTER_NEAREST)
        else:
            imagem, masc = recorte, mascara
        # O modelo pede lados múltiplos de 8: completa com a borda espelhada. A máscara é espelhada
        # junto; senão, perto da borda da página, o modelo veria letras no espelho e as copiaria.
        h, w = masc.shape
        ph, pw = (-h) % 8, (-w) % 8
        imagem = cv2.copyMakeBorder(imagem, 0, ph, 0, pw, cv2.BORDER_REFLECT)
        masc = cv2.copyMakeBorder(masc, 0, ph, 0, pw, cv2.BORDER_REFLECT)

        entrada = (imagem.astype(np.float32) / 255.0).transpose(2, 0, 1)[None]
        buraco = (masc > 0).astype(np.float32)[None, None]
        saida = self._sessao.run(None, {"image": entrada, "mask": buraco})[0][0]
        saida = np.clip(saida.transpose(1, 2, 0) * 255.0, 0, 255).astype(np.uint8)[:h, :w]
        if escala < 1:
            saida = cv2.resize(saida, (largura, altura), interpolation=cv2.INTER_CUBIC)
        return saida


reconstrutor = Reconstrutor()


# ---------- Página ----------

def limpar_pagina(caminho: Path, areas: list[AreaDeTexto], usar_lama: bool = True) -> ResultadoLimpeza:
    """Apaga o texto das áreas. Com usar_lama=False, o fundo não liso usa o inpaint simples do OpenCV.

    Com usar_lama=True, o reconstrutor precisa estar carregado (reconstrutor.carregar()).
    """
    try:
        with Image.open(caminho) as original:
            pixels = np.array(original.convert("RGB"))
    except OSError as erro:
        raise ErroImportacao(f"Não consegui abrir a imagem {caminho.name}.") from erro
    altura, largura = pixels.shape[:2]
    resultado = ResultadoLimpeza(imagem=None)  # type: ignore[arg-type]

    for area in areas:
        mascara = mascara_da_area(area, largura, altura)
        caixa = _caixa_da_mascara(mascara)
        if caixa is None:
            continue
        x0, y0, x1, y1 = caixa
        # Trabalha num recorte com margem (para enxergar o fundo em volta).
        margem = max(32, int(max(x1 - x0, y1 - y0) * 0.35))
        rx0, ry0 = max(0, x0 - margem), max(0, y0 - margem)
        rx1, ry1 = min(largura, x1 + margem), min(altura, y1 + margem)
        recorte = pixels[ry0:ry1, rx0:rx1]
        masc = mascara[ry0:ry1, rx0:rx1]

        if cor_do_fundo_liso(recorte, masc) is not None:
            novo = preencher_fundo_liso(recorte, masc)
            recorte[masc > 0] = novo[masc > 0]
            resultado.lisas += 1
            continue
        # Texto sobre desenho: máscara mais larga, para não sobrar o contorno das letras.
        masc = mascara_da_area(area, largura, altura, folga=0.3)[ry0:ry1, rx0:rx1]
        if usar_lama:
            novo = reconstrutor.reconstruir(recorte.copy(), masc)
        else:
            novo = cv2.inpaint(recorte, masc, 5, cv2.INPAINT_TELEA)
        novo = _acertar_cor(novo, recorte, masc)
        recorte[masc > 0] = novo[masc > 0]
        resultado.reconstruidas += 1

    resultado.imagem = Image.fromarray(pixels)
    return resultado

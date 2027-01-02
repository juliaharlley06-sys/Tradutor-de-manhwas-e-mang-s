"""Limpeza das páginas: apaga o texto original e reconstrói o fundo.

Para cada área de texto:
1. monta a máscara a partir das linhas lidas pelo OCR (ou do retângulo do bloco), um pouco alargada
   para pegar a borda suave das letras;
2. olha o "anel" de pixels em volta da máscara. Se o fundo for liso (o branco de um balão), pinta
   a máscara com essa cor: rápido e sem nenhum borrão;
3. se em volta das letras só há papel limpo, mas perto passa um traço (a borda de um balão pequeno),
   pinta só as letras (`so_as_letras`; se alguma encosta na borda, `letras_do_balao`);
4. se não for liso (texto sobre desenho, retícula, degradê), usa o LaMa treinado em mangá/anime
   (ONNX na CPU) só num recorte em volta do texto, e cola de volta só os pixels da máscara.

Antes de tudo, a faixa ou o selo de anúncio que o grupo de tradução colou entre os quadros some inteiro (anuncios.py).

A imagem original nunca é alterada: o resultado é salvo em outro arquivo.
"""

import json
import math
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from app.core.config import MODELOS_DIR
from app.pipeline import anuncios
from app.pipeline.importacao import ErroImportacao
from app.pipeline.marcas import de_outra_escrita, e_marca_dagua, idioma_do_contexto

REPOSITORIO = "ogkalu/lama-manga-onnx-dynamic"
REVISAO = "ee4ed4a8447b6730fc41d34f90876b6c48af925a"  # versão fixa, conferida (licença Apache 2.0)
ARQUIVO = "lama-manga-dynamic.onnx"
PASTA = MODELOS_DIR / "lama-manga-onnx-dynamic"
TAMANHO_DOWNLOAD = "200 MB"

MAIOR_LADO_LAMA = 1024  # recortes maiores são reduzidos antes do LaMa (memória e tempo)
# Versão das regras de "o que apagar". Ao subir, as páginas limpas com regras antigas são revistas
# quando o app abre (services/manutencao.py). 2 = marcas d'água e créditos passaram a ser apagados.
# 3 = "VISIT OUR WEBSITE" lido com erro ("VISIT QUR/GUR WEBSITE") também conta como marca d'água.
# 4 = balão pequeno e traço perto do texto ficam intactos (`so_as_letras`); só muda página de mangá.
REGRA_LIMPEZA = 4
TOLERANCIA_FUNDO_LISO = 18  # diferença de cor aceita no anel para considerar o fundo liso
FOLGA_MARCA_DAGUA = 0.6  # marcas d'água têm contorno e brilho: máscara bem mais larga


@dataclass
class AreaDeTexto:
    """Uma área a apagar: as linhas do OCR (4 cantos cada) ou só o retângulo."""

    x: int
    y: int
    largura: int
    altura: int
    linhas: list[list[list[float]]] = field(default_factory=list)
    # Marca d'água: letra estilizada (contorno grosso, brilho), apagada com mais folga.
    marca_dagua: bool = False
    letras: int = 0  # quantas o OCR leu (0 = não se sabe)
    anuncio: int = 0  # ver marcas.forca_do_anuncio

    @classmethod
    def do_bloco(
        cls, x: int, y: int, largura: int, altura: int, linhas_json: str, marca_dagua: bool = False, anuncio: int = 0
    ) -> "AreaDeTexto":
        try:
            lidas = [l for l in json.loads(linhas_json or "[]") if l.get("caixa")]
        except (json.JSONDecodeError, TypeError, AttributeError):
            lidas = []
        letras = sum(c.isalnum() for l in lidas for c in l.get("texto") or "")
        return cls(x, y, largura, altura, [l["caixa"] for l in lidas], marca_dagua, letras, anuncio)


@dataclass
class ResultadoLimpeza:
    imagem: Image.Image
    lisas: int = 0  # áreas pintadas com a cor do fundo
    reconstruidas: int = 0  # áreas reconstruídas pelo LaMa
    # Anúncios apagados inteiros:
    faixas: list[anuncios.Faixa] = field(default_factory=list)
    selos: list[anuncios.Selo] = field(default_factory=list)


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


def sera_apagado(
    apagar: bool | None, texto: str, confianca: float, editado: bool, sites: frozenset[str] = frozenset()
) -> bool:
    """A escolha da usuária vale mais. No automático: marcas d'água, endereços de site e créditos
    são sempre apagados (`sites` = nomes de site do capítulo, ver `marcas.sites_nos_textos`); os
    pedaços do desenho lidos por engano ficam, e o texto de outra escrita também (japonês numa obra
    em inglês: o título da capa, placas; o idioma vem com `sites`, ver `marcas.ContextoDoCapitulo`)."""
    if apagar is not None:
        return apagar
    if e_marca_dagua(texto, sites):
        return True
    if not editado and de_outra_escrita(texto, idioma_do_contexto(sites)):
        return False
    return not parece_desenho(texto, confianca, editado)


# ---------- Máscara ----------

def espessura_das_linhas(linhas: list[list[list[float]]]) -> float:
    """Espessura típica das linhas de texto (4 cantos cada): a altura; a largura, se vertical. Medida pelos lados
    da caixa, porque a linha pode ser inclinada."""

    def espessura(caixa: list[list[float]]) -> float:
        lados = [math.dist(caixa[i], caixa[(i + 1) % 4]) for i in range(4)]
        return min(lados[0] + lados[2], lados[1] + lados[3]) / 2

    return float(np.median([espessura(caixa) for caixa in linhas]))


def _altura_tipica(area: AreaDeTexto) -> float:
    return espessura_das_linhas(area.linhas) if area.linhas else min(area.altura, area.largura) / 2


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
    return cv2.dilate(mascara, _circulo(raio))


def _circulo(raio: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * raio + 1, 2 * raio + 1))


def _anel(mascara: np.ndarray, raio: int) -> np.ndarray:
    return cv2.dilate(mascara, _circulo(raio)) & ~mascara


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


# ---------- Só as letras ----------

def _so_ha_letras(letras: np.ndarray, tinta: np.ndarray, linhas: np.ndarray, altura_da_letra: float, todas: bool) -> bool:
    """As letras achadas são todas as do texto? Sobrar tinta no meio delas é letra encostada num traço.
    `todas`: já se achou tantas quantas o OCR leu."""

    def sobra(onde: np.ndarray) -> bool:
        dentro = tinta & (onde > 0)
        return not dentro.any() or (dentro & ~letras).sum() > 0.03 * dentro.sum()

    # Na beirada das linhas passa a borda do balão, quando o texto é inclinado: vale só o miolo.
    if not sobra(cv2.erode(linhas, _circulo(round(0.22 * altura_da_letra)))):
        return True
    # Num balão muito pequeno, a caixa da linha pega até o lado de fora dele: vale o contorno em volta das letras.
    contorno = cv2.convexHull(cv2.findNonZero(letras.astype(np.uint8)))
    return todas and not sobra(cv2.fillConvexPoly(np.zeros_like(linhas), contorno, 255))


def _papel_do_texto(pixels: np.ndarray, linhas: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """O papel (a cor de fundo mais comum nas linhas de texto) da imagem: onde ele está, os pedaços dele, e quanto de
    cada pedaço fica nas linhas. None = o texto não está em cima de papel."""
    dentro = pixels[linhas > 0].astype(np.int16)
    if len(dentro) < 20:
        return None
    grupos, quantos = np.unique(dentro // 16, axis=0, return_counts=True)
    cor = np.median(dentro[(dentro // 16 == grupos[quantos.argmax()]).all(axis=1)], axis=0)
    papel = (np.abs(pixels.astype(np.int16) - cor).max(axis=2) <= TOLERANCIA_FUNDO_LISO).astype(np.uint8)
    if papel[linhas > 0].mean() < 0.4:
        return None
    quantas, partes = cv2.connectedComponents(papel, connectivity=4)
    contagem = np.bincount(partes[linhas > 0], minlength=quantas)
    contagem[0] = 0  # o que não é papel
    return papel, partes, contagem


def _sem_buracos(livre: np.ndarray) -> np.ndarray:
    contornos, _ = cv2.findContours(livre, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    return cv2.drawContours(np.zeros_like(livre), contornos, -1, 1, cv2.FILLED)


def so_as_letras(
    recorte: np.ndarray,
    mascara: np.ndarray,
    linhas: np.ndarray,
    altura_da_letra: float,
    quantas_lidas: int = 0,
    na_borda: tuple[bool, bool, bool, bool] = (False,) * 4,
) -> np.ndarray | None:
    """Máscara só das letras, quando em volta delas só há papel limpo, mas perto passa um traço (a borda do balão
    que o texto quase enche, a borda do quadro). Reconstruir a área toda apagaria ou borraria esse traço.

    `linhas`: a máscara justa das linhas de texto. `quantas_lidas`: as letras que o OCR leu. `na_borda`: os
    lados do recorte (cima, baixo, esquerda, direita) que são a borda da página. None = o texto está mesmo
    em cima do desenho: letra encostada num traço, retícula, ou letra com contorno próprio.
    """
    achado = _papel_do_texto(recorte, linhas)
    if achado is None:
        return None
    papel, partes, contagem = achado
    maior = int(contagem.argmax())
    if contagem[maior] < 0.8 * contagem.sum():
        return None
    livre = (partes == maior).astype(np.uint8)
    ilhas = _sem_buracos(livre) & (1 - livre)
    # Letra = ilha no papel que cabe na máscara (ou a enfeitada, que passa dela, mas fica quase toda na linha).
    quantas, marcas = cv2.connectedComponents(ilhas, connectivity=8)
    area = np.bincount(marcas.ravel(), minlength=quantas)
    e_letra = (np.bincount(marcas[mascara > 0], minlength=quantas) >= 0.98 * area) | (
        np.bincount(marcas[linhas > 0], minlength=quantas) >= 0.5 * area
    )
    e_letra[0] = False
    pontinhos = e_letra & (area <= (0.12 * altura_da_letra) ** 2 + 4)
    todas = 0 < 0.8 * quantas_lidas <= (e_letra & ~pontinhos).sum()
    if not e_letra.any() or not _so_ha_letras(e_letra[marcas], papel == 0, linhas, altura_da_letra, todas):
        return None
    # Pontinhos longe das letras são retícula (perto delas, só sujeira da imagem comprimida).
    longe = cv2.dilate((e_letra & ~pontinhos)[marcas].astype(np.uint8), np.ones((9, 9), np.uint8)) == 0
    if len(np.unique(marcas[longe & pontinhos[marcas]])) > 5 + (e_letra & ~pontinhos).sum():
        return None
    letras = cv2.dilate(e_letra[marcas].astype(np.uint8), np.ones((5, 5), np.uint8))
    em_volta = (cv2.dilate(letras, _circulo(max(4, round(0.2 * altura_da_letra)))) > 0) & (letras == 0)
    # Papel que não sai do recorte é balão, e a borda dele pode passar bem perto das letras. No papel aberto, traço
    # tão perto assim quer dizer letra com contorno próprio em cima do desenho.
    lados = (livre[0], livre[-1], livre[:, 0], livre[:, -1])
    aberto = any(lado.any() and not borda for lado, borda in zip(lados, na_borda, strict=True))
    if livre[em_volta].mean() < (0.93 if aberto else 0.65):
        return None
    return letras * 255


def letras_do_balao(
    pixels: np.ndarray, mascara: np.ndarray, linhas: np.ndarray, altura_da_letra: float, outros: np.ndarray
) -> np.ndarray | None:
    """Máscara das letras de um balão fechado, mesmo com alguma encostada na borda. O reconstrutor via a borda e o
    desenho dos dois lados, e continuava o desenho por dentro do balão (um balão branco virava uma faixa escura).

    `pixels`: a página em volta do texto, com folga para o balão inteiro caber. `outros`: onde há outros textos.
    None = não é um balão fechado, ou há desenho dentro dele.
    """
    caixa = _caixa_da_mascara(mascara)
    achado = _papel_do_texto(pixels, linhas)
    if caixa is None or achado is None:
        return None
    papel, partes, contagem = achado
    maior = int(contagem.argmax())
    livre = (partes == maior).astype(np.uint8)
    if any(lado.any() for lado in (livre[0], livre[-1], livre[:, 0], livre[:, -1])):
        return None
    balao = _sem_buracos(livre)
    # Daqui em diante, só o que está perto do texto.
    perto = round(0.6 * altura_da_letra) + 8
    x0, y0, x1, y1 = caixa
    recorte = np.s_[max(0, y0 - perto) : y1 + perto, max(0, x0 - perto) : x1 + perto]
    papel, partes, livre, balao = papel[recorte], partes[recorte], livre[recorte], balao[recorte]
    mascara, linhas, outros = mascara[recorte], linhas[recorte], outros[recorte]

    # A letra encostada na borda é um traço fino que entra no papel: fechar o papel a cobre, e a borda fica (do outro
    # lado dela não há papel do balão). O miolo dela ("D", "O") é papel preso, com o balão logo depois do traço; os
    # furinhos da retícula do lado de fora são bem menores.
    fino = _circulo(max(3, round(0.2 * altura_da_letra)))
    tamanho = np.bincount(partes.ravel(), minlength=len(contagem))
    menor = max(6, (0.15 * altura_da_letra) ** 2)
    presos = np.flatnonzero((contagem >= 0.95 * np.maximum(tamanho, menor)) & (contagem <= altura_da_letra**2))
    for preso in presos[presos != maior][:60]:
        miolo = (partes == preso).astype(np.uint8)
        volta = (cv2.dilate(miolo, _circulo(max(4, round(0.3 * altura_da_letra)))) > 0) & (miolo == 0) & (papel > 0)
        if livre[volta].sum() > 0.5 * volta.sum():
            balao = balao | miolo
    balao = balao | cv2.morphologyEx(balao & papel, cv2.MORPH_CLOSE, fino)

    # Em volta do balão há uma linha (ou um fundo escuro) sem falhas. O contorno branco de uma letra escrita em cima
    # do desenho também é papel fechado, mas em volta dele há retícula, com partes claras.
    cor = np.median(pixels[recorte][livre > 0], axis=0)
    contraste = np.abs(pixels[recorte].astype(np.int16) - cor).max(axis=2).astype(np.float32)
    na_borda = (cv2.dilate(balao, np.ones((3, 3), np.uint8)) > 0) & (balao == 0)
    if (cv2.dilate(contraste, np.ones((3, 3), np.uint8))[na_borda] < 90).sum() > 0.025 * na_borda.sum():
        return None

    escuro = papel == 0
    quantas, marcas, medidas, _ = cv2.connectedComponentsWithStats((escuro & (balao > 0)).astype(np.uint8), connectivity=8)
    area = medidas[:, cv2.CC_STAT_AREA]
    lado = medidas[:, [cv2.CC_STAT_WIDTH, cv2.CC_STAT_HEIGHT]].max(axis=1)
    e_letra = (np.bincount(marcas[mascara > 0], minlength=quantas) >= 0.95 * area) & (
        (np.bincount(marcas[linhas > 0], minlength=quantas) >= 0.5 * area) | (lado <= 0.5 * altura_da_letra)
    )
    e_letra[0] = False
    letras = e_letra[marcas]
    # No meio das linhas só pode sobrar o encontro das letras com a borda. Uma linha que ficaria quase toda está fora
    # do balão ("HEHE" ao lado da fala).
    quantas, qual = cv2.connectedComponents(cv2.erode(linhas, _circulo(round(0.22 * altura_da_letra))))
    tinta, sobra = (np.bincount(qual[onde], minlength=quantas)[1:] for onde in (escuro, escuro & ~letras))
    if not letras.any() or sobra.sum() > 0.2 * tinta.sum() or (sobra > 0.35 * tinta).any():
        return None
    # Mais tinta em volta: umas poucas soltas são letras que não foram lidas ("..."); um traço comprido ou muitos
    # pontos são desenho, e aí o reconstrutor continua melhor.
    em_volta = np.unique(marcas[(cv2.dilate(mascara, _circulo(perto - 8)) > 0) & (outros == 0) & ~letras])
    em_volta = em_volta[em_volta > 0]
    muitos = len(em_volta) > 8 and area[em_volta].sum() > 0.08 * letras.sum()
    if muitos or (lado[em_volta] > 1.3 * altura_da_letra).any():
        return None
    larga = cv2.dilate(letras.astype(np.uint8), np.ones((5, 5), np.uint8)) & balao
    larga[escuro & ~letras] = 0  # a borda do balão fica inteira
    inteira = np.zeros(pixels.shape[:2], np.uint8)
    inteira[recorte] = larga * 255
    return inteira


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

def _abrir(caminho: Path) -> np.ndarray:
    try:
        with Image.open(caminho) as imagem:
            return np.array(imagem.convert("RGB"))
    except OSError as erro:
        raise ErroImportacao(f"Não consegui abrir a imagem {caminho.name}.") from erro


def _textos_na_pagina(areas: list[AreaDeTexto]) -> list[anuncios.TextoNaPagina]:
    sem_contar = 10_000  # letras: o que não se sabe quanto tem protege a faixa
    return [
        anuncios.TextoNaPagina(
            a.y, a.y + a.altura, a.letras or sem_contar * (not a.marca_dagua), a.marca_dagua, a.anuncio, a.x, a.x + a.largura
        )
        for a in areas
    ]


def anuncios_apagados_como_hoje(original: Path, limpa: Path, areas: list[AreaDeTexto]) -> bool:
    """A página já limpa tem apagadas as mesmas faixas que a regra de hoje apagaria? (Sem as imagens, não há o que refazer.)"""
    if not original.exists() or not limpa.exists():
        return True
    linhas = anuncios.Linhas.da_imagem(_abrir(original))
    depois, _ = anuncios.variacao_e_cor(_abrir(limpa))
    hoje = np.zeros(len(linhas), bool)
    for faixa in anuncios.faixas(linhas, _textos_na_pagina(areas)):
        hoje[faixa.topo : faixa.fundo] = True
    conferir = linhas.variacao > anuncios.LINHA_LISA
    for area in areas:
        if not area.marca_dagua:  # a fala some de qualquer jeito, e num espaço branco as linhas dela ficam lisas
            conferir[max(0, area.y - area.altura) : area.y + 2 * area.altura] = False
    return len(linhas) == len(depois) and (((depois == 0) ^ hoje) & conferir).sum() <= 0.03 * linhas.largura


def _letras_do_balao_na_pagina(
    pixels: np.ndarray, area: AreaDeTexto, textos: np.ndarray, caixa: tuple[int, int, int, int]
) -> np.ndarray | None:
    """`letras_do_balao` numa janela em que o balão inteiro caiba (ele pode ser bem mais alto que o texto)."""
    altura, largura = pixels.shape[:2]
    x0, y0, x1, y1 = caixa
    folga = max(400, 2 * max(x1 - x0, y1 - y0))
    janela = np.s_[max(0, y0 - folga) : y1 + folga, max(0, x0 - folga) : x1 + folga]
    larga = mascara_da_area(area, largura, altura, folga=0.3)[janela]
    justa = mascara_da_area(area, largura, altura, folga=0)[janela]
    letras = letras_do_balao(pixels[janela], larga, justa, _altura_tipica(area), textos[janela] & ~larga)
    if letras is None:
        return None
    pagina = np.zeros((altura, largura), np.uint8)
    pagina[janela] = letras
    return pagina


def limpar_pagina(
    caminho: Path,
    areas: list[AreaDeTexto],
    usar_lama: bool = True,
    ficam: list[AreaDeTexto] = (),
    falas: list[AreaDeTexto] = (),
) -> ResultadoLimpeza:
    """Apaga o texto das áreas, e inteiros os anúncios que o grupo colou na página. Com usar_lama=False, o fundo não liso
    usa o inpaint simples do OpenCV.

    `ficam`: o que o OCR leu e continua no desenho. A máscara de um som grande tem folga, e comia o rabisco ao lado.
    `falas`: o texto da história, quando ele não é para apagar (o capítulo já está em português).

    Com usar_lama=True, o reconstrutor precisa estar carregado (reconstrutor.carregar()).
    """
    pixels = _abrir(caminho)
    altura, largura = pixels.shape[:2]
    resultado = ResultadoLimpeza(imagem=None)  # type: ignore[arg-type]

    if any(area.marca_dagua for area in areas):
        linhas = anuncios.Linhas.da_imagem(pixels)
        resultado.faixas = list(anuncios.faixas(linhas, _textos_na_pagina([*areas, *falas])))
        for faixa in resultado.faixas:
            pixels[faixa.topo : faixa.fundo] = faixa.cor
        soltos = [a for a in [*areas, *falas, *ficam] if not any(f.tem(a.y, a.y + a.altura) for f in resultado.faixas)]
        resultado.selos = anuncios.selos(pixels, linhas, _textos_na_pagina(soltos))
        for selo in resultado.selos:
            pixels[selo.topo : selo.fundo, selo.esquerda : selo.direita] = selo.cor

    def juntas(quais: list[AreaDeTexto]) -> np.ndarray:
        todas = np.zeros((altura, largura), bool)
        for uma in quais:
            todas |= mascara_da_area(uma, largura, altura) > 0
        return todas

    desenho, historia = juntas(ficam), juntas(falas)
    textos: np.ndarray | None = None  # onde há texto na página (montado só quando precisa)

    for area in areas:
        x1, y1 = area.x + area.largura, area.y + area.altura
        if any(f.tem(area.y, y1) for f in resultado.faixas) or any(s.tem(area.x, area.y, x1, y1) for s in resultado.selos):
            continue  # já sumiu junto com o anúncio
        mascara = mascara_da_area(area, largura, altura, folga=0.3 if area.marca_dagua else 0.15)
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
        justa = mascara_da_area(area, largura, altura, folga=0)[ry0:ry1, rx0:rx1]
        # Em volta de uma marca d'água, o que sobra (o logotipo) pode ir junto.
        intocado = desenho[ry0:ry1, rx0:rx1] & (justa == 0) & (not area.marca_dagua) | historia[ry0:ry1, rx0:rx1]

        if cor_do_fundo_liso(recorte, masc) is not None:
            novo = preencher_fundo_liso(recorte, masc)
            masc[intocado] = 0
            recorte[masc > 0] = novo[masc > 0]
            resultado.lisas += 1
            continue
        # Texto sobre desenho: máscara mais larga, para não sobrar o contorno das letras (e mais
        # ainda nas marcas d'água, com contorno e brilho).
        folga = FOLGA_MARCA_DAGUA if area.marca_dagua else 0.3
        masc = mascara_da_area(area, largura, altura, folga=folga)[ry0:ry1, rx0:rx1]
        na_borda = (ry0 == 0, ry1 == altura, rx0 == 0, rx1 == largura)
        letras = so_as_letras(recorte, masc, justa, _altura_tipica(area), area.letras, na_borda)
        if letras is None and not area.marca_dagua:
            if textos is None:
                textos = np.zeros((altura, largura), np.uint8)
                for uma in [*areas, *ficam]:
                    textos |= mascara_da_area(uma, largura, altura, folga=0.3)
            letras = _letras_do_balao_na_pagina(pixels, area, textos, (x0, y0, x1, y1))
            letras = None if letras is None else letras[ry0:ry1, rx0:rx1]
        if letras is not None:
            novo = preencher_fundo_liso(recorte, letras)
            letras[intocado] = 0
            recorte[letras > 0] = novo[letras > 0]
            resultado.lisas += 1
            continue
        masc[intocado] = 0
        if usar_lama:
            novo = reconstrutor.reconstruir(recorte.copy(), masc)
        else:
            novo = cv2.inpaint(recorte, masc, 5, cv2.INPAINT_TELEA)
        novo = _acertar_cor(novo, recorte, masc)
        recorte[masc > 0] = novo[masc > 0]
        resultado.reconstruidas += 1

    resultado.imagem = Image.fromarray(pixels)
    return resultado

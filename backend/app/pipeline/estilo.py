"""Estilo das letras do texto original, para a tradução sair parecida.

A página original e a limpa só diferem onde havia letras: essa diferença dá a forma exata das
letras do original. Dela saem (usando as caixas das linhas do OCR):
- a cor das letras (o "miolo" dos traços) e, se ela muda do alto para o pé do texto (degradê,
  comum em manhwa colorido), a cor de cima e a de baixo;
- a cor do contorno, se houver (a borda dos traços com uma cor que não é só a mistura da letra
  com o fundo) e a espessura dele;
- se as letras são inclinadas (itálico: pensamento, emoção): a inclinação que mais alinha os traços;
- se são grossas (grito, efeito): espessura do traço em relação à altura da linha.

Quando a medida não é confiável (texto pequeno demais, pouca diferença entre as imagens, tamanhos
diferentes), devolve None e o texto sai no estilo padrão.
"""

from dataclasses import dataclass

import cv2
import numpy as np

DIFERENCA_MINIMA = 40  # diferença de cor entre original e limpa para contar como letra
PIXELS_MINIMOS = 60  # menos que isso: pouca coisa para medir
GROSSA = 0.3  # espessura do traço / altura da linha a partir da qual a letra é "grossa"
INCLINACAO_ITALICO = 0.26  # inclinação (deslocamento por altura) a partir da qual é itálico
GANHO_ITALICO = 1.04  # o alinhamento inclinado tem que ser melhor que o reto
DEGRADE_MINIMO = 45  # diferença entre a cor de cima e a de baixo das linhas para ser degradê
DUAS_CORES = 150  # distância entre a cor da letra e a do contorno para medir cada uma separada
CROMA_COLORIDA = 40  # diferença entre o maior e o menor canal para a cor contar como "colorida"

Cor = tuple[int, int, int]
Caixa = tuple[int, int, int, int]


@dataclass
class Estilo:
    cor: Cor  # cor das letras (no degradê, a do meio)
    cor_cima: Cor | None  # degradê: cor no alto do texto…
    cor_baixo: Cor | None  # …e no pé (None = cor única)
    contorno: Cor | None  # cor do contorno, se o original tinha
    contorno_relativo: float  # espessura do contorno / altura da linha
    grossa: bool
    italico: bool
    espessura: float  # espessura do traço / altura da linha
    inclinacao: float  # deslocamento horizontal por pixel de altura (positivo = para a direita)
    ganho_inclinacao: float  # quanto a inclinação alinha os traços melhor que reto


def _distancia(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(np.asarray(a, float) - np.asarray(b, float)))


def _e_mistura(cor: np.ndarray, letra: np.ndarray, fundo: np.ndarray) -> bool:
    """A cor da borda é só a mistura (antisserrilhado) da letra com o fundo?"""
    eixo = letra.astype(float) - fundo.astype(float)
    tamanho = float(eixo @ eixo)
    if tamanho < 1:
        return True
    t = float(np.clip((cor.astype(float) - fundo) @ eixo / tamanho, 0, 1))
    return _distancia(cor, fundo + t * eixo) < 35


def _letra_com_contorno(antes: np.ndarray, depois: np.ndarray, letras: np.ndarray) -> np.ndarray | None:
    """A cor da letra, quando ela e o contorno (ou a sombra) têm cores bem diferentes; None = uma cor só.
    A letra quase só encosta no contorno; o contorno encosta na letra e no fundo."""
    pixels = antes[letras > 0]
    cv2.setRNGSeed(1)
    criterio = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _, grupo, cores = cv2.kmeans(pixels.astype(np.float32), 2, None, criterio, 3, cv2.KMEANS_PP_CENTERS)
    grupo = grupo.ravel()
    if _distancia(*cores) < DUAS_CORES or not 0.15 <= grupo.mean() <= 0.85:
        return None
    # A cor de cada ponto: uma das duas ou o fundo. Num fundo claro, parte do contorno branco não mudou na limpeza,
    # então fora das letras também vale a mais parecida.
    fundo = 2
    opcoes = np.stack([np.broadcast_to(cores[0], antes.shape), np.broadcast_to(cores[1], antes.shape), depois], axis=2)
    mapa = np.linalg.norm(antes[:, :, None] - opcoes.astype(float), axis=3).argmin(axis=2)
    mapa[letras > 0] = grupo
    encosta_no_fundo = []
    for cor in (0, 1):
        vizinhos = np.concatenate([
            vizinho[(ponto == cor) & (dentro > 0) & (vizinho != cor)]
            for ponto, dentro, vizinho in (
                (mapa[1:], letras[1:], mapa[:-1]), (mapa[:-1], letras[:-1], mapa[1:]),
                (mapa[:, 1:], letras[:, 1:], mapa[:, :-1]), (mapa[:, :-1], letras[:, :-1], mapa[:, 1:]),
            )
        ])
        encosta_no_fundo.append(float((vizinhos == fundo).mean()) if len(vizinhos) else 1.0)
    if abs(encosta_no_fundo[0] - encosta_no_fundo[1]) < 0.1:
        return None
    return np.median(pixels[grupo == int(np.argmin(encosta_no_fundo))], axis=0)


def _para_tupla(cor: np.ndarray) -> Cor:
    return tuple(int(round(c)) for c in np.clip(cor, 0, 255))


def _inclinacao(forma: np.ndarray, linhas: list[Caixa]) -> tuple[float, float]:
    """Inclinação que mais alinha os traços na vertical e quanto ela melhora em relação a reto.
    Cada linha de texto é endireitada em volta do próprio meio, para as linhas não se misturarem."""
    ys, xs = np.nonzero(forma)
    if len(xs) < PIXELS_MINIMOS:
        return 0.0, 1.0
    linha_de_cada = np.full(len(ys), -1)
    meio = np.zeros(len(ys))
    for indice, (_x0, y0, _x1, y1) in enumerate(linhas):
        dentro = (ys >= y0) & (ys < y1) & (linha_de_cada < 0)
        linha_de_cada[dentro] = indice
        meio[dentro] = (y0 + y1) / 2
    usados = linha_de_cada >= 0
    if usados.sum() < PIXELS_MINIMOS:
        return 0.0, 1.0
    xs, ys, linha_de_cada, meio = xs[usados], ys[usados], linha_de_cada[usados], meio[usados]
    altura_rel = meio - ys  # positivo acima do meio da linha
    folga = int(np.ceil(np.abs(altura_rel).max() * 0.5)) + 2
    largura = forma.shape[1] + 2 * folga + 2

    def nitidez(inclinacao: float) -> float:
        colunas = np.clip(np.round(xs - inclinacao * altura_rel + folga).astype(int), 0, largura - 1)
        contagem = np.bincount(linha_de_cada * largura + colunas)
        return float((contagem.astype(float) ** 2).sum())

    reta = nitidez(0.0)
    melhor, valor = 0.0, reta
    for inclinacao in np.arange(-0.4, 0.401, 0.04):
        v = nitidez(float(inclinacao))
        if v > valor:
            melhor, valor = float(inclinacao), v
    return melhor, valor / max(reta, 1.0)


def _degrade(antes: np.ndarray, miolo: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """Cor no alto e no pé das letras do texto todo (nos manhwas coloridos, o degradê costuma ir
    do alto do balão até embaixo, passando por todas as linhas)."""
    ys, xs = np.nonzero(miolo)
    if len(ys) < 40:
        return None
    topo, pe = ys.min(), ys.max()
    rel = (ys - topo) / max(1, pe - topo)
    cores = antes[ys, xs]
    cima, baixo = rel <= 0.25, rel >= 0.75
    if cima.sum() < 10 or baixo.sum() < 10:
        return None
    return np.median(cores[cima], axis=0), np.median(cores[baixo], axis=0)


def estilo_do_original(
    original: np.ndarray, limpa: np.ndarray, caixa: Caixa, linhas: list[Caixa] | None = None
) -> Estilo | None:
    """Estilo das letras na `caixa` (x0, y0, x1, y1) da página. `original` e `limpa` são RGB do
    mesmo tamanho; `linhas` são as caixas das linhas do texto original (na página)."""
    if original.shape != limpa.shape:
        return None
    altura_pag, largura_pag = original.shape[:2]
    x0, y0 = max(0, caixa[0]), max(0, caixa[1])
    x1, y1 = min(largura_pag, caixa[2]), min(altura_pag, caixa[3])
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None
    # Linhas na área recortada (sem elas, o texto todo conta como uma linha).
    locais = []
    for lx0, ly0, lx1, ly1 in linhas or []:
        lx0, ly0, lx1, ly1 = max(lx0 - x0, 0), max(ly0 - y0, 0), min(lx1 - x0, x1 - x0), min(ly1 - y0, y1 - y0)
        if lx1 - lx0 >= 2 and ly1 - ly0 >= 2:
            locais.append((int(lx0), int(ly0), int(lx1), int(ly1)))
    if not locais:
        locais = [(0, 0, x1 - x0, y1 - y0)]
    altura_linha = float(np.median([b[3] - b[1] for b in locais]))
    if altura_linha < 8:
        return None

    antes = original[y0:y1, x0:x1].astype(np.int16)
    depois = limpa[y0:y1, x0:x1].astype(np.int16)
    letras = (np.abs(antes - depois).max(axis=2) > DIFERENCA_MINIMA).astype(np.uint8)
    if int(letras.sum()) < PIXELS_MINIMOS:
        return None
    fora = letras == 0
    fundo = np.median((depois[fora] if fora.any() else depois.reshape(-1, 3)).reshape(-1, 3), axis=0)

    distancia = cv2.distanceTransform(letras, cv2.DIST_L2, 3)
    valores = distancia[letras > 0]
    miolo = letras.astype(bool) & (distancia >= max(1.5, float(np.percentile(valores, 75))))
    if miolo.sum() < 10:
        miolo = letras.astype(bool) & (distancia >= float(valores.max()) * 0.8)
    cor_miolo = np.median(antes[miolo].reshape(-1, 3), axis=0)

    # Contorno: pixels de letra com cor longe do miolo que não são só mistura com o fundo.
    pixels = antes[letras > 0].reshape(-1, 3).astype(float)
    com_contorno = _letra_com_contorno(antes, depois, letras)
    if com_contorno is not None and not _e_mistura(com_contorno, cor_miolo, fundo):
        cor_miolo = com_contorno
    longe_do_miolo = np.linalg.norm(pixels - cor_miolo, axis=1) > 90
    contorno = None
    contorno_relativo = 0.0
    if longe_do_miolo.mean() > 0.25:
        cor_borda = np.median(pixels[longe_do_miolo], axis=0)
        if not _e_mistura(cor_borda, cor_miolo, fundo) and _distancia(cor_borda, fundo) > 60:
            contorno = cor_borda
            # Espessura do contorno: área da borda dividida pelo comprimento da borda das letras.
            miolo_das_letras = np.zeros_like(letras)
            miolo_das_letras[letras > 0] = (~longe_do_miolo).astype(np.uint8)
            contornos, _ = cv2.findContours(miolo_das_letras, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
            perimetro = sum(cv2.arcLength(c, True) for c in contornos)
            if perimetro > 0:
                contorno_relativo = float(longe_do_miolo.sum()) / perimetro / altura_linha

    # A forma das letras sem o contorno (para medir espessura, inclinação e degradê).
    if contorno is not None:
        forma = np.zeros_like(letras)
        forma[letras > 0] = (~longe_do_miolo).astype(np.uint8)
        dist_forma = cv2.distanceTransform(forma, cv2.DIST_L2, 3)
        miolo = forma.astype(bool) & (dist_forma >= 1)
    else:
        forma = letras
        dist_forma = distancia
    if int(forma.sum()) < PIXELS_MINIMOS:
        return None
    # Espessura típica do traço: o dobro da distância até a borda nos pixels mais "por dentro".
    espessura = float(np.percentile(dist_forma[forma > 0], 90)) * 2 / altura_linha
    inclinacao, ganho = _inclinacao(forma.astype(bool), locais)

    cor_cima = cor_baixo = None
    degrade = _degrade(antes, miolo)
    # Degradê de verdade tem cor: entre dois cinzas é só o brilho em volta das letras.
    if degrade is not None and _distancia(*degrade) >= DEGRADE_MINIMO and any(
        colorida(_para_tupla(c)) for c in degrade
    ):
        cor_cima, cor_baixo = _para_tupla(degrade[0]), _para_tupla(degrade[1])

    return Estilo(
        cor=_para_tupla(cor_miolo),
        cor_cima=cor_cima,
        cor_baixo=cor_baixo,
        contorno=_para_tupla(contorno) if contorno is not None else None,
        contorno_relativo=contorno_relativo,
        grossa=espessura >= GROSSA,
        italico=inclinacao >= INCLINACAO_ITALICO and ganho >= GANHO_ITALICO,
        espessura=espessura,
        inclinacao=inclinacao,
        ganho_inclinacao=ganho,
    )


def colorida(cor: Cor) -> bool:
    return max(cor) - min(cor) >= CROMA_COLORIDA


def _luminancia_relativa(cor: Cor) -> float:
    canais = []
    for c in cor:
        c = c / 255
        canais.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * canais[0] + 0.7152 * canais[1] + 0.0722 * canais[2]


def contraste(a: Cor, b: Cor) -> float:
    """Contraste entre duas cores (1 a 21; texto confortável a partir de ~4,5)."""
    la, lb = _luminancia_relativa(a), _luminancia_relativa(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)

"""Capa automática de cada capítulo: um recorte de uma página do próprio capítulo.

A usuária quer capas que mostrem o capítulo (o rosto de um personagem, por exemplo), sem precisar
escolher. Ordem:

1. **Rosto de personagem:** um detector de rostos de anime/mangá (`deepghs/anime_face_detection`,
   YOLOv8 nano em ONNX, licença MIT, revisão fixa, 12 MB baixados na primeira vez para
   `data/modelos/`) procura rostos nas páginas; fica o maior. O recorte mostra cabeça e ombros,
   com o rosto um pouco acima do meio.
2. **Sem rosto** (ou sem o detector, por exemplo sem internet na primeira vez): a parte mais
   desenhada e colorida das páginas (muitas linhas e cor, pouco fundo liso), evitando os balões
   de texto quando a leitura já foi feita.

O recorte tem o formato das capas da interface (3:4).
"""

import logging
import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from app.core.config import MODELOS_DIR

REPOSITORIO = "deepghs/anime_face_detection"
REVISAO = "784dc4c0bb692351ddcdbe6131a050b17d3025d5"  # versão fixa, conferida (licença MIT)
ARQUIVO = "face_detect_v1.4_n/model.onnx"
PASTA = MODELOS_DIR / "anime_face_detection"
CONFIANCA = 0.4  # o modelo sugere 0,278; para capa, só rostos bem claros
LADO_DO_MODELO = 640  # o pedaço da página é reduzido para esse lado maior

LARGURA, ALTURA = 360, 480  # formato 3:4 das capas
MAXIMO_DE_PAGINAS = 16  # páginas olhadas por capítulo (espalhadas), para não demorar

Caixa = tuple[int, int, int, int]  # x0, y0, x1, y1

_trava = threading.Lock()
_sessao = None
_indisponivel = False  # o download falhou nesta execução: usa só a parte mais desenhada


@dataclass
class Escolha:
    indice: int  # posição da página na lista recebida
    caixa: Caixa  # recorte em pixels da página original
    rosto: bool  # True = achou um rosto; False = a parte mais desenhada


def _detector():
    """A sessão do detector de rostos (baixa na primeira vez). None se não deu para baixar."""
    global _sessao, _indisponivel
    with _trava:
        if _sessao is None and not _indisponivel:
            try:
                import onnxruntime as ort

                if not (PASTA / ARQUIVO).is_file():
                    from huggingface_hub import snapshot_download

                    snapshot_download(repo_id=REPOSITORIO, revision=REVISAO, local_dir=PASTA, allow_patterns=[ARQUIVO])
                opcoes = ort.SessionOptions()
                opcoes.intra_op_num_threads = 2  # não disputa a CPU com a fila de capítulos
                _sessao = ort.InferenceSession(str(PASTA / ARQUIVO), opcoes, providers=["CPUExecutionProvider"])
            except Exception:  # noqa: BLE001  (sem internet etc.: a capa sai da parte mais desenhada)
                logging.getLogger(__name__).warning("Detector de rostos indisponível", exc_info=True)
                _indisponivel = True
        return _sessao


def _abrir(caminho: Path) -> np.ndarray:
    with Image.open(caminho) as imagem:
        return np.asarray(imagem.convert("RGB"))


def _rostos_no_pedaco(sessao, pedaco: np.ndarray) -> list[tuple[float, float, float, float, float]]:
    """Roda o modelo num pedaço da página. Devolve (x0, y0, x1, y1, confiança) em pixels do pedaço."""
    altura, largura = pedaco.shape[:2]
    escala = LADO_DO_MODELO / max(altura, largura)
    w, h = max(32, round(largura * escala)), max(32, round(altura * escala))
    entrada = np.zeros(((h + 31) // 32 * 32, (w + 31) // 32 * 32, 3), np.float32)
    entrada[:h, :w] = cv2.resize(pedaco, (w, h), interpolation=cv2.INTER_AREA) / 255.0
    saida = sessao.run(None, {"images": entrada.transpose(2, 0, 1)[None]})[0][0]  # (5, N): cx, cy, w, h, nota
    saida = saida[:, saida[4] >= CONFIANCA]
    return [
        ((cx - bw / 2) / escala, (cy - bh / 2) / escala, (cx + bw / 2) / escala, (cy + bh / 2) / escala, float(nota))
        for cx, cy, bw, bh, nota in saida.T
    ]


def rostos(rgb: np.ndarray) -> list[Caixa]:
    """Rostos de personagens de anime/mangá na imagem, em pixels da imagem (vazio sem o detector).
    Tiras altas de manhwa são olhadas em pedaços quase quadrados, senão os rostos ficam minúsculos."""
    sessao = _detector()
    if sessao is None:
        return []
    altura, largura = rgb.shape[:2]
    alto = round(largura * 1.4)
    passo = max(1, round(alto * 0.7))
    caixas, notas = [], []
    for y in range(0, max(1, altura - alto + passo), passo):
        for x0, y0, x1, y1, nota in _rostos_no_pedaco(sessao, rgb[y:y + alto]):
            caixas.append([round(x0), round(y0 + y), round(x1 - x0), round(y1 - y0)])
            notas.append(nota)
    if not caixas:
        return []
    ficam = cv2.dnn.NMSBoxes(caixas, notas, CONFIANCA, 0.4)
    return [
        (max(0, x), max(0, y), min(largura, x + w), min(altura, y + h))
        for x, y, w, h in (caixas[i] for i in np.array(ficam).flatten())
    ]


def _encaixar(centro_x: float, topo: float, largura_recorte: float, largura: int, altura: int) -> Caixa:
    """Recorte 3:4 com essa largura, deslocado para caber na página (encolhe se a página é menor)."""
    largura_recorte = min(largura_recorte, largura, altura * 3 / 4)
    altura_recorte = largura_recorte * 4 / 3
    x0 = min(max(0.0, centro_x - largura_recorte / 2), largura - largura_recorte)
    y0 = min(max(0.0, topo), altura - altura_recorte)
    return round(x0), round(y0), round(x0 + largura_recorte), round(y0 + altura_recorte)


def _primeira_faixa_lisa(lisa: np.ndarray, inicio: int, passo: int, faixa: int) -> int:
    """A partir de `inicio`, andando de `passo` em `passo`, a posição onde começa uma faixa de
    `faixa` linhas lisas seguidas (a calha entre quadrinhos). Sem calha: a borda da imagem."""
    seguidas = 0
    i = inicio
    while 0 <= i < len(lisa):
        seguidas = seguidas + 1 if lisa[i] else 0
        if seguidas >= faixa:
            return i - passo * (faixa - 1)
        i += passo
    return 0 if passo < 0 else len(lisa)


# (id da imagem, cinza, cor do fundo da página, linhas que são calha, soma acumulada do branco liso)
_ultima_pagina: tuple[int, np.ndarray, float, np.ndarray, np.ndarray] | None = None


def _calha(faixas: np.ndarray, fundo: float, eixo: int) -> np.ndarray:
    """Linhas (ou colunas) lisas e da cor do fundo da página: a calha entre os quadrinhos. Um céu
    liso de outra cor dentro do quadrinho não conta."""
    return (faixas.std(axis=eixo) < 4) & (np.abs(faixas.mean(axis=eixo) - fundo) < 12)


def _pagina(rgb: np.ndarray) -> tuple[np.ndarray, float, np.ndarray, np.ndarray]:
    """Calculado uma vez por página (vários rostos na mesma página usam o mesmo)."""
    global _ultima_pagina
    if _ultima_pagina is None or _ultima_pagina[0] != id(rgb) or _ultima_pagina[1].shape != rgb.shape[:2]:
        cinza = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
        fundo = float(np.median(np.concatenate([cinza[:, :3].ravel(), cinza[:, -3:].ravel()])))
        # Branco puro e liso: balões de fala e calhas (a pele e o cabelo claro quase nunca chegam a isso).
        branco = (rgb.min(axis=2) >= 248).astype(np.float32)
        _ultima_pagina = (id(rgb), cinza, fundo, _calha(cinza, fundo, 1), cv2.integral(branco))
    return _ultima_pagina[1], _ultima_pagina[2], _ultima_pagina[3], _ultima_pagina[4]


def _fracao_branca(integral: np.ndarray, caixa: Caixa) -> float:
    x0, y0, x1, y1 = caixa
    soma = integral[y1, x1] - integral[y0, x1] - integral[y1, x0] + integral[y0, x0]
    return float(soma) / max(1, (x1 - x0) * (y1 - y0))


def quadro_em_volta(rgb: np.ndarray, caixa: Caixa) -> Caixa:
    """Os limites do quadrinho em volta da caixa: as calhas (faixas lisas da cor do fundo da
    página) mais próximas acima, abaixo e dos lados."""
    largura = rgb.shape[1]
    cinza, fundo, linhas_lisas, _branco = _pagina(rgb)
    x0, y0, x1, y1 = caixa
    faixa = max(4, round(largura * 0.012))
    topo = _primeira_faixa_lisa(linhas_lisas, y0, -1, faixa)
    pe = _primeira_faixa_lisa(linhas_lisas, y1, 1, faixa)
    colunas_lisas = _calha(cinza[topo:pe], fundo, 0)
    esquerda = _primeira_faixa_lisa(colunas_lisas, x0, -1, faixa)
    direita = _primeira_faixa_lisa(colunas_lisas, x1, 1, faixa)
    return esquerda, topo, direita, pe


def recorte_do_rosto(rosto: Caixa, rgb: np.ndarray, textos: list[Caixa]) -> tuple[Caixa, float, float]:
    """Cabeça e ombros: o recorte tem ~3× a altura do rosto, com o rosto um pouco acima do meio,
    dentro do quadrinho do personagem e fugindo dos balões (pelas caixas de texto da leitura e, sem
    ela, pelo branco liso). Devolve (recorte, fração do recorte que é balão ou texto, fração do
    recorte dentro do quadrinho)."""
    altura, largura = rgb.shape[:2]
    x0, y0, x1, y1 = rosto
    qx0, qy0, qx1, qy1 = quadro_em_volta(rgb, rosto)
    desejada = max((y1 - y0) * 3.0 * 3 / 4, (x1 - x0) * 1.9)
    minima = (x1 - x0) * 1.3  # o rosto inteiro precisa caber
    cabe_no_quadro = min(qx1 - qx0, (qy1 - qy0) * 3 / 4)
    largura_recorte = min(desejada, max(cabe_no_quadro, minima), largura, altura * 3 / 4)
    altura_recorte = largura_recorte * 4 / 3
    # Posição preferida: rosto centrado na horizontal e um pouco acima do meio.
    preferido_x = (x0 + x1) / 2 - largura_recorte / 2
    preferido_y = (y0 + y1) / 2 - altura_recorte * 0.42
    # Faixa de posições que mantêm o rosto inteiro, de preferência dentro do quadrinho e da página.
    def faixa(rosto0, rosto1, quadro0, quadro1, tamanho, limite):
        menor = max(rosto1 - tamanho, quadro0 if quadro1 - quadro0 >= tamanho else rosto1 - tamanho, 0)
        maior = min(rosto0, quadro1 - tamanho if quadro1 - quadro0 >= tamanho else rosto0, limite - tamanho)
        return (menor, maior) if menor <= maior else (min(max(0, rosto0 - (tamanho - (rosto1 - rosto0)) / 2), limite - tamanho),) * 2

    xs, ys = faixa(x0, x1, qx0, qx1, largura_recorte, largura), faixa(y0, y1, qy0, qy1, altura_recorte, altura)
    melhor: tuple[float, Caixa, float] | None = None
    for x in np.linspace(xs[0], xs[1], 7):
        for y in np.linspace(ys[0], ys[1], 9):
            caixa = (round(x), round(y), round(x + largura_recorte), round(y + altura_recorte))
            # balão: a caixa de texto lida ou, sem leitura, o branco liso (vale a metade)
            texto = max(_sobreposicao(caixa, textos), 0.5 * _fracao_branca(_pagina(rgb)[3], caixa))
            distancia = abs(x - preferido_x) / largura_recorte + abs(y - preferido_y) / altura_recorte
            custo = 3 * texto + 0.5 * distancia
            if melhor is None or custo < melhor[0]:
                melhor = (custo, caixa, texto)
    caixa = melhor[1]
    return caixa, melhor[2], _sobreposicao(caixa, [(qx0, qy0, qx1, qy1)])


def _sobreposicao(caixa: Caixa, outras: list[Caixa]) -> float:
    """Fração da caixa coberta pelas outras (somadas, no máximo 1)."""
    x0, y0, x1, y1 = caixa
    area = max(1, (x1 - x0) * (y1 - y0))
    coberta = 0
    for a0, b0, a1, b1 in outras:
        coberta += max(0, min(x1, a1) - max(x0, a0)) * max(0, min(y1, b1) - max(y0, b0))
    return min(1.0, coberta / area)


def parte_mais_desenhada(rgb: np.ndarray, textos: list[Caixa]) -> tuple[float, Caixa]:
    """A janela 3:4 com mais desenho (linhas + cor, pouco fundo liso) e menos texto. Devolve (nota, caixa)."""
    altura, largura = rgb.shape[:2]
    escala = min(1.0, 240 / largura)
    pequena = cv2.resize(rgb, (max(1, round(largura * escala)), max(1, round(altura * escala))),
                         interpolation=cv2.INTER_AREA)
    cinza = cv2.cvtColor(pequena, cv2.COLOR_RGB2GRAY)
    linhas = cv2.Canny(cinza, 60, 160).astype(np.float32) / 255
    cor = cv2.cvtColor(pequena, cv2.COLOR_RGB2HSV)[:, :, 1].astype(np.float32) / 255
    # fundo liso (branco, preto ou de uma cor só): pouca variação em volta
    variacao = cv2.absdiff(cinza, cv2.blur(cinza, (9, 9))).astype(np.float32) / 255
    liso = (cv2.blur(variacao, (9, 9)) < 0.02).astype(np.float32)
    mapa = linhas + 0.8 * cor - 0.4 * liso

    h, w = mapa.shape
    janela_w = max(1, min(w, round(h * 3 / 4)) * 9 // 10)
    janela_h = min(h, round(janela_w * 4 / 3))
    integral = cv2.integral(mapa)
    passo = max(1, janela_h // 8)
    melhor: tuple[float, Caixa] = (-1e9, (0, 0, largura, altura))
    for y in range(0, h - janela_h + 1, passo):
        for x in sorted({0, (w - janela_w) // 2, w - janela_w}):
            soma = integral[y + janela_h, x + janela_w] - integral[y, x + janela_w] - integral[y + janela_h, x] + integral[y, x]
            caixa = (round(x / escala), round(y / escala), round((x + janela_w) / escala), round((y + janela_h) / escala))
            nota = soma / (janela_w * janela_h) - 0.6 * _sobreposicao(caixa, textos)
            if nota > melhor[0]:
                melhor = (nota, caixa)
    return melhor


def _amostra(total: int) -> list[int]:
    if total <= MAXIMO_DE_PAGINAS:
        return list(range(total))
    return sorted({round(i * (total - 1) / (MAXIMO_DE_PAGINAS - 1)) for i in range(MAXIMO_DE_PAGINAS)})


def escolher_capa(paginas: list[tuple[Path, list[Caixa]]]) -> Escolha | None:
    """Escolhe o recorte da capa entre as páginas: (caminho, caixas dos textos da página)."""
    melhor_rosto: tuple[float, Escolha] | None = None
    melhor_desenho: tuple[float, Escolha] | None = None
    for indice in _amostra(len(paginas)):
        caminho, textos = paginas[indice]
        try:
            rgb = _abrir(caminho)
        except (OSError, ValueError):
            continue
        largura = rgb.shape[1]
        for rosto in rostos(rgb):
            # Rosto que é quase só texto (o detector às vezes confunde letras) não conta.
            if _sobreposicao(rosto, textos) > 0.3:
                continue
            caixa, texto, dentro = recorte_do_rosto(rosto, rgb, textos)
            tamanho = (rosto[2] - rosto[0]) / largura
            # Rosto grande é melhor, até um limite (close demais corta). Balão na capa e recorte
            # que escapa do quadrinho (pega a calha, o quadro vizinho, balões) tiram nota.
            nota = min(tamanho, 0.45) * (1 - min(1.0, 2 * texto)) * dentro ** 3
            if melhor_rosto is None or nota > melhor_rosto[0]:
                melhor_rosto = (nota, Escolha(indice, caixa, True))
        if melhor_rosto is None:
            nota, caixa = parte_mais_desenhada(rgb, textos)
            if melhor_desenho is None or nota > melhor_desenho[0]:
                melhor_desenho = (nota, Escolha(indice, caixa, False))
    global _ultima_pagina
    _ultima_pagina = None  # libera a memória da última página
    escolhida = melhor_rosto or melhor_desenho
    return escolhida[1] if escolhida else None


def gravar_capa(caminho_pagina: Path, caixa: Caixa, destino: Path) -> None:
    """Recorta, reduz para o tamanho da capa e grava em JPEG."""
    with Image.open(caminho_pagina) as imagem:
        recorte = imagem.convert("RGB").crop(caixa)
    recorte = recorte.resize((LARGURA, ALTURA), Image.Resampling.LANCZOS)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_suffix(".tmp")
    recorte.save(temporario, format="JPEG", quality=88, optimize=True)
    temporario.replace(destino)

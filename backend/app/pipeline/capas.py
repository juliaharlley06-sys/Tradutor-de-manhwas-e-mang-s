"""Capa automática de cada capítulo: um recorte de uma página do próprio capítulo.

A usuária quer capas que mostrem o capítulo (o rosto de um personagem, por exemplo), sem precisar
escolher. Ordem:

1. **Rosto de personagem:** um detector de rostos de anime/mangá (`deepghs/anime_face_detection`,
   YOLOv8 nano em ONNX, licença MIT, revisão fixa, 12 MB baixados na primeira vez para
   `data/modelos/`) procura rostos nas páginas; fica o grande, claro e inteiro, longe dos balões (`_nota`). O recorte
   mostra cabeça e ombros, com o rosto um pouco acima do meio, sem sair do quadrinho; se ele é apertado, só o rosto.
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
from app.pipeline.ordem_leitura import e_tira

REPOSITORIO = "deepghs/anime_face_detection"
REVISAO = "784dc4c0bb692351ddcdbe6131a050b17d3025d5"  # versão fixa, conferida (licença MIT)
ARQUIVO = "face_detect_v1.4_n/model.onnx"
PASTA = MODELOS_DIR / "anime_face_detection"
CONFIANCA = 0.4  # o modelo sugere 0,278; para capa, só rostos bem claros
LADO_DO_MODELO = 640  # o pedaço da página é reduzido para esse lado maior

LARGURA, ALTURA = 360, 480  # formato 3:4 das capas
MAXIMO_DE_PAGINAS = 40  # páginas olhadas por capítulo (espalhadas), para não demorar
# Quantas vezes a altura do rosto cabe no recorte, e quanto cada tamanho agrada: mais perto só se de longe entra um balão
# ou o quadrinho vizinho.
TAMANHOS = ((3.0, 1.0), (2.4, 0.95), (1.9, 0.88))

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


def rostos(rgb: np.ndarray) -> list[tuple[Caixa, float]]:
    """Rostos de personagens de anime/mangá na imagem, em pixels dela, com a certeza de cada um (vazio sem o detector).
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
        ((max(0, x), max(0, y), min(largura, x + w), min(altura, y + h)), nota)
        for (x, y, w, h), nota in ((caixas[i], notas[i]) for i in np.array(ficam).flatten())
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


def _calha(faixas: np.ndarray, fundo: float, eixo: int) -> np.ndarray:
    """Linhas (ou colunas) lisas e da cor do fundo da página: a calha entre os quadrinhos. Um céu
    liso de outra cor dentro do quadrinho não conta."""
    return (faixas.std(axis=eixo) < 4) & (np.abs(faixas.mean(axis=eixo) - fundo) < 12)


def _bordas(cinza: np.ndarray) -> list[list[float]]:
    """As linhas retas e compridas da página (x0, y0, x1, y1). Num mangá são quase sempre as bordas dos quadrinhos, que
    podem ser inclinadas e não ter uma calha de um lado ao outro da página."""
    escala = min(1.0, 700 / cinza.shape[1])
    pequena = cv2.resize(cinza.astype(np.uint8), None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA)
    achadas = cv2.createLineSegmentDetector().detect(pequena)[0]
    if achadas is None:
        return []
    linhas = achadas.reshape(-1, 4) / escala
    return linhas[np.hypot(linhas[:, 2] - linhas[:, 0], linhas[:, 3] - linhas[:, 1]) > 0.16 * cinza.shape[1]].tolist()


class Medidas:
    """O que se mede uma vez por página, para todos os rostos dela."""

    def __init__(self, rgb: np.ndarray):
        self.altura, self.largura = rgb.shape[:2]
        self.cinza = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
        self.fundo = float(np.median(np.concatenate([self.cinza[:, :3].ravel(), self.cinza[:, -3:].ravel()])))
        self.calhas = _calha(self.cinza, self.fundo, 1)
        # Branco puro e liso: balões de fala e calhas (a pele e o cabelo claro quase nunca chegam a isso).
        self.branco = cv2.integral((rgb.min(axis=2) >= 248).astype(np.float32))
        self.bordas = [] if e_tira(self.largura, self.altura) else _bordas(self.cinza)

    def fracao_branca(self, caixa: Caixa) -> float:
        x0, y0, x1, y1 = caixa
        soma = self.branco[y1, x1] - self.branco[y0, x1] - self.branco[y1, x0] + self.branco[y0, x0]
        return float(soma) / max(1, (x1 - x0) * (y1 - y0))


def _entre_as_bordas(bordas: list[list[float]], rosto: Caixa, quadro: Caixa) -> Caixa:
    """O quadrinho, sem o que fica depois das linhas que passam ao longo do rosto: acima, abaixo ou de um lado dele."""
    limites = list(quadro)
    for borda in bordas:
        eixo = 0 if abs(borda[2] - borda[0]) >= abs(borda[3] - borda[1]) else 1  # deitada ou em pé
        (a0, b0), (a1, b1) = sorted([(borda[eixo], borda[1 - eixo]), (borda[2 + eixo], borda[3 - eixo])])
        comeco, fim = max(a0, rosto[eixo]), min(a1, rosto[2 + eixo])
        if fim - comeco < 0.6 * (rosto[2 + eixo] - rosto[eixo]):
            continue
        onde = [b0 + (b1 - b0) * (a - a0) / (a1 - a0) for a in (comeco, fim)]
        antes, depois = rosto[1 - eixo], rosto[3 - eixo]
        folga = 0.1 * (depois - antes)  # o cabelo às vezes passa da borda
        if max(onde) <= antes + folga:
            limites[1 - eixo] = max(limites[1 - eixo], round(max(onde)))
        elif min(onde) >= depois - folga:
            limites[3 - eixo] = min(limites[3 - eixo], round(min(onde)))
    return tuple(limites)


def quadro_em_volta(pagina: Medidas, caixa: Caixa) -> Caixa:
    """Os limites do quadrinho em volta da caixa: as calhas (faixas lisas da cor do fundo da
    página) mais próximas acima, abaixo e dos lados e, no mangá, as bordas."""
    x0, y0, x1, y1 = caixa
    faixa = max(4, round(pagina.largura * 0.012))
    topo = _primeira_faixa_lisa(pagina.calhas, y0, -1, faixa)
    pe = _primeira_faixa_lisa(pagina.calhas, y1, 1, faixa)
    colunas_lisas = _calha(pagina.cinza[topo:pe], pagina.fundo, 0)
    esquerda = _primeira_faixa_lisa(colunas_lisas, x0, -1, faixa)
    direita = _primeira_faixa_lisa(colunas_lisas, x1, 1, faixa)
    return _entre_as_bordas(pagina.bordas, caixa, (esquerda, topo, direita, pe))


def recorte_do_rosto(
    rosto: Caixa, pagina: Medidas, quadro: Caixa, textos: list[Caixa], vezes: float = TAMANHOS[0][0]
) -> tuple[Caixa, float, float]:
    """O recorte tem `vezes` a altura do rosto (com 3, cabeça e ombros), com o rosto um pouco acima do meio,
    dentro do quadrinho do personagem e fugindo dos balões (pelas caixas de texto da leitura e, sem
    ela, pelo branco liso). Devolve (recorte, fração do recorte que é balão ou texto, fração do
    recorte dentro do quadrinho)."""
    altura, largura = pagina.altura, pagina.largura
    x0, y0, x1, y1 = rosto
    qx0, qy0, qx1, qy1 = quadro
    desejada = vezes * max((y1 - y0) * 3 / 4, (x1 - x0) * 0.63)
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
            texto = max(_sobreposicao(caixa, textos), 0.5 * pagina.fracao_branca(caixa))
            distancia = abs(x - preferido_x) / largura_recorte + abs(y - preferido_y) / altura_recorte
            custo = 3 * texto + 0.5 * distancia
            if melhor is None or custo < melhor[0]:
                melhor = (custo, caixa, texto)
    caixa = melhor[1]
    return caixa, melhor[2], _sobreposicao(caixa, [quadro])


def _de_0_a_1(valor: float, comeca: float, termina: float) -> float:
    return min(1.0, max(0.0, (valor - comeca) / (termina - comeca)))


def _claro(pagina: Medidas, rosto: Caixa) -> float:
    """De 0,15 (a pele quase some na sombra) a 1."""
    x0, y0, x1, y1 = rosto
    w, h = x1 - x0, y1 - y0
    pele = pagina.cinza[y0 + round(0.25 * h) : y0 + round(0.9 * h), x0 + round(0.2 * w) : x0 + round(0.8 * w)] / 255
    if not pele.size:
        return 0.0
    meio, claro = np.percentile(pele, (50, 75))
    return 0.15 + 0.85 * _de_0_a_1(max(meio, 0.8 * claro), 0.25, 0.55)


def _vazio(pagina: Medidas, caixa: Caixa) -> float:
    """Fração do recorte que é um fundo liso, preto ou branco."""
    x0, y0, x1, y1 = caixa
    cinza = cv2.resize(pagina.cinza[y0:y1, x0:x1], (240, 320), interpolation=cv2.INTER_AREA)
    liso = cv2.blur(cv2.absdiff(cinza, cv2.blur(cinza, (9, 9))), (9, 9)) < 2
    return float((liso & ((cinza < 20) | (cinza > 248))).mean())


def _nota(pagina: Medidas, rosto: Caixa, certeza: float, caixa: Caixa, texto: float, dentro: float) -> float:
    """O rosto grande é melhor, até um limite (close demais corta). Tiram nota: balão no recorte, sair do quadrinho (pega a
    calha, o quadro vizinho), rosto na sombra ou que mal parece um rosto, e fundo vazio."""
    tamanho = min(0.4, (rosto[2] - rosto[0]) / pagina.largura)
    parece = 0.2 + 0.8 * _de_0_a_1(certeza, 0.6, 0.85)
    return tamanho * max(0.0, 1 - 3 * texto) * dentro**3 * _claro(pagina, rosto) * parece * (1 - _vazio(pagina, caixa))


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
    melhor_rosto: tuple[float, Escolha | None] = (0.0, None)
    melhor_desenho: tuple[float, Escolha | None] = (-1e9, None)
    for indice in _amostra(len(paginas)):
        caminho, textos = paginas[indice]
        try:
            rgb = _abrir(caminho)
        except (OSError, ValueError):
            continue
        # Rosto que é quase só texto (o detector às vezes confunde letras) não conta.
        achados = [(rosto, certeza) for rosto, certeza in rostos(rgb) if _sobreposicao(rosto, textos) <= 0.3]
        pagina = Medidas(rgb) if achados else None
        for rosto, certeza in achados:
            quadro = quadro_em_volta(pagina, rosto)
            for vezes, agrada in TAMANHOS:
                caixa, texto, dentro = recorte_do_rosto(rosto, pagina, quadro, textos, vezes)
                nota = agrada * _nota(pagina, rosto, certeza, caixa, texto, dentro)
                if nota > melhor_rosto[0]:
                    melhor_rosto = (nota, Escolha(indice, caixa, True))
        if melhor_rosto[1] is None:
            nota, caixa = parte_mais_desenhada(rgb, textos)
            if nota > melhor_desenho[0]:
                melhor_desenho = (nota, Escolha(indice, caixa, False))
    return melhor_rosto[1] or melhor_desenho[1]


def gravar_capa(caminho_pagina: Path, caixa: Caixa, destino: Path) -> None:
    """Recorta, reduz para o tamanho da capa e grava em JPEG."""
    with Image.open(caminho_pagina) as imagem:
        recorte = imagem.convert("RGB").crop(caixa)
    recorte = recorte.resize((LARGURA, ALTURA), Image.Resampling.LANCZOS)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_suffix(".tmp")
    recorte.save(temporario, format="JPEG", quality=88, optimize=True)
    temporario.replace(destino)

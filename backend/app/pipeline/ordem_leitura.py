"""A ordem de leitura dos textos de uma página.

O tradutor recebe as falas em ordem, então a ordem errada mistura as conversas. O mangá é lido da direita para a
esquerda, também na versão em inglês.

Ordenar quadrinho por quadrinho (achando as bordas dos quadros na imagem) foi medido e não melhorou a tradução:
em três comparações, empatou uma e perdeu duas.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol, TypeVar

import numpy as np
from PIL import Image

POUCA_COR = 0.02  # parte colorida de uma página de mangá (nos manhwas da biblioteca, 0,13 a 0,18)


class Caixa(Protocol):
    x: int
    y: int
    largura: int
    altura: int


Texto = TypeVar("Texto", bound=Caixa)


def e_tira(largura: int, altura: int) -> bool:
    """Tira comprida de manhwa/webtoon (senão, página de mangá ou de quadrinho impresso)."""
    return altura >= 2.5 * largura


def quanta_cor(imagem: Image.Image) -> float:
    """A parte colorida da página, de 0 a 1."""
    pequena = np.asarray(imagem.convert("RGB").resize((160, 240))).astype(np.int16)
    return float((pequena.max(axis=2) - pequena.min(axis=2) > 40).mean())


def e_manga(paginas: Sequence[Path]) -> bool:
    """O capítulo é de mangá: páginas em preto e branco, e não tiras. (Manhwa é colorido, e às vezes vem cortado
    em páginas do tamanho das de mangá.) Olha algumas páginas; a capa e os adesivos coloridos não contam."""
    coloridas = []
    for caminho in paginas[:: max(1, len(paginas) // 9)]:
        try:
            with Image.open(caminho) as original:
                if e_tira(*original.size):
                    return False
                coloridas.append(quanta_cor(original))
        except OSError:
            continue
    return bool(coloridas) and float(np.median(coloridas)) < POUCA_COR


def ordenar(textos: Sequence[Texto], da_direita: bool) -> list[Texto]:
    """De cima para baixo; os que estão lado a lado, pelo sentido da leitura."""

    def vem_antes(a: Texto, b: Texto) -> bool:
        if min(a.y + a.altura, b.y + b.altura) - max(a.y, b.y) > 0.5 * min(a.altura, b.altura):
            return (a.x + a.largura / 2 > b.x + b.largura / 2) == da_direita
        return a.y < b.y

    # Conta de quantos cada um vem antes: a comparação de dois em dois pode dar voltas (A < B < C < A).
    vitorias = {id(a): sum(vem_antes(a, b) for b in textos if b is not a) for a in textos}
    return sorted(textos, key=lambda t: (-vitorias[id(t)], t.y))

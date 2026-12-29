"""Gravar arquivos sem risco de ficarem pela metade."""

import os
import time
from pathlib import Path


def por_no_lugar(novo: Path, destino: Path) -> None:
    """Troca `destino` por `novo`, que já está escrito inteiro. Se o computador desligar no meio, fica um ou outro,
    nunca um arquivo pela metade."""
    with open(novo, "rb+") as arquivo:
        os.fsync(arquivo.fileno())
    for tentativa in range(10):
        try:
            novo.replace(destino)
            return
        except PermissionError:  # no Windows, o arquivo pode estar aberto por outro leitor por um instante
            if tentativa == 9:
                raise
            time.sleep(0.05)

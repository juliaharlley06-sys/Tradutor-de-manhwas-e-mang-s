"""Gravar arquivos sem risco de ficarem pela metade."""

import os
import time
from pathlib import Path


NOME_DO_APP = "Mangá Lab"
NOME_DE_ANTES = "Tradutor de Manhwas"


def pasta_do_app(onde: Path, mudar_o_nome: bool = False) -> Path:
    """A pasta com o nome do app, dentro de `onde`. A que tem o nome de antes continua servindo até o Windows deixar mudar: ele
    não deixa enquanto algum arquivo dela está aberto."""
    nova, antiga = onde / NOME_DO_APP, onde / NOME_DE_ANTES
    if nova.exists() or not antiga.is_dir():
        return nova
    if mudar_o_nome:
        try:
            return antiga.rename(nova)
        except OSError:
            pass
    return antiga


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

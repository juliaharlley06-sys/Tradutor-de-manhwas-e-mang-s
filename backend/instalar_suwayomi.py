"""Põe o Suwayomi no computador, para o app trazer os capítulos que já existem em português (app/pipeline/suwayomi.py).

    python instalar_suwayomi.py PACOTE SHA256 LISTA EXTENSAO [EXTENSAO ...]

PACOTE é o "windows-x64.zip" de um lançamento do Suwayomi-Server, que já traz o Java, e SHA256, o código que a página do
lançamento mostra para ele. LISTA é o endereço da lista de extensões, e EXTENSAO, o nome do pacote de cada uma.

Com um pacote mais novo, troca só o programa: o que ele já sabe fica. O app precisa estar fechado.
"""

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path, PurePosixPath

from app.pipeline import suwayomi

PASTA_DO_PROGRAMA = suwayomi.PROGRAMA.parents[1]


def conferir(pacote: Path, sha256: str) -> None:
    with pacote.open("rb") as arquivo:
        achado = hashlib.file_digest(arquivo, "sha256").hexdigest()
    if achado != sha256.lower():
        sys.exit(f"O pacote não é o do lançamento: o código dele é {achado}.")


def extrair(pacote: Path) -> None:
    """Só o Java e o programa. O resto do pacote serve para usá-lo sem o app."""
    novo = PASTA_DO_PROGRAMA.with_name("programa-novo")
    shutil.rmtree(novo, ignore_errors=True)
    with zipfile.ZipFile(pacote) as z:
        for item in z.infolist():
            partes = PurePosixPath(item.filename).parts[1:]  # a primeira pasta tem o nome da versão
            if item.is_dir() or not (partes[:1] == ("jre",) or partes == ("bin", suwayomi.PROGRAMA.name)):
                continue
            destino = novo.joinpath(*partes)
            destino.parent.mkdir(parents=True, exist_ok=True)
            with z.open(item) as de, destino.open("wb") as para:
                shutil.copyfileobj(de, para)
    velho = PASTA_DO_PROGRAMA.with_name("programa-velho")
    shutil.rmtree(velho, ignore_errors=True)
    if PASTA_DO_PROGRAMA.exists():
        try:
            PASTA_DO_PROGRAMA.rename(velho)
        except PermissionError:
            shutil.rmtree(novo, ignore_errors=True)
            sys.exit("O Suwayomi está aberto. Feche o Mangá Lab e tente de novo.")
    novo.rename(PASTA_DO_PROGRAMA)
    shutil.rmtree(velho, ignore_errors=True)


def ajustar(lista: str) -> None:
    """O app manda as opções dele a cada vez que o liga. Estas valem também se alguém o abrir por fora."""
    suwayomi.DADOS.mkdir(parents=True, exist_ok=True)
    (suwayomi.DADOS / "server.conf").write_text(
        f'server.ip = "127.0.0.1"\nserver.extensionStores = [{json.dumps(lista)}]\n', encoding="utf-8"
    )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    opcoes = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    opcoes.add_argument("pacote", type=Path)
    opcoes.add_argument("sha256")
    opcoes.add_argument("lista")
    opcoes.add_argument("extensoes", nargs="+")
    pedido = opcoes.parse_args()

    conferir(pedido.pacote, pedido.sha256)
    extrair(pedido.pacote)
    ajustar(pedido.lista)
    try:
        fontes = suwayomi.instalar_extensoes(pedido.extensoes)
    except suwayomi.SuwayomiFora as erro:
        sys.exit(str(erro))
    finally:
        suwayomi.programa.desligar()
    print("Pronto. Fontes em português:", ", ".join(fontes) or "nenhuma")


if __name__ == "__main__":
    main()

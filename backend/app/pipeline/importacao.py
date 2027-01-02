"""Importação de capítulos: transforma os arquivos enviados numa lista ordenada de páginas.

Formatos aceitos: CBZ, ZIP, PDF e imagens soltas (PNG, JPEG, WEBP, GIF, BMP, AVIF). A página do site que ela salvou junto com
as imagens (HTML) serve para saber a ordem delas.
As imagens são mantidas exatamente como vieram (mesmos bytes), para preservar a qualidade. Só as AVIF viram PNG, sem perda: o
OpenCV e o PDF não as abrem.
"""

import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import BinaryIO

import pymupdf
from PIL import Image

from app.pipeline import ordem_paginas

# Páginas de manhwa podem ser tiras muito longas; aceita imagens grandes.
Image.MAX_IMAGE_PIXELS = 300_000_000

EXTENSOES_IMAGEM = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif"}
EXTENSOES_ARQUIVO = {".zip", ".cbz"}
EXTENSOES_PAGINA_SALVA = {".html", ".htm"}
EXTENSAO_POR_FORMATO = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp", "GIF": ".gif", "BMP": ".bmp"}

TAMANHO_MAXIMO_IMAGEM = 200 * 1024 * 1024  # 200 MB por imagem
DPI_RENDERIZACAO_PDF = 200


class ErroImportacao(Exception):
    """Erro com mensagem amigável para mostrar à usuária."""


@dataclass
class PaginaExtraida:
    dados: bytes
    extensao: str
    largura: int
    altura: int
    nome: str = ""  # o do arquivo, como veio


@dataclass
class CapituloExtraido:
    paginas: list[PaginaExtraida]
    ordem: dict | None = None  # o que se sabe da ordem delas (ver ordem_paginas.ao_chegar)


def ordem_natural(nome: str) -> list:
    """Chave de ordenação que põe "2.png" antes de "10.png", e "imagem.png" antes de "imagem (1).png"."""
    sem_extensao = re.sub(r"\.(?:png|jpe?g|webp|gif|bmp|avif|zip|cbz|pdf)$", "", nome.lower())
    return [int(parte) if parte.isdigit() else parte for parte in re.split(r"(\d+)", sem_extensao)]


def ler_imagem(dados: bytes, nome: str = "") -> PaginaExtraida | None:
    """Confere se os bytes são uma imagem válida. Devolve None se não forem."""
    try:
        if dados[4:12] in (b"ftypavif", b"ftypavis"):
            dados = _em_png(dados)
        with Image.open(io.BytesIO(dados)) as imagem:
            formato = imagem.format
            largura, altura = imagem.size
            imagem.verify()
    except Image.DecompressionBombError as erro:
        raise ErroImportacao("Uma das imagens é grande demais para ser aberta com segurança.") from erro
    except Exception:
        return None
    extensao = EXTENSAO_POR_FORMATO.get(formato or "")
    if extensao is None:
        return None
    return PaginaExtraida(dados=dados, extensao=extensao, largura=largura, altura=altura, nome=nome)


def _em_png(dados: bytes) -> bytes:
    saida = io.BytesIO()
    with Image.open(io.BytesIO(dados)) as imagem:
        imagem.save(saida, "PNG")
    return saida.getvalue()


def _arquivo_oculto(caminho: str) -> bool:
    return any(parte.startswith(".") or parte == "__MACOSX" for parte in PurePosixPath(caminho).parts)


def _extrair_de_zip(arquivo: BinaryIO, paginas_salvas: list[str]) -> list[PaginaExtraida]:
    try:
        with zipfile.ZipFile(arquivo) as zip_:
            membros = [
                m
                for m in zip_.infolist()
                if not m.is_dir()
                and not _arquivo_oculto(m.filename)
                and PurePosixPath(m.filename).suffix.lower() in EXTENSOES_IMAGEM | EXTENSOES_PAGINA_SALVA
            ]
            membros.sort(key=lambda m: ordem_natural(m.filename))
            paginas = []
            for membro in membros:
                if membro.file_size > TAMANHO_MAXIMO_IMAGEM:
                    raise ErroImportacao(f"A imagem {membro.filename} é grande demais.")
                if PurePosixPath(membro.filename).suffix.lower() in EXTENSOES_PAGINA_SALVA:
                    paginas_salvas.append(zip_.read(membro).decode("utf-8", "replace"))
                    continue
                pagina = ler_imagem(zip_.read(membro), membro.filename)
                if pagina:
                    paginas.append(pagina)
            return paginas
    except zipfile.BadZipFile as erro:
        raise ErroImportacao("Este arquivo parece estragado ou incompleto. Tente baixar de novo.") from erro


def _extrair_de_pdf(dados: bytes) -> list[PaginaExtraida]:
    try:
        documento = pymupdf.open(stream=dados, filetype="pdf")
    except Exception as erro:
        raise ErroImportacao("Este PDF parece estragado ou incompleto. Tente baixar de novo.") from erro
    if documento.needs_pass:
        raise ErroImportacao("O PDF está protegido por senha.")

    paginas = []
    with documento:
        for numero, pagina_pdf in enumerate(documento, start=1):
            pagina = _imagem_inteira_da_pagina(documento, pagina_pdf)
            if pagina is None:
                # A página não é uma imagem única: renderiza a página inteira.
                pixmap = pagina_pdf.get_pixmap(dpi=DPI_RENDERIZACAO_PDF)
                pagina = PaginaExtraida(pixmap.tobytes("png"), ".png", pixmap.width, pixmap.height)
            pagina.nome = str(numero)
            paginas.append(pagina)
    return paginas


def _imagem_inteira_da_pagina(documento, pagina_pdf) -> PaginaExtraida | None:
    """Se a página do PDF for só uma imagem ocupando a página toda (caso comum em mangás
    escaneados), devolve essa imagem original, sem perda de qualidade."""
    imagens = pagina_pdf.get_images(full=True)
    if len(imagens) != 1:
        return None
    xref = imagens[0][0]
    area_pagina = pagina_pdf.rect.width * pagina_pdf.rect.height
    retangulos = pagina_pdf.get_image_rects(xref)
    if not retangulos or area_pagina <= 0:
        return None
    area_imagem = max(r.width * r.height for r in retangulos)
    if area_imagem < 0.9 * area_pagina:
        return None
    try:
        info = documento.extract_image(xref)
    except Exception:
        return None
    if not info or info.get("smask"):
        return None  # imagem com transparência separada: mais seguro renderizar
    return ler_imagem(info["image"])


def extrair_paginas(arquivos: list[tuple[str, BinaryIO]]) -> CapituloExtraido:
    """Recebe (nome, conteúdo) de cada arquivo enviado e devolve as páginas em ordem.

    Os arquivos são processados em ordem natural pelo nome (ou caminho, no caso de pastas).
    """
    paginas: list[PaginaExtraida] = []
    paginas_salvas: list[str] = []
    for nome, conteudo in sorted(arquivos, key=lambda a: ordem_natural(a[0])):
        extensao = PurePosixPath(nome.replace("\\", "/")).suffix.lower()
        if _arquivo_oculto(nome.replace("\\", "/")):
            continue
        if extensao in EXTENSOES_ARQUIVO:
            paginas.extend(_extrair_de_zip(conteudo, paginas_salvas))
        elif extensao == ".pdf":
            paginas.extend(_extrair_de_pdf(conteudo.read()))
        elif extensao in EXTENSOES_PAGINA_SALVA:
            paginas_salvas.append(conteudo.read().decode("utf-8", "replace"))
        elif extensao in EXTENSOES_IMAGEM:
            pagina = ler_imagem(conteudo.read(), nome)
            if pagina:
                paginas.append(pagina)

    if not paginas:
        raise ErroImportacao(
            "Nenhuma página foi encontrada. Envie um arquivo CBZ, ZIP ou PDF, ou imagens PNG/JPEG."
        )
    paginas, ordem = ordem_paginas.ao_chegar(paginas, paginas_salvas)
    maior = max(p.largura * p.altura for p in paginas)
    return CapituloExtraido([p for p in paginas if not e_icone(p.largura, p.altura, maior)], ordem)


def e_icone(largura: int, altura: int, maior: int) -> bool:
    """Ícone de site (24×24, 48×48…) que o navegador salvou na mesma pasta das páginas. `maior` = área da
    maior página do capítulo."""
    return max(largura, altura) <= 200 and largura * altura < 0.02 * maior

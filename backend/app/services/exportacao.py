"""Exportação de capítulos em CBZ (zip de imagens, lido por apps de mangá) ou PDF.

- Só as páginas da história (as de propaganda repetida ficam de fora), na ordem original.
- Cada página vai na versão mais pronta que tem: com a tradução > limpa > original.
- As imagens vão sem perder qualidade: os arquivos entram como estão (o PDF só converte para PNG
  os formatos que ele não aceita, como WEBP, sem perda).
- Nos que vão sozinhos para o iPad (`leve`), as páginas que o app fez vão em JPEG, que pesa um quarto: nos 6 capítulos
  medidos, a diferença não se vê (de 38 a 48 dB).
- Vários capítulos de uma vez: um .zip com um arquivo por capítulo, numa pasta com o nome da obra,
  montado aos poucos enquanto é baixado (não precisa caber na memória).
"""

import io
import re
import zipfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

import pymupdf
from PIL import Image

from app.core.arquivos import NOME_DO_APP
from app.core.config import DATA_DIR
from app.models.tabelas import Capitulo, Pagina
from app.services.capitulos import formatar_numero, paginas_da_historia

FORMATOS = ("cbz", "pdf")
FICHA = "ComicInfo.xml"
# Maior lado de uma página de PDF que os leitores de PDF aceitam (14.400 pontos, limite do Acrobat).
# Tiras longas de manhwa passam disso: as folhas do PDF encolhem, a imagem continua inteira.
_LADO_MAXIMO_PDF = 14400
# Formatos que o PDF recebe como estão.
_ACEITOS_NO_PDF = {".png", ".jpg", ".jpeg"}
_QUALIDADE = 93  # do JPEG, de 0 a 100
_LADO_MAXIMO_JPEG = 65500


class NadaParaExportar(Exception):
    pass


@dataclass
class PaginaParaExportar:
    caminho: Path
    largura: int
    altura: int


@dataclass
class CapituloParaExportar:
    """O que é preciso para montar o arquivo de um capítulo (lido do banco antes, para não segurar
    a conexão enquanto o arquivo é montado)."""

    obra_titulo: str
    numero: float
    titulo: str | None
    paginas: list[PaginaParaExportar]
    sem_traducao: int  # páginas que vão sem a tradução colocada

    @property
    def nome(self) -> str:
        nome = f"{self.obra_titulo} - Capítulo {formatar_numero(self.numero)}"
        if self.titulo:
            nome += f" - {self.titulo}"
        return nome_de_arquivo(nome)


def nome_de_arquivo(texto: str) -> str:
    """Tira os caracteres que o Windows não aceita em nomes de arquivo."""
    limpo = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", texto)
    limpo = re.sub(r"\s+", " ", limpo).strip().rstrip(".")
    return limpo[:150] or "capitulo"


def arquivo_da_pagina(pagina: Pagina) -> str:
    """A versão mais pronta da página (a mesma que o leitor mostra)."""
    if pagina.insercao_feita_em is not None:
        return pagina.arquivo_traduzido or pagina.arquivo_limpo or pagina.arquivo
    if pagina.limpeza_feita_em is not None:
        return pagina.arquivo_limpo or pagina.arquivo
    return pagina.arquivo


def preparar(capitulo: Capitulo) -> CapituloParaExportar:
    paginas = []
    sem_traducao = 0
    for pagina in paginas_da_historia(capitulo):
        caminho = DATA_DIR / arquivo_da_pagina(pagina)
        if not caminho.is_file():
            caminho = DATA_DIR / pagina.arquivo  # a versão processada sumiu: vai o original
        if not caminho.is_file():
            continue
        if pagina.insercao_feita_em is None:
            sem_traducao += 1
        paginas.append(PaginaParaExportar(caminho, pagina.largura, pagina.altura))
    if not paginas:
        raise NadaParaExportar(f"O capítulo {formatar_numero(capitulo.numero)} não tem páginas para exportar.")
    return CapituloParaExportar(capitulo.obra.titulo, capitulo.numero, capitulo.titulo, paginas, sem_traducao)


def _comic_info(capitulo: CapituloParaExportar) -> str:
    """Ficha do capítulo dentro do CBZ (formato ComicInfo, lido por apps como Mihon e Komga)."""
    campos = [
        ("Series", capitulo.obra_titulo),
        ("Number", formatar_numero(capitulo.numero)),
        ("Title", capitulo.titulo or ""),
        ("PageCount", str(len(capitulo.paginas))),
        ("LanguageISO", "pt"),
        ("Manga", "Yes"),
    ]
    linhas = "".join(f"  <{nome}>{escape(valor)}</{nome}>\n" for nome, valor in campos if valor)
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<ComicInfo xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n'
        f"{linhas}</ComicInfo>\n"
    )


def _imagem(caminho: Path, leve: bool) -> tuple[bytes, str]:
    """A imagem da página e a extensão dela."""
    if leve and caminho.suffix.lower() == ".png":
        with Image.open(caminho) as imagem:
            if imagem.mode in ("RGB", "L") and max(imagem.size) <= _LADO_MAXIMO_JPEG:
                em_jpeg = _gravar(imagem, "JPEG", quality=_QUALIDADE, subsampling=0)  # com as cores inteiras: as letras não borram
                if len(em_jpeg) < caminho.stat().st_size:
                    return em_jpeg, ".jpg"
    return caminho.read_bytes(), caminho.suffix.lower()


def _gravar(imagem: Image.Image, formato: str, **opcoes) -> bytes:
    saida = io.BytesIO()
    imagem.save(saida, formato, **opcoes)
    return saida.getvalue()


def montar_cbz(capitulo: CapituloParaExportar, leve: bool = False) -> bytes:
    saida = io.BytesIO()
    digitos = max(3, len(str(len(capitulo.paginas))))
    # Sem compressão: as imagens já são comprimidas, e assim abre mais rápido.
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_STORED) as cbz:
        for i, pagina in enumerate(capitulo.paginas, start=1):
            dados, extensao = _imagem(pagina.caminho, leve)
            cbz.writestr(f"{i:0{digitos}d}{extensao}", dados)
        cbz.writestr(FICHA, _comic_info(capitulo))
    return saida.getvalue()


def largura_das_folhas(tamanhos: list[tuple[int, int]]) -> float:
    """Todas as folhas do PDF têm a mesma largura, a mais comum no capítulo: senão, no iPad, umas páginas aparecem menores que as
    outras."""
    comum = Counter(largura for largura, _ in tamanhos).most_common(1)[0][0]
    return min(comum, _LADO_MAXIMO_PDF / max(altura / largura for largura, altura in tamanhos))


def montar_pdf(capitulo: CapituloParaExportar, leve: bool = False) -> bytes:
    documento = pymupdf.open()
    largura_da_folha = largura_das_folhas([(p.largura, p.altura) for p in capitulo.paginas])
    try:
        for pagina in capitulo.paginas:
            dados, extensao = _imagem(pagina.caminho, leve)
            if extensao not in _ACEITOS_NO_PDF:
                with Image.open(pagina.caminho) as imagem:
                    if leve:
                        dados = _gravar(imagem.convert("RGB"), "JPEG", quality=_QUALIDADE, subsampling=0)
                    else:
                        dados = _gravar(imagem.convert("RGBA" if imagem.mode in ("RGBA", "LA", "P") else "RGB"), "PNG")
            with Image.open(io.BytesIO(dados)) as imagem:
                largura, altura = imagem.size
            folha = documento.new_page(width=largura_da_folha, height=altura * largura_da_folha / largura)
            folha.insert_image(folha.rect, stream=dados)
        documento.set_metadata(
            {"title": f"{capitulo.obra_titulo} - Capítulo {formatar_numero(capitulo.numero)}", "creator": NOME_DO_APP}
        )
        # Compressão sem perda (sem ela, as imagens PNG ficam umas 5 vezes maiores dentro do PDF).
        return documento.tobytes(garbage=3, deflate=True, deflate_images=True)
    finally:
        documento.close()


def montar(capitulo: CapituloParaExportar, formato: str, leve: bool = False) -> bytes:
    return montar_cbz(capitulo, leve) if formato == "cbz" else montar_pdf(capitulo, leve)


class _SaidaAosPoucos(io.RawIOBase):
    """Recebe o que o zip escreve e entrega aos pedaços (o zip não precisa voltar atrás no arquivo)."""

    def __init__(self) -> None:
        self._pedaco = bytearray()

    def writable(self) -> bool:
        return True

    def write(self, dados) -> int:
        self._pedaco += dados
        return len(dados)

    def retirar(self) -> bytes:
        pedaco = bytes(self._pedaco)
        self._pedaco.clear()
        return pedaco


def zip_de_varios(capitulos: list[CapituloParaExportar], formato: str, pasta: str) -> Iterator[bytes]:
    """Um .zip com um arquivo por capítulo dentro da pasta da obra, entregue aos pedaços."""
    saida = _SaidaAosPoucos()
    usados: set[str] = set()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_STORED) as pacote:
        for capitulo in capitulos:
            nome = capitulo.nome
            while nome in usados:
                nome += " (2)"
            usados.add(nome)
            pacote.writestr(f"{pasta}/{nome}.{formato}", montar(capitulo, formato))
            yield saida.retirar()
    yield saida.retirar()

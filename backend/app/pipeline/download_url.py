"""Importação por link: baixa as páginas de um capítulo a partir de URLs.

Duas formas de uso:
- Um único link de página (HTML): o app procura as imagens do capítulo na página e baixa todas.
- Links diretos das imagens (um ou vários, na ordem das páginas), ou um link direto de CBZ/ZIP/PDF.

Sites que montam as páginas só com JavaScript, exigem login ou bloqueiam downloads não funcionam;
nesses casos a usuária deve salvar as imagens e importar por arquivo.
"""

import io
import statistics
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import PurePosixPath
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.core.texto import plural
from app.pipeline.importacao import (
    EXTENSOES_ARQUIVO,
    TAMANHO_MAXIMO_IMAGEM,
    CapituloExtraido,
    ErroImportacao,
    PaginaExtraida,
    _ler_imagem,
    extrair_paginas,
)

# Função chamada para informar o progresso: (texto da etapa, feito, total ou None).
AoProgredir = Callable[[str, int, int | None], None]

CABECALHOS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}
MAXIMO_IMAGENS = 500
DOWNLOADS_SIMULTANEOS = 4
ATRIBUTOS_DE_IMAGEM = ("data-src", "data-lazy-src", "data-original", "data-url", "src")

# Trocado nos testes por um transporte falso (sem internet).
TRANSPORTE: httpx.BaseTransport | None = None


def _validar_urls(urls: list[str]) -> list[str]:
    limpas = [u.strip() for u in urls if u and u.strip()]
    if not limpas:
        raise ErroImportacao("Cole pelo menos um link.")
    if len(limpas) > MAXIMO_IMAGENS:
        raise ErroImportacao(f"São links demais (máximo de {MAXIMO_IMAGENS}).")
    for url in limpas:
        partes = urlparse(url)
        if partes.scheme not in ("http", "https") or not partes.netloc:
            raise ErroImportacao(f"Isto não parece um link válido: {url[:80]}")
    return limpas


def _tipo(resposta: httpx.Response) -> str:
    return resposta.headers.get("content-type", "").split(";")[0].strip().lower()


def _baixar(cliente: httpx.Client, url: str, referer: str | None = None) -> httpx.Response:
    cabecalhos = {"Referer": referer} if referer else {}
    try:
        resposta = cliente.get(url, headers=cabecalhos)
    except httpx.TimeoutException as erro:
        raise ErroImportacao("O site demorou demais para responder. Tente de novo mais tarde.") from erro
    except httpx.HTTPError as erro:
        raise ErroImportacao("Não consegui acessar o link. Confira se ele está certo e se há internet.") from erro
    if resposta.status_code in (401, 403):
        raise ErroImportacao(
            "O site não deixou o app baixar as páginas. Salve as imagens no computador "
            "e importe pela opção de arquivo ou pasta."
        )
    if resposta.status_code == 404:
        raise ErroImportacao("A página do link não existe (erro 404). Confira se o link está certo.")
    if resposta.status_code >= 400:
        raise ErroImportacao(f"O site respondeu com erro ({resposta.status_code}). Tente de novo mais tarde.")
    if len(resposta.content) > TAMANHO_MAXIMO_IMAGEM:
        raise ErroImportacao("Um dos arquivos do link é grande demais.")
    return resposta


def imagens_da_pagina(html: str, url_base: str) -> list[str]:
    """Encontra os links das imagens numa página HTML, na ordem em que aparecem."""
    sopa = BeautifulSoup(html, "html.parser")
    encontradas: list[str] = []
    for img in sopa.find_all("img"):
        endereco = None
        for atributo in ATRIBUTOS_DE_IMAGEM:
            valor = (img.get(atributo) or "").strip()
            if valor and not valor.startswith("data:"):
                endereco = valor
                break
        if endereco is None:
            srcset = (img.get("data-srcset") or img.get("srcset") or "").strip()
            if srcset:
                endereco = srcset.split(",")[-1].strip().split(" ")[0]
        if endereco:
            completo = urljoin(url_base, endereco)
            if urlparse(completo).scheme in ("http", "https") and completo not in encontradas:
                encontradas.append(completo)
    return encontradas[:MAXIMO_IMAGENS]


def _filtrar_paginas(imagens: list[PaginaExtraida]) -> list[PaginaExtraida]:
    """Descarta ícones, logos e anúncios, ficando com as páginas do capítulo.

    As páginas de um capítulo costumam ter a mesma largura; pedaços curtos de tiras de manhwa
    também têm essa largura e são mantidos.
    """
    grandes = [i for i in imagens if i.largura >= 300 and i.largura * i.altura >= 100_000]
    if not grandes:
        return []
    ids_grandes = {id(i) for i in grandes}
    largura_referencia = statistics.median(i.largura for i in grandes)
    return [
        i
        for i in imagens
        if abs(i.largura - largura_referencia) <= 0.05 * largura_referencia
        or (id(i) in ids_grandes and i.largura >= 0.6 * largura_referencia)
    ]


def _baixar_imagens(
    cliente: httpx.Client, urls: list[str], referer: str | None, ao_progredir: AoProgredir, estrito: bool
) -> tuple[list[PaginaExtraida | None], int]:
    """Baixa várias imagens mantendo a ordem. Devolve (imagens, quantidade de falhas)."""
    total = len(urls)
    feitos = 0
    trava = threading.Lock()
    ao_progredir(f"Baixando página 1 de {total}…", 0, total)

    def baixar_uma(url: str) -> PaginaExtraida | None:
        nonlocal feitos
        try:
            resposta = _baixar(cliente, url, referer)
            imagem = _ler_imagem(resposta.content)
            if imagem is None and estrito:
                raise ErroImportacao(f"Este link não é uma imagem: {url[:80]}")
        except ErroImportacao:
            if estrito:
                raise
            imagem = None
        with trava:
            feitos += 1
            ao_progredir(f"Baixando página {min(feitos + 1, total)} de {total}…", feitos, total)
        return imagem

    with ThreadPoolExecutor(max_workers=DOWNLOADS_SIMULTANEOS) as executor:
        resultados = list(executor.map(baixar_uma, urls))
    return resultados, sum(1 for r in resultados if r is None)


def baixar_paginas(urls: list[str], ao_progredir: AoProgredir) -> tuple[CapituloExtraido, str | None]:
    """Baixa as páginas e devolve (páginas em ordem, aviso opcional para a usuária)."""
    urls = _validar_urls(urls)
    with httpx.Client(
        headers=CABECALHOS, follow_redirects=True, timeout=30.0, transport=TRANSPORTE
    ) as cliente:
        if len(urls) == 1:
            ao_progredir("Abrindo o link…", 0, None)
            resposta = _baixar(cliente, urls[0])
            tipo = _tipo(resposta)
            nome = PurePosixPath(urlparse(str(resposta.url)).path).name or "arquivo"

            if tipo.startswith("text/html") or tipo == "application/xhtml+xml":
                ao_progredir("Procurando as páginas…", 0, None)
                candidatas = imagens_da_pagina(resposta.text, str(resposta.url))
                if not candidatas:
                    raise ErroImportacao(
                        "Não encontrei imagens nessa página. Alguns sites carregam as páginas de um "
                        "jeito que o app não consegue ler. Salve as imagens e importe por arquivo ou pasta."
                    )
                baixadas, falhas = _baixar_imagens(
                    cliente, candidatas, str(resposta.url), ao_progredir, estrito=False
                )
                paginas = _filtrar_paginas([b for b in baixadas if b is not None])
                if not paginas:
                    raise ErroImportacao(
                        "Não consegui baixar as páginas desse link. O site pode estar bloqueando "
                        "downloads. Salve as imagens e importe por arquivo ou pasta."
                    )
                aviso = None
                if falhas:
                    verbo = "pôde ser baixada" if falhas == 1 else "puderam ser baixadas"
                    aviso = (
                        f"{plural(falhas, 'imagem', 'imagens')} da página não {verbo}. "
                        "Confira se não falta nenhuma página no capítulo."
                    )
                return CapituloExtraido(paginas, None if falhas else {"estado": "certa"}), aviso

            if tipo == "application/pdf" or PurePosixPath(nome).suffix.lower() in EXTENSOES_ARQUIVO | {".pdf"} \
                    or tipo in ("application/zip", "application/x-cbz", "application/vnd.comicbook+zip"):
                if PurePosixPath(nome).suffix.lower() not in EXTENSOES_ARQUIVO | {".pdf"}:
                    nome += ".pdf" if tipo == "application/pdf" else ".zip"
                ao_progredir("Organizando as páginas…", 0, None)
                return extrair_paginas([(nome, io.BytesIO(resposta.content))]), None

            imagem = _ler_imagem(resposta.content)
            if imagem is None:
                raise ErroImportacao("O link não é uma página de capítulo, imagem, CBZ, ZIP nem PDF.")
            return CapituloExtraido([imagem]), None

        # Vários links: cada um deve ser uma imagem, na ordem das páginas.
        baixadas, _ = _baixar_imagens(cliente, urls, None, ao_progredir, estrito=True)
        return CapituloExtraido([b for b in baixadas if b is not None]), None

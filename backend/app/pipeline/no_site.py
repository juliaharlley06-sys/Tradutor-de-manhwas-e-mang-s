"""Que capítulos há no site de onde ela pega a obra: o app abre a página do link, como ela faria, e lê a lista.

O jeito de se portar num site: um pedido por obra, de vez em quando; dizer quem é no `User-Agent`; seguir o robots.txt; e,
se o site não quer programas (vários não querem), não insistir nem se disfarçar: o app diz a ela que ali não consegue.
"""

import re
import threading
import time
from collections import defaultdict
from dataclasses import dataclass
from functools import cache
from math import floor
from urllib.parse import unquote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, Tag

from app.pipeline.sites import CAPITULO, nome_do_site

NOME = "leitor-pessoal"
CABECALHOS = {"User-Agent": f"{NOME}/0.1", "Accept": "text/html,application/json;q=0.9", "Accept-Language": "en,pt-BR;q=0.8"}
INTERVALO = 1.0  # segundos entre dois pedidos ao mesmo site, se o robots.txt dele não pedir mais
INTERVALO_MAXIMO = 30.0
VALIDADE_DO_ROBOTS = 86_400.0  # segundos
DESVIOS = 5  # quantas vezes um endereço pode levar a outro

# Trocado nos testes por um transporte falso (sem internet).
TRANSPORTE: httpx.BaseTransport | None = None


@dataclass(frozen=True)
class NoSite:
    """O que o site respondeu. `estado`: ok | nao_deixa (não aceita programas) | sem_lista (a página não tem uma lista de
    capítulos) | sumiu (o endereço não existe mais)."""

    estado: str
    capitulos: tuple[float, ...] = ()  # os que dá para abrir
    trancados: tuple[float, ...] = ()  # já estão na lista, mas o site cobra por eles


class SiteFora(Exception):
    """Sem internet ou com o site fora do ar: vale o que já se sabia."""


class _NaoDeixa(Exception):
    pass


class _Sumiu(Exception):
    pass


# ---------- Os pedidos ----------

_travas: dict[str, threading.Lock] = defaultdict(threading.Lock)  # um pedido por vez em cada site
_proximo_pedido: dict[str, float] = {}  # time.monotonic()
_robots: dict[str, tuple[float, "_Robots"]] = {}


@dataclass(frozen=True)
class _Robots:
    regras: tuple[tuple[bool, str], ...]  # (deixa?, começo do caminho)
    intervalo: float

    def deixa(self, url: str) -> bool:
        """Vale a regra mais comprida que serve para o caminho; empatadas, a que deixa (RFC 9309)."""
        partes = urlparse(url)
        caminho = (partes.path or "/") + (f"?{partes.query}" if partes.query else "")
        servem = [(len(regra), deixa) for deixa, regra in self.regras if re.match(_em_regex(regra), caminho)]
        return max(servem, default=(0, True))[1]


def _em_regex(regra: str) -> str:
    return re.sub(r"\\\$$", "$", re.escape(regra).replace(r"\*", ".*"))


def _ler_robots(texto: str) -> _Robots:
    """As regras do grupo com o nome do app ou, se não houver, as do grupo de todos ("*")."""
    grupos: dict[str, list[tuple[bool, str]]] = {}
    esperas: dict[str, float] = {}
    nomes: list[str] = []
    ainda_nos_nomes = False
    for linha in texto.splitlines():
        campo, _, valor = linha.split("#")[0].partition(":")
        campo, valor = campo.strip().lower(), valor.strip()
        if campo == "user-agent":
            nomes = [*(nomes if ainda_nos_nomes else ()), valor.lower()]
            grupos.setdefault(valor.lower(), [])
            ainda_nos_nomes = True
            continue
        ainda_nos_nomes = ainda_nos_nomes and not campo
        for nome in nomes:
            if campo in ("allow", "disallow") and valor:
                grupos[nome].append((campo == "allow", valor))
            elif campo == "crawl-delay" and re.fullmatch(r"\d+(?:\.\d+)?", valor):
                esperas[nome] = float(valor)
    grupo = NOME if NOME in grupos else "*"
    return _Robots(tuple(grupos.get(grupo, ())), min(max(INTERVALO, esperas.get(grupo, 0.0)), INTERVALO_MAXIMO))


@cache
def _cliente(transporte: httpx.BaseTransport | None) -> httpx.Client:
    return httpx.Client(headers=CABECALHOS, timeout=20.0, transport=transporte)


def _abrir(metodo: str, url: str, intervalo: float, seguir: bool = False) -> httpx.Response:
    site = urlparse(url).netloc
    time.sleep(max(0.0, _proximo_pedido.get(site, 0.0) - time.monotonic()))
    try:
        return _cliente(TRANSPORTE).request(metodo, url, follow_redirects=seguir)
    except httpx.HTTPError as erro:
        raise SiteFora from erro
    finally:
        _proximo_pedido[site] = time.monotonic() + intervalo


def _robots_do_site(url: str) -> _Robots:
    partes = urlparse(url)
    guardado = _robots.get(partes.netloc)
    if guardado and time.monotonic() - guardado[0] < VALIDADE_DO_ROBOTS:
        return guardado[1]
    resposta = _abrir("GET", f"{partes.scheme}://{partes.netloc}/robots.txt", INTERVALO, seguir=True)
    if resposta.status_code in (401, 403):
        raise _NaoDeixa
    if resposta.status_code == 429 or resposta.status_code >= 500:
        raise SiteFora
    robots = _ler_robots(resposta.text if resposta.status_code == 200 else "")
    _robots[partes.netloc] = (time.monotonic(), robots)
    return robots


def _pedir(url: str, metodo: str = "GET") -> httpx.Response:
    for _ in range(DESVIOS):
        with _travas[urlparse(url).netloc]:
            robots = _robots_do_site(url)
            if not robots.deixa(url):
                raise _NaoDeixa
            resposta = _abrir(metodo, url, robots.intervalo)
        if resposta.next_request is None:
            break
        # O site mudou de endereço: agora valem as regras do novo.
        metodo, url = resposta.next_request.method, str(resposta.next_request.url)
    else:
        raise SiteFora  # dá voltas sem chegar
    if resposta.status_code in (401, 403, 451) or "cf-mitigated" in resposta.headers:  # o último: "prove que é gente"
        raise _NaoDeixa
    if resposta.status_code in (404, 410):
        raise _Sumiu
    if resposta.status_code >= 400:
        raise SiteFora
    return resposta


# ---------- A lista de capítulos ----------

_NUMERO = r"(\d{1,4}(?:[-_.]\d{1,2})?)(?!\d)"
_NO_TEXTO = re.compile(rf"\b{CAPITULO}[-_ .:#]*{_NUMERO}", re.IGNORECASE)
# Depois do nome da obra, no endereço: "/chapter/12", "-chapter-12", "/vol-2/ch-12"… ou só "/12".
_NO_ENDERECO = re.compile(rf"(?:[^?#]*?[-_/]{CAPITULO}[-_/ .]*|/){_NUMERO}(?=[-_/?#.]|$)", re.IGNORECASE)
# O que um site põe na linha de um capítulo pago ("Locked", o desenho de um cadeado, o preço em moedas).
_TRANCADO = re.compile(r"(?<![a-z])(?:lock(?:ed)?|coins?|premium|paywall)(?![a-z])", re.IGNORECASE)
_PAGINAS_DE_LISTA = {"list", "chapters", "index.html", "index.php"}  # no fim do endereço, e não são o nome da obra
SEGUIDOS_PERDIDOS = 3  # quanto um buraco ou um número repetido pesa contra uma lista
COMECO = 2  # quanto pesa a favor ela começar do primeiro capítulo
LISTA_CLARA = 5  # com esta nota, não há dúvida


def _numero(achado: re.Match | None) -> float | None:
    return float(re.sub(r"[-_]", ".", achado[1])) if achado else None


def _nota(numeros: dict[float, set[str]]) -> int:
    """Quanto um punhado de links parece a lista de capítulos de uma obra só: números seguidos, sem buracos e sem o mesmo
    número em dois endereços. Os de várias obras juntas ("Ch. 58", "Ch. 30", "Ch. 29") parecem pouco."""
    inteiros = sorted({floor(n) for n in numeros})
    seguidos = sum(b - a == 1 for a, b in zip(inteiros, inteiros[1:], strict=False))
    buracos = len(inteiros) - 1 - seguidos
    repetidos = sum(len(enderecos) - 1 for enderecos in numeros.values())
    return seguidos - SEGUIDOS_PERDIDOS * (buracos + repetidos) + COMECO * (inteiros[0] <= 1)


def ler_lista(html: str, url: str, ja_tem: frozenset[float] = frozenset()) -> NoSite:
    """Os capítulos da obra na página dela. `ja_tem`: os que ela já pegou ali, que ajudam a reconhecer a lista certa."""
    pedacos = [p for p in urlparse(url).path.split("/") if p and p.lower() not in _PAGINAS_DE_LISTA]
    if not pedacos:
        return NoSite("sem_lista")  # é o site, e não a página da obra
    nome = "|".join({re.escape(pedacos[-1]), re.escape(unquote(pedacos[-1]))})
    da_obra = re.compile(rf"(?<![^/\"'=])(?:{nome})(?=[-_/])([^\"'\s<>\\]*)", re.IGNORECASE)

    def numero_no_endereco(endereco: str) -> float | None:
        achado = da_obra.search(unquote(endereco))
        return _numero(_NO_ENDERECO.match(achado[1])) if achado else None

    # Com o nome da obra no endereço não há dúvida. Muitos sites montam a lista com um programa na própria página, e os
    # endereços estão no texto dele.
    texto = html.replace("\\/", "/").replace("\\u002F", "/")
    certos = {n for achado in da_obra.finditer(texto) if (n := _numero(_NO_ENDERECO.match(achado[1]))) is not None}

    # Nos outros, só o texto do link diz o capítulo, e a página também mostra os de outras obras: a lista é o pedaço da
    # página em que os números mais parecem os de uma obra só.
    grupos: dict[int, dict[float, set[str]]] = defaultdict(lambda: defaultdict(set))
    links: list[tuple[Tag, float]] = []
    for link in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        endereco = urljoin(url, link["href"])
        n = _numero(_NO_TEXTO.search(link.get_text(" ", strip=True)))
        n = numero_no_endereco(endereco) if n is None else n
        if n is None:
            continue
        links.append((link, n))
        for parte in (link, *link.parents):
            grupos[id(parte)][n].add(endereco)
    if grupos:
        melhor = max(grupos.values(), key=lambda g: (_nota(g) + len(ja_tem & g.keys()), -len(g)))
        if _nota(melhor) < LISTA_CLARA:  # obra com poucos capítulos: a lista dela vem antes das de outras
            melhor = next((g for g in grupos.values() if _nota(g) >= COMECO), melhor)
        conhecidos = len(ja_tem & melhor.keys())
        parece = _nota(melhor) >= (COMECO if 2 * conhecidos >= len(ja_tem) else LISTA_CLARA)
        if certos <= melhor.keys() and (certos or parece):
            certos = set(melhor)
    if not certos:
        return NoSite("sem_lista")

    trancados = {n for link, n in links if n in certos and _TRANCADO.search(_linha(link, n, grupos))}
    if len(trancados) == len(certos):
        trancados = set()  # se todos têm a marca, ela não quer dizer isso
    return NoSite("ok", tuple(sorted(certos - trancados)), tuple(sorted(trancados)))


def _linha(link: Tag, n: float, grupos: dict[int, dict[float, set[str]]]) -> str:
    """O pedaço da página que é só desse capítulo."""
    linha = link
    for parte in link.parents:
        if grupos[id(parte)].keys() != {n}:
            break
        linha = parte
    return str(linha)


# ---------- Cada site ----------

_MANGADEX = re.compile(r"/(?:title|manga)/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})", re.IGNORECASE)
IDIOMAS_DO_MANGADEX = {"zh": ("zh", "zh-hk")}


def _no_mangadex(serie: str, idioma: str) -> NoSite:
    """A página dele vem vazia (um programa a monta), mas o site tem um endereço próprio para programas."""
    idiomas = "&".join(f"translatedLanguage[]={i}" for i in IDIOMAS_DO_MANGADEX.get(idioma, (idioma,)))
    volumes = _pedir(f"https://api.mangadex.org/manga/{serie}/aggregate?{idiomas}").json().get("volumes") or {}
    numeros = set()
    for volume in volumes.values() if isinstance(volumes, dict) else volumes:
        capitulos = volume["chapters"]
        for capitulo in capitulos.values() if isinstance(capitulos, dict) else capitulos:
            if re.fullmatch(r"\d+(?:\.\d+)?", capitulo["chapter"]) and not capitulo.get("isUnavailable"):
                numeros.add(float(capitulo["chapter"]))
    return NoSite("ok", tuple(sorted(numeros))) if numeros else NoSite("sem_lista")


def olhar(url: str, idioma: str | None = None, ja_tem: frozenset[float] = frozenset()) -> NoSite:
    """`idioma`: o das páginas que ela baixa (num site com a mesma obra em várias línguas)."""
    try:
        if nome_do_site(url) == "mangadex.org" and (achado := _MANGADEX.search(url)):
            return _no_mangadex(achado[1].lower(), idioma or "en")
        if not urlparse(url).path.strip("/"):
            return NoSite("sem_lista")
        resposta = _pedir(url)
        if not urlparse(str(resposta.url)).path.strip("/"):  # a página que não existe mais leva à inicial
            return NoSite("sumiu")
        if "html" not in resposta.headers.get("content-type", ""):
            return NoSite("sem_lista")
        lido = ler_lista(resposta.text, url, ja_tem)
        if lido.estado == "sem_lista" and 'id="manga-chapters-holder"' in resposta.text:
            # Um modelo de site muito usado traz a lista depois, neste endereço.
            lido = ler_lista(_pedir(f"{str(resposta.url).rstrip('/')}/ajax/chapters/", "POST").text, url, ja_tem)
        return lido
    except _NaoDeixa:
        return NoSite("nao_deixa")
    except _Sumiu:
        return NoSite("sumiu")

"""O catálogo que diz se uma obra terminou, quantos capítulos já saíram e quais se parecem com ela: o MangaUpdates
(https://api.mangaupdates.com/), gratuito e sem conta.

O que ele pede de quem usa: dizer que os dados são dele, com um link; apresentar-se no `User-Agent`; poucos pedidos por
segundo; guardar o que já foi buscado; e esperar quando ele mandar (`Retry-After`). Do computador só sai o nome da obra.
"""

import io
import os
import re
import threading
import time
from dataclasses import dataclass
from functools import cache
from urllib.parse import urlparse

import httpx
from PIL import Image

ENDERECO = os.environ.get("TRADUTOR_CATALOGO", "https://api.mangaupdates.com/v1")
CABECALHOS = {"User-Agent": "leitor-pessoal/0.1", "Accept": "application/json"}
INTERVALO = 0.6  # segundos entre um pedido e outro (as capas não entram na conta: são só imagens)
CAPAS_JUNTAS = 3
ESPERA_MAXIMA = 5.0  # segundos que alguém espera a vez; mais do que isso, o catálogo mandou esperar
ACHADAS = 6  # quantas aparecem numa busca

# Trocado nos testes por um transporte falso (sem internet).
TRANSPORTE: httpx.BaseTransport | None = None

NAO_SAO_QUADRINHOS = {"Novel", "Doujinshi", "Artbook", "Drama CD"}
GENEROS_ADULTOS = {"Adult", "Hentai", "Smut"}

_trava = threading.Lock()
_poucas_capas = threading.Semaphore(CAPAS_JUNTAS)
_proximo_pedido = 0.0  # time.monotonic()


class CatalogoFora(Exception):
    """O catálogo não respondeu. A mensagem já é para a usuária."""


class SemEssaObra(CatalogoFora):
    """O catálogo respondeu que não tem mais essa obra."""


@dataclass(frozen=True)
class Achada:
    """Uma obra numa busca ou numa indicação."""

    id: int
    titulo: str
    url: str
    capa: str | None
    tipo: str = ""  # Manga, Manhwa, Manhua…
    ano: str = ""
    adulta: bool = False


@dataclass(frozen=True)
class Situacao:
    estado: str | None  # no original: completa | em_andamento | em_pausa | cancelada; None = o catálogo não diz
    ultimo: float | None  # o último capítulo que saiu em inglês, contando desde o começo da obra
    total: float | None  # quantos ela tem no original
    acabou: bool  # não sai mais nada: terminou no original, e todos já saíram em inglês


@dataclass(frozen=True)
class Serie:
    achada: Achada
    situacao: Situacao
    oficiais: list[str]  # editoras que a publicam em inglês
    indicadas: list[Achada]  # da mais parecida para a menos


def _esperar_a_vez(intervalo: float) -> None:
    global _proximo_pedido
    with _trava:
        falta = _proximo_pedido - time.monotonic()
        if falta > ESPERA_MAXIMA:
            raise CatalogoFora("O catálogo pediu para esperar um pouco. Tente de novo mais tarde.")
        _proximo_pedido = max(_proximo_pedido, time.monotonic()) + intervalo
    time.sleep(max(0.0, falta))


@cache
def _cliente(transporte: httpx.BaseTransport | None) -> httpx.Client:
    """Um só, sempre aberto: abrir uma conexão para cada pedido levava mais tempo do que o próprio pedido."""
    return httpx.Client(headers=CABECALHOS, timeout=20.0, follow_redirects=True, transport=transporte)


def _pedir(metodo: str, url: str, intervalo: float | None = None, **opcoes) -> httpx.Response:
    global _proximo_pedido
    _esperar_a_vez(INTERVALO if intervalo is None else intervalo)
    try:
        resposta = _cliente(TRANSPORTE).request(metodo, url, **opcoes)
    except httpx.HTTPError as erro:
        raise CatalogoFora("Não consegui falar com o catálogo. Confira a internet e tente de novo.") from erro
    if resposta.status_code in (429, 503):
        pedida = resposta.headers.get("retry-after", "")
        with _trava:
            _proximo_pedido = time.monotonic() + (min(int(pedida), 86_400) if pedida.isdigit() else 60)
        raise CatalogoFora("O catálogo pediu para esperar um pouco. Tente de novo mais tarde.")
    if resposta.status_code == 404:
        raise SemEssaObra("O catálogo não tem mais essa obra.")
    if resposta.status_code >= 400:
        raise CatalogoFora("O catálogo respondeu com erro. Tente de novo mais tarde.")
    return resposta


def _achada(dados: dict, nome: str = "") -> Achada:
    """`dados`: o registro de uma obra (numa busca ou inteiro) ou uma indicação, que tem só o nome e a capa."""
    return Achada(
        id=int(dados["series_id"]),
        titulo=dados.get("title") or dados.get("series_name") or nome,
        url=dados.get("url") or dados.get("series_url") or "",
        capa=((dados.get("image") or dados.get("series_image") or {}).get("url") or {}).get("original"),
        tipo=dados.get("type") or "",
        ano=dados.get("year") or "",
        adulta=any(g.get("genre") in GENEROS_ADULTOS for g in dados.get("genres") or []),
    )


def procurar(nome: str) -> list[Achada]:
    achadas = [
        _achada(resultado["record"], resultado.get("hit_title") or "")
        for resultado in _pedir("POST", f"{ENDERECO}/series/search", json={"search": nome, "perpage": 15}).json()["results"]
    ]
    return [a for a in achadas if a.tipo not in NAO_SAO_QUADRINHOS][:ACHADAS]


def buscar(serie_id: int) -> Serie:
    dados = _pedir("GET", f"{ENDERECO}/series/{serie_id}").json()
    indicadas = [
        _achada(indicada)
        for lista in ("recommendations", "category_recommendations")  # das pessoas, depois as do próprio catálogo
        for indicada in sorted(dados.get(lista) or [], key=lambda i: -(i.get("weight") or 0))
    ]
    return Serie(
        achada=_achada(dados),
        situacao=situacao(dados.get("status") or "", dados.get("latest_chapter"), bool(dados.get("completed"))),
        oficiais=sorted(
            editora["publisher_name"]
            for editora in dados.get("publishers") or []
            if editora.get("type") == "English" and "defunct" not in (editora.get("notes") or "").lower()
        ),
        indicadas=list({i.id: i for i in indicadas}.values()),
    )


_ESTADOS = (
    ("em_andamento", r"ongoing"),
    ("em_pausa", r"(?:on )?hiatus"),
    ("completa", r"completed?"),
    ("cancelada", r"cancell?ed|discontinued|dropped"),
)
_CAPITULOS = re.compile(r"(\d+)[~+]?\s*(?:chapters?|chs?\b)", re.IGNORECASE)
_VOLUMES = re.compile(r"\bvol(?:ume)?s?\b|\bomnibus|\bprint\b", re.IGNORECASE)
# Do capítulo tal ao tal: "(86-122)", "(312~)".
_FAIXA = re.compile(r"\(\s*(\d+)\s*\\?[-–~]\s*(\d+)?\s*\)")
FOLGA = 2  # capítulos: o prólogo e o epílogo entram numa conta e na outra não


def _estado(texto: str) -> str | None:
    return next(
        (nome for nome, palavras in _ESTADOS if re.search(rf"\((?:[^()]*; *)?(?:{palavras})\b", texto, re.IGNORECASE)), None
    )


def _contar(linhas: list[str]) -> tuple[float | None, list[float], bool]:
    """Quantos capítulos a obra tem, quantos em cada temporada ("S1: …", "Epilogue: …") e se o texto diz de qual a qual
    vai cada uma."""
    inteiras, partes, fins, tem_faixa = [], [], [], False
    for linha in linhas:
        if not (achado := _CAPITULOS.search(linha)):
            continue
        (partes if ":" in linha[: achado.start()] else inteiras).append(float(achado[1]))
        for comeco, fim in _FAIXA.findall(linha):
            if int(comeco) < 1900:  # senão, são anos
                tem_faixa = True
                fins.append(float(fim or 0))
    return max([inteiras[0] if inteiras else sum(partes), *fins]) or None, partes, tem_faixa


def situacao(texto: str, ultimo: float | None, toda_em_ingles: bool) -> Situacao:
    """`texto` é escrito à mão no catálogo e fala do original: "79 Chapters (Ongoing)", "200 Chapters + Prologue
    (Complete)\\n15 Volumes (Ongoing)\\n\\nS1: 110 Chapters (1-110)…". Os volumes de papel e uma temporada completa não dizem
    se a obra terminou. `ultimo` é o último que saiu em inglês, mas às vezes na conta da temporada (o 235 da 3ª, numa obra
    de 650) ou, depois que todos saíram, o de uma edição nova (o 1)."""
    linhas = texto.splitlines()
    sem_volumes = [linha for linha in linhas if _CAPITULOS.search(linha) or not _VOLUMES.search(linha)]
    estado = _estado("\n".join(sem_volumes)) or _estado(texto) or ("completa" if toda_em_ingles else None)
    total, temporadas, tem_faixa = _contar(linhas)
    ultimo = float(ultimo) if ultimo else None
    if ultimo is None or toda_em_ingles:
        ultimo = max(ultimo or 0.0, total or 0.0) or None
    elif total and ultimo < total * 0.6 and len(temporadas) > 1 and not tem_faixa and ultimo <= temporadas[-1] + FOLGA:
        ultimo += sum(temporadas[:-1])
    todos_sairam = toda_em_ingles or (total is not None and ultimo >= total - FOLGA)
    return Situacao(estado, ultimo, total, acabou=estado in ("completa", "cancelada") and todos_sairam)


def baixar_capa(url: str) -> bytes:
    """A capa em JPEG."""
    if not f".{urlparse(url).hostname}".endswith(".mangaupdates.com") and not url.startswith(ENDERECO):
        raise CatalogoFora("Esta capa não é do catálogo.")
    with _poucas_capas:
        dados = _pedir("GET", url, intervalo=0.0).content
    saida = io.BytesIO()
    try:
        with Image.open(io.BytesIO(dados)) as imagem:
            imagem.convert("RGB").save(saida, format="JPEG", quality=90)
    except Exception as erro:  # noqa: BLE001
        raise CatalogoFora("A capa do catálogo não abriu.") from erro
    return saida.getvalue()

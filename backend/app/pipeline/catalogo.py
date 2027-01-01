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
from urllib.parse import urlparse

import httpx
from PIL import Image

ENDERECO = os.environ.get("TRADUTOR_CATALOGO", "https://api.mangaupdates.com/v1")
CABECALHOS = {"User-Agent": "leitor-pessoal/0.1", "Accept": "application/json"}
INTERVALO = 0.6  # segundos entre um pedido e outro
ESPERA_MAXIMA = 5.0  # segundos que alguém espera a vez; mais do que isso, o catálogo mandou esperar
ACHADAS = 6  # quantas aparecem numa busca

# Trocado nos testes por um transporte falso (sem internet).
TRANSPORTE: httpx.BaseTransport | None = None

NAO_SAO_QUADRINHOS = {"Novel", "Doujinshi", "Artbook", "Drama CD"}
GENEROS_ADULTOS = {"Adult", "Hentai", "Smut"}

_trava = threading.Lock()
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
class Serie:
    achada: Achada
    estado: str | None  # completa | em_andamento | em_pausa | cancelada; None = o catálogo não diz
    ultimo: float | None  # último capítulo que saiu
    oficiais: list[str]  # editoras que a publicam em inglês
    indicadas: list[Achada]  # da mais parecida para a menos


def _esperar_a_vez() -> None:
    global _proximo_pedido
    with _trava:
        falta = _proximo_pedido - time.monotonic()
        if falta > ESPERA_MAXIMA:
            raise CatalogoFora("O catálogo pediu para esperar um pouco. Tente de novo mais tarde.")
        _proximo_pedido = max(_proximo_pedido, time.monotonic()) + INTERVALO
    time.sleep(max(0.0, falta))


def _pedir(metodo: str, url: str, **opcoes) -> httpx.Response:
    global _proximo_pedido
    _esperar_a_vez()
    try:
        with httpx.Client(headers=CABECALHOS, timeout=20.0, follow_redirects=True, transport=TRANSPORTE) as cliente:
            resposta = cliente.request(metodo, url, **opcoes)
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
    estado, ultimo = situacao(dados.get("status") or "", dados.get("latest_chapter"), bool(dados.get("completed")))
    indicadas = [
        _achada(indicada)
        for lista in ("recommendations", "category_recommendations")  # das pessoas, depois as do próprio catálogo
        for indicada in sorted(dados.get(lista) or [], key=lambda i: -(i.get("weight") or 0))
    ]
    return Serie(
        achada=_achada(dados),
        estado=estado,
        ultimo=ultimo,
        oficiais=sorted(
            editora["publisher_name"]
            for editora in dados.get("publishers") or []
            if editora.get("type") == "English" and "defunct" not in (editora.get("notes") or "").lower()
        ),
        indicadas=list({i.id: i for i in indicadas}.values()),
    )


def situacao(texto: str, ultimo: float | None, toda_em_ingles: bool) -> tuple[str | None, float | None]:
    """O estado da obra e o último capítulo que saiu. `texto` é escrito à mão no catálogo: "79 Chapters (Ongoing)",
    "200 Chapters + Prologue (Complete)\\n\\nS1: Prologue + 110 Chapters (1-110)…". Uma temporada completa não quer dizer
    que a obra terminou. Numa obra terminada, `ultimo` às vezes é só o capítulo 1 de uma edição nova: vale o total do
    texto."""
    estado = next(
        (
            nome
            for nome, palavras in (
                ("em_andamento", r"ongoing"),
                ("em_pausa", r"(?:on )?hiatus"),
                ("completa", r"completed?"),
                ("cancelada", r"cancell?ed|discontinued|dropped"),
            )
            if re.search(rf"\((?:{palavras})\b", texto, re.IGNORECASE)
        ),
        "completa" if toda_em_ingles else None,
    )
    ultimo = float(ultimo) if ultimo else None
    if estado in ("completa", "cancelada"):
        inteiras, partes = [], []  # linhas do total e linhas de um pedaço ("S1: …", "Epilogue: …")
        for linha in texto.splitlines():
            if achado := re.search(r"(\d+)[~+]?\s*(?:chapters?|chs?\b)", linha, re.IGNORECASE):
                (partes if ":" in linha[: achado.start()] else inteiras).append(float(achado[1]))
        total = inteiras[0] if inteiras else sum(partes)
        ultimo = total or ultimo
    return estado, ultimo


def baixar_capa(url: str) -> bytes:
    """A capa em JPEG."""
    if not f".{urlparse(url).hostname}".endswith(".mangaupdates.com") and not url.startswith(ENDERECO):
        raise CatalogoFora("Esta capa não é do catálogo.")
    dados = _pedir("GET", url).content
    saida = io.BytesIO()
    try:
        with Image.open(io.BytesIO(dados)) as imagem:
            imagem.convert("RGB").save(saida, format="JPEG", quality=90)
    except Exception as erro:  # noqa: BLE001
        raise CatalogoFora("A capa do catálogo não abriu.") from erro
    return saida.getvalue()

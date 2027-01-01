"""O link do site onde ela pega os capítulos de uma obra."""

import re
from pathlib import Path
from urllib.parse import unquote, urlparse, urlunparse

CAPITULO = r"(?:chapter|chap|ch|cap[ií]tulo|cap|episode|ep)"
# Um pedaço do endereço que é só o capítulo: "chapter-12", "12", "ch_12-5".
_SO_O_CAPITULO = re.compile(rf"(?:{CAPITULO}[-_ .]*)?\d+(?:[-_.]\d+)*(?:\.html?)?", re.IGNORECASE)
_ARQUIVO = re.compile(r"\.(?:png|jpe?g|webp|gif|bmp|cbz|zip|pdf)$", re.IGNORECASE)
# O nome da obra junto com o capítulo: "nome-da-obra-chapter-12".
_NOME_E_CAPITULO = re.compile(rf"(.+?)[-_ ]+{CAPITULO}[-_ .]*\d.*", re.IGNORECASE)


def arrumar(link: str) -> str | None:
    """O mesmo link, com o "https://" que faltar. None = não parece um link."""
    link = link.strip()
    if not re.match(r"[a-z][a-z0-9+.-]*:", link, re.IGNORECASE):
        link = f"https://{link}"
    partes = urlparse(link)
    if partes.scheme.lower() not in ("http", "https") or "." not in (partes.hostname or "") or " " in link:
        return None
    return link


def nome_do_site(link: str) -> str:
    """ "site.com", sem o "www." (ou o "m." do celular, ou o "ww5." de quem troca de endereço)."""
    return re.sub(r"^(?:www\d*|ww\d+|m)\.(?=[^.]+\.)", "", urlparse(link).hostname or "")


def mudar_de_site(link: str, pagina_do_site: str) -> str:
    """A mesma página no endereço novo do site (os sites de capítulos mudam de endereço de vez em quando)."""
    novo = urlparse(pagina_do_site)
    return urlunparse(urlparse(link)._replace(scheme=novo.scheme, netloc=novo.netloc))


def pagina_inicial(link: str) -> str:
    partes = urlparse(link)
    return urlunparse((partes.scheme, partes.netloc, "/", "", "", ""))


def _pedacos(link: str) -> list[str]:
    return [p for p in urlparse(link).path.split("/") if p]


def pagina_da_obra(link_do_capitulo: str) -> str | None:
    """O endereço da obra, a partir do de um capítulo: ".../series/nome/chapter-12" → ".../series/nome". Sem um endereço
    dela ("site.com/nome-chapter-12"), o do site. O link direto de uma imagem ou de um arquivo não diz onde a obra está."""
    link = arrumar(link_do_capitulo)
    pedacos = _pedacos(link) if link else []
    if link is None or (pedacos and _ARQUIVO.search(pedacos[-1])):
        return None
    if pedacos and _SO_O_CAPITULO.fullmatch(unquote(pedacos[-1])):
        pedacos.pop()
    if pedacos and _NOME_E_CAPITULO.fullmatch(unquote(pedacos[-1])):
        pedacos = []
    partes = urlparse(link)
    return urlunparse((partes.scheme, partes.netloc, "/" + "/".join(pedacos), "", "", ""))


def colado(link: str) -> str | None:
    """O link da obra, como ela colou. Se foi com um capítulo aberto (".../nome/chapter-12"), sai o capítulo; só um número
    ("site.com/manga/1234") fica, porque pode ser o da própria obra."""
    link = arrumar(link)
    pedacos = _pedacos(link) if link else []
    ultimo = unquote(pedacos[-1]) if pedacos else ""
    return pagina_da_obra(link) if _SO_O_CAPITULO.fullmatch(ultimo) and not ultimo[0].isdigit() else link


def nome_no_link(link: str) -> str | None:
    """O nome da obra escrito no endereço ("the-duke-s-secret" → "the duke s secret"), para procurar no catálogo."""
    for pedaco in reversed(_pedacos(link)):
        pedaco = unquote(pedaco)
        if achado := _NOME_E_CAPITULO.fullmatch(pedaco):
            pedaco = achado[1]
        palavras = re.split(r"[-_+ ]+", pedaco)
        while palavras and re.search(r"\d", palavras[-1]):  # um código no fim: "nome-da-obra-3f9a1c"
            palavras.pop()
        if len(palavras) > 1:
            return " ".join(palavras)
    return None


def de_onde_veio(arquivo: Path) -> str | None:
    """A página em que ela baixou o arquivo: o Windows guarda isso junto dele (é de onde vem o aviso "este arquivo veio
    da internet")."""
    try:
        with open(f"{arquivo}:Zone.Identifier", encoding="utf-8", errors="replace") as marca:
            texto = marca.read(8192)
    except (OSError, ValueError):
        return None
    achado = re.search(r"^ReferrerUrl=(https?://\S+)", texto, re.MULTILINE)
    return achado[1] if achado else None

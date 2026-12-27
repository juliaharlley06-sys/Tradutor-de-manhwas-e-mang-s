"""Marcas d'água, endereços de site e créditos de grupos de tradução ("VISIT OUR WEBSITE: X.ORG").

Esses textos só poluem a página: no automático, eles são **apagados da imagem** na limpeza e
**não vão para a tradução** (economiza tempo e, no Claude, dinheiro). Na colocação da tradução não
se escreve nada no lugar deles. A usuária pode mudar isso texto a texto na revisão ("manter no
desenho").

Além das regras fixas, o app aprende o nome dos sites do capítulo (`sites_nos_textos`: "ezmanga" de
"EZMANGA.ORG") e reconhece pedaços soltos deles que a leitura separou ("NGA EZMANGA", "MANGA").

As regras evitam falas comuns: "Join us!" ou "Read it on the way" sozinhos não são créditos.
"""

import re
from collections.abc import Iterable

_TLD = r"(?:com|org|net|io|me|co|xyz|site|info|tv|to|cc|gg|ru|club|online|fun|vip|top)"
_SITE = re.compile(rf"(https?://|www\.|\w\.{_TLD}\b)", re.IGNORECASE)
_DOMINIO = re.compile(rf"\b([a-z0-9][a-z0-9-]{{2,}})\.{_TLD}\b(?:/([a-z0-9_-]{{4,}}))?", re.IGNORECASE)
# Créditos e anúncios de grupos de tradução, sem endereço.
_CREDITOS = re.compile(
    r"\b(?:visit|check out)\s+(?:us|our)\b|\bon\s+our\s+(?:web)?site\b|\bour\s+(?:discord|patreon|telegram)\b"
    r"|\bjoin\b.{0,25}\b(?:discord|server|telegram|patreon)\b|\bdiscord\s*(?:server|\.gg)\b"
    r"|\b(?:patreon|ko-?fi|scanlations?|scans?\s+group)\b|\btranslated\s+by\b|\braws?\s+(?:provider|by)\b"
    r"|\bsupport\s+us\b|\bfollow\s+us\s+(?:on|for)\b|\bread\s+(?:more|the\s+latest|latest|new)\s+chapters?\b"
    # Ficha de créditos: "TL: Fulano", "Proofreader - Fulano", "Typesetter: Fulano".
    r"|^\s*(?:tl|pr|ts|qc|cl|rd|tl/pr)\s*[:\-]|\b(?:translator|proofreader|typesetter|cleaner|redrawer|"
    r"raw\s+provider|quality\s+check(?:er)?)\s*[:\-]"
    # Título sozinho de uma página de créditos: "PROOFREADERS", "EDITORS".
    # (a leitura às vezes junta as palavras: "CHINESETRANSLATORS", "WEARE HIRING")
    r"|^\W*(?:(?:chinese|korean|japanese|english|raw)\s*)?(?:translators?|proofreaders?|typesetters?|"
    r"cleaners?|redrawers?|editors?|raw\s*providers?|quality\s*checkers?|credits)\W*$"
    # Recrutamento do grupo: "WE ARE HIRING".
    r"|^\W*(?:we\s*are|we'?re)\s*(?:hiring|recruiting)\W*$"
    # Com erros comuns de leitura: "VIST OUR", "ISIT DUR", "VISIT QUR", "VISIT GUR", "OUR WESSITS",
    # "OUR WERSITE", "VISIT XXX WEBSITE".
    r"|\b[vw]?i?s[il]?t\s+[od0qgc]ur\b|\bour\s+we[a-z]{1,2}it|\bvisit\s+\w{2,4}\s+we[a-z]{1,2}ite\b",
    re.IGNORECASE | re.MULTILINE,
)
# Anúncio do grupo (painel inteiro de propaganda, não uma marquinha no canto de um quadro da história).
_ANUNCIO = re.compile(
    r"\bread\s+(?:more|the\s+latest|latest|new)\s+chapters?\b|\bchapters?\b.{0,40}\bavailable\b"
    r"|\bsupport\s+us\b|\bfollow\s+us\b|\bexclusively\b|\bdon'?t\s+miss\b|\bjoin\b.{0,25}\bdiscord\b"
    r"|\b(?:patreon|ko-?fi)\b|\bunexpired\b|^\W*(?:we\s*are|we'?re)\s*(?:hiring|recruiting)\W*$",
    re.IGNORECASE | re.DOTALL,
)
_PALAVRA = re.compile(r"[a-z0-9]+", re.IGNORECASE)
_NAO_SAO_SITES = {"www", "discord", "http", "https"}


def sites_nos_textos(textos: Iterable[str]) -> frozenset[str]:
    """Nomes de sites citados nos textos (em minúsculas): "EZMANGA.ORG" → "ezmanga",
    "DISCORD.GG/EZMANGA" → "ezmanga"."""
    sites = set()
    for texto in textos:
        for nome, caminho in _DOMINIO.findall(texto):
            for parte in (nome, caminho):
                parte = parte.lower()
                if len(parte) >= 4 and parte.isalpha() and parte not in _NAO_SAO_SITES:
                    sites.add(parte)
    return frozenset(sites)


def _pedaco_de_site(texto: str, sites: frozenset[str]) -> bool:
    """Texto curto feito só de pedaços do nome de um site ("NGA EZMANGA", "MANGA")."""
    partes = [p.lower() for p in _PALAVRA.findall(texto)]
    if not partes or len(partes) > 3:
        return False
    def no_site(parte: str) -> bool:
        return any(parte in site for site in sites)
    return any(len(p) >= 4 and no_site(p) for p in partes) and all(len(p) <= 2 or no_site(p) for p in partes)


def e_marca_dagua(texto: str, sites: frozenset[str] = frozenset()) -> bool:
    """Endereço de site, crédito ou anúncio do grupo de tradução. `sites` = nomes aprendidos no
    capítulo (ver `sites_nos_textos`), para reconhecer pedaços soltos."""
    if _SITE.search(texto) or _CREDITOS.search(texto):
        return True
    return bool(sites) and _pedaco_de_site(texto, sites)


def e_anuncio(texto: str) -> bool:
    """Propaganda do grupo ("READ MORE CHAPTERS ON…", "SUPPORT US…"): o painel inteiro em volta
    pode ser apagado (ver limpeza.limpar_pagina)."""
    return bool(_ANUNCIO.search(texto))


# ---------- Texto de outra escrita ----------
# Numa obra em inglês feita de um mangá japonês, sobra japonês desenhado: o título na capa, placas,
# sons. Ele é parte da arte: não é traduzido nem apagado. (O tradutor devolvia o japonês com um
# pedaço em português no fim, e a fonte não tem essas letras: saíam quadradinhos na capa.)

_KANA = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\uff66-\uff9f]")
_HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_HANGUL = re.compile(r"[\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]")


class ContextoDoCapitulo(frozenset):
    """Os nomes de site do capítulo (continua sendo o frozenset de antes) e o idioma da obra, que
    decide o que é texto de outra escrita. Vem de `services.capitulos.sites_do_capitulo`."""

    idioma: str | None

    def __new__(cls, sites: Iterable[str] = (), idioma: str | None = None):
        contexto = super().__new__(cls, sites)
        contexto.idioma = idioma
        return contexto


def idioma_do_contexto(sites: frozenset[str]) -> str | None:
    return getattr(sites, "idioma", None)


def de_outra_escrita(texto: str, idioma: str | None) -> bool:
    """O texto está (mais da metade das letras) numa escrita que não é a da obra: japonês, chinês ou
    coreano numa obra em inglês, coreano numa japonesa ou chinesa, japonês numa coreana."""
    if not idioma:
        return False
    letras = sum(1 for c in texto if c.isalpha())
    if not letras:
        return False
    kana, han, hangul = (len(r.findall(texto)) for r in (_KANA, _HAN, _HANGUL))
    if idioma in ("ja", "zh"):
        estrangeiras = hangul
    elif idioma == "ko":
        estrangeiras = kana
    else:
        estrangeiras = kana + han + hangul
    return estrangeiras >= 0.5 * letras

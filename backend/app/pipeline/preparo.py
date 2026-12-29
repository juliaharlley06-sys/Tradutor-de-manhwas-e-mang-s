"""Prepara o texto lido para o tradutor do computador (ia_local):

- os nomes do glossário são trocados já no texto original;
- textos em CAIXA ALTA (comum em inglês) viram frase normal, e a tradução volta em maiúsculas;
- marcas d'água e textos sem letras não são traduzidos.
"""

import re
from dataclasses import dataclass

from app.pipeline.marcas import e_marca_dagua

_LETRA = re.compile(r"[^\W\d_]")


@dataclass
class TermoTroca:
    original: str
    traducao: str


def deve_manter(texto: str) -> bool:
    """Textos que voltam iguais: endereços de site / marcas d'água e textos sem nenhuma letra."""
    return e_marca_dagua(texto) or not _LETRA.search(texto)


def esta_em_caixa_alta(texto: str) -> bool:
    """Também quando a leitura errou uma letra ou outra ("...you BROUGHT THIS ON YOURSELF!")."""
    letras = [c for c in texto if c.isalpha() and c.upper() != c.lower()]  # só letras com maiúscula
    maiusculas = sum(c.isupper() for c in letras)
    return len(letras) >= 2 and maiusculas == len(letras) or len(letras) >= 5 and maiusculas >= 0.7 * len(letras)


def _frase_normal(texto: str) -> str:
    """'HELLO, MINA! I'M HUNGRY.' -> 'Hello, mina! I'm hungry.' (o tradutor erra menos assim)."""
    texto = texto.lower()
    texto = re.sub(r"(^|[.!?…]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), texto)
    return re.sub(r"\bi\b", "I", texto)


def aplicar_glossario(texto: str, glossario: list[TermoTroca]) -> str:
    """Troca os termos do glossário pela tradução já no original (nomes passam intactos)."""
    for termo in sorted(glossario, key=lambda t: len(t.original), reverse=True):
        if not termo.original:
            continue
        if termo.original.isascii():
            padrao = re.compile(rf"(?<!\w){re.escape(termo.original)}(?!\w)", re.IGNORECASE)
        else:
            padrao = re.compile(re.escape(termo.original))
        texto = padrao.sub(lambda _m, t=termo.traducao: t, texto)
    return texto


# Honoríficos que o tradutor estraga (ex.: 先輩 virava "Senhoras e senhores"): viram a forma
# romanizada antes de traduzir. No coreano, só quando a palavra está sozinha (vocativo), para não
# mexer em palavras maiores (형 em 인형 = boneca).
_HANGUL = "가-힣"
_SOZINHO_KO = rf"(?<![{_HANGUL}])({{}})(?=[\s,.!?…~]|$)"
HONORIFICOS: dict[str, list[tuple[re.Pattern, str]]] = {
    "ja": [
        (re.compile(r"先輩|センパイ|せんぱい"), "Senpai"),
        (re.compile(r"お兄ちゃん|おにいちゃん"), "Onii-chan"),
        (re.compile(r"お姉ちゃん|おねえちゃん"), "Onee-chan"),
    ],
    "ko": [
        (re.compile(_SOZINHO_KO.format("선배님")), "Sunbae-nim"),
        (re.compile(_SOZINHO_KO.format("선배")), "Sunbae"),
        (re.compile(_SOZINHO_KO.format("오빠")), "Oppa"),
        (re.compile(_SOZINHO_KO.format("언니")), "Unnie"),
        (re.compile(_SOZINHO_KO.format("누나")), "Noona"),
        (re.compile(_SOZINHO_KO.format("형")), "Hyung"),
    ],
}


def preparar_texto(texto: str, glossario: list[TermoTroca], idioma: str = "") -> tuple[str, bool]:
    """Devolve (texto pronto para o tradutor, se a resposta deve voltar em caixa alta)."""
    texto = " ".join(texto.split())
    caixa_alta = esta_em_caixa_alta(texto)
    if caixa_alta:
        texto = _frase_normal(texto)
    texto = aplicar_glossario(texto, glossario)
    for padrao, troca in HONORIFICOS.get(idioma, []):
        texto = padrao.sub(troca, texto)
    return texto, caixa_alta

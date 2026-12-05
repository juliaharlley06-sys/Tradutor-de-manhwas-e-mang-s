"""Marcas d'água e créditos de grupos de tradução (ex.: "VISIT OUR WEBSITE: EXEMPLO.ORG").

Esses textos não são traduzidos e, por padrão, ficam no desenho como estão (não são apagados nem
reescritos). A usuária pode mudar isso texto a texto na revisão.
"""

import re

_SITE = re.compile(r"(https?://|www\.|\.(com|org|net|io|me|co|xyz|site|info|tv|to|cc)\b)", re.IGNORECASE)
# Créditos de grupos de tradução e marcas d'água sem endereço.
_CREDITOS = re.compile(
    r"\b(visit our (web)?site|read (it )?(at|on)|join (us|our)|discord|patreon|ko-?fi|scanlation|"
    r"translated by|raws?\b)"
    # Com erros comuns de leitura: "VIST OUR", "ISIT DUR", "OUR WESSITS", "OUR WERSITE".
    r"|\b[vw]?i?s[il]?t\s+[od0]ur\b|\bour\s+we[a-z]{1,2}it",
    re.IGNORECASE,
)


def e_marca_dagua(texto: str) -> bool:
    return bool(_SITE.search(texto) or _CREDITOS.search(texto))

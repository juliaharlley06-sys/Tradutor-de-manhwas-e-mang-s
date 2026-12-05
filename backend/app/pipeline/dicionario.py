"""Dicionário de frequência das palavras (biblioteca wordfreq, sem internet).

`frequencia(palavra, idioma)` vai de 0 (nunca vista) a ~8 (as mais comuns, como "the"). Cerca de 3 é
uma palavra conhecida; abaixo de 1,5, quase sempre é erro de leitura ou nome próprio raro.

Atenção: o português da internet tem muito inglês misturado ("reaper" aparece em textos em
português), então "é inglês" se decide comparando as duas frequências, não só olhando uma.
"""

import re
import unicodedata
from functools import lru_cache

_PALAVRA = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")


@lru_cache(maxsize=50_000)
def frequencia(palavra: str, idioma: str) -> float:
    from wordfreq import zipf_frequency

    return zipf_frequency(palavra.lower(), idioma)


def palavras(texto: str) -> list[str]:
    return _PALAVRA.findall(texto)


def sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def parece_ingles(palavra: str) -> bool:
    """Palavra inglesa comum que não é uma palavra comum do português (ex.: "reaper", "grim").

    Nomes ("Carlo", "Luce") têm frequência parecida nas duas línguas e não entram.
    """
    if len(palavra) < 3:
        return False
    en, pt = frequencia(palavra, "en"), frequencia(palavra, "pt")
    return en >= 3.0 and pt < 3.5 and en - pt >= 0.45

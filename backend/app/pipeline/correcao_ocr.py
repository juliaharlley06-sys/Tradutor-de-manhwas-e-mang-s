"""Conserta erros típicos da leitura (OCR) em textos em inglês, antes de traduzir.

O texto guardado não muda: a correção vale só para o que vai para o tradutor. Quatro consertos, só
quando a palavra lida não existe e o conserto dá palavras comuns:
- palavra cortada no fim da linha: "neighbor- hood" → "neighborhood", "MAYUMI- CHAN" → "MAYUMI-CHAN";
- palavras grudadas: "ANDI" → "AND I", "ASWORD" → "A SWORD", "ELEGANTARMOR" → "ELEGANT ARMOR";
- acento que o inglês não tem: "RÉAPER" → "REAPER", "TREÁTED" → "TREATED";
- letras que o OCR confunde: "ENOLIGH" → "ENOUGH" (li/u), "GLY" → "GUY" (l/u).
"""

import re
from collections.abc import Set

from app.pipeline.dicionario import frequencia, sem_acentos

_TOKEN = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*")
CONHECIDA = 3.0  # frequência a partir da qual a palavra é considerada comum
_LETRA_SOZINHA = {"a", "i"}
# Palavras de duas letras aceitas como pedaço (as outras costumam ser sigla ou erro: "ST", "WI").
_DUAS_LETRAS = {
    "am", "an", "as", "at", "be", "by", "do", "go", "he", "hi", "if", "in", "is", "it", "me", "my",
    "no", "of", "oh", "ok", "on", "or", "so", "to", "up", "us", "we",
}
COMUM_DEMAIS = 4.0  # palavras mais comuns que isso nunca são mexidas
# Trocas que o OCR costuma fazer (lido → certo).
_CONFUSOES = [("li", "u"), ("l", "u"), ("ii", "u"), ("rn", "m"), ("cl", "d"), ("vv", "w"), ("l", "i"), ("i", "l"),
              ("0", "o"), ("1", "i"), ("1", "l"), ("5", "s")]


def _freq(palavra: str) -> float:
    return frequencia(palavra, "en")


def _boa_peca(peca: str) -> bool:
    if len(peca) == 1:
        return peca.lower() in _LETRA_SOZINHA
    if len(peca) == 2:
        return peca.lower() in _DUAS_LETRAS
    return _freq(peca) >= CONHECIDA


def _separar(palavra: str) -> list[str] | None:
    """Melhor divisão em 2 (ou 3) palavras comuns, ou None.

    Entre as divisões possíveis, fica a que tem a palavra mais longa ("A SWORD" ganha de
    "AS WORD"): o OCR costuma grudar uma palavra curta numa longa.
    """
    minuscula = palavra.lower()
    opcoes = [[i] for i in range(1, len(minuscula))]
    if len(minuscula) >= 9:
        opcoes += [[i, j] for i in range(1, len(minuscula) - 1) for j in range(i + 1, len(minuscula))]
    melhor, nota_melhor = None, None
    for cortes in opcoes:
        limites = [0, *cortes, len(minuscula)]
        pecas = [palavra[a:b] for a, b in zip(limites, limites[1:])]
        if not all(_boa_peca(p) for p in pecas):
            continue
        nota = (-len(pecas), max(len(p) for p in pecas), min(_freq(p) for p in pecas))
        if nota_melhor is None or nota > nota_melhor:
            melhor, nota_melhor = pecas, nota
    return melhor


def _consertar_letras(palavra: str) -> str | None:
    minuscula = palavra.lower()
    candidatas = []
    for errado, certo in _CONFUSOES:
        inicio = minuscula.find(errado)
        while inicio != -1:
            nova = minuscula[:inicio] + certo + minuscula[inicio + len(errado) :]
            if _freq(nova) >= CONHECIDA + 0.5:
                candidatas.append(nova)
            inicio = minuscula.find(errado, inicio + 1)
    if not candidatas:
        return None
    melhor = max(candidatas, key=_freq)
    return melhor.upper() if palavra.isupper() else melhor


def corrigir_palavra(palavra: str) -> str:
    freq = _freq(palavra)
    if freq >= COMUM_DEMAIS or "'" in palavra:
        return palavra
    if not palavra.isascii():
        sem = sem_acentos(palavra)
        if sem.isascii() and _freq(sem) >= CONHECIDA:
            return sem
    pecas = _separar(palavra)
    # Separa só se as partes forem bem mais comuns que a palavra lida ("ANDI" é um nome raro;
    # "AND" e "I" estão entre as palavras mais comuns).
    # Palavra que existe ("BASELESS", "SHOWDOWN") só é separada se um pedaço for uma palavrinha
    # curta, o caso típico do OCR ("ANDI", "WEARE", "ALOT").
    if pecas and freq >= 2.0 and all(len(p) > 2 for p in pecas):
        pecas = None
    if pecas and min(_freq(p) for p in pecas) >= freq + 1.5:
        return " ".join(pecas)
    if freq < 1.5 and len(palavra) >= 3:
        return _consertar_letras(palavra) or palavra
    return palavra


def _corrigir_pedaco(pedaco: str, manter: Set[str]) -> str:
    # Endereços ("EZMANGA.ORG", "discord.gg/x") ficam como estão.
    if re.search(r"\w[./@]\w", pedaco):
        return pedaco
    return _TOKEN.sub(lambda m: m[0] if m[0].lower() in manter else corrigir_palavra(m[0]), pedaco)


# "neighbor- hood": o hífen do fim da linha do balão, com a continuação na linha de baixo.
_CORTADA = re.compile(r"(?<![\w'-])([^\W\d_]{2,})-\s+([^\W\d_]{2,})(?![\w'])")
CORTADA_CONHECIDA = 2.4  # frequência a partir da qual a palavra inteira existe
_HONORIFICO = re.compile(r"(?:sa+n|cha+n|ku+n|sama|senpai|sensei|dono|nim|ssi)", re.IGNORECASE)


def _juntar_cortada(m: re.Match, manter: Set[str]) -> str:
    comeco, fim = m.groups()
    inteira = comeco + fim
    # Gagueira e fala interrompida ("TO- TODAY", "WAIT- WHAT") não são palavra cortada.
    gaguejou = fim.lower().startswith(comeco.lower())
    if inteira.lower() in manter or (not gaguejou and _freq(inteira) >= CORTADA_CONHECIDA):
        return inteira
    if _HONORIFICO.fullmatch(fim):
        return f"{comeco}-{fim}"
    return m.group(0)


def corrigir_texto_lido(texto: str, idioma: str, manter: Set[str] = frozenset()) -> str:
    """Só para inglês (os outros idiomas têm outros tipos de erro). `manter`: palavras (em minúsculas) que
    estão certas mesmo sem existir no dicionário, como os nomes do glossário ("HAEWON", não "HAE WON")."""
    if idioma != "en":
        return texto
    texto = _CORTADA.sub(lambda m: _juntar_cortada(m, manter), texto)
    return re.sub(r"\S+", lambda m: _corrigir_pedaco(m.group(0), manter), texto)

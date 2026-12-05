"""Conserta erros típicos da leitura (OCR) em textos em inglês, antes de traduzir.

O texto guardado não muda: a correção vale só para o que vai para o tradutor. Três consertos, só
quando a palavra lida não existe e o conserto dá palavras comuns:
- palavras grudadas: "ANDI" → "AND I", "ASWORD" → "A SWORD", "ELEGANTARMOR" → "ELEGANT ARMOR";
- acento que o inglês não tem: "RÉAPER" → "REAPER", "TREÁTED" → "TREATED";
- letras que o OCR confunde: "ENOLIGH" → "ENOUGH" (li/u), "GLY" → "GUY" (l/u).
"""

import re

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


def _corrigir_pedaco(pedaco: str) -> str:
    # Endereços ("EZMANGA.ORG", "discord.gg/x") ficam como estão.
    if re.search(r"\w[./@]\w", pedaco):
        return pedaco
    return _TOKEN.sub(lambda m: corrigir_palavra(m.group(0)), pedaco)


def corrigir_texto_lido(texto: str, idioma: str) -> str:
    """Só para inglês (os outros idiomas têm outros tipos de erro)."""
    if idioma != "en":
        return texto
    return re.sub(r"\S+", lambda m: _corrigir_pedaco(m.group(0)), texto)

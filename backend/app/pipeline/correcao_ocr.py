"""Conserta erros típicos da leitura (OCR) em textos em inglês, antes de traduzir.

O texto guardado não muda: a correção vale só para o que vai para o tradutor. Os consertos só valem
quando a palavra lida não existe e o resultado são palavras comuns:
- palavra cortada no fim da linha: "neighbor- hood" → "neighborhood", "MAYUMI- CHAN" → "MAYUMI-CHAN";
- palavras grudadas: "ANDI" → "AND I", "ASWORD" → "A SWORD", "ELEGANTARMOR" → "ELEGANT ARMOR";
- acento que o inglês não tem: "RÉAPER" → "REAPER", "TREÁTED" → "TREATED";
- letras que o OCR confunde: "ENOLIGH" → "ENOUGH" (li/u), "GLY" → "GUY" (l/u), "MUICH" → "MUCH" (ui/u),
  "ISSVE" → "ISSUE" (v/u), "S0" → "SO", "WA!T" → "WAIT";
- letra a mais na ponta: "BBECAUSE" → "BECAUSE", "TOILETL!" → "TOILET!", "WENTNT" → "WENT";
- o "I" lido como número ou sinal: "7 THINK", "1 MEAN", ")'M", "1ORDERED", "WHEN1" → "I THINK"…;
- "IS" e "SO" lidos como números: "THIS 15 DEFAMATION", "BEING 50 STUBBORN";
- contração grudada: "I'MGETTING" → "I'M GETTING", "IDON'TWANT" → "I DON'T WANT".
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
MAIS_USADAS = 5.5  # "out", "you", "but"
# Trocas que o OCR costuma fazer (lido → certo).
_CONFUSOES = [("ui", "u"), ("li", "u"), ("lu", "u"), ("l", "u"), ("ii", "u"), ("v", "u"), ("rn", "m"), ("cl", "d"),
              ("vv", "w"), ("l", "i"), ("i", "l"), ("0", "o"), ("1", "i"), ("1", "l"), ("5", "s"), ("!", "i")]


def _freq(palavra: str) -> float:
    return frequencia(palavra, "en")


def _boa_peca(peca: str) -> bool:
    if len(peca) == 1:
        return peca.lower() in _LETRA_SOZINHA
    if len(peca) == 2:
        return peca.lower() in _DUAS_LETRAS
    # Três letras: só palavra das comuns ("THE", "AND"). Com as raras, "TRISTANOS" virava "TRI STA NOS".
    return _freq(peca) >= (COMUM_DEMAIS if len(peca) == 3 else CONHECIDA)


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
    # Letra a mais na ponta: repetida ("BBECAUSE", "MUCHH") ou o "!" do fim lido como letra ("TOILETL").
    if len(minuscula) >= 5:
        sobras = [minuscula[1:]] if minuscula[0] == minuscula[1] else []
        sobras += [minuscula[:-1]] if minuscula[-1] in "lhomzbi" or minuscula[-1] == minuscula[-2] else []
        sobras += [minuscula[:-2]] if minuscula[-2:] == minuscula[-4:-2] else []  # o fim lido duas vezes
        candidatas += [s for s in sobras if _freq(s) >= COMUM_DEMAIS]
    if not candidatas:
        return None
    melhor = max(candidatas, key=_freq)
    return melhor.upper() if palavra.isupper() else melhor[:1].upper() + melhor[1:] if palavra[0].isupper() else melhor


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
    if freq < 2.5 and len(palavra) >= 3:  # palavra rara: só se a outra for das mais usadas ("OLT" → "OUT")
        certa = _consertar_letras(palavra)
        return certa if certa and _freq(certa) >= MAIS_USADAS else palavra
    return palavra


def parece_erro_de_leitura(palavra: str) -> bool:
    """Trocando uma letra que o OCR confunde, vira uma das palavras mais usadas do inglês ("OLT")."""
    certa = _consertar_letras(palavra)
    return certa is not None and _freq(certa) >= MAIS_USADAS


# Número ou "!" no meio das letras: "S0", "WA!T", "Y0U".
_COM_NUMERO = re.compile(r"(?=[^\W\d_]*[\d!])(?=[\d!]*[^\W\d_])[^\W_](?:[\w!]*[^\W_])?")
_TROCAS_DE_NUMERO = str.maketrans({"0": "o", "1": "i", "!": "i", "5": "s"})


def _sem_numero(m: re.Match) -> str:
    lida = m.group(0)
    certa = lida.lower().translate(_TROCAS_DE_NUMERO)
    if lida.isalpha() or not certa.isalpha() or _freq(certa) < COMUM_DEMAIS:
        return lida
    return certa.upper() if lida.upper() == lida else certa[:1].upper() + certa[1:] if lida[0].isupper() else certa


def _corrigir_pedaco(pedaco: str, manter: Set[str]) -> str:
    # Endereços ("EZMANGA.ORG", "discord.gg/x") ficam como estão.
    if re.search(r"\w[./@]\w", pedaco):
        return pedaco
    pedaco = _COM_NUMERO.sub(_sem_numero, pedaco)
    def corrigir(m: re.Match) -> str:
        cortada = pedaco[m.end() : m.end() + 1] == "-"  # "THE JACKE-": fala interrompida
        return m[0] if m[0].lower() in manter or (cortada and len(m[0]) > 3 and not _separar(m[0])) else corrigir_palavra(m[0])

    return _TOKEN.sub(corrigir, pedaco)


# "neighbor- hood", "some~ thing": o hífen do fim da linha do balão, com a continuação na linha de baixo.
_CORTADA = re.compile(r"(?<![\w'-])([^\W\d_]{2,})[-~]\s+([^\W\d_]{2,})(?![\w'])")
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


# ---------- O "I" lido como número ou sinal, e contrações grudadas ----------

# O que vem depois de "eu": só com uma destas o "7" ou "1" sozinho é um "I" ("7 PEOPLE" fica).
_DEPOIS_DO_I = (
    r"(?:am|was|did|do|don'?t|didn'?t|had|have|haven'?t|will|won'?t|would|can|can'?t|could|couldn'?t|think|thought|"
    r"know|knew|want|wanted|need|needed|guess|hope|love|loved|hate|feel|felt|said|say|see|saw|mean|meant|just|really|"
    r"never|always|also|still|even|only|almost|actually|totally|honestly|swear|become|became|should|wonder|must|might|"
    r"remember|forgot|like|liked|got|get|gave|give|heard|told|tell|asked|found|find|went|go|came|come|made|make|took|"
    r"take|tried|try|wish|believe|promise|apologize|understand|bought|brought|left|lost|met|spent|used|beg|already|"
    r"appreciate|humbly|realized?|turned)"
)
_COMECO = r"(?<![^\s\"“(])"  # só no começo de uma palavra ("STOP!! DON'T" não tem "I")
_I_SOZINHO = re.compile(rf"{_COMECO}[71l|!)/](?=\s+{_DEPOIS_DO_I}\b)", re.IGNORECASE)
_I_CONTRAIDO = re.compile(rf"(?:(?<![\w'!?])[71l|!)/]|{_COMECO})(?='(?:m|ll|ve|d)\b)", re.IGNORECASE)
_I_GAGO = re.compile(rf"{_COMECO}[71l]-\s?(?=I\b)", re.IGNORECASE)  # "7-7'M SO HAPPY"
_AM_I = re.compile(r"(?<!\bi )\b(am )[17](?![\w'])", re.IGNORECASE)  # "WHAT AM 1 THINKING?"
_I_E_VIRGULA = re.compile(r"^1(?=,\s*[^\W\d_]{2})")  # "1, towards him..."
_I_NO_COMECO = re.compile(rf"{_COMECO}(?:[1l|](?={_DEPOIS_DO_I}(?![\w']))|1(?=[^\W\d_]{{3,}}ed(?![\w'])))", re.IGNORECASE)
_OHHH = re.compile(r"(?<![^\W_])C(?=H{2,}(?![^\W_]))")  # "CHHH!"
_YOU = re.compile(r"(?<![\w'])[4v](?=ou(?:r|rs|rself)?(?![^\W_]))", re.IGNORECASE)  # "4OU MEAN"
_I_NO_FIM = re.compile(r"\b(if|when|do|but|and|that|what|can|should|am|did|how|so|because|though|since|where|as)1(?![\w'])",
                       re.IGNORECASE)
# "IS" e "SO" lidos como números, só onde um número não cabe ("CHAPTER 15 IS OUT" e "50 PEOPLE" ficam).
_IS = re.compile(
    r"\b(this|that|it|he|she|what|who|where|how|there|here|which|smile|name)\s15\b(?!\s(?:years?|minutes?|hours?|days?|percent)\b)",
    re.IGNORECASE,
)
_SO = re.compile(
    r"(?<![\w.,:/])50(?=\s(?:i|i'm|you|he|she|it|we|they|what|that|much|many|good|bad|cute|cool|mean|happy|tired|stubborn|annoying)\b)",
    re.IGNORECASE,
)
_CONTRACOES = (
    "i'm|i'll|i've|i'd|it's|it'll|that's|that'll|what's|who's|he's|she's|he'll|she'll|there's|here's|let's|you're|you'll|"
    "you've|you'd|we're|we'll|we've|they're|they'll|don't|didn't|doesn't|can't|won't|isn't|aren't|wasn't|couldn't|"
    "wouldn't|shouldn't|haven't|hasn't|ain't"
)
_CONTRACAO_GRUDADA = re.compile(rf"(?<![\w'])([^\W\d_]*?)({_CONTRACOES})([^\W\d_]*)(?![\w'])", re.IGNORECASE)


def _separar_no_comeco(m: re.Match) -> str:
    # "1ORDERED" → "I ORDERED"; "LCAN" → "I CAN". Palavra que já existe com o "l" ("LEVEN", "LAM") fica.
    palavra = re.match(r"\w+", m.string[m.start() :])
    return m.group(0) if m.group(0).isalpha() and _freq(palavra[0]) >= 1.5 else "I "


def _separar_contracao(m: re.Match) -> str:
    antes, contracao, depois = m.groups()
    if not (antes or depois):
        return m.group(0)
    if antes.lower() in ("i", "ii"):  # "II'M", "IIT'S", "IIDON'T"
        antes = "" if contracao[0] in "iI" else "I"
    if any(p and not _boa_peca(p) for p in (antes, depois)):
        return m.group(0)
    return " ".join(p for p in (antes, contracao, depois) if p)


def _consertar_o_i(texto: str) -> str:
    texto = texto.replace("’", "'")
    texto = _I_CONTRAIDO.sub("I", texto)
    texto = _AM_I.sub(r"\1I", _I_SOZINHO.sub("I", _I_E_VIRGULA.sub("I", texto)))
    texto = _I_GAGO.sub("I-", texto)
    texto = _I_NO_COMECO.sub(_separar_no_comeco, texto)
    texto = _OHHH.sub("O", texto)
    texto = _YOU.sub(lambda m: "Y" if m.string[m.end()].isupper() else "y", texto)
    texto = _I_NO_FIM.sub(lambda m: f"{m.group(1)} I", texto)
    texto = _SO.sub("SO", _IS.sub(r"\1 IS", texto))
    return _CONTRACAO_GRUDADA.sub(_separar_contracao, texto)


def corrigir_texto_lido(texto: str, idioma: str, manter: Set[str] = frozenset()) -> str:
    """Só para inglês (os outros idiomas têm outros tipos de erro). `manter`: palavras (em minúsculas) que
    estão certas mesmo sem existir no dicionário, como os nomes do glossário ("HAEWON", não "HAE WON")."""
    if idioma != "en":
        return texto
    texto = _consertar_o_i(_CORTADA.sub(lambda m: _juntar_cortada(m, manter), texto))
    return re.sub(r"\S+", lambda m: _corrigir_pedaco(m.group(0), manter), texto)

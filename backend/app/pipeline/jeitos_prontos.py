"""Jeitos prontos de falar de si sem dizer se é homem ou mulher: "Estou exausto." → "Que cansaço.", "Fui enganado" → "Me
enganaram", "Não estou bravo com você" → "Não estou com raiva de você".

São para as palavras em que o tradutor quase nunca conhece outro jeito. O resto é ele quem acha (ver quem_fala.py).
"""

import re

from app.pipeline.conferencia import na_caixa_de
from app.pipeline.dicionario import frequencia
from app.pipeline.quem_fala import palavras_de_quem_fala

_FICAR = (
    r"(?:estou|tô|estive|estava|tava|estaria|estiver|estivesse|esteja|estar|fico|fiquei|ficava|ficaria|ficar|ficasse|"
    r"fique|ficarei|ando|andava)"
)
_ME_SINTO = r"me (?:sinto|senti|sentia|sentir)"
_ESTOU = r"(?:estou|tô|ando|me sinto|fico)"
_MUITO = r"(?:muito|bem|super|realmente|completamente|totalmente|profundamente|extremamente|incrivelmente)"
_BASTANTE = rf"(?: (?:tão|{_MUITO}))?"
_NO_MEIO = r"(?:(?:só|já|nunca|também|quase|não|ainda|até|\w+mente) )*"
# A frase inteira é isso: "Estou tão cansado..."
_SO_ISSO = rf"(?:^|(?<=[.!?…,] ))(?:eu )?(?:estou|tô|fiquei|ando|me sinto|me senti){_BASTANTE}"
_FIM = r"(?=\s*(?:, [^\W\d_]+(?:[ -][^\W\d_]+)?\s*)?(?:[.!…]|$))"  # pode vir o nome de alguém: "…, Luce."


# ---------- "Estou bravo" → "estou com raiva", "estou curioso" → "tenho curiosidade", "me sinto culpado" → "sinto culpa" ----------

_COM = {  # estar com…
    "bravo irritado furioso zangado": "raiva", "envergonhado constrangido": "vergonha", "entediado": "tédio",
    "faminto esfomeado": "fome", "apressado": "pressa", "enjoado": "enjoo", "tonto": "tontura",
    "apavorado aterrorizado amedrontado": "medo",
}
_TER = {
    "curioso": "curiosidade", "interessado": "interesse", "orgulhoso": "orgulho", "sortudo": "sorte", "ciumento enciumado": "ciúme",
}
_SENTIR = _COM | _TER | {
    "culpado": "culpa", "atraído": "atração", "ansioso": "ansiedade", "aliviado": "um alívio", "nervoso": "um nervosismo",
    "cansado exausto esgotado": "um cansaço",
}
_ERA_SO = {"curioso": "curiosidade", "preocupado": "preocupação"}  # "eu só tava curioso" → "era só curiosidade"
_TEMPOS = {
    "tenho": "estou tô ando fico sou considero", "tive": "estive fiquei fui", "tinha": "estava tava ficava andava era",
    "teria": "estaria ficaria seria", "ter": "estar ficar ser", "tiver": "estiver for", "tivesse": "estivesse ficasse fosse",
    "tenha": "esteja fique seja",
}
_TEMPO = {estar: ter for ter, verbos in _TEMPOS.items() for estar in verbos.split()}


def _nomes(tabela: dict[str, str]) -> dict[str, str]:
    return {adjetivo: nome for adjetivos, nome in tabela.items() for adjetivo in adjetivos.split()}


def _com_raiva(m: re.Match) -> str:
    return f"{m['verbo']} com {_quanta(m['quanto'], _nomes(_COM)[m['palavra'].lower()])}"


def _tenho_curiosidade(m: re.Match) -> str | None:
    verbo, so = _TEMPO.get(m["verbo"].lower()), "só " if (m["quanto"] or "").lower() == "só" else ""
    return f"{so}{verbo} {_quanta(m['quanto'], _nomes(_TER)[m['palavra'].lower()])}" if verbo else None


def _sinto_culpa(m: re.Match) -> str:
    return f"{m['verbo']} {_quanta(m['quanto'], _nomes(_SENTIR)[m['palavra'].lower()])}"


def _era_so_curiosidade(m: re.Match) -> str:
    verbo = {"estou": "é", "tô": "é", "fiquei": "foi"}.get(m["verbo"].lower(), "era")
    return f"{(m['nao'] or '').lower()}{verbo} só {_ERA_SO[m['palavra'].lower()]}"


def _quanta(quanto: str | None, nome: str) -> str:
    """"Tão" + "raiva" → "tanta raiva"."""
    fim = "a" if nome in ("raiva", "vergonha", "fome", "pressa", "tontura", "curiosidade", "sorte", "culpa", "atração", "ansiedade") else "o"
    if not quanto or quanto.lower() == "só":
        return nome
    return f"{'tant' if quanto.lower() == 'tão' else 'muit'}{fim} {nome.removeprefix('um ')}"


# ---------- "Fiquei decepcionado" → "me decepcionei" ----------

# Os que soam bem assim ("me tranquei" já é outra coisa).
_DE_SI = frozenset(
    "acostumado adaptado animado apaixonado arrependido assustado atrapalhado atrasado cansado casado decepcionado "
    "desapontado desesperado distraído divorciado emocionado empolgado encantado entusiasmado envolvido esgotado familiarizado ferido "
    "formado frustrado impressionado machucado magoado ofendido perdido preocupado preparado queimado recuperado surpreendido "
    "viciado".split()
)
_COM_SOU = frozenset("acostumado apaixonado casado divorciado formado viciado".split())
_IGUAIS = {"exausto": "esgotado", "farto": "cansado", "surpreso": "surpreendido"}
_DEPOIS = {"tão": " tanto", "muito": " muito", "bem": " muito", "super": " muito", "meio": " um pouco", "um pouco": " um pouco"}


def _me_decepcionei(m: re.Match) -> str | None:
    verbo, palavra, quanto = m["verbo"].lower(), m["palavra"].lower(), (m["quanto"] or "").lower()
    palavra = _IGUAIS.get(palavra, palavra)
    if palavra not in (_COM_SOU if verbo == "sou" else _DE_SI):
        return None
    raiz, (inteiro, tema) = palavra[:-3], _verbo(palavra)
    if palavra.endswith("ado") and (verbo in ("fico", "ando") or palavra == "preocupado" and verbo in ("estou", "tô", "me sinto")):
        novo = raiz + "o"
    elif verbo in ("ficar", "me sentir"):
        novo = inteiro
    elif verbo in ("ficaria", "estaria"):
        novo = inteiro + "ia"
    elif verbo in ("ficasse", "estivesse"):
        novo = tema + "sse"
    elif verbo == "ficarei":
        novo = inteiro + "ei"
    elif verbo in ("estou", "tô", "sou", "fiquei", "estive", "estava", "tava", "me sinto", "me senti", "me sentia"):
        novo = re.sub("c$", "qu", re.sub("g$", "gu", raiz)) + "ei" if palavra.endswith("ado") else raiz + palavra[-3]
    else:
        return None
    if quanto in ("realmente", "simplesmente", "finalmente"):  # "realmente me surpreendi"
        return f"{quanto} me {novo}"
    return f"me {novo}{_DEPOIS.get(quanto, quanto and ' ' + quanto)}"


# ---------- "Fui enganado" → "me enganaram" ----------

# Não são coisa que alguém fez com quem fala.
_NAO_FIZERAM = frozenset(
    "apaixonado apressado atrevido casado cansado comportado cuidado dedicado delicado descuidado desconfiado determinado "
    "divertido educado malcriado obcecado ousado precipitado querido trazido".split()
)
_IRREGULARES = {
    "pego": "pegado", "preso": "prendido", "morto": "matado", "salvo": "salvado", "aceito": "aceitado", "expulso": "expulsado",
    "solto": "soltado", "descoberto": "descobrido",
}
_SENDO = {  # "estou sendo seguido" → "estão me seguindo"
    "estou": "estão", "tô": "tão", "estava": "estavam", "tava": "tavam", "acabei": "acabaram", "vou acabar": "vão acabar",
}
_PODER = {  # "não posso ser pego" → "não podem me pegar"
    "vou": "vão", "ia": "iam", "posso": "podem", "poderia": "poderiam", "podia": "podiam", "devo": "devem", "deveria": "deveriam",
    "acabei de": "acabaram de",
}
_QUERO = ("quero", "odeio", "detesto", "adoro", "prefiro", "mereço", "espero", "gosto de")  # "quero que me amem"
_QUERIA = ("queria", "gostaria de", "adoraria", "odiaria", "preferia", "merecia")  # "queria que me amassem"
# "Medo de ser punido" → "medo de me punirem"; mas não "a intenção de ser punido".
_DEPOIS_DE = r"(?:depois|antes|medo|raiva|vergonha|risco|perigo) de|pens\w+ em|por|sem|para|pra"
_SER = (
    rf"(?:{'|'.join(_SENDO)}) sendo|(?:{'|'.join((*_PODER, *_QUERO, *_QUERIA))}|{_DEPOIS_DE}) ser|fui|for|fosse|serei|(?<=\beu )seria"
)


def _me_enganaram(m: re.Match) -> str | None:
    verbo, palavra, como = m["verbo"].lower(), m["palavra"].lower(), (m["como"] or "").lower()
    if palavra in _NAO_FIZERAM or (formas := _verbo(_IRREGULARES.get(palavra, palavra))) is None:
        return None
    inteiro, tema = formas
    antes = verbo.removesuffix(" ser").removesuffix(" sendo")
    if verbo.endswith(" sendo"):
        novo = f"{_SENDO[antes]} me {inteiro[:-1]}ndo"
    elif antes in _PODER:
        novo = f"{_PODER[antes]} me {inteiro}"
    elif antes in _QUERO:
        if not inteiro.endswith("ar"):  # "que me firam", "que me persigam": cada um de um jeito
            return None
        raiz = re.sub("ç$", "c", re.sub("c$", "qu", re.sub("g$", "gu", inteiro[:-2])))
        novo = f"{antes.removesuffix(' de')} que me {raiz}em"
    elif antes in _QUERIA:
        novo = f"{antes.removesuffix(' de')} que me {tema}ssem"
    elif verbo.endswith(" ser"):
        novo = f"{antes} me {tema}rem"
    else:
        fins = {"fui": tema + "ram", "for": tema + "rem", "fosse": tema + "ssem", "seria": inteiro + "iam", "serei": "vão me " + inteiro}
        novo = fins[verbo] if verbo == "serei" else f"me {fins[verbo]}"
    return f"{m['meio'].lower()}{novo}{' ' + {'tão': 'tanto'}.get(como, como) if como else ''}"


def _verbo(participio: str) -> tuple[str, str] | None:
    """O infinitivo e o tema ("enganaram", "enganassem"): "enganado" → "enganar", "engana"; "traído" → "trair", "traí"."""
    raiz = participio[:-3]
    temas = {"ado": "a", "ido": "ei", "ído": "í"}.get(participio[-3:], "")
    formas = [(raiz + tema.replace("í", "i") + "r", raiz + tema) for tema in temas]
    melhor = max(formas, key=lambda f: frequencia(f[0], "pt"), default=None)
    return melhor if melhor and frequencia(melhor[0], "pt") >= 1.5 else None


# ---------- A lista ----------


def _uma_de(tabela: dict[str, str]) -> str:
    return rf"(?P<palavra>{'|'.join(_nomes(tabela))})\b"


_VONTADE = r"\b(?:look\w* forward|eager|excited|anxious to|(?:can|could)n'?t wait|dying to)\b"
_ANSIOSO = r"(?:ansioso|animado|empolgado|entusiasmado)"
_POR = r"(?=(?:para|pra|por|pel[oa]s?)\b)"
_SOZINHO = r"(?<!moro )(?<!morar )(?<!vivo )(?<!viver )\bsozinho\b(?! com\b)"

# (no original, o que sai, o jeito pronto). Vale o primeiro que serve para a palavra de quem fala. Os que começam por
# "(?:eu )?" deixam de ser uma frase sobre "eu".
_JEITOS = [
    (re.compile(ingles, re.IGNORECASE), re.compile(sai, re.IGNORECASE), jeito)
    for ingles, sai, jeito in (
        (_VONTADE, rf"\b(?:eu )?{_ESTOU}{_BASTANTE} {_ANSIOSO} {_POR}", "mal posso esperar "),
        (_VONTADE, rf"\b(?:eu )?(?:estava|tava){_BASTANTE} {_ANSIOSO} {_POR}", "mal podia esperar "),
        (_VONTADE, rf"(?:^|(?<=[.!?…,] ))(?:eu )?{_ESTOU}{_BASTANTE} {_ANSIOSO}{_FIM}", "mal posso esperar"),
        ("", rf"\b((?:{_FICAR}|{_ME_SINTO}|deix\w+)(?: tão| \w+mente)?) (?:sozinho|solitário)\b(?! com\b)", r"\1 só"),
        (r"\b(?:by myself|on my own)\b", _SOZINHO, "por conta própria"),
        ("", r"\bser (?:(?:bem|muito|totalmente) )?(?:honesto|sincero|franco) com\b", "falar a verdade para"),
        ("", r"\bser (?:(?:bem|muito|totalmente) )?(?:honesto|sincero|franco)\b", "falar a verdade"),
        ("", rf"\b({_FICAR}(?: tão)?)(?: {_MUITO})? ocupado\b(?! com\b)", r"\1 sem tempo"),
        ("", rf"\b({_FICAR}) (?:calado|quieto)\b", r"\1 em silêncio"),
        (r"\b(?:stand(?:ing)? by|sit(?:ting)? (?:back|around))\b", rf"\b({_FICAR}) parado\b", r"\1 sem fazer nada"),
        (r"\bsingle\b", r"(?<!não )\b(?:sou|estou|tô) solteiro\b", "não tenho ninguém"),
        (r"\bsingle\b", r"(?<!não )\b(?:era|estava|tava) solteiro\b", "não tinha ninguém"),
        (r"\bsingle\b", r"(?<!não )\b(?:ser|estar|ficar) solteiro\b", "não ter ninguém"),
        ("", r"\bsou((?: muito| bem)? mais) velho(?=\s*(?:do que|que|[.!…]|$))", r"tenho\1 idade"),
        ("", r"(?<!já )(?<!não )\b(?:estou|tô|sou) acostumado\b", "já me acostumei"),
        ("", rf"\b(?:estou|tô|estava|tava){_BASTANTE} (?:enganado|equivocado)\b", "me enganei"),
        ("", rf"{_SO_ISSO} (?:cansado|exausto|esgotado){_FIM}", "que cansaço"),
        ("", rf"{_SO_ISSO} aliviado{_FIM}", "que alívio"),
        ("", rf"{_SO_ISSO} surpreso{_FIM}", "que surpresa"),
        ("", rf"{_SO_ISSO} assustado{_FIM}", "que susto"),
        ("", rf"{_SO_ISSO} (?:decepcionado|desapontado){_FIM}", "que decepção"),
        ("", rf"{_SO_ISSO} frustrado{_FIM}", "que frustração"),
        ("", rf"{_SO_ISSO} impressionado{_FIM}", "impressionante"),
        ("", rf"{_SO_ISSO} nervoso{_FIM}", "que nervosismo"),
        ("", rf"{_SO_ISSO} vivo{_FIM}", "sobrevivi"),
        ("", r"\benquanto (?:eu )?(?:estiver|for) vivo\b", "enquanto eu viver"),
        ("", r"\bmim (?:mesmo|próprio)\b", "mim"),
        ("", rf"\b(?:eu )?(?P<nao>não )?(?=(?:\w+ )?só )(?:só )?(?P<verbo>estou|tô|estava|tava|fiquei)(?: só)? {_uma_de(_ERA_SO)}{_FIM}", _era_so_curiosidade),
        ("", rf"(?:^|(?<=[.!?…,] ))(?:eu )?{_ESTOU} preocupado{_FIM}", "isso me preocupa"),
        ("", rf"\b(?:eu )?(?:estou|tô|fico){_BASTANTE} aliviado(?: por)?(?= )", "é um alívio"),
        ("", rf"\b(?:eu )?fiquei{_BASTANTE} aliviado(?: por)?(?= )", "foi um alívio"),
        ("", rf"\b(?:eu )?({_NO_MEIO})fiquei{_BASTANTE} nervoso\b", r"\1me deu um nervosismo"),
        ("", rf"\b(?:eu )?({_NO_MEIO})fico{_BASTANTE} nervoso\b", r"\1me dá um nervosismo"),
        ("", rf"\b(?:eu )?({_NO_MEIO})fico{_BASTANTE} ansioso\b", r"\1me dá ansiedade"),
        ("", rf"\bme (?P<verbo>sinto|senti|sentia|sentir)(?: (?P<quanto>tão|{_MUITO}))? {_uma_de(_SENTIR)}", _sinto_culpa),
        ("", rf"\b(?P<verbo>{_FICAR})(?: (?P<quanto>tão|{_MUITO}))? {_uma_de(_COM)}", _com_raiva),
        ("", rf"\b(?:me )?(?P<verbo>\w+)(?: (?P<quanto>tão|só|{_MUITO}))? {_uma_de(_TER)}", _tenho_curiosidade),
        ("", rf"\b(?P<verbo>{_FICAR}|{_ME_SINTO}|sou)(?: (?P<quanto>tão|muito|bem|super|meio|um pouco|\w+mente))? (?P<palavra>\w+o)\b", _me_decepcionei),
        # Quem fez não pode estar na frase ("enganado por ele").
        ("", rf"\b(?:eu )?(?P<meio>{_NO_MEIO})(?P<verbo>{_SER})(?: (?P<como>\w+mente|mal|bem|muito|tão))? (?P<palavra>\w+o)\b(?![^.!?…,]*\b(?:por|pel[oa]s?)\b)", _me_enganaram),
    )
]
# "Estou cansado, triste e nervoso", "cansado e triste": mudar só o começo estraga a frase.
_UMA_LISTA = re.compile(
    r"(?:,| e| nem| ou| mas)(?: [^\W\d_]+){0,3}? [^\W\d_]{3,}o\b| (?:e|nem|ou)(?: (?:tão|muito|meio|bem|mais))? [^\W\d_]+(?=\W*(?:$|[.!?…,]))",
    re.IGNORECASE,
)
# "Eu … me enganaram": não pode sobrar um "eu" antes.
_SOBROU_EU = re.compile(r"\beu\b(?:,[^,.!?…]*,)?(?:(?!\b(?:que|se|porque|quando|como|mas|e|onde|enquanto)\b)[^.!?…,;:])*$", re.IGNORECASE)
_EMENDAS = [
    (re.compile(sai, re.IGNORECASE), certo)
    for sai, certo in (
        (r"\b(raiva|vergonha) comigo\b", r"\1 de mim"),  # "bravo com ele" → "com raiva dele"
        (r"\b(raiva|vergonha) com (?=(?:el[ea]s?|isso|isto|aquilo|ess[ea]s?|est[ea]s?|aquel[ea]s?|[oa]s?)\b)", r"\1 d"),
        (r"\b(raiva|vergonha) com\b", r"\1 de"),
        (r"\b(me dá (?:ansiedade|um nervosismo)) pensando\b", r"\1 pensar"),
    )
]


def jeito_pronto(ingles: str, traducao: str) -> str | None:
    """A tradução sem a palavra que muda se quem fala é homem ou mulher. None = não há um jeito pronto para ela."""
    achadas = palavras_de_quem_fala(ingles, traducao)
    if len(achadas) != 1:
        return None
    [lugar] = achadas
    for no_original, sai, jeito in _JEITOS:
        for m in sai.finditer(traducao) if no_original.search(ingles) else ():
            novo = jeito(m) if callable(jeito) else m.expand(jeito)
            if novo is None or not m.start() <= lugar < m.end() or _UMA_LISTA.match(traducao, m.end()):
                continue
            if traducao[: m.start()].endswith("-"):  # a gagueira é da palavra que sai: "E-estou cansado"
                continue
            if "(?:eu )?" in sai.pattern and _SOBROU_EU.search(traducao[: m.start()]):
                continue
            nova = traducao[: m.start()] + na_caixa_de(m[0], novo) + traducao[m.end() :]
            for emenda, certo in _EMENDAS:
                nova = emenda.sub(lambda e, c=certo: na_caixa_de(e[0], e.expand(c)), nova)
            return nova
    return None

"""Tradução pronta para sons desenhados, interjeições e falas curtas.

Num som sozinho o tradutor não tem em que se apoiar e às vezes inventa ("STROKE", um carinho, virava "DERRAME").
Para esses, uma lista feita à mão funciona melhor. Em inglês, fala curta de verdade ("EXCUSE ME?!", "YEAH!") vai
para o tradutor, que vê as falas em volta: "COMO É QUE É?!" numa briga, não "COM LICENÇA?!".

Mantém a pontuação e a gagueira do original ("O-OUCH!" → "A-AI!") e a caixa alta.
Interjeições e sons que são iguais em português ("Hmmm", "Ah") ficam como estão.
"""

import re
from difflib import SequenceMatcher
from functools import lru_cache

from app.pipeline.dicionario import frequencia

# Chave: a fala sem pontuação, em minúsculas e sem gagueira.
_EN = {
    "to be continued": "Continua", "the end": "Fim", "end": "Fim", "wow": "Uau", "whoa": "Opa", "woah": "Opa",
    "oops": "Opa", "yay": "Eba", "ouch": "Ai", "ow": "Ai", "oi": "Ei", "oy": "Ei",
}
# Palavras cortadas no meio ("WAI-", "WH-?!"). As outras ficam com `terminar_pedaco`.
_CORTADAS = {"w": "O q", "wh": "O q", "wha": "O qu", "wai": "Espe", "sto": "Par"}
# Onomatopeias e ações desenhadas ("CLICK", "Yawn", "Ding dong"). O tradutor trocava por frases
# ("CLICK" → "CLIQUE NELES.", "Ding dong" → "O quê?", "THROW" → "ATIRA."). Repetidas ("CLICK CLICK",
# "Beep beep") viram a tradução repetida; sem ponto final inventado.
_SONS_EN = {
    "click": "Clic", "clack": "Clac", "clink": "Tlim", "beep": "Bip", "bip": "Bip", "ding": "Dim",
    "dong": "Dom", "ding dong": "Ding-dong", "ring": "Trim", "knock": "Toc", "tap": "Tap", "pat": "Tap",
    "thud": "Tum", "thump": "Tum", "bam": "Bam", "bang": "Bang", "boom": "Bum", "crash": "Crash",
    "slam": "Pá", "smack": "Paf", "slap": "Paf", "whack": "Pá", "pow": "Pow", "punch": "Soco",
    "kick": "Chute", "splash": "Splash", "drip": "Pinga", "drop": "Cai", "rustle": "Farfalha",
    "rattle": "Chacoalha", "creak": "Rangido", "squeak": "Rangido", "zip": "Zip", "whoosh": "Vush",
    "swish": "Vush", "flap": "Flap", "flutter": "Esvoaça", "buzz": "Bzz", "vibrate": "Vibra",
    "yawn": "Bocejo", "sniff": "Snif", "sob": "Soluço", "sniffle": "Snif", "cough": "Cof",
    "pant": "Arf", "giggle": "Risadinha", "chuckle": "Risadinha",
    "smile": "Sorriso", "grin": "Sorriso", "smirk": "Sorrisinho", "blush": "Cora", "nod": "Acena",
    "melt": "Derrete", "shake": "Treme", "shiver": "Treme", "tremble": "Treme", "twitch": "Treme", "flinch": "Estremece",
    "shock": "Choque", "stare": "Encara", "glare": "Encara", "glance": "Olha", "peek": "Espia",
    "grab": "Agarra", "grip": "Agarra", "squeeze": "Aperta", "hug": "Abraça", "pull": "Puxa",
    "push": "Empurra", "tug": "Puxa", "throw": "Joga", "toss": "Joga", "dash": "Corre", "rush": "Corre",
    "sneak": "Esgueira", "tiptoe": "Pé ante pé", "step": "Passo", "stomp": "Pisa", "thrust": "Estoca",
    "turn": "Vira", "spin": "Gira", "lick": "Lambe", "kiss": "Beijo", "suck": "Chupa", "slurp": "Slurp",
    "chu": "Chu", "throb": "Pulsa", "pulse": "Pulsa", "squish": "Esmaga", "rub": "Esfrega",
    "stroke": "Acaricia", "stir": "Mexe", "drag": "Arrasta", "fall": "Cai", "thrash": "Se debate",
    "jolt": "Susto", "startle": "Susto", "stiff": "Trava", "freeze": "Congela",
    "pop": "Pop", "snap": "Estalo", "crack": "Crack", "tick": "Tique", "tock": "Taque", "ding ding": "Dim-dim",
    "clatter": "Trec", "squelch": "Chlep", "plop": "Plof", "flop": "Plof", "bump": "Tum", "badump": "Tu-tum",
    "ba dump": "Tu-tum", "doom": "Doom", "crunch": "Croc", "munch": "Nhac", "chomp": "Nhac", "swoosh": "Vush", "fwip": "Fwip",
    "vroom": "Vrum", "clap": "Clap", "ping": "Ping", "chirp": "Piu", "meow": "Miau", "woof": "Au-au", "hic": "Hic",
    "huff": "Arf", "puff": "Puf", "wheeze": "Arfa", "inhale": "Inspira", "exhale": "Expira", "ahem": "Aham",
    "mutter": "Murmura", "mumble": "Murmura", "murmur": "Murmura", "whisper": "Sussurra", "grumble": "Resmunga",
    "whimper": "Choraminga", "whine": "Choraminga", "squeal": "Gritinho", "groan": "Grunhido", "moan": "Gemido",
    "growl": "Rosnado", "roar": "Rugido", "chatter": "Burburinho", "silence": "Silêncio",
    "shudder": "Treme", "quiver": "Treme", "wobble": "Balança", "sway": "Balança", "swing": "Balança",
    "grope": "Apalpa", "gropes": "Apalpa", "caress": "Acaricia", "clench": "Aperta", "press": "Aperta",
    "poke": "Cutuca", "pinch": "Belisca", "tickle": "Cócegas", "scratch": "Coça", "bite": "Morde",
    "nibble": "Mordisca", "chew": "Mastiga", "swallow": "Engole", "drool": "Baba", "touch": "Toca",
    "snuggle": "Aconchego", "cuddle": "Aconchego", "nuzzle": "Aconchego", "cling": "Se agarra",
    "fidget": "Se remexe", "squirm": "Se contorce", "writhe": "Se contorce", "wriggle": "Se contorce",
    "struggle": "Se debate", "lean": "Se inclina", "stretch": "Se espreguiça", "slide": "Desliza",
    "slip": "Escorrega", "trip": "Tropeça", "stumble": "Tropeça", "slump": "Desaba", "collapse": "Desaba",
    "jump": "Pula", "shove": "Empurra", "yank": "Puxa", "rip": "Rasga", "tear": "Rasga", "peel": "Descola",
    "flip": "Vira", "wipe": "Limpa", "pour": "Despeja", "crumple": "Amassa", "scribble": "Rabisca",
    "stab": "Crava", "spread": "Abre", "wink": "Piscadela", "blink": "Pisca", "pout": "Faz bico",
    "sparkle": "Brilha", "shine": "Brilha", "glint": "Brilha", "gleam": "Brilha", "twinkle": "Brilha",
    "sweat": "Suor", "sweating": "Suando", "chill": "Calafrio", "chills": "Calafrios", "dizzy": "Tontura",
    "startled": "Susto", "gloom": "Desânimo", "smooch": "Smack", "snatch": "Puxa", "tighten": "Aperta",
    "grind": "Esfrega", "reach": "Estica", "creep": "Esgueira", "retreat": "Recua", "shrink": "Encolhe",
    "flail": "Se debate", "observe": "Observa", "shaky": "Treme", "shining": "Brilha", "slippery": "Escorrega",
    "angry": "Raiva", "irritated": "Irritação", "nervous": "Nervosismo", "excited": "Empolgação", "surprise": "Surpresa",
    "surprised": "Surpresa", "menacing": "Ameaça", "shriek": "Grito", "clang": "Clang", "clank": "Clang", "wham": "Pá",
    "fwoosh": "Vush", "zwoop": "Vush", "splosh": "Splash", "spurt": "Jorra", "splurt": "Jorra", "ker chack": "Clic-clac",
    "slup": "Slurp", "shlick": "Chlic", "shlop": "Chlop", "shlup": "Chlup", "glug": "Glub", "snore": "Ronca",
    "sneer": "Desdém", "snub": "Esnoba", "gasp": "Arfa", "gulp": "Glup", "sigh": "Suspiro",
}
# Numa pergunta é uma fala ("ANGRY?"), e o tradutor vê com quem.
_SENTIMENTOS = {"angry", "irritated", "nervous", "excited", "surprised", "startled", "dizzy"}
# Palavras de verdade que, sozinhas, são quase sempre um destes sons mal lido.
_PARECEM_OUTRO_SOM = {"crab": "grab", "chilis": "chills", "boop": "beep", "flug": "hug", "ffug": "hug", "hfug": "hug"}
# Letras que a leitura troca nos sons desenhados à mão.
_LETRAS_PARECIDAS = {frozenset(par) for par in "ae cd ce cg co eo ft go hl il it lu mn nr nu rv uv uw vw".split()}
# Interjeições que em português se escrevem de outro jeito, também esticadas ("HUUUH?!"). "UM..." parecia o número.
_INTERJEICOES = [
    (re.compile(padrao, re.IGNORECASE), traducao)
    for padrao, traducao in (
        ("h+u+h+", "Hã"), ("u+h*m+", "Hum"), ("e+r+m*", "É"), ("p+h+e+w+", "Ufa"), ("s+i+g+h+", "Suspiro"),
        ("h+m+p+h+", "Hunf"), ("g+a+s+p+", "Arfa"), ("g+u+l+p+", "Glup"),
    )
]
# Sons e interjeições que funcionam iguais em português.
_SONS = re.compile(
    r"^(a+h+|o+h+|u+h+|e+h+|h+m+|h+u+|u+g+h+|t+s+k+|t+c+h+|a+r+g+h+|a+c+k+|a+g+h+|g+r+|h+e+h+(e+h*)*|"
    r"a?h+a+(h+a+)*h*|e+h+e+(h+e+)*h*|(f+u+)+|k+y+a+h*|e+k+|m+m+|m+h+m*|m+p+h+|w+a+h+|a+a+h+|[ghmn]{3,}|p+f+t*|"
    r"b+r{2,}|b+z{2,})$",
    re.IGNORECASE,
)
_JA = {
    "はい": "Sim", "いいえ": "Não", "え": "Hã", "えっ": "Hã", "うん": "Uhum", "ううん": "Não",
    "なに": "O quê", "何": "O quê", "なんで": "Por quê", "本当": "Sério", "ほんと": "Sério",
    "ちょっと": "Ei", "ありがとう": "Obrigado", "ごめん": "Desculpa", "ごめんなさい": "Desculpa",
    "すみません": "Com licença", "待って": "Espera", "やめて": "Para", "そう": "É mesmo",
    "なるほど": "Entendi", "よし": "Certo", "あ": "Ah", "ああ": "Ah", "おい": "Ei",
}
_KO = {
    "네": "Sim", "예": "Sim", "응": "Uhum", "아니": "Não", "아니요": "Não", "뭐": "O quê",
    "왜": "Por quê", "진짜": "Sério", "정말": "Sério", "아": "Ah", "어": "Hã", "헐": "Caramba",
    "고마워": "Obrigado", "감사합니다": "Obrigado", "미안": "Desculpa", "미안해": "Desculpa",
    "죄송합니다": "Desculpe", "잠깐": "Espera", "잠깐만": "Espera aí", "야": "Ei", "그래": "Tá bom",
}
_LISTAS = {"en": _EN, "ja": _JA, "ko": _KO}

_PONTUACAO_FINAL = re.compile(r"[\s.!?…~,。！？、‥・―—-]*$")
# "B-BUT", "W-W-WAIT", "WH- WHAT", "TH... THAT": o pedaço é o começo da palavra ("S-RANK", "T-SHIRT" não são).
_GAGUEIRA = re.compile(
    r"^(?:([^\W\d_])-\s*(?=\1)|([^\W\d_]{2,3})-\s*(?=\2[^\W\d_])|(th|wh|sh|ch|st|bu|re|wa)(?:\.{2,}|…)\s*(?=\3[^\W\d_]))+",
    re.IGNORECASE,
)


def gaguejar(traducao: str, original: str) -> str:
    """Repete na tradução a gagueira do original: "B-BUT" → "M-Mas"."""
    gagueira = _GAGUEIRA.match(original.strip())
    if not gagueira or not traducao[:1].isalpha():
        return traducao
    vezes = max(1, gagueira.group(0).count("-"))
    return f"{traducao[0]}-" * vezes + traducao


def tirar_gagueira(texto: str) -> str:
    """"B-BUT I..." → "BUT I..." (o tradutor se confunde com a gagueira)."""
    texto = texto.strip()
    return _GAGUEIRA.sub("", texto, count=1)


_PEDACO = re.compile(r"\W*([^\W\d_]{1,4})-\W*")


def pedaco_de_palavra(texto: str) -> str | None:
    """O começo de uma palavra que ficou no meio, sozinho no balão ("TH-", "WAI-!"). Som não conta ("HAA-")."""
    achado = _PEDACO.fullmatch(texto.strip())
    return achado[1] if achado and traducao_pronta(achado[1], "en") is None else None


def terminar_pedaco(texto: str, vizinhas: list[tuple[str, str]]) -> str | None:
    """A tradução de um pedaço de palavra, tirada da fala vizinha (original, tradução) que diz a palavra inteira:
    "TH-" ao lado de "THIS IS..." ("ISTO É...") → "IS-". None se nenhuma diz."""
    pedaco = pedaco_de_palavra(texto)
    for original, traducao in vizinhas:
        palavra = re.search(r"[^\W\d_]+", tirar_gagueira(original))
        traduzida = re.search(r"[^\W\d_]+", tirar_gagueira(traducao))
        if pedaco and palavra and traduzida and len(palavra[0]) > len(pedaco) and palavra[0].lower().startswith(pedaco.lower()):
            return texto.replace(pedaco, _mesma_caixa(traduzida[0][: len(pedaco)], pedaco), 1)
    return None


def traducao_pronta(texto: str, idioma: str) -> str | None:
    """Tradução da lista, se o texto for uma fala curta conhecida (senão None)."""
    limpo = " ".join(texto.split())
    final = _PONTUACAO_FINAL.search(limpo)
    miolo, pontuacao = limpo[: final.start()], final.group(0).replace(" ", "")
    inicio = ""
    if miolo.startswith(("...", "…")):
        inicio, miolo = "...", miolo.lstrip("….  ")
    nucleo = _GAGUEIRA.sub("", miolo)
    if not nucleo:
        return None
    if idioma == "en" and all(map(_SONS.match, re.findall(r"[^\W\d_]+", nucleo) or [""])):
        return limpo  # só interjeições e sons ("AH... AHAHA."): fica igual
    traducao = _LISTAS.get(idioma, {}).get(nucleo.lower().replace("’", "'"))
    if idioma == "en":
        traducao = _interjeicao(nucleo) or (_CORTADAS.get(nucleo.lower()) if "-" in pontuacao else None) or traducao
    if traducao is None and idioma == "en" and not ("?" in pontuacao and nucleo.lower() in _SENTIMENTOS):
        som = _som_desenhado(nucleo)
        if som is not None:
            return inicio + som + pontuacao
    if traducao is None:
        return None
    pontuacao = pontuacao.translate(str.maketrans({"。": ".", "！": "!", "？": "?", "、": ","}))
    return inicio + gaguejar(traducao, miolo) + pontuacao


def e_som(palavra: str) -> bool:
    """Interjeição ou som ("Ahaha", "Argh", "Uhmm")."""
    return bool(_SONS.match(palavra.strip()) or _interjeicao(palavra.strip()))


def e_som_desenhado(texto: str) -> bool:
    """Só sons e ações desenhadas ("RUB", "Ba-dump", "HAA"), mesmo mal lidos."""
    palavras = re.findall(r"[^\W\d_]+", texto)
    return bool(palavras) and (all(map(_SONS.match, palavras)) or _som_desenhado(" ".join(palavras)) is not None)


def _interjeicao(palavra: str) -> str | None:
    return next((traducao for padrao, traducao in _INTERJEICOES if padrao.fullmatch(palavra)), None)


def _som(palavra: str) -> str | None:
    pronto = _SONS_EN.get(palavra) or _interjeicao(palavra) or (palavra.capitalize() if _SONS.match(palavra) else None)
    return pronto or _SONS_EN.get(_som_mal_lido(palavra) or "")


@lru_cache(maxsize=4096)
def _som_mal_lido(palavra: str) -> str | None:
    """O som da lista que virou uma palavra que não existe: "uhisper", "SUIDE", "Gvab" (whisper, slide, grab)."""
    if palavra in _PARECEM_OUTRO_SOM:
        return _PARECEM_OUTRO_SOM[palavra]
    if len(palavra) < 4 or not palavra.isascii() or not palavra.isalpha() or frequencia(palavra, "en") >= 1.5:
        return None
    nota, som = min(((_diferenca(palavra, s), s) for s in _SONS_EN if len(s) >= 4 and s.isalpha()), key=lambda n: n[0])
    return som if nota <= 0.3 * len(palavra) - 0.15 else None


def _diferenca(lida: str, certa: str) -> float:
    """Quantas letras mudam de uma palavra para a outra (trocar duas parecidas conta menos)."""
    antes = [0.9 * j for j in range(len(certa) + 1)]
    for i, a in enumerate(lida, 1):
        atual = [0.9 * i]
        for j, b in enumerate(certa, 1):
            troca = 0 if a == b else 0.6 if frozenset((a, b)) in _LETRAS_PARECIDAS else 1
            atual.append(min(antes[j] + 0.9, atual[-1] + 0.9, antes[j - 1] + troca))
        antes = atual
    return antes[-1]


def _mais_parecido(palavra: str, sons: list[str]) -> str | None:
    """O som de que a palavra é um pedaço mal lido ("SNIFF SNIRN SLIFF"). Palavra de verdade não conta."""
    if frequencia(palavra, "en") >= 3:
        return None
    nota, som = max((SequenceMatcher(None, palavra, s).ratio(), s) for s in sons)
    return som if nota >= 0.4 else None


def _som_desenhado(nucleo: str) -> str | None:
    """"CLICK" → "CLIC", "Beep beep" → "Bip bip", "ding dong" → "Ding-dong", "beep CLICK" → "bip
    CLIC" (None se alguma palavra não for um som). Mantém a caixa de cada palavra."""
    junto = " ".join(nucleo.lower().replace("-", " ").split())
    if junto in _SONS_EN:
        return _mesma_caixa(_SONS_EN[junto], nucleo)
    originais = [o for o in re.split(r"[\s\-.,!~…]+", nucleo) if o]
    sons = [o.lower() for o in originais if o.lower() in _SONS_EN or _som_mal_lido(o.lower())]
    if not sons:
        return None
    traduzidas = []
    for original in originais:
        palavra = original.lower()
        som = _som(palavra) or _som(_mais_parecido(palavra, sons) or "")
        if som is None:
            return None
        traduzidas.append(_mesma_caixa(som, original))
    # Som repetido sem caixa alta: só o primeiro com maiúscula ("Beep beep" → "Bip bip").
    for i in range(1, len(traduzidas)):
        if not originais[i].isupper():
            traduzidas[i] = traduzidas[i].lower()
    return " ".join(traduzidas)


def _mesma_caixa(traducao: str, original: str) -> str:
    if original.isupper():
        return traducao.upper()
    if original.islower():
        return traducao.lower()
    return traducao

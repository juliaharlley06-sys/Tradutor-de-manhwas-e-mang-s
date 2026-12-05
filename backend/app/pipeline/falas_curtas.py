"""Tradução pronta para falas curtas ("Hey.", "Yeah.", "B-but...", "Really?!").

O tradutor gratuito inventa muito em textos de uma ou duas palavras ("Hey." virava "Olá. O que
foi?", "Really?" virava "Sério? - Sim."). Para essas, uma lista feita à mão funciona melhor.

Mantém a pontuação e a gagueira do original ("B-BUT...!" → "M-MAS...!") e a caixa alta.
Interjeições e sons ("Hmmm", "Huff", "Ah") ficam como estão.
"""

import re

# Chave: a fala sem pontuação, em minúsculas e sem gagueira.
_EN = {
    "hey": "Ei", "hey hey": "Ei, ei", "hey you": "Ei, você", "yeah": "É", "yeah yeah": "Tá, tá",
    "yep": "Aham", "yup": "Aham", "yes": "Sim", "no": "Não", "nope": "Não", "no no": "Não, não",
    "no way": "Não pode ser", "but": "Mas", "and": "E", "so": "Então", "or": "Ou", "what": "O quê",
    "huh": "Hã", "eh": "Hein", "really": "Sério", "seriously": "Sério", "for real": "Sério",
    "is that so": "É mesmo", "i see": "Entendi", "right": "Certo", "okay": "Tá bom", "ok": "Tá bom",
    "fine": "Tudo bem", "alright": "Tudo bem", "all right": "Tudo bem", "good": "Ótimo",
    "wait": "Espera", "wait a minute": "Espera aí", "hold on": "Espera aí", "stop": "Para",
    "sorry": "Desculpa", "i'm sorry": "Desculpa", "thanks": "Obrigado", "thank you": "Obrigado",
    "please": "Por favor", "excuse me": "Com licença", "hello": "Olá", "hi": "Oi", "bye": "Tchau",
    "goodbye": "Adeus", "why": "Por quê", "who": "Quem", "where": "Onde", "when": "Quando",
    "how": "Como", "me": "Eu", "me too": "Eu também", "you": "Você", "here": "Aqui",
    "there": "Ali", "now": "Agora", "help": "Socorro", "look": "Olha", "listen": "Escuta",
    "come on": "Qual é", "let's go": "Vamos", "go": "Vai", "run": "Corre", "hurry": "Rápido",
    "damn": "Droga", "dammit": "Droga", "damn it": "Droga", "shit": "Merda", "crap": "Droga",
    "of course": "Claro", "sure": "Claro", "what is it": "O que foi", "what's wrong": "O que houve",
    "what happened": "O que aconteceu", "what's this": "O que é isso", "what the": "Mas o quê",
    "what the hell": "Mas que diabos", "oh my god": "Meu Deus", "my god": "Meu Deus",
    "oh my": "Nossa", "wow": "Uau", "whoa": "Opa", "oops": "Opa", "yay": "Eba", "ouch": "Ai",
    "ow": "Ai", "this": "Isto", "that": "Aquilo", "this is": "Este é", "that's": "Isso é",
    "to be continued": "Continua", "the end": "Fim", "end": "Fim", "idiot": "Idiota",
    "liar": "Mentiroso", "impossible": "Impossível", "of course not": "Claro que não",
    "not really": "Na verdade, não", "maybe": "Talvez", "probably": "Provavelmente",
    "never": "Nunca", "never mind": "Deixa pra lá", "forget it": "Esquece", "enough": "Chega",
    "shut up": "Cala a boca", "get out": "Sai daqui", "welcome": "Bem-vindo", "congratulations": "Parabéns",
}
# Sons e interjeições que funcionam iguais em português.
_SONS = re.compile(
    r"^(a+h+|o+h+|u+h+|e+h+|h+m+|h+u+h*|u+g+h+|h+u+f+|p+h+e+w+|t+s+k+|a+r+g+h+|g+r+|h+e+(h+e+)*h*|"
    r"h+a+(h+a+)*h*|k+y+a+|e+k+|m+m+|u+m+|s+i+g+h+|g+a+s+p+|g+u+l+p+|w+a+h+|a+a+h+|n+g+h+)$",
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
_GAGUEIRA = re.compile(r"^(?:([^\W\d_])-)+(?=[^\W\d_])", re.IGNORECASE)


def gaguejar(traducao: str, original: str) -> str:
    """Repete na tradução a gagueira do original: "B-BUT" → "M-Mas"."""
    gagueira = _GAGUEIRA.match(original.strip())
    if not gagueira or not traducao[:1].isalpha():
        return traducao
    vezes = gagueira.group(0).count("-")
    return f"{traducao[0]}-" * vezes + traducao


def tirar_gagueira(texto: str) -> str:
    """"B-BUT I..." → "BUT I..." (o tradutor se confunde com a gagueira)."""
    texto = texto.strip()
    return _GAGUEIRA.sub("", texto, count=1)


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
    if idioma == "en" and _SONS.match(nucleo):
        return limpo  # interjeição ou som: fica igual
    traducao = _LISTAS.get(idioma, {}).get(nucleo.lower().replace("’", "'"))
    if traducao is None:
        return None
    pontuacao = pontuacao.translate(str.maketrans({"。": ".", "！": "!", "？": "?", "、": ","}))
    return inicio + gaguejar(traducao, miolo) + pontuacao

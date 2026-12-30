"""As palavras que mudam se quem fala é homem ou mulher: "obrigado" ou "obrigada", "estou cansado" ou "cansada".

O inglês quase nunca diz ("THANK YOU."), e o tradutor punha o masculino até nas falas das personagens: em 12 capítulos,
11 falas de mulher. Descobrir quem fala olhando o desenho foi medido (dez/2026) e não compensa: de cada 55 homens, 10 eram
tomados por mulher (herói de cabelo comprido, quadro em que só aparece quem ouve). Então, na dúvida, o app escolhe um jeito
de dizer que serve para os dois, como fazem os tradutores: "É uma honra" no lugar de "Me sinto honrado".

Aqui ficam só as palavras. O outro jeito vem de uma lista (jeitos_prontos.py) ou do próprio tradutor
(ia_local.de_outro_jeito).
"""

import re

from app.pipeline.conferencia import na_caixa_de
from app.pipeline.dicionario import frequencia
from app.pipeline.personagens import HOMEM, MULHER

_EU_EM_INGLES = re.compile(r"\b(?:I|I'?(?:m|ve|ll|d)|me|my|myself|mine|to be (?:honest|frank))\b", re.IGNORECASE)
# O que liga a palavra a quem fala ("estou cansado"). Estes verbos só servem para "eu"…
_SO_EU = (
    "estou|tô|estive|estarei|sou|fui|serei|fiquei|fico|ficarei|sinto|senti|ando|continuo|continuei|virei|pareço|"
    "acabei|nasci|cresci|cheguei|voltei|dormi|acordei|passei|fingi|acho|vejo|considero|tornei|permaneço|permaneci|saí|vivo|"
    "vivi|morri"
)
# … e estes, para os outros também ("ele estava cansado").
_DE_QUALQUER_UM = (
    "estava|tava|estaria|estiver|estivesse|esteja|estar|era|seria|fosse|for|seja|ser|ficava|ficaria|ficar|ficasse|fique|sentia|"
    "sentir|andava|achava|parecer|parecia|acabar|deixou|deixa|faz|fez"
)
_NO_MEIO = (
    r"(?:tão|muito|meio|bem|mais|menos|um pouco|ainda|já|sempre|nunca|só|apenas|não|quase|demais|aqui|assim|me|também|"
    r"mesmo|de verdade|sendo|ficando|\w+mente)"
)
_TAMBEM = re.compile(rf"(?:\s*,|\s+(?:e|nem|ou|mas))(?:\s+{_NO_MEIO}\b)*\s+(?P<palavra>[^\W\d_]{{4,}})", re.IGNORECASE)  # "cansado e sozinho"
_DEPOIS_DO_VERBO = re.compile(
    rf"\b(?:{_SO_EU}|({_DE_QUALQUER_UM}))\b(?:-me\b)?(?:[\s,]+{_NO_MEIO}\b)*\s+(?P<palavra>[^\W\d_]{{4,}})", re.IGNORECASE
)
# "Você pode ser mais bonito que eu": a palavra é de quem ouve. (Com vírgula no meio, já é outra frase.)
_DE_OUTRA_PESSOA = re.compile(
    r"\b(?:você|vocês|ele|ela|eles|elas)\b(?:(?!\b(?:eu|me|mim)\b)[^,.!?;:…])*$", re.IGNORECASE
)
_OBRIGADO = re.compile(r"\b(?P<palavra>obrigad[oa])\b", re.IGNORECASE)
_SOZINHO = re.compile(r"\b(?:(?P<palavra>sozinh[oa])|(?:eu|mim) (?P<mesmo>mesm[oa]|própri[oa]))\b", re.IGNORECASE)
# Têm a outra forma no dicionário, mas não são o jeito de ninguém ("era tudo", "sou melhor", "estava fora").
_NAO_SAO = frozenset(
    "como para pelo pela nada tudo isso esse essa dele dela meu minha seu sua muito muita outro outra quando quanto "
    "certo certa tanto tanta pouco pouca ainda agora caso tempo hora coisa todo toda dono modo jeito lado nosso nossa novo nova "
    "medo fora vida cara dia aquilo aquele aquela mesmo mesma acordo inferno filho filha parte culpa vista falta conta "
    "ideia preciso necessário melhor pior maior menor superior inferior anterior algo destino desculpa sentido tinha "
    # "Estou cansado e não consigo dormir": verbos.
    "acho consigo sinto penso digo gosto falo fico vejo tenho faço posso volto espero prometo juro lembro moro odeio adoro "
    "trabalho estudo durmo venho deixo levo passo chego tento acredito peço conheço agradeço creio imagino pergunto procuro "
    "canto corro ouço saio ajudo".split()
)
_DE_JEITO = ("ado", "ada", "ido", "ida", "oso", "osa")
_TERMINACOES = (("o", "a"), ("a", "o"), ("or", "ora"), ("ora", "or"), ("ês", "esa"), ("esa", "ês"))
_PALAVRA = re.compile(r"[^\W\d_]+")
# Tropeços do modelo quando sai do caminho mais provável: palavra repetida ("me sentir só só porque ela saiu") e "tá" no
# lugar de "tô" ("Eu não tá bravo", "Só tá me preocupando").
_DUAS_VEZES = re.compile(r"\b([^\W\d_]+) \1\b", re.IGNORECASE)
_OUTRA_PESSOA = re.compile(r"\b(?:tá|está)\b", re.IGNORECASE)
# Onde começa a parte da frase que fala de "eu": o resto não precisa mudar.
_COMECO_DA_ORACAO = re.compile(
    r"""[.!?…,;:—()"]\s*|\b(?:que|porque|se|quando|enquanto|mas|e|embora|pois|então|onde)\s+""", re.IGNORECASE
)


def outra_forma(palavra: str) -> str | None:
    """A mesma palavra no outro gênero ("cansado" ↔ "cansada"), se as duas existem no dicionário."""
    minuscula = palavra.lower()
    for fim, outro in _TERMINACOES:
        if minuscula.endswith(fim) and len(minuscula) > len(fim) + 2:
            trocada = minuscula[: -len(fim)] + outro
            if frequencia(trocada, "pt") >= 2.0 and frequencia(minuscula, "pt") >= 1.5:
                return trocada
    return None


def _palavras(texto: str) -> set[str]:
    return set(_PALAVRA.findall(texto.lower()))


def _genero(palavra: str) -> str:
    return MULHER if palavra.lower().endswith("a") else HOMEM


def _e_um_jeito(palavra: str) -> bool:
    """"Cansado", "nervosa", "extenuado" (rara, mas muda também)… e não "tudo", "melhor" ou "esperando"."""
    minuscula = palavra.lower()
    if minuscula in _NAO_SAO or minuscula.endswith("ndo"):
        return False
    return minuscula.endswith(_DE_JEITO) or outra_forma(palavra) is not None


def palavras_de_quem_fala(ingles: str, traducao: str) -> dict[int, str]:
    """As palavras da tradução que parecem concordar com quem fala: {onde começa: palavra}."""
    achadas = {m.start("palavra"): m["palavra"] for m in _OBRIGADO.finditer(traducao)}
    if not _EU_EM_INGLES.search(ingles):
        return achadas
    for m in _SOZINHO.finditer(traducao):
        grupo = "palavra" if m["palavra"] else "mesmo"
        achadas[m.start(grupo)] = m[grupo]
    for m in _DEPOIS_DO_VERBO.finditer(traducao):
        if m[1] and _DE_OUTRA_PESSOA.search(traducao[: m.start()]):
            continue
        genero = _genero(m["palavra"])  # as outras concordam com a primeira; "Mina", em "Estou exausto, Mina", não
        while m and _e_um_jeito(m["palavra"]) and _genero(m["palavra"]) == genero:
            achadas[m.start("palavra")] = m["palavra"]
            m = _TAMBEM.match(traducao, m.end())
    return dict(sorted(achadas.items()))


def no_masculino(ingles: str, traducao: str) -> set[str]:
    """As palavras com que quem fala se trata no masculino ("obrigado"), em minúsculas."""
    return {p.lower() for p in palavras_de_quem_fala(ingles, traducao).values() if _genero(p) == HOMEM}


def so_no_feminino(ingles: str, traducao: str) -> bool:
    return {_genero(p) for p in palavras_de_quem_fala(ingles, traducao).values()} == {MULHER}


def dita_por_homem(ingles: str, traducao: str) -> str:
    """A mesma tradução com as palavras de quem fala no masculino: "MUITO OBRIGADA!" → "MUITO OBRIGADO!"."""
    for lugar, palavra in reversed(palavras_de_quem_fala(ingles, traducao).items()):
        if _genero(palavra) == MULHER and (outra := outra_forma(palavra)):
            traducao = traducao[:lugar] + na_caixa_de(palavra, outra) + traducao[lugar + len(palavra) :]
    return traducao


def dependem_de_quem_fala(ingles: str, traducao: str, dita_por_mulher: str) -> set[str]:
    """Das palavras no masculino, as que mudam quando o tradutor sabe que é uma mulher falando (`dita_por_mulher`).
    "Meu treino era tão duro" continua igual na boca dela: não é o jeito de quem fala."""
    dela = _palavras(dita_por_mulher)
    no_feminino = any(_genero(p) == MULHER for p in palavras_de_quem_fala(ingles, dita_por_mulher).values())
    return {p for p in no_masculino(ingles, traducao) if p not in dela and (no_feminino or outra_forma(p) in dela)}


def serve_para_os_dois(ingles: str, de_antes: str, nova: str) -> bool:
    """A tradução nova não diz se quem fala é homem ou mulher? (`de_antes` dizia.)"""
    return not palavras_de_quem_fala(ingles, nova) and not no_masculino(ingles, de_antes) & _palavras(nova)


def bem_escrita(ingles: str, de_antes: str, nova: str) -> bool:
    """A tradução nova não tem os tropeços que a conferência comum deixa passar (e que `de_antes` não tinha)."""
    if any(erro.search(nova) and not erro.search(de_antes) for erro in (_DUAS_VEZES, _OUTRA_PESSOA)):
        return False
    # "Quando eu era single": palavras conhecidas aqui também, pelos nomes das músicas.
    do_ingles = _palavras(ingles) & _palavras(nova) - _palavras(de_antes)
    return not any(frequencia(p, "en") - frequencia(p, "pt") >= 1 for p in do_ingles)


def onde_diz_quem_fala(ingles: str, traducao: str) -> tuple[int, int]:
    """O pedaço que vai da primeira à última palavra que dizem se quem fala é homem ou mulher. (0, 0) = nenhuma."""
    achadas = palavras_de_quem_fala(ingles, traducao)
    return (min(achadas), max(achadas) + len(achadas[max(achadas)])) if achadas else (0, 0)


def onde_trocar(ingles: str, traducao: str) -> tuple[int, int]:
    """O pedaço em que outras palavras podem dar uma frase que serve para os dois: do começo da oração até a palavra
    que diz quem fala. (0, 0) = nenhum."""
    achadas = palavras_de_quem_fala(ingles, traducao)
    if not achadas:
        return 0, 0
    primeira, ultima = min(achadas), max(achadas)
    comecos = [m.end() for m in _COMECO_DA_ORACAO.finditer(traducao, 0, primeira)]
    return max(comecos, default=0), ultima + 1

"""O texto lido já está em português? As palavras mais comuns de cada língua bastam para saber, menos as que as duas têm ("a",
"me", "no"). Elas são comparadas sem acento, porque o leitor de inglês os lê de qualquer jeito.
"""

from collections.abc import Iterable

from app.pipeline.dicionario import palavras, sem_acentos

# Não existem em espanhol nem em italiano, e não são palavras comuns do inglês.
_EM_PORTUGUES = frozenset(
    "nao voce voces isso disso nisso ele ela eles elas dele dela uma entao bem mais mesmo foi minha meu meus minhas agora "
    "assim tem pra fazer vai vou tambem muito muita sua seu seus tudo estou ao aos verdade tenho quem pode ainda bom boa "
    "sim pouco coisa coisas quero quer sou dizer disse acho estava sem estao depois nem novo comigo alguma dois hoje "
    "pessoa melhor alguem talvez seja nenhum fazendo noite primeiro qualquer algum aquele aquela falando nosso nossa "
    "precisa preciso olha obrigado obrigada desculpa porque tao das pelo pela".split()
)
_EM_INGLES = frozenset(
    "the you it that is of this and be in my what but it's i'm just with was like have are don't if your on we not right "
    "even now all at about why you're that's her his get from up how here think want him i'll been go really would when out "
    "who know too she can't please can did by he's an going there see because should say has will look they them".split()
)
_BASTAM = 12  # com menos, ainda pode ser uma frase solta em português numa obra em inglês
_MAIS_QUE_AS_OUTRAS = 4


def parece(textos: Iterable[str]) -> bool:
    lidas = [sem_acentos(p.lower()) for texto in textos for p in palavras(texto)]
    em_portugues = sum(p in _EM_PORTUGUES for p in lidas)
    return em_portugues >= max(_BASTAM, _MAIS_QUE_AS_OUTRAS * sum(p in _EM_INGLES for p in lidas))

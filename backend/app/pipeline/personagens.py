"""Quem é homem e quem é mulher na história, para o artigo antes do nome sair sempre certo.

"Asahina-san" não diz se é homem ou mulher, e o tradutor decidia fala por fala: num capítulo, o mesmo personagem saiu
31 vezes certo e 10 errado. O app descobre pelo original de toda a obra ("Asahina… he", "Lady Elena", "Mayumi-chan")
e pelo que mais aparece nas traduções. O tradutor recebe a apresentação dos personagens antes das falas (assim acerta também
"cansado"/"cansada"), e a fala que mesmo assim sai com o artigo errado é refeita ou consertada.
"""

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from itertools import permutations

from app.pipeline.dicionario import frequencia

HOMEM, MULHER = "homem", "mulher"

# O que vem antes do nome: (se é homem, se é mulher). "Pra" serve para os dois ("pra Asahina" = "para Asahina").
_ANTES = {
    "o": "a", "do": "da", "no": "na", "pelo": "pela", "ao": "à", "esse": "essa", "este": "esta", "aquele": "aquela",
    "desse": "dessa", "deste": "desta", "daquele": "daquela", "nesse": "nessa", "meu": "minha", "seu": "sua",
}
_TITULOS = {"sr.": "sra.", "sr": "sra", "senhor": "senhora"}
_DE_MULHER = {**{m: h for h, m in _ANTES.items()}, **{m: h for h, m in _TITULOS.items()}, "srta.": "sr.", "srta": "sr", "senhorita": "senhor"}
_DE_HOMEM = {**_ANTES, **_TITULOS}
_PALAVRA = r"(?<![\w-])({})(?=\s+(?:(?:{})\s+)?{}\b)"
_TITULO = "|".join(re.escape(t) for t in ("sr.", "sra.", "srta.", "sr", "sra", "srta", "senhor", "senhora", "senhorita"))
# "A" sem artigo, depois destas palavras: "pergunte a Asahina" é "ao Asahina", não "o Asahina".
_PEDE_A = re.compile(
    r"\b(?:(?:pergunt|ped[ie]|peç|diss|diz|dig|cont[aoe]|mostr|entreg|explic|agrade[cç]|respond|obede[cç]|perten[cç]|"
    r"graças|devid|quant|relaç|junt|igual)\w*|d(?:ei|eu|ar|ou|á|ê))\s+$",
    re.IGNORECASE,
)
_TITULO_EM_INGLES = {
    HOMEM: r"mr|mister|sir|lord|prince|king|duke|count|viscount|marquis|baron|emperor",
    MULHER: r"mrs|ms|miss|lady|madam|princess|queen|duchess|countess|viscountess|marchioness|baroness|empress",
}
_DEPOIS_DO_NOME = {HOMEM: "kun|oppa|hyung", MULHER: "chan|unnie|noona|eonni"}  # "Mayumi-chan", "Seom unnie"
# "Asahina-san is late, he…": o nome como assunto da frase (com vírgula ou ponto depois, é só um chamado: "Mayumi! He
# made me cry!") e o primeiro "ele" ou "ela" que vem depois. Medido na biblioteca: 13 a 0, 7 a 0 e 9 a 1 para o lado
# certo; só quando aparece uma vez é que erra. Por isso vale mais que um artigo, mas não decide sozinho.
_COMO_ASSUNTO = r"""\b{}\b(?:-\s*(?:san|kun|chan|sama|senpai|sensei))?(?:'s?\b|\s+(?=[^\W\d_]))([^"“”]*)"""
_ELE_OU_ELA = re.compile(r"\b(?:(he|him|his|himself)|she|hers?|herself)\b", re.IGNORECASE)
PESO_DO_INGLES = 2
# Palavras de tratamento: servem para qualquer um, e não são o nome de ninguém.
_NAO_SAO_NOMES = {
    "senpai", "sensei", "kohai", "sunbae", "stalker", "san", "kun", "chan", "sama", "mister", "miss",
    "oppa", "hyung", "unnie", "noona", "eonni",
}
_NA_OBSERVACAO = {
    HOMEM: re.compile(r"\b(?:homem|menino|garoto|rapaz|masculino|ele)\b", re.IGNORECASE),
    MULHER: re.compile(r"\b(?:mulher|menina|garota|moça|feminino|ela)\b", re.IGNORECASE),
}
VOTOS = 5  # para o app decidir (cada artigo antes do nome é um)
MAIORIA = 2.0  # vezes que um lado precisa aparecer mais que o outro


class Personagens:
    """`nomes`: (nome, observação no glossário). A observação dela vale mais que tudo ("Sora: menino")."""

    def __init__(self, nomes: Iterable[tuple[str, str]]) -> None:
        self._votos: dict[str, Counter] = {}
        self._depois: dict[str, Counter] = {}  # os nomes que vêm depois do sobrenome ("Jung Da-min")
        self._decididos: dict[str, str] = {}
        for nome, observacao in nomes:
            if nome.lower() in _NAO_SAO_NOMES or not nome[:1].isalpha():
                continue
            self._votos[nome], self._depois[nome] = Counter(), Counter()
            ditos = [genero for genero, palavra in _NA_OBSERVACAO.items() if palavra.search(observacao or "")]
            if len(ditos) == 1:
                self._decididos[nome] = ditos[0]

    def ler(self, originais: Iterable[str]) -> None:
        """Conta o que o texto em inglês diz de cada nome. Serve a obra inteira, mesmo o que falta traduzir."""
        for original in originais:
            original = " ".join(original.split())
            citados = [n for n in self._votos if re.search(rf"\b{re.escape(n)}\b", original, re.IGNORECASE)]
            # "Yoon Seom" são dois nomes e uma pessoa só. Com duas pessoas na fala, não dá para saber de quem é o "she".
            inteiros = sum(f"{a} {b}".lower() in original.lower() for a, b in permutations(citados, 2))
            uma_pessoa = len(citados) - inteiros == 1
            for nome in citados:
                votos, este = self._votos[nome], re.escape(nome)
                for genero, titulo in _TITULO_EM_INGLES.items():
                    tratado = rf"\b(?:{titulo})\.?\s+{este}\b|\b{este}[-\s]+(?:{_DEPOIS_DO_NOME[genero]})\b"
                    votos[genero] += len(re.findall(tratado, original, re.IGNORECASE))
                assunto = re.search(_COMO_ASSUNTO.format(este), original, re.IGNORECASE)
                pronome = _ELE_OU_ELA.search(assunto[1]) if assunto and uma_pessoa else None
                if pronome:
                    votos[HOMEM if pronome[1] else MULHER] += PESO_DO_INGLES
                for seguinte in re.findall(rf"\b{este}\s+([^\W\d_]+(?:-\s?[^\W\d_]+)*)", original, re.IGNORECASE):
                    seguinte = re.sub(r"\W", "", seguinte).lower()
                    if frequencia(seguinte, "en") < 2 and seguinte not in _NAO_SAO_NOMES:
                        self._depois[nome][seguinte] += 1

    def anotar(self, falas: Iterable[tuple[str, str]]) -> None:
        """Conta os artigos que as traduções (original, tradução) puseram antes de cada nome."""
        for original, traducao in falas:
            for nome, votos in self._votos.items():
                if nome.lower() in original.lower():
                    votos[HOMEM] += len(self._achar(_DE_HOMEM, nome).findall(traducao))
                    votos[MULHER] += len(self._achar(_DE_MULHER, nome).findall(traducao))

    def decidir(self) -> None:
        """Só decide com folga; o que já foi decidido não muda mais neste capítulo. Sobrenome de várias pessoas ("Jung
        Da-min", "Jung Da-seul") fica sem decisão."""
        for nome, votos in self._votos.items():
            if sum(vezes >= 2 for vezes in self._depois[nome].values()) >= 2:
                continue
            mais, menos = (HOMEM, MULHER) if votos[HOMEM] >= votos[MULHER] else (MULHER, HOMEM)
            if votos[mais] >= max(VOTOS, MAIORIA * votos[menos]):
                self._decididos.setdefault(nome, mais)

    def apresentacao(self, textos: Iterable[str], maximo: int = 8) -> tuple[str, str] | None:
        """Os personagens que aparecem nos textos, como uma fala já traduzida."""
        tudo = " ".join(textos).lower()
        vezes = {nome: len(re.findall(rf"\b{re.escape(nome.lower())}\b", tudo)) for nome in self._decididos}
        quem = sorted((n for n in vezes if vezes[n]), key=lambda n: -vezes[n])[:maximo]
        if not quem:
            return None
        homem = {n: self._decididos[n] == HOMEM for n in quem}
        return (
            "\n".join(f"{n} is a {'man' if homem[n] else 'woman'}." for n in quem),
            "\n".join(f"O {n} é um homem." if homem[n] else f"A {n} é uma mulher." for n in quem),
        )

    def errado(self, original: str, traducao: str) -> bool:
        return any(self._trocas(nome, original).search(traducao) for nome in self._citados(original))

    def acertar(self, original: str, traducao: str) -> str:
        """Troca só o artigo (ou "Sra.") antes do nome: o último recurso."""
        for nome in self._citados(original):
            para = _DE_MULHER if self._decididos[nome] == HOMEM else _DE_HOMEM

            def trocar(m: re.Match) -> str:
                certa = para[m[1].lower()]
                if m[1].lower() == "a" and _PEDE_A.search(m.string[: m.start()]):
                    certa = "ao"
                if m.string[m.end() :].split()[0].isupper():  # o nome está em CAIXA ALTA
                    return certa.upper()
                return certa.capitalize() if m[1][0].isupper() else certa

            traducao = self._trocas(nome, original).sub(trocar, traducao)
        return traducao

    def _citados(self, original: str) -> Sequence[str]:
        return [nome for nome in self._decididos if nome.lower() in original.lower()]

    def _trocas(self, nome: str, original: str) -> re.Pattern:
        """O que não pode vir antes do nome. "Mrs. Asahina" é outra pessoa da família: aí nada está errado."""
        genero = self._decididos[nome]
        outro = _TITULO_EM_INGLES[MULHER if genero == HOMEM else HOMEM]
        if re.search(rf"\b(?:{outro})\.?\s+{re.escape(nome)}\b", original, re.IGNORECASE):
            return re.compile(r"(?!)")
        return self._achar(_DE_MULHER if genero == HOMEM else _DE_HOMEM, nome)

    @staticmethod
    def _achar(quais: dict[str, str], nome: str) -> re.Pattern:
        opcoes = "|".join(sorted(map(re.escape, quais), key=len, reverse=True))
        return re.compile(_PALAVRA.format(opcoes, _TITULO, re.escape(nome)), re.IGNORECASE)

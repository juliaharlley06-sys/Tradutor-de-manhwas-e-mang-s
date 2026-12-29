"""Nomes que o glossário da obra aprende sozinho (tradutor do computador, obras em inglês).

Nome de pessoa ou lugar tem frequência parecida em inglês e em português ("Carlo", "Luce", "Arnolfo") e se
repete na obra. Entra no glossário como "fica igual" (origem "auto"): sem isso, num texto em CAIXA ALTA o
tradutor não tem como saber que é nome ("MINA" → "minha"), e o mesmo nome mudaria de um capítulo para outro.
O que a usuária escreveu à mão nunca é trocado.

A melhor prova é o tratamento: "VISCOUNT ASTUTO", "ASAHINA-SAN". Sem ela, uma palavra errada faz mal (fica em
inglês na obra toda), então não valem pedaço de palavra cortada ("ADOR- ABLE", "STA-RE"), som ("Fwip"), nem
palavra que vem depois de "the", "my", "other"… ("THE OTHER MOLES" são pintas, não nome).
"""

import re
from collections import Counter
from collections.abc import Iterable

from app.pipeline.correcao_ocr import corrigir_texto_lido, parece_erro_de_leitura
from app.pipeline.dicionario import frequencia, palavras, sem_acentos

# Palavras que nunca viram nome.
FUNCIONAIS = {
    "the", "a", "an", "of", "to", "in", "on", "at", "by", "for", "with", "and", "or", "but", "is", "are",
    "was", "were", "be", "been", "i", "you", "he", "she", "it", "we", "they", "me", "him", "her", "us",
    "them", "my", "your", "his", "its", "our", "their", "that", "this", "these", "those", "from", "as",
    "so", "not", "no", "do", "did", "does", "have", "has", "had", "will", "would", "can", "could",
    "what", "who", "how", "why", "when", "where", "all", "just", "very", "too", "if", "then", "than",
    "there", "here", "up", "out", "about", "into", "over", "now", "oh", "hey", "yes", "yeah", "okay",
    "www", "com", "org", "net", "mister", "missus", "madam", "lady", "lord", "sir",
}
# Antes de um nome, estas são raras; antes de uma palavra comum, são o normal.
_ANTES_DE_PALAVRA = {
    "the", "a", "an", "my", "your", "his", "her", "its", "our", "their", "this", "that", "these", "those", "other",
    "another", "some", "any", "no", "every", "each", "more", "many", "much", "few", "such", "own", "of", "to", "be",
}
_VOGAIS = set("aeiouy")
_HONORIFICOS = r"(?:san|chan|kun|sama|senpai|sensei|dono|nim|ssi)"
# O que sobrou cortado no fim da linha ou por um hífen ("SE- COND", "STA-RE"); "MINA-SAN" fica.
_CORTADA = re.compile(rf"[^\W\d_]+(?:-\s*(?!{_HONORIFICOS}\b)[^\W\d_]+)+", re.IGNORECASE)
_COM_TITULO = re.compile(
    r"\b(?:lady|lord|count(?:ess)?|prince(?:ss)?|marquis|marquess|viscount(?:ess)?|duke|duchess|baron(?:ess)?|king|queen|"
    r"mrs?|ms|miss|sir|dr|doctor|professor|detective|officer|director|president)\b\.?\s+([^\W\d_]{3,})", re.IGNORECASE)
_COM_HONORIFICO = re.compile(rf"\b([^\W\d_]{{3,}})-{_HONORIFICOS}\b", re.IGNORECASE)


def _normal(texto: str) -> str:
    return sem_acentos(texto).lower()


def _parece_palavra(palavra: str) -> bool:
    """Exclui lixo de leitura ("ptpbmjfxcj") e fala esticada ("saaan"): vogais na medida, sem 4 consoantes
    seguidas nem a mesma letra três vezes."""
    if not 3 <= len(palavra) <= 14 or re.search(r"(.)\1\1", palavra):
        return False
    vogais = sum(c in _VOGAIS for c in palavra)
    return 0.25 <= vogais / len(palavra) <= 0.75 and not re.search(r"[^aeiouy]{4}", palavra)


def parece_som(palavra: str) -> bool:
    """Interjeição ou som ("Ahaha", "Aaa", "Argh"): fica igual e não é nome."""
    from app.pipeline.falas_curtas import e_som

    normal = _normal(palavra)
    return len(set(normal)) <= 2 or e_som(normal)


def _ilegivel(texto: str) -> bool:
    """Letra desenhada que a leitura não entendeu ("nezrurn jun hurt·k hegrurin qun"): metade não é palavra."""
    lidas = {p.lower() for p in palavras(texto) if len(p) > 1}
    return len(lidas) >= 4 and 2 * sum(frequencia(p, "en") < 2 for p in lidas) >= len(lidas)


def nomes_provaveis(textos: Iterable[str], ja_no_glossario: set[str] = frozenset()) -> list[str]:
    """Nomes (em minúsculas) que aparecem em 2 ou mais textos da obra."""
    em_quantos: Counter = Counter()
    em_frases: Counter = Counter()  # com outras palavras em volta (som desenhado aparece sozinho)
    ocorrencias: Counter = Counter()
    como_palavra: Counter = Counter()  # depois de "the", "my"…
    com_titulo: Counter = Counter()
    com_honorifico: Counter = Counter()
    textos = [" ".join(t.split()) for t in textos]
    # Palavra que não existe mas se repete é nome da obra: o corretor não a separa ("HAEWON", não "HAE WON").
    lidas_cruas = Counter(p for t in textos for p in {_normal(p) for p in palavras(t)})
    manter = {p for p, n in lidas_cruas.items() if n >= 3 and frequencia(p, "en") == 0}
    for texto in textos:
        texto = _CORTADA.sub(" ", corrigir_texto_lido(texto, "en", manter))
        if _ilegivel(texto):
            continue
        com_titulo.update({_normal(p) for p in _COM_TITULO.findall(texto)})
        com_honorifico.update({_normal(p) for p in _COM_HONORIFICO.findall(texto)})
        lidas = [_normal(p) for p in palavras(texto)]
        em_quantos.update(set(lidas))
        if len(set(lidas)) >= 3:
            em_frases.update(set(lidas))
        ocorrencias.update(lidas)
        como_palavra.update(b for a, b in zip(lidas, lidas[1:]) if a in _ANTES_DE_PALAVRA)
    nomes = []
    for palavra, vezes in em_quantos.items():
        if vezes < 2 or palavra in FUNCIONAIS or palavra in ja_no_glossario or "'" in palavra:
            continue
        if not palavra.isascii() or not _parece_palavra(palavra) or parece_som(palavra):
            continue
        en, pt = frequencia(palavra, "en"), frequencia(palavra, "pt")
        if en >= 3.8 or parece_erro_de_leitura(palavra):  # comum em inglês é palavra, não nome
            continue
        # "Miss Neighbor" é um jeito de chamar: palavra do inglês depois do título não vira nome.
        if com_honorifico[palavra] >= 2 or (com_titulo[palavra] >= 2 and en - pt < 0.45):
            nomes.append(palavra)
            continue
        if abs(en - pt) >= 0.35:  # diferença grande entre as línguas também é palavra
            continue
        # Desconhecida nas duas línguas ("Haewon"), muito curta ou fim de palavra ("Ling", de "TICK- LING"): só se
        # aparecer bastante.
        if vezes < 3 and (len(palavra) == 3 or palavra.endswith("ing") or (en == 0 and pt == 0)):
            continue
        if em_frases[palavra] < vezes / 3 or como_palavra[palavra] > ocorrencias[palavra] / 3:
            continue
        nomes.append(palavra)
    return sorted(nomes)


def forma_de_exibir(termo: str) -> str:
    """"grim reaper" → "Grim Reaper" (como fica guardado no glossário)."""
    return " ".join(p[:1].upper() + p[1:] for p in termo.split())

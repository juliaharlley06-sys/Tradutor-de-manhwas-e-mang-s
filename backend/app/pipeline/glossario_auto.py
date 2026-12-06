"""Glossário que aprende sozinho (tradutor gratuito, obras em inglês).

Duas fontes de termos novos para o glossário da obra, sem a usuária precisar fazer nada:
- **nomes**: palavras que se repetem no capítulo e têm frequência parecida em inglês e em português
  (nomes de pessoas: "Carlo", "Luce", "Arnolfo"). Entram como "fica igual", o que deixa os nomes
  do mesmo jeito em todos os capítulos (e ajuda o Claude, se ele for usado depois);
- **termos que o tradutor não conhece**: palavras que ficaram em inglês na tradução ("REAPER").
  `frases_candidatas` acha a expressão inteira em volta ("grim reaper"), e o tradutor traduz o
  termo sozinho (ver `TradutorLocal.traduzir_termos`), com uma prova: a tradução, traduzida de
  volta, tem que dar o termo original. Assim "reaper" → "Requeijão" é recusado e "Grim Reaper" →
  "Ceifador" é aceito.

Os termos entram no glossário com origem "auto" e valem para todos os próximos capítulos. O que a
usuária escreveu à mão nunca é trocado.
"""

import re
from collections import Counter

from app.pipeline.dicionario import frequencia, palavras, sem_acentos

# Palavras que nunca começam nem terminam um termo, nem viram nome.
FUNCIONAIS = {
    "the", "a", "an", "of", "to", "in", "on", "at", "by", "for", "with", "and", "or", "but", "is", "are",
    "was", "were", "be", "been", "i", "you", "he", "she", "it", "we", "they", "me", "him", "her", "us",
    "them", "my", "your", "his", "its", "our", "their", "that", "this", "these", "those", "from", "as",
    "so", "not", "no", "do", "did", "does", "have", "has", "had", "will", "would", "can", "could",
    "what", "who", "how", "why", "when", "where", "all", "just", "very", "too", "if", "then", "than",
    "there", "here", "up", "out", "about", "into", "over", "now", "oh", "hey", "yes", "yeah", "okay",
}
_PEDACO = re.compile(r"[^,.!?…;:—–\"“”()\[\]]+")  # trechos sem pontuação (termo não atravessa vírgula)
_VOGAIS = set("aeiouy")
MAXIMO_DE_PALAVRAS = 3


def _normal(texto: str) -> str:
    return sem_acentos(texto).lower()


def _parece_palavra(palavra: str) -> bool:
    """Exclui lixo de leitura ("ptpbmjfxcj"): vogais na medida e sem 4 consoantes seguidas."""
    if not 3 <= len(palavra) <= 14:
        return False
    vogais = sum(c in _VOGAIS for c in palavra)
    return 0.25 <= vogais / len(palavra) <= 0.75 and not re.search(r"[^aeiouy]{4}", palavra)


def nomes_provaveis(textos: list[str], ja_no_glossario: set[str]) -> list[str]:
    """Nomes (em minúsculas) que aparecem em 2 ou mais textos do capítulo."""
    em_quantos = Counter()
    for texto in textos:
        em_quantos.update({_normal(p) for p in palavras(texto)})
    nomes = []
    for palavra, vezes in em_quantos.items():
        if vezes < 2 or palavra in FUNCIONAIS or palavra in ja_no_glossario or "'" in palavra:
            continue
        if not palavra.isascii() or not _parece_palavra(palavra):
            continue
        en, pt = frequencia(palavra, "en"), frequencia(palavra, "pt")
        # Comum em inglês (≥ 3,8) é palavra, não nome; diferença grande entre as línguas também.
        if en >= 3.8 or abs(en - pt) >= 0.35:
            continue
        # Desconhecida nas duas línguas: nome inventado da obra ("Arnolfo") — só se aparecer bastante.
        if en == 0 and pt == 0 and vezes < 3:
            continue
        nomes.append(palavra)
    return sorted(nomes)


def frases_candidatas(palavra: str, textos: list[str]) -> list[str]:
    """Expressões (até 3 palavras) em volta de `palavra` que aparecem em TODAS as vezes que ela
    aparece. Ordem: das mais longas para a palavra sozinha; entre as do mesmo tamanho, primeiro a
    que termina na palavra (em inglês o substantivo principal vem no fim: "grim reaper")."""
    alvo = _normal(palavra)
    contagem: Counter = Counter()
    ocorrencias = 0
    for texto in textos:
        for pedaco in _PEDACO.findall(texto):
            tokens = [_normal(p) for p in palavras(pedaco)]
            for i, token in enumerate(tokens):
                if token != alvo:
                    continue
                ocorrencias += 1
                vistas = set()
                for inicio in range(max(0, i - MAXIMO_DE_PALAVRAS + 1), i + 1):
                    for fim in range(i + 1, min(len(tokens), inicio + MAXIMO_DE_PALAVRAS) + 1):
                        grupo = tuple(tokens[inicio:fim])
                        # Nem no meio: "kind of timing" é uma frase comum, não um termo.
                        if any(t in FUNCIONAIS for t in grupo):
                            continue
                        vistas.add(grupo)
                contagem.update(vistas)
    if not ocorrencias:
        return []
    sempre = [g for g, n in contagem.items() if n == ocorrencias]
    sempre.sort(key=lambda g: (-len(g), g[-1] != alvo, g))
    return [" ".join(g) for g in sempre]


def forma_de_exibir(termo: str) -> str:
    """"grim reaper" → "Grim Reaper" (como fica guardado no glossário)."""
    return " ".join(p[:1].upper() + p[1:] for p in termo.split())


def contem_termo(texto: str, termo: str) -> bool:
    """O texto tem o termo (palavra inteira, sem ligar para acentos e maiúsculas)?"""
    return re.search(rf"(?<!\w){re.escape(_normal(termo))}(?!\w)", _normal(texto)) is not None

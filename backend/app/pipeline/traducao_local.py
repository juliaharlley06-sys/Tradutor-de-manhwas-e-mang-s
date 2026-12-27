"""Tradutor gratuito que roda no computador, sem internet depois do primeiro download.

Usa o modelo NLLB-200 (Meta), versão "distilled 1.3B" já convertida para o CTranslate2 em int8
(leve para CPU). Licença CC-BY-NC 4.0: uso pessoal, sem fins comerciais.

Ele traduz cada texto sozinho (não enxerga os balões vizinhos), então a qualidade é menor que a do
Claude. Para ajudar:
- os nomes do glossário são trocados no texto original antes de traduzir;
- textos em CAIXA ALTA (comum em inglês) são passados para minúsculas e voltam em maiúsculas;
- endereços de site, marcas d'água e textos sem letras não são traduzidos.
"""

import gc
import os
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass

from app.core.config import MODELOS_DIR
from app.pipeline.importacao import ErroImportacao
from app.pipeline.marcas import e_marca_dagua

REPOSITORIO = "OpenNMT/nllb-200-distilled-1.3B-ct2-int8"
REVISAO = "70f572adafa4794890ce7826156a4209717855af"  # versão fixa, conferida
ARQUIVOS = ["model.bin", "config.json", "shared_vocabulary.json", "tokenizer.json", "special_tokens_map.json"]
PASTA = MODELOS_DIR / "nllb-200-distilled-1.3B-ct2-int8"
TAMANHO_DOWNLOAD = "1,4 GB"

CODIGOS = {"ja": "jpn_Jpan", "ko": "kor_Hang", "zh": "zho_Hans", "en": "eng_Latn"}
DESTINO = "por_Latn"
LOTE = 8  # textos traduzidos juntos
OPCOES = 4  # opções geradas por texto; a conferência escolhe a melhor
EMPATE = 0.05  # opções com nota até essa distância da melhor são desempatadas pela tradução de volta
PESO_DA_VOLTA = 0.5  # quanto a semelhança da volta com o original pesa no desempate
PESO_PORTUGAL = 0.6  # quanto cada sinal de português de Portugal tira da nota de uma opção
# Termos soltos (glossário automático): frases-modelo, e quanto a volta tem que lembrar o termo.
_MODELOS_DE_TERMO = ["{}", "the {}", "The {}."]
SEMELHANCA_DO_TERMO = 0.6
_ARTIGOS_PT = re.compile(r"^(?:é\s+)?(?:o|a|os|as|um|uma)\s+", re.IGNORECASE)
_ARTIGOS_EN = re.compile(r"^(?:it'?s\s+|it\s+is\s+)?(?:the|a|an|your|his|her)\s+", re.IGNORECASE)


def _limpar_termo(texto: str, artigos: re.Pattern) -> str:
    """'- O Ceifador .' → 'Ceifador' (tira travessão, aspas, artigo e pontuação)."""
    texto = re.sub(r"^[\s\-–—\"“”'‘’«»]+|[\s.!?,;:\"“”'‘’«»…]+$", "", texto.strip())
    return artigos.sub("", texto).strip()

_LETRA = re.compile(r"[^\W\d_]")


@dataclass
class TermoTroca:
    original: str
    traducao: str


def esta_baixado() -> bool:
    return all((PASTA / nome).exists() for nome in ARQUIVOS)


def deve_manter(texto: str) -> bool:
    """Textos que voltam iguais: endereços de site / marcas d'água e textos sem nenhuma letra."""
    return e_marca_dagua(texto) or not _LETRA.search(texto)


def esta_em_caixa_alta(texto: str) -> bool:
    letras = [c for c in texto if c.isalpha() and c.upper() != c.lower()]  # só letras com maiúscula
    return len(letras) >= 2 and all(c.isupper() for c in letras)


def _frase_normal(texto: str) -> str:
    """'HELLO, MINA! I'M HUNGRY.' -> 'Hello, mina! I'm hungry.' (o tradutor erra menos assim)."""
    texto = texto.lower()
    texto = re.sub(r"(^|[.!?…]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), texto)
    return re.sub(r"\bi\b", "I", texto)


def aplicar_glossario(texto: str, glossario: list[TermoTroca]) -> str:
    """Troca os termos do glossário pela tradução já no original (nomes passam intactos)."""
    for termo in sorted(glossario, key=lambda t: len(t.original), reverse=True):
        if not termo.original:
            continue
        if termo.original.isascii():
            padrao = re.compile(rf"(?<!\w){re.escape(termo.original)}(?!\w)", re.IGNORECASE)
        else:
            padrao = re.compile(re.escape(termo.original))
        texto = padrao.sub(lambda _m, t=termo.traducao: t, texto)
    return texto


# Honoríficos que o tradutor estraga (ex.: 先輩 virava "Senhoras e senhores"): viram a forma
# romanizada antes de traduzir. No coreano, só quando a palavra está sozinha (vocativo), para não
# mexer em palavras maiores (형 em 인형 = boneca).
_HANGUL = "가-힣"
_SOZINHO_KO = rf"(?<![{_HANGUL}])({{}})(?=[\s,.!?…~]|$)"
HONORIFICOS: dict[str, list[tuple[re.Pattern, str]]] = {
    "ja": [
        (re.compile(r"先輩|センパイ|せんぱい"), "Senpai"),
        (re.compile(r"お兄ちゃん|おにいちゃん"), "Onii-chan"),
        (re.compile(r"お姉ちゃん|おねえちゃん"), "Onee-chan"),
    ],
    "ko": [
        (re.compile(_SOZINHO_KO.format("선배님")), "Sunbae-nim"),
        (re.compile(_SOZINHO_KO.format("선배")), "Sunbae"),
        (re.compile(_SOZINHO_KO.format("오빠")), "Oppa"),
        (re.compile(_SOZINHO_KO.format("언니")), "Unnie"),
        (re.compile(_SOZINHO_KO.format("누나")), "Noona"),
        (re.compile(_SOZINHO_KO.format("형")), "Hyung"),
    ],
}


def preparar_texto(texto: str, glossario: list[TermoTroca], idioma: str = "") -> tuple[str, bool]:
    """Devolve (texto pronto para o tradutor, se a resposta deve voltar em caixa alta)."""
    texto = " ".join(texto.split())
    caixa_alta = esta_em_caixa_alta(texto)
    if caixa_alta:
        texto = _frase_normal(texto)
    texto = aplicar_glossario(texto, glossario)
    for padrao, troca in HONORIFICOS.get(idioma, []):
        texto = padrao.sub(troca, texto)
    return texto, caixa_alta


# ---------- Do português de Portugal para o do Brasil ----------
# O modelo mistura as duas variantes. Estas trocas cobrem as diferenças mais comuns em diálogos.

_PALAVRAS_BR = {
    # tu → você (verbos mais comuns; só formas que não existem com outro sentido)
    "és": "é", "estás": "está", "tens": "tem", "vais": "vai", "queres": "quer", "podes": "pode",
    "sabes": "sabe", "fazes": "faz", "dizes": "diz", "vês": "vê", "vens": "vem", "pensas": "pensa",
    "achas": "acha", "gostas": "gosta", "precisas": "precisa", "sentes": "sente",
    "conheces": "conhece", "entendes": "entende", "percebes": "entende", "lembras": "lembra",
    "ouves": "ouve", "dás": "dá", "deves": "deve", "estavas": "estava",
    "tinhas": "tinha", "ias": "ia", "foste": "foi", "fizeste": "fez", "disseste": "disse",
    "viste": "viu", "estiveste": "esteve", "tiveste": "teve", "podias": "podia", "querias": "queria",
    "fazias": "fazia", "sabias": "sabia", "fiques": "fique", "brinques": "brinque",
    "faças": "faça", "digas": "diga", "vás": "vá", "sejas": "seja",
    "preocupes": "preocupe", "esqueças": "esqueça", "olhes": "olhe",
    "ouviste": "ouviu", "chegaste": "chegou", "mataste": "matou", "falaste": "falou",
    "pensaste": "pensou", "esqueceste": "esqueceu", "comeste": "comeu", "percebeste": "entendeu",
    "voltaste": "voltou", "encontraste": "encontrou", "deixaste": "deixou",
    "tu": "você", "contigo": "com você", "ti": "você", "teu": "seu", "tua": "sua",
    "teus": "seus", "tuas": "suas", "connosco": "conosco",
    # vocabulário
    "miúdo": "garoto", "miúda": "garota", "miúdos": "garotos", "miúdas": "garotas",
    "rapariga": "garota", "raparigas": "garotas", "autocarro": "ônibus", "comboio": "trem",
    "telemóvel": "celular", "equipa": "equipe", "facto": "fato",
    "contacto": "contato", "óptimo": "ótimo", "óptima": "ótima", "acção": "ação",
    "direcção": "direção", "actual": "atual", "objectivo": "objetivo", "fixe": "legal",
    "bué": "muito", "pequeno-almoço": "café da manhã",
    "a sério": "sério", "o que é que": "o que", "porque é que": "por que", "quando é que": "quando",
    "quem é que": "quem", "onde é que": "onde", "como é que": "como", "te metas": "se meta",
    "toda a gente": "todo mundo", "de certeza": "com certeza", "frialdade": "frieza",
    "registo": "registro", "registos": "registros", "receção": "recepção", "perceber": "entender",
    "percebo": "entendo", "percebi": "entendi", "percebeu": "entendeu", "a gente toda": "todo mundo",
    "percebe": "entende", "percebem": "entendem",
    # mais verbos com "tu" (presente e imperfeito), só formas que não são outra palavra comum
    "consegues": "consegue", "ficas": "fica", "olhas": "olha", "amas": "ama", "odeias": "odeia",
    "preferes": "prefere", "acreditas": "acredita", "confias": "confia", "mereces": "merece",
    "pareces": "parece", "choras": "chora", "dormes": "dorme", "bebes": "bebe", "lês": "lê",
    "escreves": "escreve", "trabalhas": "trabalha", "vives": "vive", "morres": "morre",
    "ganhas": "ganha", "perdes": "perde", "tentas": "tenta", "sorris": "sorri", "costumas": "costuma",
    "devias": "devia", "conseguias": "conseguia", "eras": "era", "dizias": "dizia", "pensavas": "pensava",
    "achavas": "achava", "gostavas": "gostava", "vinhas": "vinha", "sentias": "sentia",
    "precisavas": "precisava", "falavas": "falava", "olhavas": "olhava", "esperavas": "esperava",
    "estiveres": "estiver", "tiveres": "tiver", "puderes": "puder", "quiseres": "quiser",
    "fores": "for", "fizeres": "fizer", "disseres": "disser", "vieres": "vier", "souberes": "souber",
    "ires": "ir", "teres": "ter", "dares": "dar", "veres": "ver", "estares": "estar",
    "vós": "vocês", "convosco": "com vocês",
    # vocabulário (alguns de Portugal soam errado ou ofensivo no Brasil: "puto", "bicha", "rapariga")
    "sarilho": "encrenca", "sarilhos": "encrenca", "ligeiramente": "um pouco",
    "chávena": "xícara", "talho": "açougue", "peúgas": "meias", "gajo": "cara",
    "gaja": "garota", "gajos": "caras", "puto": "garoto", "putos": "garotos", "esquadra": "delegacia",
    "constipado": "resfriado", "constipada": "resfriada",
    "relva": "grama", "bicha": "fila", "camisola": "blusa",
    "sítio web": "site", "sítio": "lugar", "sítios": "lugares", "isto": "isso", "nisto": "nisso", "disto": "disso",
    "apanhá-lo": "pegá-lo", "apanhá-la": "pegá-la", "apanhas": "pega",
    # "planear" (Portugal) → "planejar" (Brasil)
    "planear": "planejar", "planeio": "planejo", "planeia": "planeja", "planeias": "planeja",
    "planeiam": "planejam", "planeando": "planejando", "planeado": "planejado", "planeada": "planejada",
    "planeados": "planejados", "planeadas": "planejadas", "planeou": "planejou", "planeei": "planejei",
    "planearam": "planejaram", "planeava": "planejava", "planeavam": "planejavam", "planeie": "planeje",
    "planeamento": "planejamento",
    # acento de Portugal
    "incómodo": "incômodo", "incómoda": "incômoda", "incómodos": "incômodos", "cómodo": "cômodo",
    "cómoda": "cômoda", "económico": "econômico", "económica": "econômica", "fenómeno": "fenômeno",
    "género": "gênero", "académico": "acadêmico", "académica": "acadêmica", "polémica": "polêmica",
    "bebé": "bebê", "bebés": "bebês", "ténis": "tênis", "quilómetro": "quilômetro",
    "quilómetros": "quilômetros", "anónimo": "anônimo", "anónima": "anônima", "cómico": "cômico",
    "insónia": "insônia", "matrimónio": "matrimônio", "património": "patrimônio", "demónio": "demônio",
    "demónios": "demônios", "antónia": "antônia", "antónio": "antônio",
    # ---- Versão 6 (obras traduzidas pelo gratuito em dez/2026) ----
    # mais formas de "tu" (imperfeito, condicional, subjuntivo) que não são outra palavra
    "parecias": "parecia", "continuas": "continua", "chores": "chore", "atreves": "atreve", "atrevas": "atreva",
    "te atreves": "se atreve", "te atrevas": "se atreva", "serias": "seria", "terias": "teria",
    "poderias": "poderia", "deverias": "deveria", "irias": "iria", "estarias": "estaria", "saberias": "saberia",
    "dirias": "diria", "gostarias": "gostaria", "ficarias": "ficaria", "irás": "irá",
    "possas": "possa", "tenhas": "tenha", "queiras": "queira", "saibas": "saiba", "venhas": "venha",
    "vejas": "veja", "ponhas": "ponha", "consigas": "consiga", "sintas": "sinta", "estejas": "esteja",
    "fujas": "fuja", "mintas": "minta", "percas": "perca", "esperes": "espere", "fales": "fale",
    "voltes": "volte", "deixes": "deixe", "mexas": "mexa", "ouças": "ouça",
    # vocabulário ("paragem de autocarro", "um bocadinho", "cobarde", "coser a boca")
    "paragem": "parada", "paragens": "paradas", "bocadinho": "pouquinho", "cobarde": "covarde",
    "cobardes": "covardes", "cobardia": "covardia", "coser": "costurar", "cosido": "costurado",
    "cosida": "costurada", "cosendo": "costurando", "coseu": "costurou",
}
# Palavras da lista acima que também existem no Brasil com outro sentido ("Ninguém percebeu" = notou,
# "o sítio do meu avô", "ficou puto", "de camisola", "a esquadra inimiga", "isto é"). No texto do
# tradutor gratuito elas são de Portugal e mudam; no texto do Claude, que já escreve como no Brasil,
# ficam como estão. O detector não as marca: no tradutor gratuito elas já foram trocadas antes.
_COM_SENTIDO_NO_BRASIL = {
    "perceber", "percebo", "percebi", "percebeu", "percebe", "percebem", "sítio", "sítios", "isto", "nisto",
    "disto", "puto", "putos", "camisola", "constipado", "constipada", "esquadra", "bicha", "talho",
}
# Palavras de Portugal cuja troca muda o gênero: o artigo antes delas muda junto
# ("à casa de banho" → "ao banheiro", não "à banheiro").
_COM_GENERO = {
    "casa de banho": ("banheiro", "m"), "casa-de-banho": ("banheiro", "m"), "ecrã": ("tela", "f"),
    "constipação": ("resfriado", "m"), "ementa": ("cardápio", "m"), "rebuçado": ("bala", "f"),
    "rebuçados": ("balas", "f"), "frigorífico": ("geladeira", "f"),
}
# Artigos e palavras que concordam com o nome logo depois (masculino, feminino).
_PARES_DE_GENERO = [
    ("o", "a"), ("os", "as"), ("um", "uma"), ("uns", "umas"), ("ao", "à"), ("aos", "às"), ("do", "da"),
    ("dos", "das"), ("no", "na"), ("nos", "nas"), ("pelo", "pela"), ("pelos", "pelas"), ("num", "numa"),
    ("este", "esta"), ("esse", "essa"), ("aquele", "aquela"), ("neste", "nesta"), ("nesse", "nessa"),
    ("naquele", "naquela"), ("deste", "desta"), ("desse", "dessa"), ("daquele", "daquela"), ("meu", "minha"),
    ("teu", "tua"), ("seu", "sua"), ("nosso", "nossa"), ("meus", "minhas"), ("teus", "tuas"),
    ("seus", "suas"), ("nossos", "nossas"), ("outro", "outra"), ("novo", "nova"), ("velho", "velha"),
]
_MASCULINO = {m: f for m, f in _PARES_DE_GENERO}
_FEMININO = {f: m for m, f in _PARES_DE_GENERO}
_DETERMINANTE = r"(?:(?<![-\w])(" + "|".join(sorted(set(_MASCULINO) | set(_FEMININO), key=len, reverse=True)) + r")\s+)?"
_PADRAO_COM_GENERO = re.compile(
    _DETERMINANTE + r"(?<![-\w])(" + "|".join(sorted(map(re.escape, _COM_GENERO), key=len, reverse=True)) + r")(?![-\w])",
    re.IGNORECASE,
)
# Também conserta traduções já guardadas com o artigo errado ("A BANHEIRO NÃO É POR AQUI?").
_GENERO_ERRADO = re.compile(
    r"(?<![-\w])(" + "|".join(sorted(set(_MASCULINO) | set(_FEMININO), key=len, reverse=True)) + r")\s+("
    + "|".join(sorted({n for n, _ in _COM_GENERO.values()}, key=len, reverse=True)) + r")(?![-\w])",
    re.IGNORECASE,
)


def _no_genero(determinante: str, genero: str, nome: str = "") -> str:
    """O artigo/possessivo no gênero pedido, no mesmo formato (maiúsculas) do original. Artigo de uma
    letra só ("À") segue o nome: "À BANHEIRO" → "AO BANHEIRO", não "Ao BANHEIRO"."""
    chave = determinante.lower()
    novo = _MASCULINO.get(chave, chave) if genero == "f" else _FEMININO.get(chave, chave)
    if len(determinante) == 1 and determinante.isupper() and nome.isupper() and len(nome) > 1:
        return novo.upper()
    return _mesmo_formato(determinante, novo)


def _trocar_com_genero(texto: str) -> str:
    def trocar(m: re.Match) -> str:
        determinante, palavra = m.group(1), m.group(2)
        nova, genero = _COM_GENERO[palavra.lower()]
        nova = _mesmo_formato(palavra, nova)
        return (f"{_no_genero(determinante, genero, palavra)} " if determinante else "") + nova

    def consertar(m: re.Match) -> str:
        determinante, palavra = m.group(1), m.group(2)
        genero = next(g for n, g in _COM_GENERO.values() if n == palavra.lower())
        return f"{_no_genero(determinante, genero, palavra)} {palavra}"

    return _GENERO_ERRADO.sub(consertar, _PADRAO_COM_GENERO.sub(trocar, texto))
# Ortografia antiga de Portugal ("correcção", "objectivo", "óptimo"): (padrão, letra que fica).
_ORTOGRAFIA_PT = [
    # "acção", "direcção", "correcção" → "ação", "direção", "correção" (não "infecção", "ficção").
    (re.compile(r"\b(a|rea|reda|transa|dire|corre|sele|prote|cole|inspe|obje|se|ere)cç", re.IGNORECASE), "ç"),
    # "correcto", "director", "objectivo", "exacto", "actual" → "correto", "diretor", "objetivo"…
    # (também "contactou", "afecto", "insectos", "erecto")
    (re.compile(r"\b(corre|dire|obje|exa|efe|a|prote|cole|sele|inspe|conta|afe|inse|ere)ct(?=\w)", re.IGNORECASE), "t"),
    (re.compile(r"\b(ó)pt(?=im)", re.IGNORECASE), "t"),
    # "excepto", "excepção", "adoptar", "baptizar", "Egipto", "espectáculo" → "exceto", "exceção", "adotar"…
    # ("excepcional", "egípcio" e "espectador" ficam, como no Brasil)
    (re.compile(r"\b(exce|ado|ba|egi)p(?=t|ç)", re.IGNORECASE), ""),
    (re.compile(r"\b(espe)c(?=tácul)", re.IGNORECASE), ""),
]


def _acento_do_brasil(palavra: str) -> str:
    """Acento de Portugal antes de m/n ("prémio", "gémeo", "anónimas", "pseudónimo") → do Brasil
    ("prêmio", "gêmeo", "anônimas"). Só troca se a forma nova é pelo menos tão comum quanto a antiga
    (assim "Pokémon", "Gómez" e "nómada" ficam). "também", "parabéns" e "recém-" nunca mudam: o m/n
    precisa vir antes de uma vogal."""
    from app.pipeline.dicionario import frequencia

    m = _ACENTO_PT.search(palavra)
    if not m:
        return palavra
    letra = {"é": "ê", "ó": "ô", "É": "Ê", "Ó": "Ô"}[m.group(1)]
    nova = palavra[: m.start(1)] + letra + palavra[m.end(1) :]
    velha_f, nova_f = frequencia(palavra, "pt"), frequencia(nova, "pt")
    return nova if nova_f > 0 and nova_f >= velha_f else palavra


_ACENTO_PT = re.compile(r"([éóÉÓ])(?=[mnMN][aeiouáéíóúAEIOUÁÉÍÓÚ])")
_PALAVRA_COM_ACENTO_PT = re.compile(r"[^\W\d_]*[éóÉÓ][mnMN][aeiouáéíóúAEIOUÁÉÍÓÚ][^\W\d_]*")
# "ter a certeza" → "ter certeza"; "tenho de ir" → "tenho que ir"; "precisa de estar" → "precisa estar".
_A_CERTEZA = re.compile(r"\b(tenho|tem|temos|têm|tinha|tinham|ter|tenha|terá|teria)\s+a\s+certeza\b", re.IGNORECASE)
_DEPOIS_DO_DE = r"(?=(?:(?:me|te|se|nos|lhe)\s+)?\w*[aeiô]r\b)"  # verbo no infinitivo (com pronome)
_TER_DE = re.compile(
    r"\b((?:tenho|tem|temos|têm|tinha|tinham|ter|tenha|terá|teria|teremos|tive|teve|terei|terás|terão|teríamos|"
    r"teriam|tivesse|tivessem|tiver|tiverem|tens|tinhas|tínhamos|tivemos|tiveram|tenham|tenhamos)"
    r"(?:\s+(?:mesmo|ainda|já|sempre|realmente|simplesmente|agora))?)\s+de\s+"
    + r"(?=(?:(?:me|te|se|nos|lhe|o|a|os|as)\s+)?\w*[aeiô]r\b)",  # "tem de o fazer" → "tem que o fazer"
    re.IGNORECASE,
)
_PRECISAR_DE = re.compile(
    r"\b(preciso|precisa|precisamos|precisam|precisava|precisavam|precisar)\s+de\s+" + _DEPOIS_DO_DE,
    re.IGNORECASE,
)
# "se te sentes bem" → "se você se sente bem" (reflexivo com "tu" depois de "se/quando").
_SE_TE_TU = re.compile(
    r"\b(se|quando|enquanto|como|porque)\s+(te)\s+(sentes|lembras|preocupas|importas|esqueces|acalmas|"
    r"arrependes|cansas|machucas|sentias|lembravas)\b",
    re.IGNORECASE,
)
# "não tem que te preocupar" → "não tem que se preocupar" (com "você", o reflexivo é "se").
_TE_REFLEXIVO = re.compile(
    r"\b(tem que|precisa|pode|vai|deve|não)\s+te\s+(?=(preocupar|esquecer|lembrar|acalmar|sentar|levantar|"
    r"mexer|meter|apressar|machucar|arrepender|preocupe|esqueça|lembre|acalme|mexa|meta|apresse)\b)",
    re.IGNORECASE,
)
# Futuro do subjuntivo com "tu": "se olhares" → "se olhar"; também com palavras no meio ("se o engolires",
# "se não conseguires", "se me tocares"). O "o/a" no meio é pronome: artigo no singular antes de um nome
# no plural ("a colheres") não existe.
_SE_TU = re.compile(r"\b(se|quando|quem|enquanto|e|ou|nem|assim que|logo que)\s+((?:(?:não|nunca|já|me|te|lhe|nos|o|a)\s+)*)"
                    r"(\w+?[aei]r)es\b", re.IGNORECASE)
_PADRAO_BR = re.compile(
    r"(?<!\w)(" + "|".join(sorted(map(re.escape, _PALAVRAS_BR), key=len, reverse=True)) + r")(?!\w)",
    re.IGNORECASE,
)
_ESTAR_ANTES = (
    r"\b(estou|está|estás|estamos|estão|estava|estavas|estávamos|estavam|esteja|estejas|estejam|estar|"
    r"estarem|estará|estarão|estaria|estariam|estive|esteve|estiveram|estivesse|estivessem|estiver|"
    r"fica|ficou|ficar|ficam|ficava|continua|continuo|continuar|continuam|continuava|anda|ando|andar|"
    r"continuasse|continuassem|continuou|continuei|continuaram|continuará|continuaria|continue|continuem|"
    r"ficasse|ficassem|fiquei|ficaram|ficaria|ficará|fique|fiquem|andei|andou|andaram|andasse|"
    r"continuas|continuavas|ficas|ficavas|andas|andavas|"  # "De onde continuas a aparecer?!"
    r"andam|andava|andado|estado)(\s+(?:só|sempre|ainda|já|apenas|mesmo|também|agora|aqui|lá|todo|toda|eu|ele|ela|"
    r"\w+mente))?\s+a\s+"
)
# "estou a comer" / "estão a se divertir" (o pronome pode vir entre o "a" e o verbo)
_ESTAR_A = re.compile(_ESTAR_ANTES + r"((?:me|te|se|nos|lhe|lhes)\s+)?(\w+?)(ar|er|ir|or)\b", re.IGNORECASE)
# "está só a entregá-los" / "estava a segurá-la" → "entregando-os" / "segurando-a"
_ESTAR_A_LO = re.compile(_ESTAR_ANTES + r"(\w+?)(á|ê|i|ô)-(l[oa]s?)\b", re.IGNORECASE)
_GERUNDIO = {"ar": "ando", "er": "endo", "ir": "indo", "or": "ondo"}
_GERUNDIO_LO = {"á": "ando", "ê": "endo", "i": "indo", "ô": "ondo"}
# "Está a par disso?", "Estou a favor", "a qualquer momento": depois do "a" não vem verbo (antes viravam
# "está pando", "estou favondo").
_NAO_SAO_VERBOS = {"par", "mar", "lar", "bar", "favor", "qualquer", "dor", "cor", "amor", "flor", "pior", "melhor",
                   "maior", "menor", "mulher", "colher", "valor", "calor", "sabor", "vapor", "senhor"}


def _e_verbo(raiz: str, fim: str, depois: str = "") -> bool:
    """O que vem depois do "a" é um verbo no infinitivo? (o gerúndio tem que ser uma palavra conhecida).
    `depois` é o texto que vem em seguida: "a partir de agora" e "a julgar pelo" não são "a + verbo"."""
    from app.pipeline.dicionario import frequencia

    infinitivo = (raiz + fim).lower()
    if infinitivo in _NAO_SAO_VERBOS:
        return False
    if infinitivo == "partir" and re.match(r"\s+(?:d[aeo]|agora|hoje|amanhã|então|já|ali|aqui|lá)", depois, re.IGNORECASE):
        return False
    if infinitivo == "julgar" and re.match(r"\s+pel?[ao]", depois, re.IGNORECASE):
        return False
    return frequencia(raiz + _GERUNDIO[fim.lower()], "pt") >= 1.0


def _gerundio(raiz: str, fim: str) -> str:
    """"cheg" + "ar" → "chegando" (em maiúsculas se o fim do infinitivo estava em maiúsculas)."""
    novo = _GERUNDIO[fim.lower()]
    return raiz + (novo.upper() if fim.isupper() else novo)
_ENCLISE = re.compile(r"\b(\w+)-(me|te|se|nos|lhe|lhes|o|a|os|as)\b", re.IGNORECASE)


def _mesmo_formato(modelo: str, troca: str) -> str:
    if modelo.isupper() and len(modelo) > 1:
        return troca.upper()
    if modelo[:1].isupper():
        return troca[:1].upper() + troca[1:]
    return troca


_SO_NO_GRATUITO: set[re.Pattern] = set()


def _so_gratuito(padrao: re.Pattern) -> re.Pattern:
    """Troca que só vale no texto do tradutor gratuito: no Brasil a forma também existe com outro
    sentido ("Vossa Majestade", "Você está bem?" = está machucado?, "Pois não?" do atendente,
    "guardou para si", "nenhuma hipótese" do detetive), e o Claude escolhe pelo contexto."""
    _SO_NO_GRATUITO.add(padrao)
    return padrao


# ---- Versão 6: padrões usados nas trocas e no detector (achados nas obras traduzidas em dez/2026) ----
_BEM_VINDO_A_CASA = re.compile(
    r"\b(bem[-\s]vind[oa]s?)\s+a\s+casa\b(?!\s+(?:d[oae]s?|nova|nov[oa]s?|dele|dela|deles|delas)\b)", re.IGNORECASE
)
_TEM_CUIDADO = re.compile(
    r"(^|[.!?…,]\s*|\bpor\s+favor,?\s+)tem\s+(cuidado|calma|paciência|juízo|piedade)\b(?!\s*\?)", re.IGNORECASE
)
_DEITAR_FORA = re.compile(
    r"(?<!\bse\s)(?<!\bme\s)(?<!\bte\s)(?<!\bnos\s)\bdeit(\w*?)((?:-l[oa]s?)?\s+(?:(?:isso|isto|tudo|aquilo)\s+)?)"
    r"fora\b(?!\s+d[eoa])",
    re.IGNORECASE,
)
_COMECAR_POR = re.compile(r"\b(começ\w*|comec\w*)\s+por\s+([^\W\d_]+?)(ar|er|ir|or)\b", re.IGNORECASE)
_VOCE_TE = re.compile(r"\b(você)\s+te\b(?!-)", re.IGNORECASE)
_BOM_A_FAZER = re.compile(
    r"(?<![-\w])(bo[ma]s?|ótim[oa]s?|péssim[oa]s?|excelentes?|melhor(?:es)?|pior(?:es)?)\s+a\s+"
    r"(?=(?:(?:me|te|se|nos|lhe)\s+)?([^\W\d_]+?)(?:(ar|er|ir)\b|([áêí])-l[oa]s?\b))",
    re.IGNORECASE,
)
# Palavra logo antes de "bom a": só troca quando "bom" descreve alguém ("sou muito boa a cantar").
_ANTES_DE_BOM = {
    "sou", "é", "és", "somos", "são", "era", "eras", "éramos", "eram", "foi", "fui", "foste", "ser", "seja", "sejas",
    "fosse", "fosses", "está", "estou", "estás", "estava", "sendo", "ficou", "fica", "ficar", "parece", "pareces",
    "muito", "tão", "bem", "realmente", "mesmo", "bastante", "super",
}
_CONTROLO = re.compile(r"\b(o|do|no|ao|pelo|de|sem|sob|seu|meu|teu|nosso|nossos|total|qualquer)\s+controlo\b",
                       re.IGNORECASE)
_APANHAR = re.compile(r"(?<![-\w])apanh(\w*)", re.IGNORECASE)
# Depois de "apanhar" com objeto ("apanhar um resfriado", "apanhá-los", "te apanhei") é "pegar"; sozinho
# ("vai apanhar!", "apanhou do pai") é "levar uma surra" no Brasil e fica.
_OBJETO_DE_PEGAR = {
    "o", "a", "os", "as", "um", "uma", "uns", "umas", "isso", "isto", "aquilo", "tudo", "ele", "ela", "eles", "elas",
    "você", "vocês", "alguém", "algum", "alguma", "alguns", "algumas", "esse", "essa", "esses", "essas", "este",
    "esta", "estes", "estas", "aquele", "aquela", "aqueles", "aquelas", "meu", "minha", "meus", "minhas", "seu", "sua",
    "seus", "suas", "nosso", "nossa", "todos", "todas", "nenhum", "nenhuma", "outro", "outra", "ar",
}
_PRONOME_DE_PEGAR = {"me", "te", "o", "os", "as", "nos", "lhe", "lhes", "vos"}
_TE_SENTIR_BEM = re.compile(
    r"\bte\s+(sentir|sentindo|sente|sentiu|sentia|sentirá|sentiria)\s+(?=(?:bem|melhor|mal|pior|ainda\s+(?:melhor|pior)|"
    r"muito\s+(?:bem|mal|melhor)|tão\s+(?:bem|mal)|culpad|sozinh|confortável|à\s+vontade|em\s+casa|nojent|enojad|"
    r"envergonhad|estranh|sortud|feliz|triste|cansad|segur|livre|orgulhos|aliviad|humilhad)\w*)"
    r"(?!bem\s+(?:perto|fundo|dentro|aqui|de\s+perto))",
    re.IGNORECASE,
)
_O_TIPO_ALI = re.compile(
    r"\b(o|um)\s+tipo\s+(?=(?:no|na|nos|nas|ali|aqui|lá|ao\s+lado|ao\s+meu\s+lado|sentado|do\s+lado)\b)", re.IGNORECASE
)
_UM_TIPO_ESTRANHO = re.compile(
    r"\b(um|uns|outro|outros|daquele|daqueles|desse|desses|aquele|aqueles|esse|esses|deste|destes)\s+tipo(s?)\s+"
    r"((?:muito|tão|bem|meio|super)\s+)?(?=(?:estranh|esquisit|simpátic|decente|perigos|assustador|bonit|legal|"
    r"interessante|engraçad|chat|espert|ric|velh|jovem|jovens|alt|baix|gord|magr|sombri|bacana)\w*\b(?!\s+de\b))",
    re.IGNORECASE,
)
_ESQUECI_DESSE_TIPO = re.compile(r"\b(esquec\w*|lembr\w*)\s+(deste|desse|daquele)\s+tipo\b(?!\s+de\b)", re.IGNORECASE)
_TENHO_FOME = re.compile(
    r"\b(tenho|temos|tinha|tínhamos|tinhas|tens)\s+((?:muita|tanta|um\s+pouco\s+de)\s+)?(fome|sede|frio|calor|sono)\b"
    r"(?!\s+(?:de|leve|pesado|profundo)\b)",
    re.IGNORECASE,
)
_ESTAR_COM = {"tenho": "estou", "temos": "estamos", "tinha": "estava", "tínhamos": "estávamos", "tinhas": "estava",
              "tens": "está"}
_ME_DESTE = re.compile(r"\b(me|nos|lhe|lhes|você)\s+deste\b", re.IGNORECASE)
_RAIOS_PARTAM = re.compile(r"\b(?:que\s+)?(?:os\s+)?raios\s+(?:(?:o|a|os|as|te|me|nos|vos)\s+)?partam\b", re.IGNORECASE)
_ISSO_E_MAU = re.compile(
    r"\b(isso|isto|aquilo|tudo|não)\s+((?:é|foi|está|era|seria|será|parece|pareceu|ficou|deve\s+ser|vai\s+ser|"
    r"pode\s+ser)\s+)((?:muito|tão|absolutamente|bem|assim\s+tão|realmente|mesmo|nada)\s+)?mau\b"
    r"(?=\s*(?:[.!?,…~]|$|para\b|em\b|assim\b))",
    re.IGNORECASE,
)
_IR_TER_COM = re.compile(
    r"\b(ir|vou|vai|vamos|vão|foi|fui|fomos|foram|ia|iam|vá|vem|venha|venham|vir|veio|vim|viesse)\s+ter\s+"
    r"(?:com\s+|(comigo|conosco|connosco)\b)",
    re.IGNORECASE,
)
_TE_IMPERATIVO_BR = re.compile(
    r"(^|[.!?…]\s+|,\s*|\bpor\s+favor,?\s+)te\s+(acalme|controle|apresse|levante|cale|comporte|prepare|afaste|cuide|"
    r"segure|deite|aproxime|ajoelhe|mexa|esconda|renda|vista|despeça|decida|lembre|esqueça|preocupe|certifique)\b",
    re.IGNORECASE,
)
_PERCEPCAO = (r"(?:ver|vejo|vê|vi|viu|via|vimos|viram|vendo|visto|olhar|ouvir|ouço|ouvi|ouviu|ouvia|sentir|sinto|senti|"
              r"sentiu|imaginar|imagino|imaginei|encontrar|encontrei|encontrou)")
_VER_A_FAZER = re.compile(
    r"((?:(?<![-\w])(?:me|te|o|a|os|as|nos|lhe|lhes)\s+" + _PERCEPCAO + r"|\b" + _PERCEPCAO
    + r"(?:-(?:me|te|o|a|os|as|nos|lhe))?\s+(?:você|vocês|ele|ela|eles|elas|alguém|todos)|\b" + _PERCEPCAO
    + r"-(?:me|te|o|a|os|as|nos|lhe)"
    # "foi apanhado a guardar escutas" (já virou "foi pego a guardar") → "foi pego guardando"
    + r"|\b(?:foi|fui|foram|fomos|ser|sido|sermos|serem|for|fosse|é|era)\s+(?:pego|pega|pegos|pegas|vist[oa]s?|"
    r"encontrad[oa]s?|flagrad[oa]s?))\s+)a\s+((?:me|te|se|nos|lhe)\s+)?([^\W\d_]+?)(ar|er|ir)\b",
    re.IGNORECASE,
)
# "a partir de", "a seguir", "a julgar por", "a saber" são expressões, não "a + verbo"
_NAO_VIRA_GERUNDIO = {"partir", "seguir", "julgar", "saber"}


def _vendo_fazer(m: re.Match) -> bool:
    """"te ver a sofrer" → "te ver sofrendo" vale? (verbo de verdade e não "a partir de")"""
    return (m.group(3) + m.group(4)).lower() not in _NAO_VIRA_GERUNDIO and _e_verbo(m.group(3), m.group(4))


def _nova_raiz(fim: str, raiz: str) -> str:
    """Troca a raiz do verbo mantendo a terminação: "deit|ei" → "jogu|ei", "apanh|ou" → "peg|ou"."""
    return raiz + ("u" if fim[:1].lower() in ("e", "é") else "") + fim


def _bom_em(m: re.Match) -> str:
    """"Sou muito boa a fazer" → "boa em fazer", só quando "bom" descreve alguém e depois vem um verbo."""
    antes = re.findall(r"[^\W\d_]+", m.string[: m.start()])
    raiz, fim = m.group(2), m.group(3) or {"á": "ar", "ê": "er", "í": "ir"}[m.group(4).lower()]
    if not antes or antes[-1].lower() not in _ANTES_DE_BOM or not _e_verbo(raiz, fim):
        return m.group(0)
    return f"{m.group(1)} em "


def _controle(m: re.Match) -> str:
    """"perdem o controlo" → "o controle"; "eu o controlo", "não o controlo" (verbo) ficam."""
    if m.group(1).lower() == "o" and re.search(r"(?<![-\w])(?:eu|não|já|só|nunca|sempre|também|ainda|que|se|quem|e|mal|bem)"
                                               r"\s+$", m.string[: m.start()], re.IGNORECASE):
        return m.group(0)
    return f"{m.group(1)} controle"


def _pegar(m: re.Match) -> str:
    """"apanhar" com objeto (= pegar) → "pegar"; "apanhado" (= pego) → "pego"."""
    fim = m.group(1)
    antes = m.string[: m.start()]
    depois = m.string[m.end() :]
    anterior = re.search(r"([^\W\d_]+)\s+$", antes)
    proxima = re.match(r"\s+([^\W\d_]+)", depois)
    participio = fim.lower() in {"ado", "ada", "ados", "adas"}
    if not (participio or depois.startswith("-") or (anterior and anterior.group(1).lower() in _PRONOME_DE_PEGAR)
            or (proxima and proxima.group(1).lower() in _OBJETO_DE_PEGAR)):
        return m.group(0)
    if participio:
        return "peg" + {"ado": "o", "ada": "a", "ados": "os", "adas": "as"}[fim.lower()]
    return _nova_raiz(fim, "peg")


# Frases prontas de Portugal → do Brasil.
_EXPRESSOES_BR = [
    (re.compile(r"\bpára\b", re.IGNORECASE), "pare"),
    (re.compile(r"\bsê\b", re.IGNORECASE), "seja"),
    (re.compile(r"\bgostava\s+que\b", re.IGNORECASE), "gostaria que"),
    (re.compile(r"\bme\s+vou\s+embora\b", re.IGNORECASE), "vou embora"),
    (re.compile(r"\bpeço\s+desculpa\b(?!s)", re.IGNORECASE), "peço desculpas"),
    (re.compile(r"\bpara\s+além\s+disso\b", re.IGNORECASE), "além disso"),
    (_so_gratuito(re.compile(r"\bvossa\b", re.IGNORECASE)), "sua"),
    (_so_gratuito(re.compile(r"\bvosso\b", re.IGNORECASE)), "seu"),
    (_so_gratuito(re.compile(r"\bvossas\b", re.IGNORECASE)), "suas"),
    (_so_gratuito(re.compile(r"\bvossos\b", re.IGNORECASE)), "seus"),
    # "sumo" (Portugal) = "suco"; "Sumo Sacerdote", "sumo pontífice", "de suma importância" ficam
    (re.compile(r"\bsumo(s?)\b(?!\s+(?:sacerdot\w*|pontíf\w*|grau|cuidado|import\w*))", re.IGNORECASE), r"suco\1"),
    (re.compile(r"\bnuma\s+altura\s+como\s+esta\b", re.IGNORECASE), "num momento como este"),
    # "nesta altura do campeonato" (expressão do Brasil) e "nesta altura do peito" ficam
    (re.compile(r"\bnesta\s+altura\b(?!\s+(?:d[oae]s?|em)\b)", re.IGNORECASE), "neste momento"),
    (re.compile(r"\bnão\s+admira\s+que\b", re.IGNORECASE), "não é de admirar que"),
    (_so_gratuito(re.compile(r",\s*está\s+bem\s*\?", re.IGNORECASE)), ", certo?"),
    (_so_gratuito(re.compile(r"^\s*está\s+bem\s*([.!]*)\s*$", re.IGNORECASE)), r"Tudo bem\1"),
    # "Está bem?" / "Está bem, Luce?" / "Bem, está bem." no começo de uma parte da frase → "Tudo bem".
    (_so_gratuito(re.compile(r"(^|[.!?…,]\s*)está\s+bem\b", re.IGNORECASE)), r"\1tudo bem"),
    (re.compile(r"\b(?:l-)?lamento\s+(?:imenso|imensamente)\b", re.IGNORECASE), "sinto muito"),
    (re.compile(r"\b(gosto|gostei|gosta|gostava|agradeço|adoro|adorei|sofri|ri|rimos|chorei|ajudou|mudou)\s+"
                r"(?:imenso|imensamente)\b", re.IGNORECASE), r"\1 muito"),
    (re.compile(r",\s*pois\s+não\b(?=\s*[,?])", re.IGNORECASE), ", né"),
    (_so_gratuito(re.compile(r"^\s*pois\s+não\s*\?", re.IGNORECASE)), "Não é?"),
    (re.compile(r"\bpois\s+claro\b", re.IGNORECASE), "claro"),
    (re.compile(r"\b(é|são|era|eram|tão|mais|muito|bem|está|estava|parece|parecia|ser|fica|ficou|acho)\s+"
                r"gir(o|a)(s?)\b", re.IGNORECASE), r"\1 fof\2\3"),
    (_so_gratuito(re.compile(r"\b(para|por)\s+si\b(?!\s+(?:mesm|própri|só\b))", re.IGNORECASE)), r"\1 você"),
    (re.compile(r"\bo\s+que\s+(?:é\s+que\s+)?se\s+passa\b", re.IGNORECASE), "o que está acontecendo"),
    (re.compile(r"\bque\s+raio\b", re.IGNORECASE), "que diabos"),
    (re.compile(r"\bsítio\s+web\b", re.IGNORECASE), "site"),
    (re.compile(r"^(vês|vê)(?=\s*[,?!])", re.IGNORECASE), "viu"),
    # "Acabámos" → "Acabamos" (o acento do pretérito com "nós" é de Portugal)
    (re.compile(r"\b(\w+)ámos\b", re.IGNORECASE), r"\1amos"),
    (re.compile(r"\baté\s+ao\b", re.IGNORECASE), "até o"),
    (re.compile(r"\baté\s+à\b", re.IGNORECASE), "até a"),
    (re.compile(r"\bpequeno\s+almoço\b", re.IGNORECASE), "café da manhã"),
    # "É suposto eu ficar aqui?" → "É para eu ficar aqui?" (só com algo depois: "para quem era
    # suposto." viraria "era para."; esse fica para o detector mandar traduzir de novo)
    (re.compile(r"\b(é|era|seria|não\s+é|não\s+era)\s+suposto\b(?=\s+\w)", re.IGNORECASE), r"\1 para"),
    # "te escolher a você" (de "escolher-te a ti") → "escolher você"
    (re.compile(r"\bte\s+(\w+)\s+a\s+você\b", re.IGNORECASE), r"\1 você"),
    # "Te sentes bem?" / "Te sente bem" (de "Sentes-te") → "Se sente bem"
    (re.compile(r"(^|[.!?…]\s+)te\s+(sente|lembra|preocupa|importa|esquece)s?\b", re.IGNORECASE), r"\1se \2"),
    # "ele se tinha amolecido" → "ele tinha se amolecido" (só depois de quem faz a ação: "se" sozinho
    # pode ser o "se" de condição)
    (re.compile(r"\b(eu|ele|ela|eles|elas|você|vocês|já|nunca|ainda)\s+se\s+(tinha|tinham|tenho|tem|havia)\s+"
                r"(\w+(?:ado|ido|ito|osto|eito|to))\b", re.IGNORECASE), r"\1 \2 se \3"),
    # ---- Versão 5 das regras (achados lendo todas as traduções reais) ----
    # "Passa-se alguma coisa?" (virou "Se passa alguma coisa?") → "Está acontecendo alguma coisa?"
    (re.compile(r"(^|[.!?…,]\s*)se\s+passa\s+(alguma\s+coisa|algo)\b", re.IGNORECASE), r"\1está acontecendo \2"),
    # "É demasiado mole" → "É mole demais"; "demasiado para mim" → "demais para mim"
    (re.compile(r"\bdemasiad[oa]s?\s+(?!(?:para|de|do|da|dos|das|em|no|na|que|e|ou|a|o|os|as|com|por|pelo|pela|"
                r"se|me|te|lhe|um|uma)\b)([^\W\d_]+)", re.IGNORECASE), r"\1 demais"),
    (re.compile(r"\bdemasiad[oa]s?\b", re.IGNORECASE), "demais"),
    (re.compile(r"\ba\s+este\s+ritmo\b", re.IGNORECASE), "neste ritmo"),
    (re.compile(r"\ba\s+esse\s+ritmo\b", re.IGNORECASE), "nesse ritmo"),
    # "altura" no sentido de tempo: "na altura," / "houve uma altura em que" / "nessa altura" → "época"
    # ("nessa altura do campeonato" e "na altura do peito" ficam)
    (re.compile(r"\b(na|nessa|naquela|numa|uma|dessa|daquela)\s+altura(?=\s+em\s+que\b)", re.IGNORECASE), r"\1 época"),
    (re.compile(r"(^|[.!?…]\s+)na\s+altura(?=\s*,)", re.IGNORECASE), r"\1na época"),
    (re.compile(r"\b(nessa|naquela)\s+altura\b(?!\s+(?:d[oae]s?|em)\b)", re.IGNORECASE), r"\1 época"),
    # "hipótese" no sentido de chance ("não teremos hipótese", "perdeu a hipótese de") → "chance"
    (_so_gratuito(re.compile(r"\b(não\s+(?:tem|têm|temos|teremos|terá|teria|tinha|tinham|tive|teve|tiver|ter|terão|"
                r"há|haverá|houve)\s+(?:nenhuma\s+)?|(?:perdeu|perdi|perder|perdemos|perde|perderam|dar|dá|dou|deu|dei|"
                r"daria|dê|deram|demos)\s+(?:a|uma|outra|nenhuma)\s+|\bsem\s+|\bnenhuma\s+)hipótese\b", re.IGNORECASE)),
     r"\1chance"),
    # "Como correu a noite?" → "Como foi a noite?" (não "Como correu tão rápido")
    (re.compile(r"\bcomo\s+(correu|correram)\b(?=\s*[?!.…]|\s+(?:a|o|as|os|tudo|isso|ontem|hoje)\b)", re.IGNORECASE),
     lambda m: "como foi" if m.group(1).lower() == "correu" else "como foram"),
    # "Me apetece te incomodar" → "Quero te incomodar"
    (re.compile(r"\bme\s+apetece\b", re.IGNORECASE), "quero"),
    (re.compile(r"\bme\s+apetecia\b", re.IGNORECASE), "queria"),
    (re.compile(r"\bte\s+apetece\b", re.IGNORECASE), "você quer"),
    # "consigo" = "com você" ("falar consigo", "se casou consigo", "contando consigo"); "consigo mesmo" fica
    (re.compile(r"\b(falar|falo|fala|falou|falei|falamos|falando|falaria|falasse|falam|falaram|fale|conversar|"
                r"converso|conversa|conversou|conversei|conversando|casar|casou|casei|casamos|casaria|casasse|"
                r"casaram|casando|casado|casada|contar|conto|conta|contamos|contando|contava|contei|contou|dançar|"
                r"danço|dança|dançou|dancei|dançando|vou|vai|vamos|ir|irei|fico|ficar|fica|estou|estar|está|"
                r"preocupad[oa]s?|zangad[oa]s?|irritad[oa]s?)\s+consigo\b(?!\s+(?:mesm|própri))(?!\s+\w+[aei]r\b)",
                re.IGNORECASE), r"\1 com você"),
    # "Estive à sua espera" → "Estive esperando por você"; "estou à espera dele" → "estou esperando ele"
    (re.compile(r"\b(est(?:ou|á|ás|amos|ão|ava|avas|ávamos|avam|ive|eve|ivemos|iveram|ar|arei|ará|eja|ivesse|ado)|"
                r"fic(?:o|a|amos|am|ou|ar|arei|ava|aram)|fiquei)\s+à\s+(sua|tua|minha|nossa|vossa)\s+espera\b",
                re.IGNORECASE),
     lambda m: f"{m.group(1)} esperando por "
               + {"sua": "você", "tua": "você", "minha": "mim", "nossa": "nós", "vossa": "vocês"}[m.group(2).lower()]),
    (re.compile(r"\b(est(?:ou|á|ás|amos|ão|ava|avas|ávamos|avam|ive|eve|ivemos|iveram|ar|arei|ará|eja|ivesse|ado)|"
                r"fic(?:o|a|amos|am|ou|ar|arei|ava|aram)|fiquei)\s+à\s+espera(?:\s+de\b|\s+d(?=(?:ele|ela|eles|elas|o|a|"
                r"os|as|isso|isto|aquilo|aquele|aquela|este|esta|esse|essa)\b))?", re.IGNORECASE),
     lambda m: f"{m.group(1)} esperando" + ("" if m.group(0).lower().endswith(("espera", "de")) else " ")),
    # "Não é assim tão assustador" → "Não é tão assustador assim"
    (re.compile(r"\bassim\s+tão\s+([^\W\d_]+)\b(?!\s+(?:quanto|como|que)\b)", re.IGNORECASE), r"tão \1 assim"),
    # "vocês os dois" → "vocês dois"
    (re.compile(r"\b(vocês|nós)\s+(?:os|as)\s+(dois|duas|três)\b", re.IGNORECASE), r"\1 \2"),
    # "Não há lá nada" → "Não há nada lá"
    (re.compile(r"\bnão\s+(há|tem|está)\s+lá\s+(nada|ninguém)\b", re.IGNORECASE), r"não \1 \2 lá"),
    # "Vai-te embora" (virou "Te vai embora") → "Vá embora"
    (re.compile(r"(^|[.!?…,]\s*)te\s+vai\s+embora\b", re.IGNORECASE), r"\1vá embora"),
    # "Vá lá, bebe!" / "Oh, vá lá~" (= "vamos") → "Vamos"; "Vá lá!" sozinho pode ser "vá até lá" e fica
    (re.compile(r"(^|[.!?…,]\s*)vá\s+lá\b(?=\s*[,~])", re.IGNORECASE), r"\1vamos"),
    # "Vem te sentar" (imperativo com "tu") → "Venha se sentar"
    (re.compile(r"(^|[.!?…]\s+|,\s*|\bpor\s+favor,?\s+)vem\s+te\s+(sentar|deitar|juntar|aquecer|lavar|vestir|"
                r"despedir|esconder)\b", re.IGNORECASE), r"\1venha se \2"),
    # "Se te sente bem" → "Se você se sente bem"
    (re.compile(r"\bse\s+te\s+sente\b", re.IGNORECASE), "se você se sente"),
    # "Está mesmo te dando bem com ela?" → "se dando bem" (reflexivo com "tu")
    (re.compile(r"\bte\s+(dando|dar|dá|dava|deu)\s+bem\b", re.IGNORECASE), r"se \1 bem"),
    # "Não tem que te desculpar" → "Não tem que se desculpar"
    (re.compile(r"\b(não\s+(?:tem|tens|precisa|precisas)\s+(?:que\s+|de\s+)?)te\s+(?=(?:afastar|desculpar|refrear|"
                r"conter|controlar|envergonhar|retrair)\b)", re.IGNORECASE), r"\1se "),
    # "Percebido." (= entendido) → "Entendido."
    (re.compile(r"^\s*percebid([oa])\b(?=\s*[.!]*\s*$)", re.IGNORECASE), r"entendid\1"),
    # "Carregámo-la" → "Carregamo-la" (o acento é de Portugal)
    (re.compile(r"\b(\w+)ámo-(l[oa]s?)\b", re.IGNORECASE), r"\1amo-\2"),
    # "Acabei por adormecer" → "Acabei adormecendo"
    (re.compile(r"\b(acab(?:ei|ou|aram|amos|ar|a|o|am|ará|aria|ava|asse))\s+por\s+(\w+?)(ar|er|ir|or)\b", re.IGNORECASE),
     lambda m: f"{m.group(1)} {m.group(2)}" + (_GERUNDIO[m.group(3).lower()].upper() if m.group(3).isupper()
                                               else _GERUNDIO[m.group(3).lower()])),
    # "Um resfriado ou assim?" → "ou algo assim"
    (re.compile(r"\bou\s+assim\b(?=\s*(?:[?!.…]|$))", re.IGNORECASE), "ou algo assim"),
    # "Olha, vê?" → "Olha, viu?"
    (re.compile(r"(,\s*)(?:vês|vê)(?=\s*[?!])", re.IGNORECASE), r"\1viu"),
    # "um tipo mais velho como eu" ("tipo" = "cara") → "um cara mais velho"
    (re.compile(r"\b(um|o|esse|este|aquele|outro)\s+tipo\s+(?=(?:mais\s+(?:velho|novo|jovem)|como\s+(?:eu|ele|você|"
                r"esse|aquele))\b)", re.IGNORECASE), r"\1 cara "),
    # "até chegarmos a casa" → "até chegarmos em casa"
    (re.compile(r"\b(cheg\w+)\s+a\s+casa\b(?!\s+d)", re.IGNORECASE), r"\1 em casa"),
    # "Por quê deixar…" → "Por que deixar…" ("por quê" só no fim da frase)
    (re.compile(r"\bpor\s+quê(?=\s+[^\W\d_])", re.IGNORECASE), "por que"),
    # ---- Versão 6 (obras traduzidas pelo gratuito em dez/2026) ----
    # "Bem-vindo a casa" (= welcome home) → "Bem-vindo de volta" ("bem-vindo à casa nova" fica)
    (_BEM_VINDO_A_CASA, r"\1 de volta"),
    # "Tem cuidado." / "TEM CALMA COMIGO" (imperativo com "tu") → "Tome cuidado" / "Tenha calma"
    (_TEM_CUIDADO, lambda m: m.group(1) + ("tome " if m.group(2).lower() == "cuidado" else "tenha ") + m.group(2)),
    # "deitou fora" → "jogou fora", "deitei fora" → "joguei fora" ("se deitou lá fora" fica)
    (_DEITAR_FORA, lambda m: _nova_raiz(m.group(1), "jog") + m.group(2) + "fora"),
    # "Se mudou para aqui" → "para cá"; "de lá para aqui" → "de lá para cá"
    (re.compile(r"\b(para|pra)\s+aqui\b", re.IGNORECASE), r"\1 cá"),
    # "pessoas suspeitas à espreita ao redor do bairro" → "rondando o bairro"
    (re.compile(r"\bà\s+espreita\s+(?:ao\s+redor|em\s+volta|à\s+volta)\s+d([oa]s?)\b", re.IGNORECASE), r"rondando \1"),
    (re.compile(r"\bà\s+espreita(?=\s+por\s+(?:aí|aqui|ali|perto)\b)", re.IGNORECASE), "rondando"),
    # "Devia começar por ter fotos" → "começar tendo fotos" (como "acabar por")
    (_COMECAR_POR, lambda m: f"{m.group(1)} {_gerundio(m.group(2), m.group(3))}" if _e_verbo(m.group(2), m.group(3))
     else m.group(0)),
    # "Mas você te mudou" → "você se mudou" ("te" logo depois de "você" é reflexivo)
    (_VOCE_TE, r"\1 se"),
    # "Sou muito boa a fazer chá" → "boa em fazer" ("o melhor a fazer", "nada melhor a fazer" ficam)
    (_BOM_A_FAZER, lambda m: _bom_em(m)),
    # "se houver alguma hipótese" (= chance)
    (_so_gratuito(re.compile(r"\b(houver|houvesse|haja|há)\s+alguma\s+hipótese\b", re.IGNORECASE)), r"\1 alguma chance"),
    # "perdem o controlo", "postos de controlo", "sob controlo" → "controle" ("eu o controlo" é verbo e fica)
    (_CONTROLO, lambda m: _controle(m)),
    # "apanhar um pouco de ar fresco" → "tomar um pouco de ar fresco"
    (re.compile(r"(?<![-\w])apanh(\w*)(?=\s+(?:um\s+(?:pouco\s+de\s+)?)?ar\b)", re.IGNORECASE), lambda m: "tom" + m.group(1)),
    # "Te apanhei", "foi apanhado", "apanhar um resfriado" (= pegar); "apanhou do pai", "vai apanhar!" ficam
    (_APANHAR, lambda m: _pegar(m)),
    # "vai te sentir melhor" → "vai se sentir melhor"; "quero te sentir bem perto" fica
    (_TE_SENTIR_BEM, r"se \1 "),
    # "tipo" = "cara": "o tipo no banco ao meu lado", "um tipo estranho", "daqueles tipos espertos", "me esqueci
    # deste tipo" ("esse tipo de", "um tipo novo", "meu tipo" ficam)
    (_O_TIPO_ALI, r"\1 cara "),
    (_UM_TIPO_ESTRANHO, r"\1 cara\2 \3"),
    (_ESQUECI_DESSE_TIPO, r"\1 \2 cara"),
    # "Não tenho fome" → "Não estou com fome" ("tenho medo" é do Brasil; "fome de vitória" fica)
    (_TENHO_FOME, lambda m: _ESTAR_COM[m.group(1).lower()] + " com " + (m.group(2) or "") + m.group(3)),
    (re.compile(r"\b(você\s+)?tem\s+((?:muita|tanta)\s+)?(fome|sede|sono)\b(?=\s*\?)", re.IGNORECASE),
     lambda m: (m.group(1) or "") + "está com " + (m.group(2) or "") + m.group(3)),
    # "JÁ NÃO!" sozinho (= não mais) → "NÃO MAIS!"
    (re.compile(r"^\s*já\s+não(?=\s*[.!…]*\s*$)", re.IGNORECASE), "não mais"),
    # "E até me deste o seu lenço" (= você me deu) → "me deu" ("deste lado" fica)
    (_ME_DESTE, r"\1 deu"),
    # "Raios partam!" → "Droga!"
    (_RAIOS_PARTAM, "droga"),
    # "mau" no sentido de "ruim": "Isso é mau...", "nada mau", "não é tão mau", "é mau para o coração"
    # ("ele é mau", "mau humor", "mau pressentimento" ficam)
    (re.compile(r"\bnada\s+mau\b", re.IGNORECASE), "nada mal"),
    (_ISSO_E_MAU, r"\1 \2\3ruim"),
    (re.compile(r"(^|[.!?…,]\s*)(é|foi|seria|era)\s+((?:muito|tão)\s+)?mau\s+(?=(?:para|em)\b)", re.IGNORECASE),
     r"\1\2 \3ruim "),
    # "Fui obrigada a ir ter com você" (= ir até você); "pode vir ter comigo" → "vir até mim"
    (_IR_TER_COM, lambda m: f"{m.group(1)} até " + ({"comigo": "mim"}.get(m.group(2).lower(), "nós") if m.group(2) else "")),
    # "Por favor, te mexa." (imperativo do Brasil com o "te" de "tu") → "se mexa"
    (_TE_IMPERATIVO_BR, r"\1se \2"),
    # "Gostava de poder desaparecer" (= gostaria) → "Gostaria de poder"
    (re.compile(r"\bgostava\s+de\s+poder\b", re.IGNORECASE), "gostaria de poder"),
    # "te ver a sofrer", "vi-o a correr", "ouvi ela a dizer" → "te ver sofrendo", "vi-o correndo"…
    (_VER_A_FAZER, lambda m: m.group(1) + (m.group(2) or "") + _gerundio(m.group(3), m.group(4))
     if _vendo_fazer(m) else m.group(0)),
]
# "porquê" (Portugal) → "por quê" no fim, "por que" antes de outra palavra; "o porquê" (o motivo) fica.
_PORQUE_ACENTO = re.compile(r"(?<!\bo\s)(?<!\bos\s)(?<!\bum\s)(?<!\bdo\s)(?<!\bseu\s)\bporquê\b", re.IGNORECASE)
# Pergunta com "porque" → "por que" ("Porque não ficam?" → "Por que não ficam?", "Então, porque não…?").
# "Porque eu te amo, entendeu?" é resposta com uma perguntinha no fim: fica. Reticências antes do "?"
# também contam ("Porque está acenando...?").
_PORQUE_PERGUNTA = re.compile(
    r"(^|[.!?…]\s+)(porque)\b(?=[^.!?…]*(?:\.{2,}|…)?\s*\?)(?![^.!?…]*,\s*(?:entendeu|entende|sabe|sabia|né|certo|"
    r"viu|ok|tá|lembra|percebe|beleza)\s*\?)",
    re.IGNORECASE,
)
_PORQUE_NAO = re.compile(r"(,\s*)(porque)(?=\s+não\b[^.!?…]*(?:\.{2,}|…)?\s*\?)", re.IGNORECASE)
# "O meu adorável Arnolfo" → "Meu adorável Arnolfo" (no começo da frase, o Brasil tira o artigo).
# Sem um nome depois, o artigo é obrigatório: "A minha é maior", "O meu ficou lá" ficam.
_ARTIGO_POSSESSIVO = re.compile(
    r"(^|[.!?…,]\s+)(?:o|a|os|as)\s+(meus?|minhas?|nossos?|nossas?)\b(?!\s*(?:[.!?,;:…~]|$))"
    r"(?!\s+(?:é|são|está|estão|era|eram|foi|foram|ficou|ficaram|fica|ficam|vai|vão|tem|têm|tinha|estava|será|"
    r"seria|parece|não|também|já|ainda|e|ou|que|sim)\b)",
    re.IGNORECASE,
)
# Pronome antes do auxiliar ("te está incomodando", "te tinha aborrecido") → depois dele, como no
# Brasil ("está te incomodando", "tinha te aborrecido").
_PRONOME_ANTES_DO_AUXILIAR = re.compile(
    r"(?<![-\w])(me|te|lhe)\s+(estou|está|estamos|estão|estava|estavam|estive|esteve|tinha|tinham|tenho|tem|"
    r"temos|têm|havia|ter|terem)\s+(\w+(?:ndo|ado|ido|ito|osto|eito|to))\b",
    re.IGNORECASE,
)
# "Deve se ter cansado" → "Deve ter se cansado" ("se" + "ter" no infinitivo nunca é o "se" de condição).
_SE_ANTES_DO_TER = re.compile(r"(?<![-\w])(se)\s+(ter|terem)\s+(\w+(?:ado|ido|ito|osto|eito|to))\b", re.IGNORECASE)
_MODAL_SE_TER = re.compile(r"\b(deve|devem|devia|deveria|pode|podem|podia|poderia|parece|parecia)-(se|me|te)\s+"
                           r"(ter)\s+(\w+(?:ado|ido|ito|osto|eito|to))\b", re.IGNORECASE)
# "Não me vai beijar", "não me pode perdoar", "que me quer perguntar" → "não vai me beijar"… (no Brasil
# o pronome fica junto do verbo principal). Sem "se": "se vai chover" é o "se" de condição.
_PRONOME_ANTES_DO_VERBO = re.compile(
    r"(?<![-\w])(me|te|lhe|nos)\s+(vai|vou|vamos|vão|ia|iam|pode|posso|podem|podemos|podia|podiam|poderia|"
    r"quer|quero|querem|queria|deve|devo|devem|devia|"
    # versão 6: "NÃO ME CONSIGO MEXER" → "NÃO CONSIGO ME MEXER"; "não te preciso dizer"
    r"consigo|consegue|conseguimos|conseguem|conseguia|conseguiam|consegui|conseguiu|preciso|precisa|precisamos|"
    r"precisam|precisava|tento|tenta|tentei|tentou|tentava|costumo|costuma|costumava)\s+(\w+(?:ar|er|ir|or))\b",
    re.IGNORECASE,
)
# "7 já não se vai mexer" → "já não vai se mexer": depois de "não/nunca/já…" o "se" não é o de condição.
# Só com "ir": "não se pode fumar" (= ninguém pode) viraria "não pode se fumar".
_SE_ANTES_DO_IR = re.compile(r"\b(não|nunca|já|também|ainda)\s+(se)\s+(vai|vou|vamos|vão|ia|iam)\s+(\w+(?:ar|er|ir|or))\b",
                             re.IGNORECASE)


def _pronome_depois(pronome: str, auxiliar: str, verbo: str) -> str:
    """"me tenho perguntado" → "tenho me perguntado"; a maiúscula do começo da frase passa para o
    auxiliar ("Me tenho perguntado" → "Tenho me perguntado", não "tenho Me perguntado")."""
    if pronome[:1].isupper() and not pronome.isupper():
        auxiliar, pronome = auxiliar[:1].upper() + auxiliar[1:], pronome.lower()
    return f"{auxiliar} {pronome} {verbo}"
# "Lhe disse…" no começo da frase → "Eu lhe disse…"; "lhe diz" (ordem com "tu") → "diga a ele/ela".
_LHE_NO_COMECO = re.compile(
    r"(^|[.!?…]\s+)(lhe)\s+(disse|pedi|falei|contei|dei|mostrei|perguntei|prometi|expliquei|avisei)\b",
    re.IGNORECASE,
)
_LHE_IMPERATIVO = re.compile(
    r"(^|[.!?…,]\s*|\bentão\s+|\bsó\s+|\bpor\s+favor,?\s+)(lhe)\s+(diz|dá|conta|mostra|pede|pergunta|explica|fala)\b",
    re.IGNORECASE,
)
_IMPERATIVO_BR = {"diz": "diga", "dá": "dê", "conta": "conte", "mostra": "mostre", "pede": "peça",
                  "pergunta": "pergunte", "explica": "explique", "fala": "fale"}
# Gagueira no imperativo: "T-te acalma" → "S-se acalme".
_GAGUEIRA_TE = re.compile(r"(^|[.!?…]\s+)(t)-(te)\s+(\w+)\b", re.IGNORECASE)
# Pretérito com "tu" ("passaste", "te tornaste") → com "você" ("passou", "se tornou").
_PRETERITO_TU = re.compile(r"\b(?:(te)\s+)?(\w{3,}?)(aste|este|iste)\b", re.IGNORECASE)
_PRETERITO_VOCE = {"aste": "ou", "este": "eu", "iste": "iu"}
# Subjuntivo com "tu" depois de "não"/"que" ("não penses", "quero que acredites") → "pense", "acredite".
_SUBJUNTIVO_TU = re.compile(r"\b(não|que|nunca\s+mais|nunca|jamais)\s+(?:(me|te|se|nos|lhe)\s+)?(\w{3,}[ae])s\b",
                            re.IGNORECASE)
# "Não toques naquele quadro!", "não danças uma dança comigo?": "toques" e "danças" também são nomes
# comuns, então o dicionário sozinho não decide; mas um nome no plural logo depois do "não" e antes
# de um artigo/preposição não existe.
_NAO_TU_ANTES_DO_ARTIGO = re.compile(
    r"\b(não|nunca)\s+(?:(me|te|se|nos|lhe)\s+)?(\w{3,}[ae])s\b(?=\s+(?:o|a|os|as|um|uma|no|na|nos|nas|naquel\w*|"
    r"nisso|nisto|nele|nela|comigo|com|em|isso|isto|aquilo|mais|nada|ninguém|aqui|ali|lá)\b|\s*!)",
    re.IGNORECASE,
)
# Presente com "tu" depois de pronome, "se" ou "quando" ("se apanhas", "me deixas", "te preocupas"):
# ali não cabe um nome no plural, e o dicionário confere que a forma é rara e a nova bem mais comum.
_PRESENTE_TU = re.compile(r"(?<![-\w])(tu|se|quando|me|te|lhe)\s+(\w{3,}[aei])s\b", re.IGNORECASE)
# "saíste", "caíste" → "saiu", "caiu" (nenhuma palavra do Brasil termina em "-íste").
_PRETERITO_ISTE = re.compile(r"\b(\w+)(íste)\b", re.IGNORECASE)
# "Leste o jornal?" (= "você leu") → "Leu o jornal?"; "leste" também é o ponto cardeal ("a leste",
# "do leste", "lado leste"), então só troca antes de um objeto e nunca depois dessas palavras.
_LESTE = re.compile(r"\bleste\b(?=\s+(?:o|a|os|as|isso|isto|esse|essa|este|esta|aquel\w+|meu|minha|seu|sua|tudo|"
                    r"algum\w*|alguma|sobre|no|na)\b|\s*\?)", re.IGNORECASE)
_LESTE_E_LUGAR = re.compile(r"\b(?:o|a|ao|à|do|da|no|na|de|para|e|sul|norte|lado|zona|ponto|vento|oeste|costa|"
                            r"região|parte|ala|mais)\s*$", re.IGNORECASE)
# Infinitivo com "tu" ("apesar de me quereres", "sem saberes", "para o fazeres") → "querer", "saber", "fazer".
# O "o/a" no meio é pronome (artigo no singular antes de nome no plural não existe); "os/as" fica de fora
# ("para os jantares"). Depois de "a" só com pronome: "te ver a me lamberes" → "a me lamber" ("ir a jantares").
_INFINITIVO_TU = re.compile(r"\b(de|para|por|sem|até|ao|suposto)\s+(?:(me|te|nos|lhe|o|a)\s+)?(\w*?[aei]r)es\b"
                            r"|\b(a)\s+(me|te|se|nos|lhe)\s+(\w*?[aei]r)es\b", re.IGNORECASE)
# Futuro com "tu" ("serás", "verás", "farás") → "será", "verá", "fará". Nenhuma palavra do Brasil termina
# em vogal + "rás" ("atrás" tem um "t" antes do "r"), e o dicionário confere.
_FUTURO_TU = re.compile(r"\b(\w+[aei]r)ás\b", re.IGNORECASE)
# Pergunta com verbo de "tu" e "isso" logo depois ("Por que perguntas isso?"): ali não cabe um nome no plural.
_PERGUNTA_TU = re.compile(r"\b(por\s+que|por\s+quê|porque|como|onde|quando)\s+(\w{3,}[aei])s\b"
                          r"(?=\s+(?:isso|isto|aquilo|tanto)\b)", re.IGNORECASE)
# "Você pertences a mim" → "Você pertence a mim": "você" como sujeito (começo da frase ou depois de "e/mas/
# que/se…"), com o verbo na forma de "tu". "Para você bolsas" não entra (o "para" não está na lista).
_VOCE_TU = re.compile(r"(^|[.!?…,]\s*|\b(?:e|mas|que|se|quando|porque|então|só|já|também|ainda|nem)\s+)(você)\s+"
                      r"(\w{3,}[aei])s\b", re.IGNORECASE)
# "Não pares!", "Não chores." no fim da frase: um nome no plural sozinho depois do "não" quase não existe.
_NAO_TU_NO_FIM = re.compile(r"\b(não|nunca)\s+(?:(me|te|se|nos|lhe)\s+)?(\w{3,}[ae])s(?=\s*[.!?…]*\s*$)",
                            re.IGNORECASE)
# Imperativo com "tu" no começo da frase ("Te acalma.", "Te controla, Al.") → "Se acalme", "Se controle".
# Lista fechada: "Te ama", "Te espera" no começo também podem ser afirmações normais.
_IMPERATIVOS_TU = {
    "acalma": "acalme", "controla": "controle", "atira": "atire", "apressa": "apresse", "levanta": "levante",
    "senta": "sente", "cala": "cale", "comporta": "comporte", "prepara": "prepare", "afasta": "afaste",
    "cuida": "cuide", "segura": "segure", "deita": "deite", "aproxima": "aproxime", "ajoelha": "ajoelhe",
    "despacha": "apresse", "mexe": "mexa",  # "despachar-se" (= apressar-se) é de Portugal "esconde": "esconda", "rende": "renda", "veste": "vista",
    "despede": "despeça", "decide": "decida", "lembra": "lembre", "esquece": "esqueça", "preocupa": "preocupe",
    "certifica": "certifique",
}
# Também depois de "Por isso,", "Então,", "Agora,", "Por favor," ("Por isso, te certifica de…"), de
# "Então"/"Por favor" sem vírgula ("Então te despacha") e de vírgula quando a frase acaba ali ("Mayumi, te
# acalma."), mas fora do começo da frase só com verbos que nunca seriam afirmação ali ("Então, te lembra?"
# pode ser pergunta normal).
_AFIRMACAO_POSSIVEL = {"lembra", "esquece", "preocupa", "cuida", "segura", "mexe", "decide"}
_IMPERATIVO_TU = re.compile(
    r"(^|[.!?…]\s+|\b(?:por isso|então|agora|por favor|vamos|vá|anda),\s+|\b(?:então|por favor)\s+"
    r"|,\s+(?=te\s+[^\W\d_]+\s*(?:[.!…]|$)))(te)\s+(" + "|".join(_IMPERATIVOS_TU) + r")\b",
    re.IGNORECASE,
)


def _como_o_original(original: str, troca: str) -> str:
    """Põe a troca em maiúsculas se o original estava todo em maiúsculas (a tradução guardada fica
    em CAIXA ALTA), ou com a primeira maiúscula se o original começava assim."""
    letras = [c for c in original if c.isalpha()]
    if len(letras) > 1 and all(c.isupper() for c in letras):
        return troca.upper()
    if letras and letras[0].isupper():
        i = next((k for k, c in enumerate(troca) if c.isalpha()), 0)
        return troca[:i] + troca[i : i + 1].upper() + troca[i + 1 :]
    return troca


def _forma_com_voce(antiga: str, nova: str) -> bool:
    """A troca só vale se a forma antiga é rara no Brasil e a nova é uma palavra bem mais comum
    (assim "existe", "triste", "casas" e "saias" nunca são mexidas). Formas de "tu" quase nunca
    usadas ("acalmaste", "seguraste") também valem quando a nova é uma palavra conhecida, mesmo
    não tão comum ("acalmou")."""
    from app.pipeline.dicionario import frequencia

    velha, nova_f = frequencia(antiga, "pt"), frequencia(nova, "pt")
    comum = velha < 3.6 and nova_f >= 3.5 and nova_f >= velha + 1.0
    rara = velha < 3.0 and nova_f >= 2.0 and nova_f >= velha + 1.2
    return comum or rara


def _tu_para_voce(texto: str) -> str:
    def preterito(m: re.Match) -> str:
        te, raiz, fim = m.group(1), m.group(2), m.group(3)
        antiga = raiz + fim
        nova = raiz + _PRETERITO_VOCE[fim.lower()]
        if not _forma_com_voce(antiga, nova):
            return m.group(0)
        nova = _mesmo_formato(antiga, nova) if not antiga.isupper() else nova.upper()
        return (f"{_mesmo_formato(te, 'se')} " if te else "") + nova

    def subjuntivo(m: re.Match) -> str:
        antes, pronome, verbo = m.group(1), m.group(2), m.group(3)
        antiga = verbo + m.group(0)[-1]
        if not _forma_com_voce(antiga, verbo):
            return m.group(0)
        if pronome and pronome.lower() == "te":
            pronome = _mesmo_formato(pronome, "se")
        return f"{antes} {pronome + ' ' if pronome else ''}{verbo}"

    def imperativo(m: re.Match) -> str:
        antes, te, verbo = m.group(1), m.group(2), m.group(3)
        # fora do começo da frase ("Então, te lembra?"), alguns verbos podem ser afirmação normal
        if re.search(r"[^\W\d_]|,", antes) and verbo.lower() in _AFIRMACAO_POSSIVEL:
            return m.group(0)
        return f"{antes}{_mesmo_formato(te, 'se')} {_como_o_original(verbo, _IMPERATIVOS_TU[verbo.lower()])}"

    def infinitivo(m: re.Match) -> str:
        antes, pronome, verbo = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(4), m.group(5), m.group(6))
        antiga = m.group(0).split()[-1]
        if not _forma_com_voce(antiga, verbo):
            return m.group(0)
        if pronome and pronome.lower() == "te" and antes.lower() != "a":
            pronome = _mesmo_formato(pronome, "se")
        return f"{antes} {pronome + ' ' if pronome else ''}{verbo}"

    def futuro(m: re.Match) -> str:
        nova = m.group(1) + m.group(0)[-2]  # "serás" → "será" (o "á" com a maiúscula do original)
        return nova if _forma_com_voce(m.group(0), nova) else m.group(0)

    def so_o_verbo(minimo: float, folga: float) -> Callable[[re.Match], str]:
        """Tira o "s" de "tu" do verbo (último grupo) se a forma sem ele é comum (>= `minimo`) e bem mais
        comum que a antiga (+ `folga`); "te" vira "se" (reflexivo com "você")."""
        def trocar(m: re.Match) -> str:
            from app.pipeline.dicionario import frequencia

            verbo = m.group(m.lastindex)
            antiga = verbo + m.group(0)[-1]
            if frequencia(verbo, "pt") < max(minimo, frequencia(antiga, "pt") + folga):
                return m.group(0)
            inicio = m.group(0)[: m.start(m.lastindex) - m.start(0)]
            inicio = re.sub(r"(?<![-\w])(te)(?=\s+$)", lambda t: _mesmo_formato(t.group(1), "se"), inicio,
                            flags=re.IGNORECASE)
            return inicio + verbo
        return trocar

    def nao_tu(m: re.Match) -> str:
        from app.pipeline.dicionario import frequencia

        antes, pronome, verbo = m.group(1), m.group(2), m.group(3)
        antiga = verbo + m.group(0)[-1]
        if frequencia(verbo, "pt") < max(3.5, frequencia(antiga, "pt") + 0.5):
            return m.group(0)
        if pronome and pronome.lower() == "te":
            pronome = _mesmo_formato(pronome, "se")
        return f"{antes} {pronome + ' ' if pronome else ''}{verbo}"

    def presente(m: re.Match) -> str:
        antes, verbo = m.group(1), m.group(2)
        antiga = m.group(0).split()[-1]
        if not _forma_com_voce(antiga, verbo):
            return m.group(0)
        if antes.lower() == "tu":
            antes = _mesmo_formato(antes, "você")
        elif antes.lower() == "te":  # "te preocupas" é reflexivo ("tu te preocupas") → "se preocupa"
            antes = _mesmo_formato(antes, "se")
        return f"{antes} {verbo}"

    def preterito_iste(m: re.Match) -> str:
        return m.group(1) + ("IU" if m.group(2).isupper() else "iu")

    texto = _PRETERITO_TU.sub(preterito, texto)
    texto = _PRETERITO_ISTE.sub(preterito_iste, texto)
    texto = _SUBJUNTIVO_TU.sub(subjuntivo, texto)
    texto = _NAO_TU_ANTES_DO_ARTIGO.sub(nao_tu, texto)
    texto = _NAO_TU_NO_FIM.sub(so_o_verbo(3.5, 0.0), texto)
    texto = _PRESENTE_TU.sub(presente, texto)
    texto = _INFINITIVO_TU.sub(infinitivo, texto)
    texto = _FUTURO_TU.sub(futuro, texto)
    texto = _PERGUNTA_TU.sub(so_o_verbo(3.0, -9.0), texto)
    texto = _VOCE_TU.sub(so_o_verbo(3.5, 0.5), texto)
    return _IMPERATIVO_TU.sub(imperativo, texto)


def abrasileirar(texto: str, do_claude: bool = False) -> str:
    """Troca as formas de Portugal pelas do Brasil.

    `do_claude=True` é para texto que já veio escrito em português do Brasil (o Claude): as trocas
    que estragariam um sentido que também existe no Brasil ficam de fora ("Ninguém percebeu",
    "Vossa Majestade", "Por favor, ajude-a!"); o resto (formas de "tu", "estar a + infinitivo",
    vocabulário de Portugal…) vale igual."""
    # "estou a comer" → "estou comendo"; "estava só a confortar" → "estava só confortando"
    def gerundio(m: re.Match) -> str:
        if not _e_verbo(m.group(4), m.group(5), m.string[m.end() :]):  # "está a par", "continuou a partir daí"
            return m.group(0)
        fim = _GERUNDIO[m.group(5).lower()]
        return f"{m.group(1)}{m.group(2) or ''} {m.group(3) or ''}{m.group(4)}{fim.upper() if m.group(5).isupper() else fim}"

    def gerundio_lo(m: re.Match) -> str:
        fim = _GERUNDIO_LO[m.group(4).lower()] + "-" + m.group(5)[1:]
        return f"{m.group(1)}{m.group(2) or ''} {m.group(3)}{fim.upper() if m.group(3).isupper() else fim}"

    texto = _SE_TE_TU.sub(lambda m: f"{m.group(1)} {_mesmo_formato(m.group(2), 'você')} "
                                    f"{_mesmo_formato(m.group(2), 'se')} {m.group(3)[:-1]}", texto)
    # Primeiro "tu" → "você" ("estejas a ser" → "esteja a ser"), para o gerúndio pegar depois.
    texto = _tu_para_voce(texto)
    texto = _ESTAR_A.sub(gerundio, texto)
    # "T-te acalma" → "S-se acalme" (gagueira antes do imperativo com "tu")
    def gagueira(m: re.Match) -> str:
        antes, t, te, verbo = m.groups()
        if verbo.lower() not in _IMPERATIVOS_TU:
            return m.group(0)
        s = "S" if t.isupper() else "s"
        return f"{antes}{s}-{_mesmo_formato(te, 'se')} {_como_o_original(verbo, _IMPERATIVOS_TU[verbo.lower()])}"

    texto = _GAGUEIRA_TE.sub(gagueira, texto)
    # "convidar-vos" → "convidar vocês" (com "vocês", o pronome vira palavra depois do verbo)
    texto = re.sub(r"\b(\w+)-vos\b", lambda m: f"{m.group(1)} {_mesmo_formato(m.group(1), 'vocês')}", texto,
                   flags=re.IGNORECASE)
    # "afasta-te" → "te afasta"; "Diz-me" → "Me diz"
    def inverter(m: re.Match) -> str:
        verbo, pronome = m.group(1), m.group(2)
        if pronome.lower().startswith(verbo.lower()):  # gagueira ("A-A LUCE?", "T-TE ACALMA"), não ênclise
            return m.group(0)
        # No texto do Claude, "ajude-a", "Diga-me", "Sente-se" são do Brasil; só "-te/-lhe" são de Portugal.
        if do_claude and pronome.lower() not in {"te", "lhe", "lhes"}:
            return m.group(0)
        # "Disse-o você mesmo" no começo da frase fica: "O disse" soa errado, e a ênclise de
        # "o/a" no começo também é o certo no Brasil.
        if pronome.lower() in {"o", "a", "os", "as"} and re.search(r"(^|[.!?…]\s*)$", texto[:m.start()]):
            return m.group(0)
        # "estava fazendo-o", "colocando-a" também ficam ("estava o fazendo" soa pior no Brasil)
        if pronome.lower() in {"o", "a", "os", "as"} and verbo.lower().endswith("ndo"):
            return m.group(0)
        if verbo[:1].isupper() and not verbo.isupper():
            return f"{pronome.capitalize()} {verbo.lower()}"
        return f"{pronome} {verbo}"

    # "Deve-se ter cansado" → "Deve ter se cansado" (virado, ficaria "Se deve ter cansado", que parece condição)
    texto = _MODAL_SE_TER.sub(lambda m: f"{m.group(1)} {m.group(3)} {m.group(2)} {m.group(4)}", texto)
    texto = _ENCLISE.sub(inverter, texto)
    # depois de virar a ênclise, para "entregando-os" não virar "os entregando" ("estava a segurando")
    texto = _ESTAR_A_LO.sub(gerundio_lo, texto)
    texto = _tu_para_voce(texto)  # de novo: "Afasta-te!" só virou "Te afasta!" agora
    def depois_do_auxiliar(m: re.Match) -> str:
        pronome, auxiliar, verbo = m.groups()
        # "se te está dando bem" (reflexivo com "tu") → "se está se dando bem"
        if pronome.lower() == "te" and re.match(r"\s+bem\b", texto[m.end():], re.IGNORECASE):
            pronome = _mesmo_formato(pronome, "se")
        return _pronome_depois(pronome, auxiliar, verbo)

    texto = _LESTE.sub(lambda m: m.group(0) if _LESTE_E_LUGAR.search(texto[:m.start()])
                       else _mesmo_formato(m.group(0), "leu"), texto)
    def eu_lhe(m: re.Match) -> str:
        antes, lhe, verbo = m.groups()
        maiusculas = lhe.isupper() and len(lhe) > 1
        return f"{antes}{'EU LHE' if maiusculas else 'Eu lhe'} {verbo}"

    texto = _LHE_NO_COMECO.sub(eu_lhe, texto)

    def lhe_imperativo(m: re.Match) -> str:
        antes, lhe, verbo = m.groups()
        maiusculas = lhe.isupper() and len(lhe) > 1
        novo = _IMPERATIVO_BR[verbo.lower()]
        quem = re.search(r"\b(ela|ele)\b", texto, re.IGNORECASE)
        if quem:
            novo += f" a {quem.group(1).lower()}"
        if maiusculas:
            novo = novo.upper()
        elif lhe[:1].isupper():
            novo = novo[:1].upper() + novo[1:]
        return f"{antes}{novo}"

    texto = _LHE_IMPERATIVO.sub(lhe_imperativo, texto)
    texto = _trocar_com_genero(texto)
    texto = _PORQUE_ACENTO.sub(lambda m: _mesmo_formato(m.group(0), "por que" if re.match(
        r"\s+[^\W\d_]", texto[m.end():]) else "por quê"), texto)
    texto = _PADRAO_BR.sub(lambda m: m.group(1) if do_claude and m.group(1).lower() in _COM_SENTIDO_NO_BRASIL
                           else _mesmo_formato(m.group(1), _PALAVRAS_BR[m.group(1).lower()]), texto)
    # Pronome para depois do auxiliar só agora, com "podes/estás" já trocados por "pode/está"
    # ("não me podes perdoar" → "não pode me perdoar").
    texto = _PRONOME_ANTES_DO_AUXILIAR.sub(depois_do_auxiliar, texto)
    texto = _SE_ANTES_DO_TER.sub(lambda m: _pronome_depois(*m.groups()), texto)
    texto = _PRONOME_ANTES_DO_VERBO.sub(lambda m: _pronome_depois(*m.groups()), texto)
    texto = _SE_ANTES_DO_IR.sub(lambda m: f"{m.group(1)} {_pronome_depois(*m.groups()[1:])}", texto)
    texto = _A_CERTEZA.sub(lambda m: f"{m.group(1)} {_mesmo_formato(m.group(0).split()[-1], 'certeza')}", texto)
    texto = _TER_DE.sub(lambda m: f"{m.group(1)} {_mesmo_formato(m.group(0).split()[-1], 'que')} ", texto)
    texto = _PRECISAR_DE.sub(lambda m: f"{m.group(1)} ", texto)
    # "se quiseres" → "se quiser". Depois de "e/ou/nem", ou com palavras no meio ("se o engolires"), confere
    # no dicionário: "e mulheres" fica.
    texto = _SE_TU.sub(lambda m: f"{m.group(1)} {m.group(2)}{m.group(3)}"
                       if (m.group(1).lower() not in {"e", "ou", "nem"} and not m.group(2))
                       or _forma_com_voce(m.group(0).split()[-1], m.group(3)) else m.group(0), texto)
    # "Ela vai te lembrar disso" (= lembrar a você) não é reflexivo: com "vai/pode/deve", "lembrar" e
    # "esquecer" ficam como estão.
    texto = _TE_REFLEXIVO.sub(lambda m: m.group(0) if m.group(1).lower() in {"vai", "pode", "deve"}
                              and m.group(2).lower() in {"lembrar", "esquecer", "lembre", "esqueça"}
                              else f"{m.group(1)} {_mesmo_formato(m.group(0).split()[-1], 'se')} ", texto)
    for padrao, troca in _EXPRESSOES_BR:
        if do_claude and padrao in _SO_NO_GRATUITO:
            continue
        texto = padrao.sub(lambda m, t=troca: _como_o_original(m.group(0), t(m) if callable(t) else m.expand(t)), texto)
    texto = _PORQUE_PERGUNTA.sub(lambda m: m.group(1) + _mesmo_formato(m.group(2), "por que"), texto)
    texto = _PORQUE_NAO.sub(lambda m: m.group(1) + _mesmo_formato(m.group(2), "por que"), texto)
    # Maiúscula só no começo da frase: depois de vírgula, "a minha voz" vira "minha voz", não "Minha voz".
    texto = _ARTIGO_POSSESSIVO.sub(lambda m: m.group(1) + (m.group(2) if "," in m.group(1)
                                                           else m.group(2)[:1].upper() + m.group(2)[1:]), texto)
    for padrao, letra in _ORTOGRAFIA_PT:
        # Tira a letra que sobra (o "c" de "acção", o "p" de "óptimo"), mantendo maiúsculas.
        texto = padrao.sub(lambda m, l=letra: m.group(1) + (l.upper() if m.group(0).isupper() else l), texto)
    # "prémio", "gémeo", "anónimas" → "prêmio", "gêmeo", "anônimas"
    texto = _PALAVRA_COM_ACENTO_PT.sub(lambda m: _acento_do_brasil(m.group(0)), texto)
    # espaço sobrando antes da pontuação ("A ." → "A.")
    return re.sub(r"\s+([.,!?…;:])", r"\1", texto).strip()


# ---------- Detector do que sobrou de Portugal ----------
# Depois das trocas, o que ainda for de Portugal pesa contra a opção de tradução (o tradutor gera
# várias; fica a mais brasileira) e, nas traduções já feitas, faz o texto ser traduzido de novo.
class _Sinal:
    """Sinal do detector que, além do padrão, passa por uma conferência (o padrão sozinho pegaria português
    do Brasil: "está a par", "eu o controlo", "apanhou do pai")."""

    def __init__(self, padrao: re.Pattern, vale: Callable[[re.Match], bool]) -> None:
        self.padrao, self.vale = padrao, vale

    def search(self, texto: str) -> re.Match | None:
        return next((m for m in self.padrao.finditer(texto) if self.vale(m)), None)


_SINAIS_DE_PORTUGAL = [
    ("palavra de Portugal", re.compile(
        r"(?<!\w)(" + "|".join(sorted(map(re.escape, (k for k in _PALAVRAS_BR if k not in _COM_SENTIDO_NO_BRASIL)),
                                      key=len, reverse=True)) + r")(?!\w)", re.IGNORECASE)),
    ("palavra de Portugal", re.compile(r"\bsumos?\b(?!\s+(?:sacerdot\w*|pontíf\w*|grau|cuidado|import\w*))",
                                       re.IGNORECASE)),
    ("ênclise de Portugal", re.compile(r"\b(?!(\w+)-\1)\w{2,}-(te|lhe|lhes|vos)\b", re.IGNORECASE)),
    ("mesóclise", re.compile(r"\b\w+-(me|te|se|lhe|nos|o|a|lo|la)-(ei|á|ás|emos|ão|ia|ias|íamos|iam)\b", re.IGNORECASE)),
    ("estar a + infinitivo", _Sinal(_ESTAR_A, lambda m: _e_verbo(m.group(4), m.group(5), m.string[m.end() :]))),
    ("expressão de Portugal", re.compile(
        r"\blamento\s+imenso\b|,\s*pois\s+não\b(?=\s*[,?])|\b(?:para|por)\s+si\b(?!\s+(?:mesm|própri|só\b))"
        r"|\bo\s+que\s+se\s+passa\b|\bque\s+raio\b|\b(?:é|tão|mais|muito)\s+gir[oa]s?\b|\bgostava\s+que\b"
        r"|\b(?:é|era|seria)\s+suposto\b|\b\w+ámos\b|\baté\s+(?:ao|à)\b|\bpequeno[\s-]almoço\b"
        r"|\bte\s+\w+\s+a\s+você\b"
        # "O disse você mesmo": ênclise virada no começo da frase (traduções antigas)
        r"|(?:^|[.!?…]\s+)(?:o|os)\s+(?:disse|fiz|fez|vi|viu|ouvi|ouviu|conheço|conheci|encontrei|"
        r"perdi|deixei|matei)\b",
        re.IGNORECASE)),
    # Versão 5: formas achadas lendo todas as traduções reais (cada troca nova tem seu sinal aqui, para
    # pegar também as variações que a troca não alcança).
    ("palavra de Portugal", re.compile(
        r"(?<![-\w])(?:" + "|".join(sorted(map(re.escape, _COM_GENERO), key=len, reverse=True)) + r")(?![-\w])",
        re.IGNORECASE)),
    ("palavra de Portugal", _PORQUE_ACENTO),
    ("estar a + infinitivo", _ESTAR_A_LO),
    ("pronome antes do auxiliar", _PRONOME_ANTES_DO_AUXILIAR),
    ("pronome antes do auxiliar", _SE_ANTES_DO_TER),
    ("pronome antes do auxiliar", _PRONOME_ANTES_DO_VERBO),
    ("pretérito com tu", _PRETERITO_ISTE),
    ("expressão de Portugal", re.compile(
        r"(?:^|[.!?…,]\s*)se\s+passa\s+(?:alguma\s+coisa|algo)\b|\bdemasiad[oa]s?\b|\ba\s+(?:este|esse)\s+ritmo\b"
        r"|\b(?:na|nessa|naquela|numa|uma|dessa|daquela)\s+altura\s+em\s+que\b|(?:^|[.!?…]\s+)na\s+altura\s*,"
        r"|\b(?:nessa|naquela)\s+altura\b(?!\s+(?:d[oae]s?|em)\b)"
        r"|\bnão\s+(?:tem|têm|temos|teremos|terá|teria|tinha|tinham|tive|teve|tiver|ter|terão|há|haverá|houve)\s+"
        r"(?:nenhuma\s+)?hipótese\b|\bperd\w+\s+a\s+hipótese\b|\b(?:sem|nenhuma)\s+hipótese\b"
        r"|\bcomo\s+corre(?:u|ram)\b(?=\s*[?!.…]|\s+(?:a|o|as|os|tudo|isso|ontem|hoje)\b)|\bapetec\w*"
        r"|\b(?:falar|falo|fala|falou|falei|falamos|falando|conversar|conversa|casar|casou|casei|casamos|casado|"
        r"casada|contar|conto|conta|contamos|contando|dançar|dança|vou|vai|vamos|ir|fico|ficar|fica|estou|estar|"
        r"está)\s+consigo\b(?!\s+(?:mesm|própri))(?!\s+\w+[aei]r\b)"
        r"|\b(?:est\w+|fic\w+|fiquei)\s+à\s+(?:\w+\s+)?espera\b|\bassim\s+tão\s+[^\W\d_]+\b(?!\s+(?:quanto|como|que)\b)"
        r"|\b(?:vocês|nós)\s+(?:os|as)\s+(?:dois|duas|três)\b|\bnão\s+(?:há|tem|está)\s+lá\s+(?:nada|ninguém)\b"
        r"|\bte\s+vai\s+embora\b|(?:^|[.!?…,]\s*)vá\s+lá\s*[,~]|\bvem\s+te\s+(?:sentar|deitar|juntar)\b"
        r"|\bse\s+te\s+sente\b|\bte\s+(?:dando|dar|dá|dava|deu)\s+bem\b|^\s*percebid[oa]\s*[.!]*\s*$"
        r"|\b\w+ámo-l[oa]s?\b|\bacab\w*\s+por\s+\w+(?:ar|er|ir|or)\b|\bou\s+assim\s*(?:[?!.…]|$)"
        r"|\bum\s+tipo\s+(?:mais\s+(?:velho|novo|jovem)|como\s+eu)\b|\bcheg\w+\s+a\s+casa\b(?!\s+d)"
        r"|\bpor\s+quê\s+[^\W\d_]|\bnão\s+(?:tem|precisa)\s+(?:que\s+)?te\s+(?:afastar|desculpar|refrear|conter|"
        r"controlar)\b",
        re.IGNORECASE)),
    # Versão 6: obras traduzidas pelo gratuito em dez/2026 (cada troca nova tem seu sinal).
    ("expressão de Portugal", _BEM_VINDO_A_CASA),
    ("expressão de Portugal", _TEM_CUIDADO),
    ("expressão de Portugal", _DEITAR_FORA),
    ("expressão de Portugal", _VOCE_TE),
    ("expressão de Portugal", _TE_SENTIR_BEM),
    ("expressão de Portugal", _O_TIPO_ALI),
    ("expressão de Portugal", _UM_TIPO_ESTRANHO),
    ("expressão de Portugal", _ESQUECI_DESSE_TIPO),
    ("expressão de Portugal", _TENHO_FOME),
    ("expressão de Portugal", _ME_DESTE),
    ("expressão de Portugal", _RAIOS_PARTAM),
    ("expressão de Portugal", _ISSO_E_MAU),
    ("expressão de Portugal", _IR_TER_COM),
    ("expressão de Portugal", _TE_IMPERATIVO_BR),
    ("expressão de Portugal", re.compile(
        r"\b(?:para|pra)\s+aqui\b|\bà\s+espreita\s+(?:ao\s+redor|em\s+volta|à\s+volta|por\s+(?:aí|aqui|ali|perto))\b"
        r"|\b(?:houver|houvesse|haja)\s+alguma\s+hipótese\b|^\s*já\s+não\s*[.!…]*\s*$|\bnada\s+mau\b"
        r"|\bgostava\s+de\s+poder\b",
        re.IGNORECASE)),
    ("expressão de Portugal", _Sinal(_COMECAR_POR, lambda m: _e_verbo(m.group(2), m.group(3)))),
    ("expressão de Portugal", _Sinal(_BOM_A_FAZER, lambda m: _bom_em(m) != m.group(0))),
    ("expressão de Portugal", _Sinal(_VER_A_FAZER, _vendo_fazer)),
    ("palavra de Portugal", _Sinal(_CONTROLO, lambda m: _controle(m) != m.group(0))),
    ("palavra de Portugal", _Sinal(_APANHAR, lambda m: _pegar(m) != m.group(0))),
    ("palavra de Portugal", _Sinal(_PALAVRA_COM_ACENTO_PT, lambda m: _acento_do_brasil(m.group(0)) != m.group(0))),
    ("pronome antes do auxiliar", _SE_ANTES_DO_IR),
]
_PRETERITO_RARO = re.compile(r"\b\w{3,}aste\b", re.IGNORECASE)
# "a + infinitivo" no lugar do gerúndio ("os sentimentos a desaparecer", "Elena, a fugir", "A replantar as
# flores?"). Quase sempre há um verbo que pede o "a" antes ("voltar a", "ajudar a", "obrigar alguém a"):
# esses ficam. Só marca (não troca): "cartas a enviar" também pode ser "cartas para enviar".
# (também "com o príncipe a apoiá-lo")
_A_INFINITIVO = re.compile(
    r"(?<![-\w])a\s+(?:(?:me|te|se|nos|lhe)\s+)?([^\W\d_]+?)(?:(ar|er|ir)\b|(á|ê|i)(?=-l[oa]s?\b))", re.IGNORECASE
)
_INFINITIVO_DO_LO = {"á": "ar", "ê": "er", "i": "ir"}
_INFINITIVOS_CURTOS = {"ver", "ler", "ir", "dar", "ter", "vir", "rir", "ser", "crer"}
_ANTES_DO_A_PRONOME = {
    "de", "para", "por", "sem", "eu", "você", "ele", "ela", "nós", "vocês", "eles", "elas", "não", "que", "se",
    "quando", "ao", "até", "como", "mas", "e", "ou", "também", "só", "já", "nunca", "me", "te", "lhe", "nos", "é",
    "era", "foi", "será", "seria", "sou", "está", "estava", "quem", "onde", "porque", "pra", "em", "a", "o",
}
_PEDEM_O_A = (
    "volt", "ajud", "começ", "comec", "prest", "forç", "forc", "obrig", "acostum", "habitu", "dispost", "pront",
    "únic", "unic", "primeir", "últim", "ultim", "segund", "ensin", "aprend", "cheg", "pass", "tend", "recus",
    "convid", "incentiv", "encoraj", "lev", "induz", "decid", "desafi", "pression", "autoriz", "conden", "dedic",
    "determin", "inclin", "resolv", "hesit", "continu", "dispos", "nada", "algo", "coisa", "muit", "pouc", "tant",
    "mais", "menos", "tudo", "tempo", "ninguém", "alguém", "nenhum", "quant", "direito", "ter", "tem", "tenho",
    "tinha", "há", "havia", "houver", "haver", "vir", "veio", "vem", "ir", "vou", "vai", "foi", "fui", "sai", "saiu",
    "mand", "pôs", "pus", "pôr", "por", "dar", "dá", "deu", "custo", "disposição", "atrev", "arrisc", "limit",
    "prefir", "prefer",  # "prefiro morrer a te tocar"
    "melhor", "pior",  # "o melhor a fazer é esperar"
)
_COMECO_COM_A_DO_BRASIL = {"partir", "seguir", "julgar", "começar", "saber", "dizer", "ver"}
_OBJETO_DO_SEGUIR = re.compile(r"\s+(?:o|a|os|as|um|uma|me|te|se|nos|lhe|ele|ela|eles|elas|você|vocês|seu|sua|meu|"
                               r"minha)\b", re.IGNORECASE)


def _a_infinitivo_de_portugal(texto: str) -> bool:
    from app.pipeline.dicionario import frequencia

    for m in _A_INFINITIVO.finditer(texto):
        raiz, fim = m.group(1), m.group(2) or _INFINITIVO_DO_LO[m.group(3).lower()]
        verbo = (raiz + fim).lower()
        # é verbo? ("a mulher", "a lugar", "a par" não são: "mulhendo" e "lugando" não existem)
        if (len(raiz) < 2 and verbo not in _INFINITIVOS_CURTOS) or frequencia(raiz + _GERUNDIO[fim.lower()], "pt") < 1.0:
            continue
        antes = texto[: m.start()]
        palavras = re.findall(r"[^\W\d_][\w-]*", antes)
        separador = re.search(r"[^\w-]*$", antes).group(0)
        if not palavras or re.search(r"[.!?…]", separador):
            if verbo not in _COMECO_COM_A_DO_BRASIL:  # começo da frase: "A replantar as flores?"
                return True
            continue
        anterior = palavras[-1].lower().split("-")[0]
        if "," not in separador and anterior in _ANTES_DO_A_PRONOME:
            continue  # "de a trair", "eu a ver": aqui o "a" é o pronome "ela"
        if any(p.lower().split("-")[0].startswith(_PEDEM_O_A) for p in palavras[-4:]):
            continue
        if verbo in _COMECO_COM_A_DO_BRASIL - {"dizer", "ver"} and not (
                verbo == "seguir" and _OBJETO_DO_SEGUIR.match(texto[m.end() :])):
            continue  # "a partir de", "a seguir" (mas "um anônimo a seguir o Kurama" é de Portugal)
        return True
    return False


# Verbo com "tu" no presente que nenhuma troca pegou ("Treinas sempre com todos?"): forma rara cuja
# forma com "você" (sem o "s") é bem mais comum, no começo da frase ou depois de vírgula (antes de outra palavra) ou depois
# de uma palavra que só vem antes de verbo. Só marca: no começo da frase também cabe um nome no plural.
_VERBO_TU_COMECO = re.compile(r"(?:^\W*|[.!?…,]\s+)([^\W\d_]{4,}[aei]s)(?=\s+[^\W\d_])", re.IGNORECASE)
_VERBO_TU_DEPOIS = re.compile(
    r"(?<![-\w])(?:já|também|sempre|ainda|nunca|não|tu|se|quando|me|te|lhe)\s+([^\W\d_]{4,}[aei]s)\b", re.IGNORECASE
)


def _verbo_com_tu(texto: str) -> bool:
    from app.pipeline.dicionario import frequencia

    for padrao in (_VERBO_TU_COMECO, _VERBO_TU_DEPOIS):
        for m in padrao.finditer(texto):
            palavra = m.group(1)
            velha, nova = frequencia(palavra, "pt"), frequencia(palavra[:-1], "pt")
            if velha < 2.6 and nova >= 3.0 and nova >= velha + 1.0:
                return True
    return False


def restos_de_portugal(texto: str) -> list[str]:
    """O que ainda parece português de Portugal no texto (lista vazia = parece do Brasil)."""
    from app.pipeline.dicionario import frequencia

    achados = list(dict.fromkeys(nome for nome, padrao in _SINAIS_DE_PORTUGAL if padrao.search(texto)))
    # "-aste" quase nunca usado no Brasil ("acalmaste"): pretérito com "tu" que a troca não pegou.
    for palavra in _PRETERITO_RARO.findall(texto):
        if palavra.lower() not in {"contraste", "desgaste", "engaste", "afaste", "gaste", "baste", "haste"} \
                and frequencia(palavra, "pt") < 2.5 and "pretérito com tu" not in achados:
            achados.append("pretérito com tu")
            break
    # "Leste o jornal?" (= você leu), mas não "a leste", "do leste"
    if any(not _LESTE_E_LUGAR.search(texto[: m.start()]) for m in _LESTE.finditer(texto)):
        achados.append("pretérito com tu")
    # Artigo no gênero errado depois de uma troca antiga ("A BANHEIRO NÃO É POR AQUI?")
    for m in _GENERO_ERRADO.finditer(texto):
        genero = next(g for n, g in _COM_GENERO.values() if n == m.group(2).lower())
        if _no_genero(m.group(1), genero).lower() != m.group(1).lower():
            achados.append("artigo no gênero errado")
            break
    if _a_infinitivo_de_portugal(texto):
        achados.append("a + infinitivo")
    if _verbo_com_tu(texto):
        achados.append("verbo com tu")
    return list(dict.fromkeys(achados))


class TradutorLocal:
    def __init__(self) -> None:
        self.trava = threading.Lock()  # uma tradução local por vez
        self._modelo = None
        self._tokenizador = None

    def baixar(self, ao_avisar: Callable[[str], None] = lambda _m: None) -> None:
        if esta_baixado():
            return
        ao_avisar(f"Baixando o tradutor gratuito (só na primeira vez, cerca de {TAMANHO_DOWNLOAD})…")
        try:
            from huggingface_hub import snapshot_download

            snapshot_download(
                repo_id=REPOSITORIO, revision=REVISAO, local_dir=PASTA, allow_patterns=ARQUIVOS
            )
        except Exception as erro:  # noqa: BLE001
            raise ErroImportacao(
                "Não consegui baixar o tradutor gratuito. Confira a internet e tente de novo "
                "(o download continua de onde parou)."
            ) from erro

    def carregar(self) -> None:
        if self._modelo is not None:
            return
        import ctranslate2
        from tokenizers import Tokenizer

        threads = max(1, (os.cpu_count() or 2) - 1)
        self._modelo = ctranslate2.Translator(
            str(PASTA), device="cpu", compute_type="int8", intra_threads=threads
        )
        self._tokenizador = Tokenizer.from_file(str(PASTA / "tokenizer.json"))

    def descarregar(self) -> None:
        """Libera a memória (o modelo ocupa cerca de 1,5 GB)."""
        self._modelo = None
        self._tokenizador = None
        gc.collect()

    def _gerar(self, textos: list[str], origem: str, destino: str, opcoes: int) -> list[list[tuple[str, float]]]:
        """Traduz e devolve, para cada texto, as `opcoes` melhores (texto, nota do modelo)."""
        tok = self._tokenizador
        fontes = [[origem, *tok.encode(t, add_special_tokens=False).tokens, "</s>"] for t in textos]
        resultados = self._modelo.translate_batch(
            fontes,
            target_prefix=[[destino]] * len(fontes),
            beam_size=max(4, opcoes),
            num_hypotheses=opcoes,
            return_scores=True,
            max_batch_size=LOTE,
            max_decoding_length=256,
            repetition_penalty=1.1,
        )
        saida = []
        for resultado in resultados:
            hipoteses = []
            for tokens, nota in zip(resultado.hypotheses, resultado.scores, strict=True):
                ids = [i for i in (tok.token_to_id(t) for t in tokens if t != destino) if i is not None]
                hipoteses.append((tok.decode(ids, skip_special_tokens=True), nota))
            saida.append(hipoteses)
        return saida

    def traduzir(self, textos: list[str], idioma: str) -> list[str]:
        """Traduz textos já preparados (ver preparar_texto). Precisa de carregar() antes.

        O tradutor gera algumas opções por texto e fica a que tem menos problemas (coisa
        inventada, nome trocado, sentido diferente…), segundo a conferência.
        """
        return [traducao for traducao, _volta in self.traduzir_e_conferir(textos, idioma)]

    def traduzir_e_conferir(self, textos: list[str], idioma: str) -> list[tuple[str, str]]:
        """Como `traduzir`, mas devolve também a tradução de volta da opção escolhida
        (para o alerta de sentido).

        1. o tradutor gera algumas opções por texto; cada uma ganha uma nota (a do próprio tradutor,
           menos os problemas que a conferência acha: coisa inventada, nome trocado…, e menos o que
           ainda soa como português de Portugal depois das trocas);
        2. as opções quase empatadas com a melhor são traduzidas de volta, e ganha a que volta mais
           parecida com o original (desempata "O perdedor…" × "O vencedor…").
        """
        from app.pipeline import conferencia

        finalistas: list[list[tuple[str, float]]] = []
        for fonte, opcoes in zip(textos, self._gerar(textos, CODIGOS[idioma], DESTINO, OPCOES), strict=True):
            notas: dict[str, float] = {}
            for traducao, nota_do_modelo in opcoes:
                if not fonte.lstrip().startswith(("-", "–", "—")):
                    traducao = re.sub(r"^\s*[-–—]\s+", "", traducao)  # travessão inventado
                traducao = conferencia.devolver_nomes(fonte, abrasileirar(traducao), idioma)
                nota = conferencia.nota_da_opcao(fonte, traducao, nota_do_modelo, idioma)
                # Entre opções parecidas, fica a mais brasileira.
                nota -= PESO_PORTUGAL * len(restos_de_portugal(traducao))
                if traducao and nota > notas.get(traducao, -1e9):
                    notas[traducao] = nota
            melhor = max(notas.values(), default=0.0)
            finalistas.append(
                sorted(((t, n) for t, n in notas.items() if n >= melhor - EMPATE), key=lambda x: -x[1])[:3]
            )

        todas = [traducao for opcoes in finalistas for traducao, _ in opcoes]
        voltas = iter(self.traduzir_de_volta(todas, idioma))
        saida = []
        for fonte, opcoes in zip(textos, finalistas, strict=True):
            avaliadas = [(t, n + PESO_DA_VOLTA * conferencia.semelhanca(fonte, v), v) for (t, n), v in zip(opcoes, voltas)]
            if not avaliadas:
                saida.append(("", ""))
                continue
            traducao, _nota, volta = max(avaliadas, key=lambda x: x[1])
            saida.append((traducao, volta))
        return saida

    def traduzir_termos(self, termos: list[str], idioma: str) -> dict[str, str]:
        """Tradução de termos soltos ("Grim Reaper" → "Ceifador"), só as que passam na prova.

        O tradutor erra muito com palavra solta ("reaper" → "Requeijão"), então: cada termo é
        traduzido em alguns modelos de frase ("the Grim Reaper"), cada opção é limpa (sem artigo nem
        pontuação) e traduzida de volta; só vale a opção sem palavra em inglês cuja volta é
        parecida com o termo. Termo sem opção boa fica de fora do resultado.
        """
        from app.pipeline import conferencia
        from app.pipeline.dicionario import palavras, parece_ingles

        if not termos:
            return {}
        fontes = [(termo, modelo.format(termo)) for termo in termos for modelo in _MODELOS_DE_TERMO]
        opcoes: dict[str, dict[str, float]] = {termo: {} for termo in termos}
        geradas = self._gerar([fonte for _, fonte in fontes], CODIGOS[idioma], DESTINO, OPCOES)
        for (termo, _), hipoteses in zip(fontes, geradas, strict=True):
            for texto, nota in hipoteses:
                candidata = _limpar_termo(abrasileirar(texto), _ARTIGOS_PT)
                if not candidata or len(palavras(candidata)) > len(palavras(termo)) + 2:
                    continue
                if any(parece_ingles(p.lower()) for p in palavras(candidata)):
                    continue
                opcoes[termo][candidata] = max(nota, opcoes[termo].get(candidata, -1e9))

        pares = [(termo, candidata) for termo in termos for candidata in opcoes[termo]]
        # Volta da opção sozinha e com artigo ("Caçador" → "Hunting", "O Caçador" → "The Hunter").
        voltas = self.traduzir_de_volta(
            [c for _, c in pares] + [f"O {c}." for _, c in pares], idioma
        )
        sozinhas, com_artigo = voltas[: len(pares)], voltas[len(pares) :]
        melhores: dict[str, tuple[float, str]] = {}
        for (termo, candidata), v1, v2 in zip(pares, sozinhas, com_artigo, strict=True):
            parecida = max(
                conferencia.semelhanca(termo, _limpar_termo(v, _ARTIGOS_EN)) for v in (v1, v2)
            )
            if parecida < SEMELHANCA_DO_TERMO:
                continue
            nota = opcoes[termo][candidata] + parecida
            if termo not in melhores or nota > melhores[termo][0]:
                melhores[termo] = (nota, candidata)
        return {termo: candidata for termo, (_, candidata) in melhores.items()}

    def traduzir_de_volta(self, traducoes: list[str], idioma: str) -> list[str]:
        """Traduz do português de volta para o idioma original (para conferir o sentido)."""
        if not traducoes:
            return []
        return [opcoes[0][0] for opcoes in self._gerar(traducoes, DESTINO, CODIGOS[idioma], 1)]


tradutor_local = TradutorLocal()

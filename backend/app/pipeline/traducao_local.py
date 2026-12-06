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
    "telemóvel": "celular", "ecrã": "tela", "equipa": "equipe", "facto": "fato",
    "contacto": "contato", "óptimo": "ótimo", "óptima": "ótima", "acção": "ação",
    "direcção": "direção", "actual": "atual", "objectivo": "objetivo", "fixe": "legal",
    "bué": "muito", "casa de banho": "banheiro", "pequeno-almoço": "café da manhã",
    "a sério": "sério", "porquê": "por quê", "o que é que": "o que", "porque é que": "por que",
    "quem é que": "quem", "onde é que": "onde", "como é que": "como", "te metas": "se meta",
    "toda a gente": "todo mundo", "de certeza": "com certeza", "frialdade": "frieza",
    "registo": "registro", "registos": "registros", "receção": "recepção", "perceber": "entender",
    "percebo": "entendo", "percebi": "entendi", "percebeu": "entendeu", "a gente toda": "todo mundo",
    "percebe": "entende", "percebem": "entendem",
    # acento de Portugal
    "incómodo": "incômodo", "incómoda": "incômoda", "incómodos": "incômodos", "cómodo": "cômodo",
    "cómoda": "cômoda", "económico": "econômico", "económica": "econômica", "fenómeno": "fenômeno",
    "género": "gênero", "académico": "acadêmico", "académica": "acadêmica", "polémica": "polêmica",
    "bebé": "bebê", "bebés": "bebês", "ténis": "tênis", "quilómetro": "quilômetro",
    "quilómetros": "quilômetros", "anónimo": "anônimo", "anónima": "anônima", "cómico": "cômico",
    "insónia": "insônia", "matrimónio": "matrimônio", "património": "patrimônio", "demónio": "demônio",
    "demónios": "demônios", "antónia": "antônia", "antónio": "antônio",
}
# Ortografia antiga de Portugal ("correcção", "objectivo", "óptimo"): (padrão, letra que fica).
_ORTOGRAFIA_PT = [
    # "acção", "direcção", "correcção" → "ação", "direção", "correção" (não "infecção", "ficção").
    (re.compile(r"\b(a|rea|reda|transa|dire|corre|sele|prote|cole|inspe|obje|se)cç", re.IGNORECASE), "ç"),
    # "correcto", "director", "objectivo", "exacto", "actual" → "correto", "diretor", "objetivo"…
    (re.compile(r"\b(corre|dire|obje|exa|efe|a|prote|cole|sele|inspe)ct(?=\w)", re.IGNORECASE), "t"),
    (re.compile(r"\b(ó)pt(?=im)", re.IGNORECASE), "t"),
]
# "ter a certeza" → "ter certeza"; "tenho de ir" → "tenho que ir"; "precisa de estar" → "precisa estar".
_A_CERTEZA = re.compile(r"\b(tenho|tem|temos|têm|tinha|tinham|ter|tenha|terá|teria)\s+a\s+certeza\b", re.IGNORECASE)
_DEPOIS_DO_DE = r"(?=(?:(?:me|te|se|nos|lhe)\s+)?\w*[aeiô]r\b)"  # verbo no infinitivo (com pronome)
_TER_DE = re.compile(
    r"\b(tenho|tem|temos|têm|tinha|tinham|ter|tenha|terá|teria|teremos|tive|teve)\s+de\s+" + _DEPOIS_DO_DE,
    re.IGNORECASE,
)
_PRECISAR_DE = re.compile(
    r"\b(preciso|precisa|precisamos|precisam|precisava|precisavam|precisar)\s+de\s+" + _DEPOIS_DO_DE,
    re.IGNORECASE,
)
# "não tem que te preocupar" → "não tem que se preocupar" (com "você", o reflexivo é "se").
_TE_REFLEXIVO = re.compile(
    r"\b(tem que|precisa|pode|vai|deve|não)\s+te\s+(?=(preocupar|esquecer|lembrar|acalmar|sentar|levantar|"
    r"mexer|meter|apressar|machucar|arrepender|preocupe|esqueça|lembre|acalme|mexa|meta|apresse)\b)",
    re.IGNORECASE,
)
# Futuro do subjuntivo com "tu": "se olhares" → "se olhar".
_SE_TU = re.compile(r"\b(se|quando|quem|enquanto)\s+(\w+?[aei]r)es\b", re.IGNORECASE)
_PADRAO_BR = re.compile(
    r"(?<!\w)(" + "|".join(sorted(map(re.escape, _PALAVRAS_BR), key=len, reverse=True)) + r")(?!\w)",
    re.IGNORECASE,
)
_ESTAR_A = re.compile(
    r"\b(estou|está|estás|estamos|estão|estava|estavas|estávamos|estavam|esteja|fica|ficou|"
    r"continua|continuo|anda|ando)(\s+(?:só|sempre|ainda|já|apenas|mesmo|também))?\s+a\s+(\w+?)(ar|er|ir|or)\b",
    re.IGNORECASE,
)
_GERUNDIO = {"ar": "ando", "er": "endo", "ir": "indo", "or": "ondo"}
_ENCLISE = re.compile(r"\b(\w+)-(me|te|se|nos|lhe|lhes|o|a|os|as)\b", re.IGNORECASE)


def _mesmo_formato(modelo: str, troca: str) -> str:
    if modelo.isupper() and len(modelo) > 1:
        return troca.upper()
    if modelo[:1].isupper():
        return troca[:1].upper() + troca[1:]
    return troca


# Frases prontas de Portugal → do Brasil.
_EXPRESSOES_BR = [
    (re.compile(r"\bpára\b", re.IGNORECASE), "pare"),
    (re.compile(r"\bsê\b", re.IGNORECASE), "seja"),
    (re.compile(r"\bgostava\s+que\b", re.IGNORECASE), "gostaria que"),
    (re.compile(r"\bme\s+vou\s+embora\b", re.IGNORECASE), "vou embora"),
    (re.compile(r"\bpeço\s+desculpa\b(?!s)", re.IGNORECASE), "peço desculpas"),
    (re.compile(r"\bpara\s+além\s+disso\b", re.IGNORECASE), "além disso"),
    (re.compile(r"\bvossa\b", re.IGNORECASE), "sua"),
    (re.compile(r"\bvosso\b", re.IGNORECASE), "seu"),
    (re.compile(r"\bvossas\b", re.IGNORECASE), "suas"),
    (re.compile(r"\bvossos\b", re.IGNORECASE), "seus"),
    (re.compile(r"\bnuma\s+altura\s+como\s+esta\b", re.IGNORECASE), "num momento como este"),
    (re.compile(r"\bnesta\s+altura\b", re.IGNORECASE), "neste momento"),
    (re.compile(r"\bnão\s+admira\s+que\b", re.IGNORECASE), "não é de admirar que"),
    (re.compile(r",\s*está\s+bem\s*\?", re.IGNORECASE), ", certo?"),
    (re.compile(r"^\s*está\s+bem\s*([.!]*)\s*$", re.IGNORECASE), r"Tudo bem\1"),
]
# Pergunta com "porque" → "por que" ("Porque não ficam?" → "Por que não ficam?").
_PORQUE_PERGUNTA = re.compile(r"(^|[.!?…]\s+)(porque)\b(?=[^.!?…]*\?)", re.IGNORECASE)
# "O meu adorável Arnolfo" → "Meu adorável Arnolfo" (no começo da frase, o Brasil tira o artigo).
_ARTIGO_POSSESSIVO = re.compile(
    r"(^|[.!?…]\s+)(?:o|a|os|as)\s+(meus?|minhas?|nossos?|nossas?)\b", re.IGNORECASE
)
# Pretérito com "tu" ("passaste", "te tornaste") → com "você" ("passou", "se tornou").
_PRETERITO_TU = re.compile(r"\b(?:(te)\s+)?(\w{3,}?)(aste|este|iste)\b", re.IGNORECASE)
_PRETERITO_VOCE = {"aste": "ou", "este": "eu", "iste": "iu"}
# Subjuntivo com "tu" depois de "não"/"que" ("não penses", "quero que acredites") → "pense", "acredite".
_SUBJUNTIVO_TU = re.compile(r"\b(não|que)\s+(?:(me|te|se|nos|lhe)\s+)?(\w{3,}[ae])s\b", re.IGNORECASE)
# Infinitivo com "tu" ("apesar de me quereres", "sem saberes") → "querer", "saber".
_INFINITIVO_TU = re.compile(r"\b(de|para|por|sem|até|ao)\s+(?:(me|te|nos|lhe)\s+)?(\w{2,}?[aei]r)es\b", re.IGNORECASE)
# Imperativo com "tu" no começo da frase ("Te acalma.", "Te controla, Al.") → "Se acalme", "Se controle".
# Lista fechada: "Te ama", "Te espera" no começo também podem ser afirmações normais.
_IMPERATIVOS_TU = {
    "acalma": "acalme", "controla": "controle", "atira": "atire", "apressa": "apresse", "levanta": "levante",
    "senta": "sente", "cala": "cale", "comporta": "comporte", "prepara": "prepare", "afasta": "afaste",
    "cuida": "cuide", "segura": "segure", "deita": "deite", "aproxima": "aproxime", "ajoelha": "ajoelhe",
    "despacha": "despache", "mexe": "mexa", "esconde": "esconda", "rende": "renda", "veste": "vista",
    "despede": "despeça", "decide": "decida", "lembra": "lembre", "esquece": "esqueça", "preocupa": "preocupe",
}
_IMPERATIVO_TU = re.compile(r"(^|[.!?…]\s+)(te)\s+(" + "|".join(_IMPERATIVOS_TU) + r")\b", re.IGNORECASE)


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
    (assim "existe", "triste", "casas" e "saias" nunca são mexidas)."""
    from app.pipeline.dicionario import frequencia

    velha, nova_f = frequencia(antiga, "pt"), frequencia(nova, "pt")
    return velha < 3.6 and nova_f >= 3.5 and nova_f >= velha + 1.0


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
        return f"{antes}{_mesmo_formato(te, 'se')} {_como_o_original(verbo, _IMPERATIVOS_TU[verbo.lower()])}"

    def infinitivo(m: re.Match) -> str:
        antes, pronome, verbo = m.group(1), m.group(2), m.group(3)
        antiga = m.group(0).split()[-1]
        if not _forma_com_voce(antiga, verbo):
            return m.group(0)
        if pronome and pronome.lower() == "te":
            pronome = _mesmo_formato(pronome, "se")
        return f"{antes} {pronome + ' ' if pronome else ''}{verbo}"

    texto = _PRETERITO_TU.sub(preterito, texto)
    texto = _SUBJUNTIVO_TU.sub(subjuntivo, texto)
    texto = _INFINITIVO_TU.sub(infinitivo, texto)
    return _IMPERATIVO_TU.sub(imperativo, texto)


def abrasileirar(texto: str) -> str:
    # "estou a comer" → "estou comendo"; "estava só a confortar" → "estava só confortando"
    def gerundio(m: re.Match) -> str:
        fim = _GERUNDIO[m.group(4).lower()]
        return f"{m.group(1)}{m.group(2) or ''} {m.group(3)}{fim.upper() if m.group(4).isupper() else fim}"

    # Primeiro "tu" → "você" ("estejas a ser" → "esteja a ser"), para o gerúndio pegar depois.
    texto = _tu_para_voce(texto)
    texto = _ESTAR_A.sub(gerundio, texto)
    # "afasta-te" → "te afasta"; "Diz-me" → "Me diz"
    def inverter(m: re.Match) -> str:
        verbo, pronome = m.group(1), m.group(2)
        if pronome.lower().startswith(verbo.lower()):  # gagueira ("A-A LUCE?", "T-TE ACALMA"), não ênclise
            return m.group(0)
        if verbo[:1].isupper() and not verbo.isupper():
            return f"{pronome.capitalize()} {verbo.lower()}"
        return f"{pronome} {verbo}"

    texto = _ENCLISE.sub(inverter, texto)
    texto = _tu_para_voce(texto)  # de novo: "Afasta-te!" só virou "Te afasta!" agora
    texto = _PADRAO_BR.sub(lambda m: _mesmo_formato(m.group(1), _PALAVRAS_BR[m.group(1).lower()]), texto)
    texto = _A_CERTEZA.sub(lambda m: f"{m.group(1)} {_mesmo_formato(m.group(0).split()[-1], 'certeza')}", texto)
    texto = _TER_DE.sub(lambda m: f"{m.group(1)} {_mesmo_formato(m.group(0).split()[-1], 'que')} ", texto)
    texto = _PRECISAR_DE.sub(lambda m: f"{m.group(1)} ", texto)
    texto = _SE_TU.sub(lambda m: f"{m.group(1)} {m.group(2)}", texto)
    texto = _TE_REFLEXIVO.sub(lambda m: f"{m.group(1)} {_mesmo_formato(m.group(0).split()[-1], 'se')} ", texto)
    for padrao, troca in _EXPRESSOES_BR:
        texto = padrao.sub(lambda m, t=troca: _como_o_original(m.group(0), m.expand(t)), texto)
    texto = _PORQUE_PERGUNTA.sub(lambda m: m.group(1) + _mesmo_formato(m.group(2), "por que"), texto)
    texto = _ARTIGO_POSSESSIVO.sub(lambda m: m.group(1) + m.group(2)[:1].upper() + m.group(2)[1:], texto)
    for padrao, letra in _ORTOGRAFIA_PT:
        # Tira a letra que sobra (o "c" de "acção", o "p" de "óptimo"), mantendo maiúsculas.
        texto = padrao.sub(lambda m, l=letra: m.group(1) + (l.upper() if m.group(0).isupper() else l), texto)
    # espaço sobrando antes da pontuação ("A ." → "A.")
    return re.sub(r"\s+([.,!?…;:])", r"\1", texto).strip()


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
           menos os problemas que a conferência acha: coisa inventada, nome trocado…);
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

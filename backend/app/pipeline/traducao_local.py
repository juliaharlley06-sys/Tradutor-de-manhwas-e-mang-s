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

REPOSITORIO = "OpenNMT/nllb-200-distilled-1.3B-ct2-int8"
REVISAO = "70f572adafa4794890ce7826156a4209717855af"  # versão fixa, conferida
ARQUIVOS = ["model.bin", "config.json", "shared_vocabulary.json", "tokenizer.json", "special_tokens_map.json"]
PASTA = MODELOS_DIR / "nllb-200-distilled-1.3B-ct2-int8"
TAMANHO_DOWNLOAD = "1,4 GB"

CODIGOS = {"ja": "jpn_Jpan", "ko": "kor_Hang", "zh": "zho_Hans", "en": "eng_Latn"}
DESTINO = "por_Latn"
LOTE = 8  # textos traduzidos juntos

_SITE = re.compile(r"(https?://|www\.|\.(com|org|net|io|me|co|xyz|site|info|tv|to|cc)\b)", re.IGNORECASE)
# Créditos de grupos de tradução e marcas d'água sem endereço.
_CREDITOS = re.compile(
    r"\b(visit our (web)?site|read (it )?(at|on)|join (us|our)|discord|patreon|ko-?fi|scanlation|"
    r"translated by|raws?\b)",
    re.IGNORECASE,
)
_LETRA = re.compile(r"[^\W\d_]")


@dataclass
class TermoTroca:
    original: str
    traducao: str


def esta_baixado() -> bool:
    return all((PASTA / nome).exists() for nome in ARQUIVOS)


def deve_manter(texto: str) -> bool:
    """Textos que voltam iguais: endereços de site / marcas d'água e textos sem nenhuma letra."""
    return bool(_SITE.search(texto) or _CREDITOS.search(texto)) or not _LETRA.search(texto)


def _esta_em_caixa_alta(texto: str) -> bool:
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
    caixa_alta = _esta_em_caixa_alta(texto)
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
}
_PADRAO_BR = re.compile(
    r"(?<!\w)(" + "|".join(sorted(map(re.escape, _PALAVRAS_BR), key=len, reverse=True)) + r")(?!\w)",
    re.IGNORECASE,
)
_ESTAR_A = re.compile(
    r"\b(estou|está|estás|estamos|estão|estava|estavas|estávamos|estavam|esteja|fica|ficou|"
    r"continua|continuo|anda|ando)\s+a\s+(\w+?)(ar|er|ir|or)\b",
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


def abrasileirar(texto: str) -> str:
    # "estou a comer" → "estou comendo"
    texto = _ESTAR_A.sub(
        lambda m: f"{m.group(1)} {m.group(2)}{_GERUNDIO[m.group(3).lower()]}", texto
    )
    # "afasta-te" → "te afasta"; "Diz-me" → "Me diz"
    def inverter(m: re.Match) -> str:
        verbo, pronome = m.group(1), m.group(2)
        if verbo[:1].isupper() and not verbo.isupper():
            return f"{pronome.capitalize()} {verbo.lower()}"
        return f"{pronome} {verbo}"

    texto = _ENCLISE.sub(inverter, texto)
    texto = _PADRAO_BR.sub(lambda m: _mesmo_formato(m.group(1), _PALAVRAS_BR[m.group(1).lower()]), texto)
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

    def traduzir(self, textos: list[str], idioma: str) -> list[str]:
        """Traduz textos já preparados (ver preparar_texto). Precisa de carregar() antes."""
        origem = CODIGOS[idioma]
        tok = self._tokenizador
        fontes = [[origem, *tok.encode(t, add_special_tokens=False).tokens, "</s>"] for t in textos]
        resultados = self._modelo.translate_batch(
            fontes,
            target_prefix=[[DESTINO]] * len(fontes),
            beam_size=4,
            max_batch_size=LOTE,
            max_decoding_length=256,
            repetition_penalty=1.1,
        )
        saida = []
        for fonte, resultado in zip(textos, resultados, strict=True):
            tokens = [t for t in resultado.hypotheses[0] if t != DESTINO]
            ids = [i for i in (tok.token_to_id(t) for t in tokens) if i is not None]
            traducao = tok.decode(ids, skip_special_tokens=True)
            if not fonte.lstrip().startswith(("-", "–", "—")):
                traducao = re.sub(r"^\s*[-–—]\s+", "", traducao)  # travessão inventado
            saida.append(abrasileirar(traducao))
        return saida


tradutor_local = TradutorLocal()

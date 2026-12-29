"""Conferência das traduções: acha sinais de tradução errada e ajuda a escolher a melhor opção.

Serve aos dois tradutores. Os sinais viram alertas:
- "ingles": palavra que ficou em inglês ("O MARQUÊS REAPER");
- "sobra": pedaço em japonês/coreano/chinês que ficou sem traduzir;
- "a_mais": a tradução tem bem mais frases ou palavras que o original (o tradutor inventou);
- "a_menos": a tradução tem bem menos palavras que o original (pulou um pedaço).

O tradutor do computador também usa `nota_da_opcao` para escolher, entre as suas tentativas, a que tem
menos desses problemas.
"""

import re
from dataclasses import asdict, dataclass, field

from app.pipeline.dicionario import frequencia, palavras, parece_ingles, sem_acentos

# Títulos que é comum deixar em inglês nas traduções de manhwa.
_MANTIDAS_EM_INGLES = {"lady", "sir", "miss", "mister", "ok", "okay"}
_ESCRITA_ASIATICA = re.compile(r"[぀-ヿ㐀-鿿가-힯ᄀ-ᇿ]")
_FRASE = re.compile(r"[^.!?…。！？]+[.!?…。！？]*")
_ABREVIATURA = re.compile(r"\b(srta|sra?|dra?|mrs?|ms|profa?)\.(?=\s)", re.IGNORECASE)


@dataclass
class Alerta:
    tipo: str
    mensagem: str
    palavras: list[str] = field(default_factory=list)  # no "ingles": as palavras que ficaram


def _normal(palavra: str) -> str:
    return sem_acentos(palavra).lower()


def palavras_em_ingles(original: str, traducao: str, idioma: str, glossario: set[str] = frozenset()) -> list[str]:
    """Palavras da tradução que ficaram em inglês. `glossario` = palavras que a usuária escolheu."""
    do_original = {_normal(p) for p in palavras(original)}
    achadas = []
    for palavra in palavras(traducao):
        normal = _normal(palavra)
        if normal in _MANTIDAS_EM_INGLES or normal in glossario or palavra in achadas:
            continue
        if idioma == "en":
            # Do inglês: só conta se a palavra veio do original (não é coincidência de grafia).
            if normal in do_original and parece_ingles(normal):
                achadas.append(palavra)
        elif parece_ingles(normal) and frequencia(normal, "en") - frequencia(normal, "pt") >= 1.0:
            achadas.append(palavra)
    return achadas


def sobrou_sem_traduzir(traducao: str) -> bool:
    return bool(_ESCRITA_ASIATICA.search(traducao))


_LETRA_ESTICADA = re.compile(r"(.)\1\1")


def palavras_inventadas(original: str, traducao: str) -> list[str]:
    """Palavras que não existem em português nem estavam no original ("AGARRER")."""
    original = original.lower()
    return [
        p
        for p in palavras(traducao)
        if len(p) >= 5
        and p.lower() not in original
        and not _LETRA_ESTICADA.search(p.lower())  # "NÃOOOO"
        and frequencia(p, "pt") == 0
    ]


def sem_sentido(original: str, traducao: str) -> bool:
    """Um som desenhado que a leitura não entendeu ("hiy") e o tradutor trocou por outra coisa ("oiy"): nenhuma
    palavra existe, nem no original nem na tradução."""

    def nenhuma(texto: str, idioma: str) -> bool:
        achadas = palavras(texto)
        return bool(achadas) and all(frequencia(p, idioma) < 1.5 and not _LETRA_ESTICADA.search(p.lower()) for p in achadas)

    return nenhuma(original, "en") and nenhuma(traducao, "pt")


def frases(texto: str) -> list[str]:
    """As frases do texto. O ponto de "Srta. Stalker" e "Mr. Ito" não acaba a frase."""
    marcado = _ABREVIATURA.sub("\\1\0", texto)
    return [f.replace("\0", ".").strip() for f in _FRASE.findall(marcado) if palavras(f)]


def _frases(texto: str) -> int:
    return len(frases(texto))


def _tamanho_original(original: str, idioma: str) -> int:
    """Quantidade aproximada de palavras do original (em japonês/chinês, ~2 caracteres por palavra)."""
    if idioma in ("ja", "zh"):
        return max(1, len(_ESCRITA_ASIATICA.findall(original)) // 2)
    return len(palavras(original))


def coisa_a_mais(original: str, traducao: str, idioma: str) -> bool:
    n_original, n_traducao = _tamanho_original(original, idioma), len(palavras(traducao))
    if n_traducao > 2.2 * n_original + 2:
        return True
    # Uma fala curta que virou duas frases ("Hey." → "Olá. O que foi?").
    return idioma == "en" and n_original <= 4 and _frases(traducao) > max(1, _frases(original))


_PARENTESES = re.compile(r"\s*\([^()]*\)")


def sem_parenteses_inventados(original: str, traducao: str) -> str:
    """O tradutor explica entre parênteses o que não entendeu ("Dash" → "Dash (Dash)", "号の隣人は"
    → "号の隣人は (o número do vizinho)"). Se o original não tem parênteses, eles saem."""
    if "(" in original:
        return traducao
    return _PARENTESES.sub("", traducao).strip() or traducao


_PONTUACAO_NO_FIM = re.compile(r"[.!?…。！？~～\-—–,:;\"'”’)\]]\s*$")


def reticencias(texto: str) -> str:
    """São três pontinhos; a leitura às vezes perde um ou dois ("ISSO..", "THIS.!")."""
    return re.sub(r"(?<!\.)(?:\.\.(?!\.)|\.(?=[!?]))", "...", texto)


def sem_ponto_inventado(original: str, traducao: str) -> str:
    """O tradutor põe ponto final em tudo ("FLINCH" → "FLINCH.", "SMA" → "SMA."); no balão, o
    original sem pontuação no fim fica sem ponto também. Reticências ficam."""
    if _PONTUACAO_NO_FIM.search(original) or not traducao.endswith(".") or traducao.endswith(".."):
        return traducao
    return traducao[:-1].rstrip() or traducao


def sem_o_inventado(original: str, traducao: str, idioma: str) -> str | None:
    """Corta as frases que o tradutor inventou no fim ("ARE YOU ALRIGHT?" → "ESTÁ BEM? - SIM."
    vira "ESTÁ BEM?"; "SOPHIA!" → "SOPHIA! NÃO!" vira "SOPHIA!"). Fica com o mesmo número de frases
    do original. None se não dá para cortar sem perder o sentido."""
    if not coisa_a_mais(original, traducao, idioma):
        return None
    pedacos = []
    for frase in frases(traducao):
        # Um travessão no meio também começa outra fala ("ESTÁ BEM? - SIM.").
        pedacos += [p for p in re.split(r"\s+[-–—]\s+", frase) if p.strip()]
    pedacos = [p.strip() for p in pedacos if palavras(p)]
    manter = max(1, _frases(original))
    if len(pedacos) <= manter:
        return None
    cortada = " ".join(pedacos[:manter])
    if coisa_a_mais(original, cortada, idioma) or coisa_a_menos(original, cortada, idioma):
        return None
    return cortada


def coisa_a_menos(original: str, traducao: str, idioma: str) -> bool:
    n_original = _tamanho_original(original, idioma)
    return n_original >= 4 and len(palavras(traducao)) < 0.5 * n_original


def nomes_do_original(original: str) -> set[str]:
    """Palavras do original (inglês) que parecem nomes: frequência parecida em inglês e português."""
    nomes = set()
    for palavra in palavras(original):
        normal = palavra.lower()
        if len(normal) < 3:
            continue
        en, pt = frequencia(normal, "en"), frequencia(normal, "pt")
        if 0 < en < 4.2 and abs(en - pt) < 0.3:
            nomes.add(normal)
    return nomes


def devolver_nomes(original: str, traducao: str, idioma: str) -> str:
    """Desfaz nomes "aportuguesados" pelo tradutor: "CARLO" → "Carlos" volta a ser "Carlo"."""
    if idioma != "en":
        return traducao
    nomes = nomes_do_original(original)
    if not nomes:
        return traducao

    def trocar(m: re.Match) -> str:
        palavra = m.group(0)
        normal = palavra.lower()
        for nome in nomes:
            if normal != nome and normal in (nome + "s", nome + "es"):
                return palavra[: len(nome)]
        return palavra

    return re.sub(r"[^\W\d_]+", trocar, traducao)


_NOBREZA = r"(?:majestade|alteza|excelência|graça|eminência|santidade|senhoria)"
_NOBREZA_EN = r"(?:majesty|highness|excellency|grace|eminence|holiness|lordship|ladyship)"


def tratamento_certo(original: str, traducao: str) -> str:
    """Tratamentos do inglês que saem cada hora de um jeito: "Your Majesty" é "Vossa Majestade" ("His
    Majesty", "Sua Majestade"), e "Lady Luce" fica "Lady Luce" (vinha "Senhora", "Senhorita", "Srta.")."""
    com_a_pessoa = re.search(rf"\byour {_NOBREZA_EN}", original, re.IGNORECASE)
    da_pessoa = re.search(rf"\b(?:his|her) {_NOBREZA_EN}", original, re.IGNORECASE)
    if bool(com_a_pessoa) != bool(da_pessoa):
        errado, certo = ("sua", "vossa") if com_a_pessoa else ("vossa", "sua")
        traducao = re.sub(
            rf"\b{errado}(?=\s+{_NOBREZA}\b)", lambda m: _na_caixa_de(m[0], certo), traducao, flags=re.IGNORECASE
        )
    for nome in re.findall(r"\blady\s+([^\W\d_]+)", original, re.IGNORECASE):
        traducao = re.sub(
            rf"\b(?:senhorita|senhora|srta\.?|sra\.?|dama|dona)(?=\s+{nome}\b)",
            lambda m: "LADY" if m[0].isupper() else "Lady", traducao, flags=re.IGNORECASE,
        )
    return traducao


_SEI = r"\bserá que (?:eu )?(?:sei|me pergunto)"  # "I wonder" em dobro
_COM_SUBSTANTIVO = (  # "quais comidas" anda junto; "qual é", "que ele" não
    r"(?:(?:de|com|em|para|por) )?(?:qual|quais|que|quant[oa]s?) "
    r"(?!(?:é|são|foi|foram|era|eram|será|seria|vai|vão|[oa]s?|el[ea]s?|eu|vocês?|nós)\b)\w+"
)
_INTERROGATIVOS = r"o que|quem|aonde|onde|(?:de|com|para|pra|por) (?:onde|quem|que)|como|qual|quais|quando|quanto|at[ée] (?:onde|quando)"
# O que o modelo traduz ao pé da letra e em português é outra coisa: (no original, o que sai, o certo).
_DESDIZER = r"\bt(?:ak(?:e|es|ing)|ook) (?:(?:it|that|this) )?back\b"
_AO_PE_DA_LETRA = [
    (re.compile(original, re.IGNORECASE), re.compile(errado, re.IGNORECASE), certo)
    for original, errado, certo in (
        (r"\bvillas?\b", r"\bvila(s?)\b", r"casa\1 de campo"),
        # "I wonder what he's doing" → "Será que sei o que ele está fazendo"; "I wonder... what was that?" → "Será que...
        # o que foi isso?"
        (r"\bwonder\b", rf"{_SEI} ({_COM_SUBSTANTIVO}|{_INTERROGATIVOS})\b", r"\1 será que"),
        (r"\bwonder\b", rf"{_SEI} se\b", "será que"),
        (r"\bwonder\b", rf"{_SEI} (?:o )?(quão)\b", r"\1"),
        (r"\bwonder what\b", r"\bserá que ([^.?!…]+) o quê(?=\W*$)", r"o que será que \1"),
        (r"\bwonder\b", rf"\bserá que(?:\.{{2,}}|,)\s*({_INTERROGATIVOS})\b", r"\1"),
        (r"\blet (?:go of )?me\b", r"\b((?:solt|larg)(?:a|e|ue|ar)) eu\b(?=\s*(?:[,.!?…]|$))", r"me \1"),
        # "You can't take that back!" → "Você não pode tirar isso de volta!"
        (_DESDIZER, r"\btirar isso de volta\b", "voltar atrás"),
        (_DESDIZER, r"\btir([aeo]) isso de volta\b", r"retir\1 o que disse"),
        (_DESDIZER, r"\btir(ar|[aeo])(?= o que\b)", r"retir\1"),
        (_DESDIZER, r"\bretrato\b", "retiro"),
    )
]


def sem_pe_da_letra(original: str, traducao: str) -> str:
    for no_original, errado, certo in _AO_PE_DA_LETRA:
        if no_original.search(original):
            traducao = errado.sub(lambda m, c=certo: _na_caixa_de(m[0], m.expand(c)), traducao)
    return traducao


def _na_caixa_de(modelo: str, palavra: str) -> str:
    return palavra.upper() if modelo.isupper() else palavra.capitalize() if modelo[0].isupper() else palavra


def sem_hifen_inventado(original: str, traducao: str) -> str:
    """Junta a palavra que o tradutor partiu, imitando a gagueira do original ("SENTI-MENTOS")."""

    def juntar(m: re.Match) -> str:
        inteira, partes = m[1] + m[2], (m[1], m[2])
        partida = frequencia(inteira, "pt") >= 3.5 and min(frequencia(p, "pt") for p in partes) < 3
        return inteira if partida and m[0].lower() not in original.lower() else m[0]

    return re.sub(r"(?<![\w-])([^\W\d_]{3,})-([^\W\d_]{3,})(?![\w-])", juntar, traducao)


def nota_da_opcao(original: str, opcao: str, idioma: str) -> float:
    """Nota de uma opção de tradução: 0 menos os problemas encontrados."""
    nota = 0.0
    nota -= 1.0 if sobrou_sem_traduzir(opcao) else 0.0
    nota -= 0.5 if coisa_a_mais(original, opcao, idioma) else 0.0
    nota -= 0.4 if coisa_a_menos(original, opcao, idioma) else 0.0
    # Travessão de diálogo inventado no meio ("A sério? - Sim.").
    if re.search(r"\s[-–—]\s", opcao) and not re.search(r"\s[-–—]\s", original):
        nota -= 0.5
    if idioma == "en":
        nomes = nomes_do_original(original)
        nota -= 0.3 * len(nomes - {p.lower() for p in palavras(opcao)})
    return nota


def alertas(original: str, traducao: str, idioma: str, glossario: set[str] = frozenset()) -> list[Alerta]:
    """Sinais de que vale conferir a tradução."""
    if not traducao.strip():
        return []
    achados = []
    em_ingles = palavras_em_ingles(original, traducao, idioma, glossario)
    if em_ingles:
        lista = ", ".join(f"“{p}”" for p in em_ingles)
        achados.append(
            Alerta("ingles", f"Ficou em inglês: {lista}. Dá para ensinar a tradução no glossário.", em_ingles)
        )
    if idioma in ("ja", "ko", "zh") and sobrou_sem_traduzir(traducao):
        achados.append(Alerta("sobra", "Ficou um pedaço sem traduzir."))
    if coisa_a_mais(original, traducao, idioma):
        achados.append(Alerta("a_mais", "A tradução parece ter coisa a mais (o tradutor pode ter inventado)."))
    elif coisa_a_menos(original, traducao, idioma):
        achados.append(Alerta("a_menos", "A tradução parece ter pulado um pedaço do original."))
    return achados


def alertas_para_json(lista: list[Alerta]) -> list[dict]:
    return [asdict(a) for a in lista]

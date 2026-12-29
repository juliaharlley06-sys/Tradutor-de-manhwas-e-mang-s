"""Conferência das traduções: acha sinais de tradução errada e ajuda a escolher a melhor opção.

Serve aos dois tradutores. Os sinais viram alertas "Conferir" na revisão:
- "ingles": palavra que ficou em inglês ("O MARQUÊS REAPER");
- "sobra": pedaço em japonês/coreano/chinês que ficou sem traduzir;
- "a_mais": a tradução tem bem mais frases ou palavras que o original (o tradutor inventou);
- "a_menos": a tradução tem bem menos palavras que o original (pulou um pedaço);
- "sentido": traduzindo de volta para o idioma original, ficou bem diferente do texto lido
  (só no tradutor gratuito, que é quem faz a volta, e só do inglês).

O tradutor gratuito também usa `nota_da_opcao` para escolher, entre as várias opções que ele gera,
a que tem menos desses problemas.
"""

import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from app.pipeline.dicionario import frequencia, palavras, parece_ingles, sem_acentos

# Títulos que é comum deixar em inglês nas traduções de manhwa.
_MANTIDAS_EM_INGLES = {"lady", "sir", "miss", "mister", "ok", "okay"}
_ESCRITA_ASIATICA = re.compile(r"[぀-ヿ㐀-鿿가-힯ᄀ-ᇿ]")
_FIM_DE_FRASE = re.compile(r"[.!?…。！？]+")
SEMELHANCA_MINIMA = 0.33  # abaixo disso, a volta ficou diferente demais do original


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


def _frases(texto: str) -> int:
    return len([f for f in _FIM_DE_FRASE.split(texto) if palavras(f)])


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


_PEDACO_DE_FRASE = re.compile(r"[^.!?…]+[.!?…]*")


_PARENTESES = re.compile(r"\s*\([^()]*\)")


def sem_parenteses_inventados(original: str, traducao: str) -> str:
    """O tradutor explica entre parênteses o que não entendeu ("Dash" → "Dash (Dash)", "号の隣人は"
    → "号の隣人は (o número do vizinho)"). Se o original não tem parênteses, eles saem."""
    if "(" in original:
        return traducao
    return _PARENTESES.sub("", traducao).strip() or traducao


_PONTUACAO_NO_FIM = re.compile(r"[.!?…。！？~～\-—–,:;\"'”’)\]]\s*$")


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
    for frase in _PEDACO_DE_FRASE.findall(traducao):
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


def _trigramas(texto: str) -> Counter:
    texto = " " + " ".join(_normal(p) for p in palavras(texto)) + " "
    return Counter(texto[i : i + 3] for i in range(len(texto) - 2))


def semelhanca(a: str, b: str) -> float:
    """0 (nada a ver) a 1 (iguais), comparando pedaços de 3 letras (tolera variações de palavras)."""
    ta, tb = _trigramas(a), _trigramas(b)
    if not ta or not tb:
        return 1.0
    comum = sum((ta & tb).values())
    precisao, cobertura = comum / sum(tb.values()), comum / sum(ta.values())
    return 0.0 if comum == 0 else 2 * precisao * cobertura / (precisao + cobertura)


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


def nota_da_opcao(original: str, opcao: str, nota_do_modelo: float, idioma: str) -> float:
    """Nota de uma opção de tradução: a do próprio tradutor, menos os problemas encontrados."""
    # Palavra que ficou em inglês NÃO tira nota: o tradutor costuma trocá-la por outra errada
    # ("REAPER" virava "CEIA"). Ela vira só um alerta, para a usuária ensinar no glossário.
    nota = nota_do_modelo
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


def alertas(
    original: str,
    traducao: str,
    idioma: str,
    volta: str | None = None,
    glossario: set[str] = frozenset(),
) -> list[Alerta]:
    """Sinais de que vale conferir a tradução. `volta` = tradução de volta para o idioma original."""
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
    # Só no inglês e em frases de 4 palavras ou mais: em japonês/coreano a volta varia demais, e em
    # falas curtas qualquer jeito diferente de dizer ("I will win" × "I'm going to win") pareceria
    # erro. Nesses casos a volta serve só para desempatar as opções.
    if (
        volta is not None
        and idioma == "en"
        and len(palavras(original)) >= 4
        and semelhanca(original, volta) < SEMELHANCA_MINIMA
    ):
        achados.append(Alerta("sentido", f"O sentido pode ter mudado. Traduzindo de volta, ficou: “{volta}”."))
    return achados


def alertas_para_json(lista: list[Alerta]) -> list[dict]:
    return [asdict(a) for a in lista]

"""Importação de vários capítulos de uma vez: uma pasta com uma subpasta (ou um CBZ/ZIP/PDF) por
capítulo, com o número no nome ("Cap 12", "Chapter 012", "12.5", "Vol 2 Ch 15").
"""

import re
from dataclasses import dataclass

from app.pipeline.importacao import ordem_natural

_NUMERO = r"(\d+(?:[.,]\d+)?)"
# "cap 12", "capítulo 12", "chapter 12", "ch.12", "ch 12", "ep 3", "episode 3", "#12".
_COM_PALAVRA = re.compile(
    rf"(?:cap[ií]tulo|cap|chapter|chap|ch|ep(?:is[oó]dio|isode)?|#)\s*[.:_\-]?\s*{_NUMERO}",
    re.IGNORECASE,
)
_QUALQUER = re.compile(_NUMERO)
# Números que não são do capítulo: resolução, ano, volume/temporada.
_NAO_E_CAPITULO = re.compile(
    r"\b\d{3,4}p\b|\b(?:19|20)\d{2}\b(?=\D*$)|\b(?:vol(?:ume)?|v|season|temporada|s)\s*[.:_\-]?\s*\d+",
    re.IGNORECASE,
)
_EXTENSAO = re.compile(r"\.(?:cbz|zip|pdf)$", re.IGNORECASE)


def numero_do_nome(nome: str) -> float | None:
    """Número do capítulo no nome da pasta/arquivo; None se não houver número."""
    nome = _EXTENSAO.sub("", nome.strip())
    achado = _COM_PALAVRA.search(nome)
    if achado is None:
        numeros = _QUALQUER.findall(_NAO_E_CAPITULO.sub(" ", nome))
        if not numeros:
            return None
        texto = numeros[-1]
    else:
        texto = achado.group(1)
    numero = float(texto.replace(",", "."))
    return numero if numero < 100_000 else None


@dataclass
class CapituloDoLote:
    nome: str  # nome da subpasta ou do arquivo
    numero: float
    numero_adivinhado: bool  # o nome não tinha número: veio depois do maior
    repetido: bool  # já existe na obra (ou repete outro do lote): vai ser pulado


def planejar(nomes: list[str], numeros_existentes: set[float]) -> list[CapituloDoLote]:
    """Número de cada capítulo do lote, em ordem crescente. Nomes sem número vão depois do maior
    número (da obra e do lote), na ordem natural dos nomes."""
    com_numero, sem_numero = [], []
    for nome in sorted(nomes, key=ordem_natural):
        numero = numero_do_nome(nome)
        (sem_numero if numero is None else com_numero).append((nome, numero))
    vistos = set(numeros_existentes)
    plano = []
    for nome, numero in sorted(com_numero, key=lambda par: (par[1], ordem_natural(par[0]))):
        plano.append(CapituloDoLote(nome, numero, False, numero in vistos))
        vistos.add(numero)
    proximo = float(int(max(vistos, default=0)) + 1)
    for nome, _ in sem_numero:
        plano.append(CapituloDoLote(nome, proximo, True, False))
        proximo += 1
    return plano

"""A ordem das páginas de um capítulo: o que prova que ela está certa, e o que dá para arrumar sem entender o desenho.

Quando os arquivos chegam (`ao_chegar`), valem a página do site, se ela foi salva junto com as imagens, e os números nos
nomes. Depois de lido o texto, o número impresso na margem de muitos mangás (`pelos_numeros`) e, nas tiras de manhwa, o
desenho cortado que continua na página seguinte (`pelas_emendas`).

Mudar errado é pior do que não mudar: uma página só muda de lugar se, no lugar novo, tudo passa a combinar.
"""

import re
from collections import Counter
from collections.abc import Hashable, Sequence
from itertools import pairwise
from pathlib import Path
from statistics import median
from typing import Protocol, TypeVar
from urllib.parse import unquote

import numpy as np
from bs4 import BeautifulSoup
from PIL import Image

MINIMO = 3  # arquivos: com menos, não há ordem para conferir
REPETIDAS = 5  # com menos, não foi o capítulo inteiro que veio duas vezes


class Arquivo(Protocol):
    nome: str
    dados: bytes
    largura: int
    altura: int


A = TypeVar("A", bound=Arquivo)


def mesma_forma(largura: int, altura: int, comum: float) -> bool:
    """A página tem a proporção das outras do capítulo."""
    return abs(largura / altura / comum - 1) <= 0.12


# ---------- Quando os arquivos chegam ----------

def ao_chegar(arquivos: Sequence[A], paginas_salvas: Sequence[str] = ()) -> tuple[list[A], dict | None]:
    """Os arquivos (que vêm na ordem dos nomes) na ordem das páginas, e o que se sabe dela: {"estado": "certa"} ou
    {"estado": "duvida", "motivo": nomes | faltam | soltas, …}. None = nada diz se está certa."""
    nomes = [_sem_pasta(a.nome) for a in arquivos]
    for html in paginas_salvas:
        lugar = _na_pagina_salva(html, set(nomes))
        if len(lugar) >= max(MINIMO, len(nomes) / 2):
            na_ordem = sorted(zip(arquivos, nomes, strict=True), key=lambda par: lugar.get(par[1], len(lugar)))
            return [a for a, _ in na_ordem], {"estado": "certa"}

    numeros = _numeros_nos_nomes(nomes)
    if numeros is None:
        return list(arquivos), {"estado": "duvida", "motivo": "nomes"} if _ao_acaso(nomes) else _so_na_segunda_vez(arquivos)
    duplas = {i: n for i, nome in enumerate(nomes) if numeros[i] is None and (n := _dupla(nome)) is not None}
    numeros = [duplas.get(i, n) for i, n in enumerate(numeros)]
    vieram = {n for n in numeros if n is not None} | {n + 1 for n in duplas.values()}
    faltam = sorted(set(range(min(vieram), max(vieram))) - vieram)
    # A mesma imagem pode ter vindo duas vezes, e só uma delas com o número.
    de_cada = {a.dados: n for a, n in reversed(list(zip(arquivos, numeros, strict=True))) if n is not None}
    for a, nome in zip(arquivos, nomes, strict=True):
        if _CAPA.search(nome) or any(n != nome and n.startswith(nome) for n in nomes):
            de_cada.setdefault(a.dados, min(vieram) - 1)  # "imagem", "imagem (1)", "imagem (2)"…: a sem número é a primeira
    comum = median(a.largura / a.altura for a in arquivos if a.dados in de_cada)
    soltas = {a.dados for a in arquivos if a.dados not in de_cada and mesma_forma(a.largura, a.altura, comum)}
    so_uma_cabe = len(faltam) == len(soltas) == 1
    if so_uma_cabe:
        de_cada[soltas.pop()] = faltam.pop()
    lugares = [de_cada.get(a.dados, max(vieram) + 1) if n is None else n for a, n in zip(arquivos, numeros, strict=True)]
    na_ordem = [a for _, a in sorted(zip(lugares, arquivos, strict=True), key=lambda par: par[0])]
    if not faltam:
        sabe = (None if so_uma_cabe else _so_na_segunda_vez(arquivos)) or {"estado": "certa"}
    elif soltas:
        sabe = {"estado": "duvida", "motivo": "soltas", "quantas": len(soltas)}
    else:
        sabe = {"estado": "duvida", "motivo": "faltam", "quantas": len(faltam)}
    return na_ordem, sabe


_CAPA = re.compile(r"(?<![a-z])(?:capa|cover)(?![a-z])", re.IGNORECASE)


def _sem_pasta(nome: str) -> str:
    """O nome do arquivo, sem a pasta e sem a extensão."""
    return re.sub(r"\.\w{1,5}$", "", nome.replace("\\", "/").rsplit("/", 1)[-1])


def _na_pagina_salva(html: str, nomes: set[str]) -> dict[str, int]:
    """O lugar de cada arquivo na página que ela salvou do navegador ("Salvar como"), que fica ao lado da pasta com as
    imagens."""
    lugar: dict[str, int] = {}
    for imagem in BeautifulSoup(html, "html.parser").find_all("img"):
        for valor in imagem.attrs.values():
            nome = _sem_pasta(unquote(str(valor).split("?")[0]))
            if nome in nomes:
                lugar.setdefault(nome, len(lugar))
                break
    return lugar


def _dupla(nome: str) -> int | None:
    """O primeiro número de um arquivo que traz duas páginas ("12-13.jpg")."""
    achado = re.search(r"(?<!\d)(\d+)\s*[-_+&]\s*(\d+)$", nome)
    return int(achado[1]) if achado and int(achado[2]) == int(achado[1]) + 1 else None


def _numeros_nos_nomes(nomes: Sequence[str]) -> list[int | None] | None:
    """O número da página em cada nome ("12-a8f3", "Cap 3 - 012", "ch3_012_final"): o que tem o mesmo texto em volta nos
    outros nomes e forma com os deles uma sequência quase sem buracos."""
    jeitos: dict[tuple, dict[int, int]] = {}  # o texto em volta de um número → em cada nome, o número
    for i, nome in enumerate(nomes):
        for achado in re.finditer(r"\d+", nome):
            antes, depois = nome[: achado.start()], nome[achado.end() :]
            for jeito in (("depois de", antes, depois[:1]), ("antes de", antes[-1:], depois)):
                jeitos.setdefault(jeito, {}).setdefault(i, int(achado[0]))
    for numeros in sorted(jeitos.values(), key=len, reverse=True):
        diferentes = set(numeros.values())
        if len(numeros) < 0.4 * len(nomes):
            break
        sem_repetir = len(diferentes) >= max(MINIMO, 0.9 * len(numeros))
        if sem_repetir and max(diferentes) - min(diferentes) < 1.25 * len(diferentes):
            return [numeros.get(i) for i in range(len(nomes))]
    return None


def _so_na_segunda_vez(arquivos: Sequence[Arquivo]) -> dict | None:
    comum = median(a.largura / a.altura for a in arquivos)
    soltas = [arquivos[i] for i in soltas_entre_as_repetidas([a.dados for a in arquivos])]
    quantas = sum(mesma_forma(a.largura, a.altura, comum) for a in soltas)
    return {"estado": "duvida", "motivo": "soltas", "quantas": quantas} if quantas else None


def soltas_entre_as_repetidas(imagens: Sequence[Hashable]) -> list[int]:
    """Às vezes o navegador guarda o capítulo inteiro duas vezes, a segunda embaralhada. Uma página que só veio na segunda
    (na primeira ainda não tinha carregado) ficou no meio das repetidas: o lugar dela na história ninguém sabe."""
    vezes, vistas = Counter(imagens), set()
    repetidas = [i for i, imagem in enumerate(imagens) if imagem in vistas or vistas.add(imagem)]
    if len(repetidas) < REPETIDAS or len(repetidas) < (len(imagens) - repetidas[0]) / 2:
        return []
    return [i for i in range(repetidas[0], len(imagens)) if vezes[imagens[i]] == 1]


def _ao_acaso(nomes: Sequence[str]) -> bool:
    """Nomes como "9f8a3c2e": a ordem alfabética deles não quer dizer nada."""
    misturados = [n for n in nomes if len(n) >= 8 and re.search(r"\d", n) and re.search(r"[a-z]", n, re.IGNORECASE)]
    sem_os_numeros = {re.sub(r"\d+", "", n) for n in misturados}
    return len(nomes) >= MINIMO and len(sem_os_numeros) >= 0.8 * len(nomes)


# ---------- Depois de lido o texto: o número impresso em cada página ----------

NUMERADAS = 6  # páginas em ordem: com menos, os números podem ser coincidência
_NUMERO_SOLTO = re.compile(r"^(\d{1,4})(?!\S)|(?<!\S)(\d{1,4})$")


def numero_impresso(linhas: Sequence[dict], altura: int) -> int | None:
    """O número da página, na margem de baixo ou de cima. `linhas`: as lidas nela (ver `Bloco.linhas_json`)."""
    achados: set[int] = set()
    for linha in linhas:
        if not linha.get("caixa") or linha.get("confianca", 0) < 0.7:
            continue
        alto, baixo = min(y for _, y in linha["caixa"]) / altura, max(y for _, y in linha["caixa"]) / altura
        numero = _NUMERO_SOLTO.search((linha.get("texto") or "").strip(" .-–—~*•|"))
        if numero and baixo - alto < 0.05 and not 0.06 < (alto + baixo) / 2 < 0.92:
            achados.add(int(numero[1] or numero[2]))
    primeiro = min(achados, default=0)
    return primeiro if achados and achados <= {primeiro, primeiro + 1} else None  # a página dupla tem dois


def pelos_numeros(numeros: Sequence[int | None], papel: Sequence[int]) -> list[int] | None:
    """A ordem certa das páginas (as posições de hoje), pelo número impresso em cada uma (None = não tem). `papel`: quantas
    páginas de papel há em cada imagem (2 na página dupla). Devolve None se os números não provam nada."""
    firmes = _ja_em_ordem(numeros)
    fora = [i for i, n in enumerate(numeros) if n is not None and i not in firmes]
    if len(firmes) < NUMERADAS or len(fora) > len(firmes) / 4:
        return None
    ordem = [i for i in range(len(numeros)) if i not in fora]

    def vagas(a: int, b: int) -> int:
        """Quantas páginas faltam entre estas duas: a conta dos números menos as que já estão ali."""
        return numeros[b] - numeros[a] - sum(papel[i] for i in ordem[ordem.index(a) : ordem.index(b)])

    def das_de_fora(a: int, b: int) -> int:
        return sum(papel[i] for i in fora if numeros[a] < numeros[i] < numeros[b])

    if sum(vagas(a, b) == das_de_fora(a, b) for a, b in pairwise(firmes)) < 0.8 * (len(firmes) - 1):
        return None  # não são números de página
    for i in fora:
        antes = max((f for f in firmes if f < i), default=None)
        depois = min((f for f in firmes if f > i), default=None)
        if antes is not None and depois is not None and vagas(antes, depois) - das_de_fora(antes, depois) >= papel[i]:
            # Cabe onde está, e a vaga não é de nenhuma outra: o número é que foi mal lido.
            ordem.insert(ordem.index(antes) + 1 + sum(antes < o < i for o in ordem), i)
            continue
        # No lugar que o número dela diz, contando a partir de qualquer uma das firmes, ela tem de caber.
        lugar = next((k for k in range(len(ordem) + 1) if _combina([*ordem[:k], i, *ordem[k:]], i, firmes, numeros, papel)), None)
        if lugar is None:
            return None
        ordem.insert(lugar, i)
        firmes = [f for f in ordem if f in firmes or f == i]
    return ordem


def _combina(ordem: list[int], nova: int, firmes: list[int], numeros: Sequence[int | None], papel: Sequence[int]) -> bool:
    """Com a página neste lugar, a conta das páginas até as duas firmes vizinhas dela dá certo com os números?"""
    lugar = ordem.index(nova)
    antes = next((k for k in range(lugar - 1, -1, -1) if ordem[k] in firmes), None)
    depois = next((k for k in range(lugar + 1, len(ordem)) if ordem[k] in firmes), None)
    conta_antes = antes is None or numeros[nova] - numeros[ordem[antes]] == sum(papel[i] for i in ordem[antes:lugar])
    conta_depois = depois is None or numeros[ordem[depois]] - numeros[nova] >= sum(papel[i] for i in ordem[lugar:depois])
    return conta_antes and conta_depois and not antes is depois is None


def quantas_mudaram(ordem: Sequence[int]) -> int:
    """Quantas páginas saem do lugar com esta ordem."""
    return len(ordem) - len(_ja_em_ordem(ordem))


def _ja_em_ordem(numeros: Sequence[int | None]) -> list[int]:
    """As posições da maior sequência de números que só cresce."""
    melhor: dict[int, list[int]] = {}
    for i, n in enumerate(numeros):
        if n is not None:
            melhor[i] = max((s for j, s in melhor.items() if numeros[j] < n), key=len, default=[]) + [i]
    return max(melhor.values(), key=len, default=[])


# ---------- Depois de lido o texto: o desenho cortado que continua na tira seguinte ----------

EMENDAS = 3  # com menos, não dá para dizer que o capítulo inteiro está em ordem
_COM_DESENHO = 8.0  # quanto as cores de uma linha de pontos variam, para não ser só um fundo liso
_DIFERENCA = 10.0
_PARECIDAS = 0.95


def pontas(caminho: Path) -> tuple[np.ndarray, np.ndarray]:
    """A primeira e a última linha de pontos da imagem."""
    with Image.open(caminho) as imagem:
        largura, altura = imagem.size
        linhas = [imagem.crop((0, y, largura, y + 1)).convert("RGB") for y in (0, altura - 1)]
    primeira, ultima = (np.asarray(x.resize((256, 1), Image.Resampling.BOX))[0].astype(float) for x in linhas)
    return primeira, ultima


def pelas_emendas(das_paginas: Sequence[tuple[np.ndarray, np.ndarray]]) -> list[int] | None:
    """A ordem certa das tiras (as posições de hoje), onde o desenho de uma continua na outra. Devolve None se quase não há
    desenho cortado, e [] se elas estão fora de ordem e não dá para saber qual é a certa."""
    comecos = {j: comeco for j, (comeco, _) in enumerate(das_paginas) if _tem_desenho(comeco)}
    fins = {i: fim for i, (_, fim) in enumerate(das_paginas) if _tem_desenho(fim)}
    segue: dict[int, int] = {}
    for i, fim in fins.items():
        continua = [j for j, comeco in comecos.items() if j != i and _emendam(fim, comeco)]
        if len(continua) == 1:
            segue[i] = continua[0]
    vezes = Counter(segue.values())
    segue = {i: j for i, j in segue.items() if vezes[j] == 1}
    hoje = list(range(len(das_paginas)))
    if all(j == i + 1 for i, j in segue.items()):
        return hoje if len(segue) >= EMENDAS else None

    ordem = hoje
    for corrente in _correntes(segue):
        no_lugar = _ja_em_ordem(corrente)
        fora = len(corrente) - len(no_lugar)
        if fora >= len(no_lugar) or fora > len(hoje) / 5:
            return []  # não dá para saber quais delas é que estão no lugar
        comeco = ordem.index(corrente[no_lugar[0]])
        outras = [i for i in ordem if i not in corrente]
        lugar = sum(i not in corrente for i in ordem[:comeco])
        ordem = [*outras[:lugar], *corrente, *outras[lugar:]]
    return ordem


def _tem_desenho(linha: np.ndarray) -> bool:
    return np.abs(linha - np.median(linha, axis=0)).mean() >= _COM_DESENHO


def _emendam(fim: np.ndarray, comeco: np.ndarray) -> bool:
    a, b = fim - fim.mean(0), comeco - comeco.mean(0)
    parecidas = (a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-9)
    return np.abs(fim - comeco).mean() <= _DIFERENCA and parecidas >= _PARECIDAS


def _correntes(segue: dict[int, int]) -> list[list[int]]:
    """As sequências de páginas que se emendam uma na outra."""
    correntes = []
    for comeco in segue.keys() - set(segue.values()):
        corrente = [comeco]
        while corrente[-1] in segue:
            corrente.append(segue[corrente[-1]])
        correntes.append(corrente)
    return correntes

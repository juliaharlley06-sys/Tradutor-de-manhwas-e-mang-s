"""Reconhecimento de texto (OCR) das páginas.

Usa o RapidOCR (modelos PP-OCR em ONNX, leves para rodar na CPU):
- Detecção: PP-OCRv6 (serve para todos os idiomas).
- Leitura: PP-OCRv6 para japonês, chinês e inglês; PP-OCRv5 coreano para coreano.

O OCR encontra *linhas* de texto; aqui elas são agrupadas em *blocos* (um balão ou uma
área de texto) e colocadas na ordem de leitura.

Os modelos são baixados da internet na primeira vez que cada idioma é usado.
"""

import math
import re
import threading
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from PIL import Image

from app.pipeline.dicionario import frequencia, palavras
from app.pipeline.falas_curtas import e_som_desenhado
from app.pipeline.importacao import ErroImportacao
from app.pipeline.marcas import de_outra_escrita
from app.pipeline.ordem_leitura import e_tira, ordenar

IDIOMAS = {
    "ja": "japonês",
    "ko": "coreano",
    "zh": "chinês",
    "en": "inglês",
}

# Idiomas escritos sem espaço entre as palavras.
_SEM_ESPACO = {"ja", "zh"}

# Páginas muito altas (tiras de manhwa) são lidas em pedaços sobrepostos.
_SOBREPOSICAO = 0.15
_CONFIANCA_MINIMA = 0.5
BEM_LIDO = 0.9  # média de confiança das letras


@dataclass
class Linha:
    texto: str
    confianca: float
    # Quatro cantos [[x, y], ...] no sistema de coordenadas da página inteira.
    caixa: list[list[float]]

    @property
    def x0(self) -> float:
        return min(p[0] for p in self.caixa)

    @property
    def y0(self) -> float:
        return min(p[1] for p in self.caixa)

    @property
    def x1(self) -> float:
        return max(p[0] for p in self.caixa)

    @property
    def y1(self) -> float:
        return max(p[1] for p in self.caixa)

    @property
    def largura(self) -> float:
        return self.x1 - self.x0

    @property
    def altura(self) -> float:
        return self.y1 - self.y0

    @property
    def vertical(self) -> bool:
        return self.altura > 1.5 * self.largura and len(self.texto) > 1

    @property
    def espessura(self) -> float:
        """Altura da letra: a menor dimensão da linha. Numa linha inclinada, o retângulo em volta é bem mais alto que ela."""
        return min(math.dist(*self.caixa[:2]), math.dist(*self.caixa[1:3]))

    @property
    def comprimento(self) -> float:
        return max(math.dist(*self.caixa[:2]), math.dist(*self.caixa[1:3]))

    @property
    def inclinacao(self) -> float:
        """Em graus, pelo lado de cima da caixa."""
        return (_angulo(*self.caixa[:2]) + 90) % 180 - 90

    @property
    def mede_inclinacao(self) -> bool:
        """Numa palavra curta a inclinação da caixa balança alguns graus."""
        comprimento, altura = math.dist(*self.caixa[:2]), math.dist(*self.caixa[1:3])
        return comprimento >= 2 * altura and sum(map(str.isalpha, self.texto)) >= 3

    @property
    def em_pe(self) -> bool:
        """O leitor deita esta caixa antes de ler (a conta é a dele)."""
        return math.dist(*self.caixa[1:3]) >= 1.5 * math.dist(*self.caixa[:2])

    @property
    def direcao(self) -> float:
        """Para onde a escrita segue, em graus (0 = reta, positivo = descendo). Com o nosso alfabeto, a linha em pé é uma
        palavra girada, e a caixa começa onde ela diz (ver `_ler_de_baixo_para_cima`); em japonês é uma coluna de letras
        direitas."""
        if self.em_pe and re.search("[A-Za-z]", self.texto):
            return _angulo(*self.caixa[1:3])
        return self.inclinacao


def _angulo(de: list[float], ate: list[float]) -> float:
    return math.degrees(math.atan2(ate[1] - de[1], ate[0] - de[0]))


@dataclass
class BlocoDetectado:
    x: int
    y: int
    largura: int
    altura: int
    texto: str
    confianca: float
    vertical: bool
    linhas: list[Linha] = field(default_factory=list)


# ---------- Agrupamento e ordem (sem dependência do modelo, fácil de testar) ----------

LETRA_PARECIDA = 1.65  # quantas vezes a letra de uma linha pode ser maior que a da outra
PERTO = 0.75  # distância entre duas linhas do mesmo texto, em alturas de letra
MENOR_TORTA = 6.0  # graus; com menos, a caixa de uma linha reta balança


def _se_tocam(a: Linha, b: Linha) -> bool:
    """Duas linhas pertencem ao mesmo bloco se estão próximas e têm letras de tamanho parecido. Os retângulos em volta de
    duas palavras tortas se encostam mesmo quando elas estão longe, e dois sons desenhados viravam um: aí a distância é
    medida também na inclinação delas."""
    ea, eb = a.espessura, b.espessura
    if max(ea, eb) > LETRA_PARECIDA * min(ea, eb):
        return False
    margem = PERTO * min(ea, eb)
    if a.x1 + margem < b.x0 or b.x1 + margem < a.x0 or a.y1 + margem < b.y0 or b.y1 + margem < a.y0:
        return False
    if _outra_direcao(a, b):
        return False
    direcao = max(a, b, key=lambda l: l.comprimento).direcao
    if min(abs(direcao), abs(90 - abs(direcao)), 180 - abs(direcao)) < MENOR_TORTA:
        return True
    (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = (_girada(l, direcao) for l in (a, b))
    return not (ax1 + margem < bx0 or bx1 + margem < ax0 or ay1 + margem < by0 or by1 + margem < ay0)


def _outra_direcao(a: Linha, b: Linha) -> bool:
    """Dois sons desenhados lado a lado, cada um para um lado. A caixa de uma palavra curta balança mais, e a de uma ou
    duas letras só diz alguma coisa se for bem comprida ("HAAA" em pé, lido "HA")."""
    if any(l.comprimento < (1.25 if len(l.texto) >= 3 else 2) * l.espessura for l in (a, b)):
        return False
    diferenca = abs(a.direcao - b.direcao) % 180
    return min(diferenca, 180 - diferenca) > (OUTRA_INCLINACAO if a.mede_inclinacao and b.mede_inclinacao else OUTRA_INCLINACAO_CURTA)


def _girada(linha: Linha, inclinacao: float) -> tuple[float, float, float, float]:
    """Esquerda, alto, direita e pé da linha, vista com o texto na horizontal."""
    cos, sen = math.cos(math.radians(inclinacao)), math.sin(math.radians(inclinacao))
    xs = [x * cos + y * sen for x, y in linha.caixa]
    ys = [y * cos - x * sen for x, y in linha.caixa]
    return min(xs), min(ys), max(xs), max(ys)


def _grupos(linhas: list[Linha]) -> list[list[Linha]]:
    """As linhas que se tocam, direto ou por meio de outras."""
    pai = list(range(len(linhas)))

    def raiz(i: int) -> int:
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i

    for i in range(len(linhas)):
        for j in range(i + 1, len(linhas)):
            if _se_tocam(linhas[i], linhas[j]):
                pai[raiz(i)] = raiz(j)

    grupos: dict[int, list[Linha]] = {}
    for i, linha in enumerate(linhas):
        grupos.setdefault(raiz(i), []).append(linha)
    return list(grupos.values())


def agrupar_em_blocos(linhas: list[Linha], idioma: str) -> list[BlocoDetectado]:
    """Junta linhas próximas em blocos e devolve os blocos na ordem de leitura."""
    blocos = [_montar_bloco(parte, idioma) for grupo in _grupos(linhas) for parte in separar_baloes(grupo, idioma)]
    return ordenar(blocos, da_direita=idioma == "ja")


# ---------- Balões encostados ----------
# Dois balões vizinhos ficam a poucos pixels um do outro (às vezes grudados, ou são os dois lados de um
# balão só), e em cima da fala há sons desenhados. Pela distância, as linhas viravam um bloco só, e o
# texto saía misturado ("You Sus- should picious probably be people?"). O que os separa é que num balão
# o texto fica empilhado: as linhas têm a mesma inclinação, o mesmo eixo e quase toda a largura em comum.
# Limites medidos nos 8.480 blocos de 2+ linhas da biblioteca (dez/2026), olhando os casos duvidosos na página.
# Os blocos já lidos antes disso são separados ao abrir o app (manutencao.rever_textos_lidos).

OUTRA_INCLINACAO = 12.0  # graus
OUTRA_INCLINACAO_CURTA = 15.0  # entre palavras curtas
POUCA_LARGURA_EM_COMUM = 0.45  # da largura do grupo mais estreito
OUTRO_EIXO = 2.2  # distância entre os meios, em alturas de letra

_LETRA_NO_LUGAR_DO_NUMERO = str.maketrans("1058", "IOSS")
_SO_PONTUACAO = re.compile(r"[\s.,!?…~♥♡★☆♪-]*")


def separar_baloes(linhas: list[Linha], idioma: str) -> list[list[Linha]]:
    """Separa um grupo de linhas próximas em textos, um por balão."""
    for dividir in (lambda ls: _o_que_nao_e_da_fala(ls, idioma), _por_inclinacao, _dividir_em_duas_colunas, _em_diagonal):
        partes = dividir(linhas)
        if partes is not None:  # sem o que saiu, o resto pode não se tocar mais
            return [texto for parte in partes for grupo in _grupos(parte) for texto in separar_baloes(grupo, idioma)]
    return [linhas]


def _o_que_nao_e_da_fala(linhas: list[Linha], idioma: str) -> list[list[Linha]] | None:
    """Japonês desenhado numa página em inglês, rabisco lido como letra e sons: cada som é um texto, no seu lugar e com a
    sua inclinação. Um som que também pode ser uma palavra da fala ("PULL") só sai do meio dela se estiver repetido
    ("SNEER", "SNEER") ou com outra letra ("Haa" em volta de uma fala em maiúsculas)."""
    japones = [l for l in linhas if de_outra_escrita(l.texto, idioma)]
    if japones:
        resto = [l for l in linhas if not de_outra_escrita(l.texto, idioma)]
        return [japones, resto] if resto else None
    if idioma != "en" or len(linhas) < 2:
        return None
    fora = {i for i, l in enumerate(linhas) if _rabisco(l)}
    sons = {i: l.texto.lower() for i, l in enumerate(linhas) if i not in fora and e_som_desenhado(l.texto)}
    fala = [l.texto.isupper() for i, l in enumerate(linhas) if i not in fora and i not in sons and not _SO_PONTUACAO.fullmatch(l.texto)]
    vezes, maiusculas = Counter(sons.values()), sum(fala) > len(fala) / 2
    for i, som in sons.items():
        if (len(sons) > 1 if not fala else vezes[som] > 1 or linhas[i].texto.isupper() != maiusculas):
            fora.add(i)
    if not fora:
        return None
    resto = [l for i, l in enumerate(linhas) if i not in fora]
    return [*([linhas[i]] for i in fora), *([resto] if resto else [])]


def _rabisco(linha: Linha) -> bool:
    """Um coração lido como "B", fios de cabelo lidos como "My"."""
    if not 1 <= sum(map(str.isalnum, linha.texto)) <= 2 or linha.confianca >= 0.7:
        return False
    palavra = re.sub(r"\W", "", linha.texto).translate(_LETRA_NO_LUGAR_DO_NUMERO)
    return linha.confianca < 0.6 or len(palavra) < 2 or frequencia(palavra, "en") < 5


def _por_inclinacao(linhas: list[Linha]) -> tuple[list[Linha], list[Linha]] | None:
    """Um salto na inclinação das linhas: um som desenhado em cima da fala, ou um balão torto ao lado de outro."""
    medidas = sorted(l.inclinacao for l in linhas if l.mede_inclinacao)
    salto, limite = max(((b - a, (a + b) / 2) for a, b in zip(medidas, medidas[1:])), default=(0.0, 0.0))
    if salto < OUTRA_INCLINACAO:
        return None
    return [l for l in linhas if l.inclinacao < limite], [l for l in linhas if l.inclinacao >= limite]


def _em_diagonal(linhas: list[Linha]) -> tuple[list[Linha], list[Linha]] | None:
    """Dois grupos quase sem largura em comum (balões em diagonal, um som ao lado da fala), ou um embaixo do
    outro, cada um centralizado num eixo bem longe do outro (texto solto no pé de um balão)."""
    if len(linhas) < 2 or any(l.vertical for l in linhas):
        return None
    faixas = _endireitar(linhas)
    por_altura = _divisoes(sorted(faixas, key=lambda f: f.y))
    melhor = min(
        (*_divisoes(sorted(faixas, key=lambda f: f.x0)), *_divisoes(sorted(faixas, key=lambda f: f.x1)), *por_altura),
        key=lambda d: _largura_em_comum(*d),
    )
    if _largura_em_comum(*melhor) > POUCA_LARGURA_EM_COMUM:
        espessura = sorted(l.espessura for l in linhas)[len(linhas) // 2]
        melhor = max(por_altura, key=lambda d: _distancia_dos_eixos(*d, espessura))
        if _distancia_dos_eixos(*melhor, espessura) < OUTRO_EIXO:
            return None
    um, outro = ([f.linha for f in parte] for parte in melhor)
    if any(all(_SO_PONTUACAO.fullmatch(l.texto) for l in parte) for parte in (um, outro)):
        return None  # "WHAT" + "?!" é uma fala só
    return um, outro


class _Faixa(NamedTuple):
    """Uma linha vista com o texto na horizontal: de x0 a x1, com o meio na altura y."""

    x0: float
    x1: float
    y: float
    linha: Linha


def _endireitar(linhas: list[Linha]) -> list[_Faixa]:
    inclinacoes = sorted(l.inclinacao for l in linhas if l.mede_inclinacao)
    inclinacao = inclinacoes[len(inclinacoes) // 2] if inclinacoes else 0.0
    faixas = []
    for linha in linhas:
        x0, y0, x1, y1 = _girada(linha, inclinacao)
        faixas.append(_Faixa(x0, x1, (y0 + y1) / 2, linha))
    return faixas


def _de_cima_para_baixo(linhas: list[Linha]) -> list[Linha]:
    """As linhas na ordem, com o texto na horizontal. Numa letra que balança o leitor pega palavra por palavra, e as da
    mesma linha vão da esquerda para a direita ("The look in / Marquis Tristan's", e não "look The Tristan's Marquis")."""
    fileiras: list[list[_Faixa]] = []
    for faixa in sorted(_endireitar(linhas), key=lambda f: (f.y, f.x0)):
        if fileiras and faixa.y - fileiras[-1][0].y < 0.5 * min(f.linha.espessura for f in (faixa, *fileiras[-1])):
            fileiras[-1].append(faixa)
        else:
            fileiras.append([faixa])
    em_ordem: list[_Faixa] = []
    for fileira in fileiras:
        lado_a_lado = sorted(fileira, key=lambda f: f.x0)
        seguidas = all(
            -0.5 * min(b.x1 - b.x0, a.x1 - a.x0) < b.x0 - a.x1 < 0.8 * min(a.linha.espessura, b.linha.espessura)
            for a, b in zip(lado_a_lado, lado_a_lado[1:])
        )
        em_ordem += lado_a_lado if seguidas else fileira
    return [f.linha for f in em_ordem]


def _divisoes(em_ordem: list[_Faixa]) -> list[tuple[list[_Faixa], list[_Faixa]]]:
    return [(em_ordem[:i], em_ordem[i:]) for i in range(1, len(em_ordem))]


def _largura_em_comum(a: list[_Faixa], b: list[_Faixa]) -> float:
    """Parte da largura do grupo mais estreito que o outro também ocupa (negativa: há um vão entre eles)."""
    (a0, a1), (b0, b1) = ((min(f.x0 for f in g), max(f.x1 for f in g)) for g in (a, b))
    return (min(a1, b1) - max(a0, b0)) / max(1.0, min(a1 - a0, b1 - b0))


def _distancia_dos_eixos(a: list[_Faixa], b: list[_Faixa], espessura: float) -> float:
    """Distância entre os meios de dois grupos centralizados, em alturas de letra. 0 se algum não é centralizado
    ou se os dois começam (ou terminam) no mesmo lugar: aí é um texto só, alinhado de um lado."""

    def meio(valores: list[float]) -> float:
        return sorted(valores)[len(valores) // 2]

    eixos = []
    for grupo in (a, b):
        meios = [(f.x0 + f.x1) / 2 for f in grupo]
        eixos.append(meio(meios))
        if max(abs(m - eixos[-1]) for m in meios) > 0.35 * espessura:
            return 0.0
    for lado in ("x0", "x1"):
        if abs(meio([getattr(f, lado) for f in a]) - meio([getattr(f, lado) for f in b])) < 0.8 * espessura:
            return 0.0
    return abs(eixos[0] - eixos[1]) / espessura


def _dividir_em_duas_colunas(linhas: list[Linha]) -> tuple[list[Linha], list[Linha]] | None:
    """Duas colunas de pelo menos 2 linhas cada, lado a lado (mesma altura na página), sem largura
    em comum. Uma linha que o OCR leu atravessando os dois balões ("away such a you wore", quando
    as frases ficam na mesma altura) é cortada no espaço entre as palavras mais perto do vão."""
    if len(linhas) < 4 or sum(1 for l in linhas if l.vertical) > len(linhas) / 2:
        return None
    espessura = sorted(l.espessura for l in linhas)[len(linhas) // 2]
    folga = 0.25 * espessura
    melhor: tuple[int, float, float, list[Linha], list[Linha], list[Linha]] | None = None
    for limite in sorted({l.x1 for l in linhas}):
        esquerda = [l for l in linhas if l.x1 <= limite + folga]
        corte_esq = max(l.x1 for l in esquerda)
        resto = [l for l in linhas if l.x1 > limite + folga]
        direita = [l for l in resto if l.x0 >= corte_esq - folga]
        meio = [l for l in resto if l.x0 < corte_esq - folga]
        if len(esquerda) < 2 or len(direita) < 2:
            continue
        corte_dir = min(l.x0 for l in direita)
        if not _lado_a_lado(esquerda, direita):
            continue
        # Balões em diagonal: a linha comprida do pé (ou do topo) de um balão passa por baixo do
        # outro, mas fica fora da altura dele. Vai para o lado onde está o meio dela. Também a que só
        # passa um pouquinho para o lado do outro.
        sobra = []
        for linha in meio:
            centro, pouquinho = (linha.x0 + linha.x1) / 2, 0.1 * linha.largura
            if centro > corte_esq and (corte_esq - linha.x0 < pouquinho or _fora_da_altura(linha, esquerda, folga)):
                direita.append(linha)
            elif centro < corte_dir and (linha.x1 - corte_dir < pouquinho or _fora_da_altura(linha, direita, folga)):
                esquerda.append(linha)
            else:
                sobra.append(linha)
        meio = sobra
        if meio:
            # Só com um vão de verdade entre as colunas, e cada linha do meio passando de um lado
            # ao outro do vão (senão não é o caso dos balões grudados).
            # Com três ou mais linhas de cada lado, e poucas atravessando, basta que elas não se invadam.
            vao = -0.1 if min(len(esquerda), len(direita)) >= 3 * len(meio) else 0.5
            if corte_dir - corte_esq < vao * espessura or len(meio) > (len(esquerda) + len(direita)) / 2:
                continue
            if any(l.x0 >= corte_esq or l.x1 <= corte_dir for l in meio):
                continue
        # Melhor: sem linha para cortar e com o maior vão entre as colunas.
        nota = (0 if meio else 1, corte_dir - corte_esq)
        if melhor is None or nota > melhor[:2]:
            melhor = (*nota, (corte_esq + corte_dir) / 2, esquerda, direita, meio)
    if melhor is None:
        return None
    _, _, corte, esquerda, direita, meio = melhor
    for linha in meio:
        pedacos = _cortar_linha(linha, corte)
        if pedacos is None:
            return None
        esquerda.append(pedacos[0])
        direita.append(pedacos[1])
    return esquerda, direita


def _lado_a_lado(a: list[Linha], b: list[Linha]) -> bool:
    """As duas colunas ocupam a mesma altura da página (pelo menos metade da menor)."""
    ay0, ay1 = min(l.y0 for l in a), max(l.y1 for l in a)
    by0, by1 = min(l.y0 for l in b), max(l.y1 for l in b)
    return min(ay1, by1) - max(ay0, by0) >= 0.5 * min(ay1 - ay0, by1 - by0)


def _fora_da_altura(linha: Linha, coluna: list[Linha], folga: float) -> bool:
    """A linha fica toda abaixo ou toda acima da coluna."""
    return linha.y0 >= max(l.y1 for l in coluna) - folga or linha.y1 <= min(l.y0 for l in coluna) + folga


def _cortar_linha(linha: Linha, x: float) -> tuple[Linha, Linha] | None:
    """Corta uma linha horizontal em x, no espaço entre palavras mais perto da posição
    proporcional (as letras têm larguras parecidas). None se não houver espaço por perto."""
    texto = linha.texto
    posicao = (x - linha.x0) / linha.largura * len(texto)
    espacos = [i for i, c in enumerate(texto) if c == " "]
    if not espacos:
        return None
    i = min(espacos, key=lambda e: abs(e - posicao))
    if abs(i - posicao) > max(2.0, 0.15 * len(texto)):
        return None
    antes, depois = texto[:i].strip(), texto[i + 1 :].strip()
    if not antes or not depois:
        return None
    y0, y1 = linha.y0, linha.y1
    return (
        Linha(antes, linha.confianca, [[linha.x0, y0], [x, y0], [x, y1], [linha.x0, y1]]),
        Linha(depois, linha.confianca, [[x, y0], [linha.x1, y0], [linha.x1, y1], [x, y1]]),
    )


def confianca_do_texto(linhas: list[Linha]) -> float:
    """A da pior linha. Mas uma linha mal lida num balão bem lido não faz dele um desenho (`limpeza.parece_desenho`):
    aí vale a média das letras."""
    pior = min(l.confianca for l in linhas)
    media = sum(l.confianca * len(l.texto) for l in linhas) / max(1, sum(len(l.texto) for l in linhas))
    return round(media if pior < 0.7 and media >= BEM_LIDO else pior, 3)


def _montar_bloco(linhas: list[Linha], idioma: str) -> BlocoDetectado:
    verticais = sum(1 for l in linhas if l.vertical)
    vertical = verticais > len(linhas) / 2
    if vertical:
        # Colunas verticais (japonês/chinês) são lidas da direita para a esquerda, como as palavras giradas de cima para
        # baixo. De baixo para cima, é ao contrário.
        sobem = sum(l.direcao < -45 for l in linhas) > len(linhas) / 2
        linhas = sorted(linhas, key=lambda l: (l.x0 + l.x1) * (1 if sobem else -1))
    else:
        linhas = _de_cima_para_baixo(linhas)
    separador = "" if idioma in _SEM_ESPACO else " "
    x0 = min(l.x0 for l in linhas)
    y0 = min(l.y0 for l in linhas)
    x1 = max(l.x1 for l in linhas)
    y1 = max(l.y1 for l in linhas)
    return BlocoDetectado(
        x=int(x0),
        y=int(y0),
        largura=int(round(x1 - x0)),
        altura=int(round(y1 - y0)),
        texto=separador.join(l.texto for l in linhas),
        confianca=confianca_do_texto(linhas),
        vertical=vertical,
        linhas=linhas,
    )


def remover_repetidas(linhas: list[Linha]) -> list[Linha]:
    """Nas faixas sobrepostas dos pedaços, a mesma linha aparece duas vezes: fica a maior. Vale o contorno de cada uma:
    os retângulos em volta de duas linhas inclinadas quase coincidem, e metade da fala sumia ("You're a disgrace to /
    the royal family!")."""
    escolhidas: list[Linha] = []
    for linha in sorted(linhas, key=lambda l: -(l.largura * l.altura)):
        if all(_em_comum(_caixa(linha), _caixa(outra)) < 0.5 for outra in escolhidas):
            escolhidas.append(linha)
    return escolhidas


def faixas_de_leitura(largura: int, altura: int) -> list[tuple[int, int]]:
    """Divide páginas muito altas em faixas sobrepostas (topo, base)."""
    altura_faixa = max(2 * largura, 1600)
    if altura <= altura_faixa * 1.15:
        return [(0, altura)]
    passo = int(altura_faixa * (1 - _SOBREPOSICAO))
    faixas = []
    topo = 0
    while True:
        base = min(topo + altura_faixa, altura)
        faixas.append((topo, base))
        if base >= altura:
            return faixas
        topo += passo


# ---------- Letra pequena ----------
# Com letra miúda (comum nas páginas de mangá) o leitor pula linhas inteiras do balão ("I WAS TRANSFERRED /
# RELATIONS DEPART-": faltou "FROM THE PUBLIC" no meio), e a tradução sai sem sentido. Por isso a página é lida
# também ampliada, e em cada lugar fica a leitura mais completa: a ampliada vê a letra miúda, a normal vê melhor
# os sons grandes. Nas tiras de manhwa a letra já é grande, e a segunda leitura não mudava nada.

# Sobe quando a leitura das páginas melhora: as já lidas são lidas de novo na próxima vez que o capítulo for
# processado (`services.capitulos.falta_ler`). 1 = leitura dupla das páginas de mangá; 2 = as linhas inclinadas que
# `remover_repetidas` perdia nas tiras (`pode_ter_perdido_linhas`) e as palavras escritas de baixo para cima.
REGRA_LEITURA = 2

ESPESSURA_IDEAL = 56.0  # da linha, em pontos
AMPLIACAO_MAXIMA = 2.0
AMPLIACAO_MINIMA = 1.25  # menos que isso não muda a leitura
_MESMA_LINHA = 0.3  # da área da menor, contando só o miolo das duas
_POR_CIMA = 0.7  # do miolo da linha
_VOGAIS = set("aeiouáéíóúâêôãõà")


def ampliacao(linhas: list[Linha]) -> float:
    """Quanto ampliar a página para a letra dela ficar do tamanho que o leitor lê melhor (1 = não precisa)."""
    medidas = sorted(l.espessura for l in linhas if sum(map(str.isalpha, l.texto)) >= 3)
    if not medidas:
        return 1.0
    escala = min(AMPLIACAO_MAXIMA, ESPESSURA_IDEAL / max(1.0, medidas[len(medidas) // 2]))
    return escala if escala >= AMPLIACAO_MINIMA else 1.0


def juntar_leituras(normal: list[Linha], ampliada: list[Linha], idioma: str) -> list[Linha]:
    """Duas leituras da mesma página: em cada lugar fica a que leu mais, e entra o que só uma delas viu."""
    linhas = [*normal, *(l for l in ampliada if not _risco_repetido(l.texto))]
    miolos = [_miolo(l) for l in linhas]
    pai = list(range(len(linhas)))

    def raiz(i: int) -> int:
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i

    for i in range(len(normal)):
        for j in range(len(normal), len(linhas)):
            if raiz(i) != raiz(j) and _em_comum(miolos[i], miolos[j]) >= _MESMA_LINHA:
                pai[raiz(i)] = raiz(j)
    lugares: dict[int, tuple[list[Linha], list[Linha]]] = {}
    for i, linha in enumerate(linhas):
        lugares.setdefault(raiz(i), ([], []))[i >= len(normal)].append(linha)
    certas: list[Linha] = []
    so_na_normal: list[Linha] = []
    so_na_ampliada: list[Linha] = []
    for um, outro in lugares.values():
        if len(um) == len(outro) == 1:
            certas.append(_a_melhor(um[0], outro[0], idioma))
        elif um and outro:
            certas += um if _lido(um, idioma) > _lido(outro, idioma) else outro
        else:
            so_na_normal += um
            so_na_ampliada += outro
    return [
        *certas,
        *(l for l in so_na_normal if not _lida_por_cima(l, [*certas, *so_na_ampliada], idioma)),
        *(l for l in so_na_ampliada if not _lida_por_cima(l, [*certas, *so_na_normal], idioma)),
    ]


def _a_melhor(normal: Linha, ampliada: Linha, idioma: str) -> Linha:
    """A mesma linha nas duas leituras. A caixa é a da normal, como em todas as medidas do app (separar balões,
    apagar, tamanho da letra), a não ser que ela tenha pegado só um pedaço da linha."""
    if _lido([normal], idioma) > _lido([ampliada], idioma):
        return normal
    comprimento, o_da_ampliada = (max(math.dist(*l.caixa[:2]), math.dist(*l.caixa[1:3])) for l in (normal, ampliada))
    if comprimento < 0.9 * o_da_ampliada:
        return ampliada
    ao_contrario = abs(normal.direcao - ampliada.direcao) > 90  # só a ampliada leu a palavra no sentido certo
    return Linha(ampliada.texto, ampliada.confianca, _do_outro_lado(normal.caixa) if ao_contrario else normal.caixa)


def _lida_por_cima(linha: Linha, outras: list[Linha], idioma: str) -> bool:
    """Duas ou três linhas de letra miúda lidas como uma só ("T'S"), no lugar onde a outra leitura leu cada uma."""
    partes = [(_em_comum(_miolo(linha), _caixa(o), de_quem=0), o) for o in outras]
    embaixo = [o for parte, o in partes if parte > 0.1]
    return sum(parte for parte, _ in partes) >= _POR_CIMA and _lido(embaixo, idioma) > _lido([linha], idioma)


def _parecem_duas(linha: Linha, outras: list[Linha]) -> bool:
    """Mal lida, e com a altura de duas ou três linhas bem lidas que estão logo em cima ou embaixo dela."""
    if linha.confianca >= 0.8 or linha.vertical:
        return False
    return any(
        o.confianca >= 0.9
        and 1.6 * o.espessura < linha.espessura < 3.5 * o.espessura
        and min(linha.x1, o.x1) - max(linha.x0, o.x0) > 0.3 * min(linha.largura, o.largura)
        and max(linha.y0, o.y0) - min(linha.y1, o.y1) < o.espessura
        for o in outras
    )


def _lido(linhas: list[Linha], idioma: str) -> float:
    """Quanto se leu: as letras, pesadas pela confiança. Em inglês, palavra que não existe vale menos."""
    total = 0.0
    for linha in linhas:
        letras = sum(map(str.isalnum, linha.texto))
        if idioma == "en":
            letras -= 0.4 * sum(len(p) for p in palavras(linha.texto) if frequencia(p, "en") < 2.5)
        total += letras * linha.confianca
    return total


def _risco_repetido(texto: str) -> bool:
    """Um ziguezague do desenho lido como "wwwwwwwwwwww"."""
    letras = set(texto.lower()) - {" "}
    return len(texto) >= 10 and len(letras) <= 2 and not letras & _VOGAIS


def pode_ter_perdido_linhas(linha: Linha) -> bool:
    """Numa tira lida antes da regra 2: o retângulo em volta desta é tão maior que ela que a linha vizinha passava por
    repetida."""
    area = math.dist(*linha.caixa[:2]) * math.dist(*linha.caixa[1:3])
    return linha.largura * linha.altura >= 1.6 * area and sum(map(str.isalpha, linha.texto)) >= 3


def _do_outro_lado(caixa: list[list[float]]) -> list[list[float]]:
    """A mesma caixa, de uma palavra escrita no sentido contrário."""
    return caixa[2:] + caixa[:2]


def _caixa(linha: Linha):
    import numpy as np

    return np.array(linha.caixa, dtype=np.float32)


def _miolo(linha: Linha):
    """A caixa com metade da espessura: as de duas linhas seguidas se encostam, os miolos não."""
    import numpy as np

    a, b, c, d = _caixa(linha)
    if math.dist(a, b) < math.dist(b, c):  # em pé: afina de lado
        return np.array([a + (b - a) / 4, b + (a - b) / 4, c + (d - c) / 4, d + (c - d) / 4])
    return np.array([a + (d - a) / 4, b + (c - b) / 4, c + (b - c) / 4, d + (a - d) / 4])


def _em_comum(a, b, de_quem: int | None = None) -> float:
    """Parte da área do menor (ou de `a`, com de_quem=0) que o outro também ocupa."""
    import cv2

    if (a.max(0) < b.min(0)).any() or (b.max(0) < a.min(0)).any():
        return 0.0
    comum, _ = cv2.intersectConvexConvex(a, b)
    areas = (cv2.contourArea(a), cv2.contourArea(b))
    return comum / max(1.0, min(areas) if de_quem is None else areas[de_quem])


# ---------- Motor de OCR ----------

class LeitorDeTexto:
    """Mantém um motor do RapidOCR carregado por vez (economiza memória) e
    garante que só uma leitura rode por vez."""

    def __init__(self) -> None:
        self.trava = threading.Lock()
        self._idioma_carregado: str | None = None
        self._motor = None

    def _obter_motor(self, idioma: str):
        if idioma not in IDIOMAS:
            raise ErroImportacao(f"Idioma não suportado: {idioma}.")
        if self._idioma_carregado == idioma and self._motor is not None:
            return self._motor

        from rapidocr import RapidOCR
        from rapidocr.utils.typings import LangDet, LangRec, ModelType, OCRVersion

        reconhecimento = {
            "ja": (LangRec.JAPAN, OCRVersion.PPOCRV6, ModelType.SMALL),
            "zh": (LangRec.CH, OCRVersion.PPOCRV6, ModelType.SMALL),
            "en": (LangRec.EN, OCRVersion.PPOCRV6, ModelType.SMALL),
            "ko": (LangRec.KOREAN, OCRVersion.PPOCRV5, ModelType.MOBILE),
        }[idioma]
        self._motor = None  # libera o motor anterior antes de carregar outro
        try:
            self._motor = RapidOCR(
                params={
                    "Global.log_level": "error",
                    # Texto de mangá nunca vem de cabeça para baixo; o classificador de
                    # rotação errava em frases curtas.
                    "Global.use_cls": False,
                    "Global.max_side_len": 4000,
                    "Global.text_score": 0.0,  # `_ler_linhas` escolhe
                    "Det.lang_type": LangDet.CH,
                    "Det.ocr_version": OCRVersion.PPOCRV6,
                    "Det.model_type": ModelType.SMALL,
                    "Rec.lang_type": reconhecimento[0],
                    "Rec.ocr_version": reconhecimento[1],
                    "Rec.model_type": reconhecimento[2],
                }
            )
        except Exception as erro:
            raise ErroImportacao(
                "Não consegui preparar o leitor de texto. Na primeira vez ele precisa de internet "
                "para baixar os modelos."
            ) from erro
        self._idioma_carregado = idioma
        return self._motor

    def preparar(self, idioma: str) -> None:
        """Carrega (e baixa, se preciso) o motor do idioma. Chamar com a trava adquirida."""
        self._obter_motor(idioma)

    def _ler_linhas(self, imagem: Image.Image, idioma: str, deslocamento=(0, 0)) -> list[Linha]:
        motor = self._obter_motor(idioma)
        resultado = motor(imagem, use_det=True)
        if resultado.boxes is None or not resultado.txts:
            return []
        dx, dy = deslocamento
        linhas = []
        for caixa, texto, confianca in zip(resultado.boxes, resultado.txts, resultado.scores):
            linha = Linha((texto or "").strip(), float(confianca), [[float(x), float(y)] for x, y in caixa])
            if idioma == "en" and linha.em_pe and linha.confianca < 0.98:
                linha = self._ler_de_baixo_para_cima(motor, imagem, linha)
            if linha.texto and linha.confianca >= _CONFIANCA_MINIMA:
                linha.caixa = [[x + dx, y + dy] for x, y in linha.caixa]
                linhas.append(linha)
        return linhas

    @staticmethod
    def _ler_de_baixo_para_cima(motor, imagem: Image.Image, linha: Linha) -> Linha:
        """O leitor lê a palavra em pé como se fosse escrita de cima para baixo. A que vai de baixo para cima (um som
        subindo o quadro) saía de cabeça para baixo: "slurp" virava "dnjus". Fica o sentido em que ela se lê bem."""
        import cv2
        import numpy as np

        caixa = _do_outro_lado(linha.caixa)
        largura, altura = (max(1, round(math.dist(*lado))) for lado in (caixa[1:3], caixa[:2]))
        cantos = np.array([caixa[1], caixa[2], caixa[3], caixa[0]], dtype=np.float32)
        deitada = np.array([[0, 0], [largura, 0], [largura, altura], [0, altura]], dtype=np.float32)
        recorte = cv2.warpPerspective(
            np.asarray(imagem), cv2.getPerspectiveTransform(cantos, deitada), (largura, altura),
            flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE,
        )
        lida = motor(Image.fromarray(recorte), use_det=False)
        if not lida.txts or lida.scores[0] < max(BEM_LIDO, linha.confianca):
            return linha
        return Linha(lida.txts[0].strip(), float(lida.scores[0]), caixa)

    def ler_pagina(self, caminho: Path, idioma: str, so_uma_vez: bool = False) -> list[BlocoDetectado]:
        """Lê uma página inteira. Chamar com a trava adquirida. `so_uma_vez`: sem ampliar a letra miúda, o que leva um terço do
        tempo e já acha o que é do grupo de tradução."""
        with Image.open(caminho) as original:
            imagem = original.convert("RGB")
        linhas = self._ler_inteira(imagem, idioma)
        if not so_uma_vez and not e_tira(*imagem.size):
            escala = ampliacao(linhas)
            if escala > 1:
                linhas = juntar_leituras(linhas, self._ler_inteira(imagem, idioma, escala), idioma)
            linhas = [nova for linha in linhas for nova in self._separar_grudadas(imagem, linha, linhas, idioma)]
        return agrupar_em_blocos(linhas, idioma)

    def _ler_inteira(self, imagem: Image.Image, idioma: str, escala: float = 1.0) -> list[Linha]:
        largura, altura = imagem.size
        linhas: list[Linha] = []
        faixas = faixas_de_leitura(largura, altura)
        for topo, base in faixas:
            pedaco = imagem.crop((0, topo, largura, base))
            if escala > 1:
                pedaco = pedaco.resize((round(largura * escala), round((base - topo) * escala)), Image.LANCZOS)
            for linha in self._ler_linhas(pedaco, idioma):
                linha.caixa = [[x / escala, y / escala + topo] for x, y in linha.caixa]
                linhas.append(linha)
        return remover_repetidas(linhas) if len(faixas) > 1 else linhas

    def _separar_grudadas(self, imagem: Image.Image, linha: Linha, todas: list[Linha], idioma: str) -> list[Linha]:
        """Duas linhas bem juntas lidas como uma só ("EVERYONE / IN THE DE-" virou "EVERYONE", com a altura das
        duas): relendo só aquele pedaço, ampliado, saem as duas."""
        outras = [l for l in todas if l is not linha]
        if not _parecem_duas(linha, outras):
            return [linha]
        margem, escala = 20, 2
        x, y = max(0, int(linha.x0) - margem), max(0, int(linha.y0) - margem)
        pedaco = imagem.crop((x, y, min(imagem.width, int(linha.x1) + margem), min(imagem.height, int(linha.y1) + margem)))
        novas = []
        for nova in self._ler_linhas(pedaco.resize((pedaco.width * escala, pedaco.height * escala), Image.LANCZOS), idioma):
            nova.caixa = [[a / escala + x, b / escala + y] for a, b in nova.caixa]
            dentro = _em_comum(_caixa(nova), _caixa(linha), de_quem=0) >= _POR_CIMA
            if dentro and nova.confianca >= 0.9 and not any(_em_comum(_miolo(nova), _miolo(o)) >= _MESMA_LINHA for o in outras):
                novas.append(nova)
        return novas if len(novas) >= 2 else [linha]

    def ler_regiao(
        self, caminho: Path, idioma: str, x: int, y: int, largura: int, altura: int
    ) -> BlocoDetectado:
        """Lê só uma área escolhida pela usuária; tudo vira um bloco só. Chamar com a trava."""
        with Image.open(caminho) as original:
            imagem = original.convert("RGB")
        margem = 6
        caixa = (
            max(0, x - margem),
            max(0, y - margem),
            min(imagem.width, x + largura + margem),
            min(imagem.height, y + altura + margem),
        )
        linhas = self._ler_linhas(imagem.crop(caixa), idioma, (caixa[0], caixa[1]))
        if linhas:
            bloco = _montar_bloco(linhas, idioma)
            texto, confianca, vertical = bloco.texto, bloco.confianca, bloco.vertical
        else:
            texto, confianca, vertical = "", 0.0, altura > 1.5 * largura
        # A área desenhada pela usuária é mantida como está.
        return BlocoDetectado(x, y, largura, altura, texto, confianca, vertical, linhas)


leitor = LeitorDeTexto()

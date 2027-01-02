"""Tempo estimado para processar um capítulo inteiro (e a fila toda).

O app mede quanto cada etapa demora **neste computador** e guarda a média em
`data/configuracoes.json` → `tempos`. Até a primeira medida, valem os números de referência
abaixo (medidos num capítulo real de 11 tiras de 700×9000).

O trabalho de cada etapa é contado pelo que ainda falta:
- ler, limpar e colocar a tradução: megapixels das páginas que faltam (tira alta pesa mais que
  página comum; a leitura da página de mangá é dupla);
- traduzir: os textos que faltam. Antes da leitura ainda não se sabe quantos são, então usa a média
  de textos por megapixel das leituras anteriores.

O capítulo que já está em português é lido uma vez só, e poucas páginas dele têm um anúncio para apagar.
"""

import time
from collections.abc import Callable

from app.models.tabelas import Capitulo, Pagina
from app.pipeline import ia_local
from app.pipeline.ordem_leitura import e_tira
from app.services import configuracoes
from app.services.capitulos import (
    falta_ler,
    falta_traduzir,
    paginas_da_historia,
    precisa_traduzir,
    sites_do_capitulo,
)

# Cada versão do tradutor tem a sua medida: a da anterior não vale para a nova.
_TRADUCAO = f"traducao_{ia_local.MARCA}"

# Segundos por unidade de trabalho (megapixel ou texto), até haver medidas deste computador.
REFERENCIA = {
    "leitura": 1.5,  # s por megapixel
    _TRADUCAO: 1.0,  # s por texto, na placa de vídeo (0,6 a 1,1 conforme o capítulo)
    "limpeza": 1.0,  # s por megapixel
    "insercao": 0.3,  # s por megapixel
    "textos_por_mp": 0.8,  # textos para traduzir por megapixel
}
# Tempo fixo de começar a etapa (carregar o modelo), contado uma vez por capítulo.
INICIO = {"leitura": 5.0, _TRADUCAO: 5.0, "limpeza": 5.0, "insercao": 1.0}
LEITURA_DUPLA = 3  # a página de mangá é lida também ampliada (ocr.ampliacao)
PESO_DA_MEDIDA_NOVA = 0.3  # média que se adapta aos poucos (uma medida estranha não estraga)
CAPITULO_COMUM = 100  # textos ou megapixels: a medida de um capítulo menor que isso pesa menos
COM_ANUNCIOS = 0.2  # das páginas de um capítulo que já está em português
ETAPAS = ("leitura", "traducao", "limpeza", "insercao")
NADA = dict.fromkeys((*ETAPAS, "novas"), 0.0)


def _chave(etapa: str) -> str:
    """Onde a medida da etapa fica guardada."""
    return _TRADUCAO if etapa == "traducao" else etapa


def _megapixels(pagina: Pagina) -> float:
    return pagina.largura * pagina.altura / 1_000_000


def _feita(feita_em, desatualizada: bool) -> bool:
    return feita_em is not None and not desatualizada


_guardado: tuple[float, dict[str, float]] | None = None  # (quando, taxas)


def taxas() -> dict[str, float]:
    """Segundos por unidade de trabalho, lidos do arquivo no máximo a cada 2 s (uma resposta da API estima vários
    capítulos de uma vez)."""
    global _guardado
    agora = time.monotonic()
    if _guardado is None or agora - _guardado[0] > 2:
        _guardado = (agora, {**REFERENCIA, **configuracoes.tempos_medidos()})
    return _guardado[1]


def pendente(capitulo: Capitulo) -> dict[str, float]:
    """O trabalho que falta em cada etapa (megapixels ou textos) e, em "novas", os megapixels das páginas nunca lidas."""
    paginas = paginas_da_historia(capitulo)
    if capitulo.em_portugues:
        return {
            **NADA,
            "leitura": sum(_megapixels(p) for p in paginas if p.ocr_feito_em is None),
            "limpeza": COM_ANUNCIOS * sum(_megapixels(p) for p in paginas if p.limpeza_feita_em is None),
        }
    ler = {p.id for p in paginas if falta_ler(p)}
    novas = sum(_megapixels(p) for p in paginas if p.ocr_feito_em is None)
    sites = sites_do_capitulo(capitulo)
    # As páginas com texto para traduzir também vão ser escritas de novo. Lida de novo, a página muda inteira.
    faltam = {
        p.id: sum(precisa_traduzir(b.texto_original, sites) and (p.id in ler or falta_traduzir(b)) for b in p.blocos)
        for p in paginas
    }
    return {
        "leitura": sum(_megapixels(p) * (1 if e_tira(p.largura, p.altura) else LEITURA_DUPLA) for p in paginas if p.id in ler),
        "traducao": sum(faltam.values()) + novas * taxas()["textos_por_mp"],
        "limpeza": sum(
            _megapixels(p) for p in paginas if p.id in ler or not _feita(p.limpeza_feita_em, p.limpeza_desatualizada)
        ),
        "insercao": sum(
            _megapixels(p) for p in paginas
            if p.id in ler or faltam[p.id] or not _feita(p.insercao_feita_em, p.insercao_desatualizada)
        ),
        "novas": novas,
    }


def segundos_estimados(capitulo: Capitulo) -> int:
    """Quanto falta para o capítulo ficar pronto (0 = pronto)."""
    total = 0.0
    falta = pendente(capitulo)
    for etapa in ETAPAS:
        chave = _chave(etapa)
        if falta[etapa] > 0.01:
            total += INICIO[chave] + falta[etapa] * taxas()[chave]
    return round(total)


def medir(etapa: str, trabalho: float, fazer: Callable[[], bool | None]) -> bool:
    """Roda a etapa e guarda quanto ela levou por unidade de trabalho (se havia trabalho). Devolve se ela parou no meio,
    porque o capítulo já está em português (ver leitura.ler_capitulo): essa medida não vale."""
    chave = _chave(etapa)
    vai_baixar = chave == _TRADUCAO and not ia_local.esta_baixado()  # o download não conta
    inicio = time.monotonic()
    if fazer():
        return True
    duracao = time.monotonic() - inicio
    if not vai_baixar and trabalho > 0.05 and duracao > INICIO[chave]:
        registrar(chave, (duracao - INICIO[chave]) / trabalho, trabalho)
    return False


def registrar(chave: str, valor: float, trabalho: float) -> None:
    """Junta uma medida nova à média guardada (que começa na referência)."""
    peso = PESO_DA_MEDIDA_NOVA * min(1.0, trabalho / CAPITULO_COMUM)
    atual = configuracoes.tempos_medidos().get(chave, REFERENCIA[chave])
    configuracoes.salvar_tempo(chave, atual * (1 - peso) + valor * peso)
    global _guardado
    _guardado = None

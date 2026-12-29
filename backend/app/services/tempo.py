"""Tempo estimado para processar um capítulo inteiro (e a fila toda).

O app mede quanto cada etapa demora **neste computador** e guarda a média em
`data/configuracoes.json` → `tempos`. Até a primeira medida, valem os números de referência
abaixo (medidos num capítulo real de 11 tiras de 700×9000).

O trabalho de cada etapa é contado pelo que ainda falta:
- ler, limpar e colocar a tradução: megapixels das páginas que faltam (tira alta pesa mais que
  página comum; a leitura da página de mangá é dupla);
- traduzir: os textos que faltam. Antes da leitura ainda não se sabe quantos são, então usa a média
  de textos por megapixel das leituras anteriores.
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

# Cada versão do tradutor gratuito tem a sua medida: a da anterior não vale para a nova.
_GRATUITO = f"traducao_{ia_local.MARCA}"

# Segundos por unidade de trabalho (megapixel ou texto), até haver medidas deste computador.
REFERENCIA = {
    "leitura": 1.5,  # s por megapixel
    _GRATUITO: 1.0,  # s por texto, na placa de vídeo (0,6 a 1,1 conforme o capítulo)
    "traducao_claude": 0.5,  # s por texto
    "limpeza": 1.0,  # s por megapixel
    "insercao": 0.3,  # s por megapixel
    "textos_por_mp": 0.8,  # textos para traduzir por megapixel
}
# Tempo fixo de começar a etapa (carregar o modelo), contado uma vez por capítulo.
INICIO = {"leitura": 5.0, _GRATUITO: 5.0, "traducao_claude": 3.0, "limpeza": 5.0, "insercao": 1.0}
LEITURA_DUPLA = 3  # a página de mangá é lida também ampliada (ocr.ampliacao)
PESO_DA_MEDIDA_NOVA = 0.3  # média que se adapta aos poucos (uma medida estranha não estraga)
CAPITULO_COMUM = 100  # textos ou megapixels: a medida de um capítulo menor que isso pesa menos
ETAPAS = ("leitura", "traducao", "limpeza", "insercao")


def _chave(etapa: str, motor: str) -> str:
    """Onde a medida da etapa fica guardada (cada tradutor tem a sua velocidade)."""
    if etapa != "traducao":
        return etapa
    return "traducao_claude" if motor == "claude" else _GRATUITO


def _megapixels(pagina: Pagina) -> float:
    return pagina.largura * pagina.altura / 1_000_000


def _feita(feita_em, desatualizada: bool) -> bool:
    return feita_em is not None and not desatualizada


_guardado: tuple[float, str, dict[str, float]] | None = None  # (quando, motor, taxas)


def _configuracao() -> tuple[str, dict[str, float]]:
    """Motor e taxas, lidos do arquivo no máximo a cada 2 s (uma resposta da API estima vários
    capítulos de uma vez)."""
    global _guardado
    agora = time.monotonic()
    if _guardado is None or agora - _guardado[0] > 2:
        salvo = configuracoes.motor_salvo()
        motor = salvo or (
            "claude" if configuracoes.chave_salva() or configuracoes.credencial_do_computador() else "local"
        )
        _guardado = (agora, motor, {**REFERENCIA, **configuracoes.tempos_medidos()})
    return _guardado[1], _guardado[2]


def motor_atual() -> str:
    """O tradutor que a fila usa (igual a `api.traducao.motor_padrao`)."""
    return _configuracao()[0]


def taxas() -> dict[str, float]:
    return dict(_configuracao()[1])


def pendente(
    capitulo: Capitulo, taxas_: dict[str, float] | None = None, motor: str | None = None
) -> dict[str, float]:
    """O trabalho que falta em cada etapa (megapixels ou textos) e, em "novas", os megapixels das páginas nunca lidas."""
    taxas_ = taxas_ or taxas()
    motor = motor or motor_atual()
    paginas = paginas_da_historia(capitulo)
    ler = {p.id for p in paginas if falta_ler(p)}
    novas = sum(_megapixels(p) for p in paginas if p.ocr_feito_em is None)
    sites = sites_do_capitulo(capitulo)
    # As páginas com texto para traduzir também vão ser escritas de novo. Lida de novo, a página muda inteira.
    faltam = {
        p.id: sum(precisa_traduzir(b.texto_original, sites) and (p.id in ler or falta_traduzir(b, motor)) for b in p.blocos)
        for p in paginas
    }
    return {
        "leitura": sum(_megapixels(p) * (1 if e_tira(p.largura, p.altura) else LEITURA_DUPLA) for p in paginas if p.id in ler),
        "traducao": sum(faltam.values()) + novas * taxas_["textos_por_mp"],
        "limpeza": sum(
            _megapixels(p) for p in paginas if p.id in ler or not _feita(p.limpeza_feita_em, p.limpeza_desatualizada)
        ),
        "insercao": sum(
            _megapixels(p) for p in paginas
            if p.id in ler or faltam[p.id] or not _feita(p.insercao_feita_em, p.insercao_desatualizada)
        ),
        "novas": novas,
    }


def segundos_estimados(capitulo: Capitulo, motor: str | None = None, taxas_: dict[str, float] | None = None) -> int:
    """Quanto falta para o capítulo ficar pronto (0 = pronto)."""
    taxas_ = taxas_ or taxas()
    motor = motor or motor_atual()
    total = 0.0
    falta = pendente(capitulo, taxas_, motor)
    for etapa in ETAPAS:
        chave = _chave(etapa, motor)
        if falta[etapa] > 0.01:
            total += INICIO[chave] + falta[etapa] * taxas_[chave]
    return round(total)


def medir(etapa: str, motor: str, contar: Callable[[], dict[str, float]], fazer: Callable[[], None]) -> None:
    """Roda a etapa e guarda quanto ela levou por unidade de trabalho (se havia trabalho)."""
    chave = _chave(etapa, motor)
    vai_baixar = chave == _GRATUITO and not ia_local.esta_baixado()  # o download não conta
    trabalho = contar()[etapa]
    inicio = time.monotonic()
    fazer()
    duracao = time.monotonic() - inicio
    if not vai_baixar and trabalho > 0.05 and duracao > INICIO[chave]:
        registrar(chave, (duracao - INICIO[chave]) / trabalho, trabalho)


def registrar(chave: str, valor: float, trabalho: float) -> None:
    """Junta uma medida nova à média guardada (que começa na referência)."""
    peso = PESO_DA_MEDIDA_NOVA * min(1.0, trabalho / CAPITULO_COMUM)
    atual = configuracoes.tempos_medidos().get(chave, REFERENCIA[chave])
    configuracoes.salvar_tempo(chave, atual * (1 - peso) + valor * peso)
    global _guardado
    _guardado = None

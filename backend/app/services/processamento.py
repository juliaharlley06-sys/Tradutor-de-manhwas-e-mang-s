"""O botão único "Processar capítulo": ler o texto → traduzir → limpar → colocar a tradução,
numa tarefa só. (Exportar é um botão separado.)

Cada etapa pula o que já está feito, então rodar de novo continua de onde parou.
"""

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Pagina
from app.services import tarefas, tempo
from app.services.insercao import colocar_traducao
from app.services.leitura import ler_capitulo
from app.services.limpeza import limpar_capitulo
from app.services.traducao import traduzir_capitulo

PASSOS = ["Ler o texto", "Traduzir", "Limpar as páginas", "Colocar a tradução"]
ETAPAS = ["leitura", "traducao", "limpeza", "insercao"]  # nomes em services/tempo.py


def _pendente(capitulo_id: int, motor: str) -> dict[str, float]:
    with SessionLocal() as db:
        capitulo = db.scalar(
            select(Capitulo).where(Capitulo.id == capitulo_id)
            .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        )
        return tempo.pendente(capitulo, motor=motor) if capitulo else dict.fromkeys(ETAPAS, 0.0)


def _medir_textos_por_megapixel(capitulo_id: int, antes: dict[str, float], motor: str) -> None:
    """Depois da leitura: quantos textos para traduzir cada megapixel lido tinha (para estimar a
    tradução de capítulos ainda não lidos)."""
    if antes["leitura"] < 0.05:
        return
    conhecidos_antes = antes["traducao"] - antes["leitura"] * tempo.taxas()["textos_por_mp"]
    depois = _pendente(capitulo_id, motor)
    if depois["leitura"] < 0.01:
        medida = max(0.0, depois["traducao"] - conhecidos_antes) / antes["leitura"]
        tempo.registrar("textos_por_mp", medida, antes["leitura"])


def processar_capitulo(tarefa_id: str, capitulo_id: int, idioma: str, motor: str) -> None:
    tarefas.atualizar(tarefa_id, encadeada=True, total_passos=len(PASSOS), capitulo_id=capitulo_id)
    etapas = [
        lambda: ler_capitulo(tarefa_id, capitulo_id, idioma, refazer=False),
        lambda: traduzir_capitulo(tarefa_id, capitulo_id, refazer=False, qual_motor=motor),
        lambda: limpar_capitulo(tarefa_id, capitulo_id, refazer=False),
        lambda: colocar_traducao(tarefa_id, capitulo_id, refazer=False),
    ]
    for numero, (nome, chave, etapa) in enumerate(zip(PASSOS, ETAPAS, etapas, strict=True), start=1):
        tarefas.atualizar(tarefa_id, passo=numero, nome_passo=nome, etapa="Começando…", feito=0, total=None)
        antes = _pendente(capitulo_id, motor)
        # Mede quanto a etapa levou, para o tempo estimado ficar certo neste computador.
        tempo.medir(chave, motor, lambda a=antes: a, etapa)
        if chave == "leitura":
            _medir_textos_por_megapixel(capitulo_id, antes, motor)

    tarefas.atualizar(tarefa_id, encadeada=False)  # antes do fim, senão o fim seria guardado como etapa
    andamento = tarefas.obter(tarefa_id)
    resumo = [r.removeprefix("Pronto! ") for r in andamento["resultados"]]
    tarefas.atualizar(
        tarefa_id,
        estado="concluida",
        etapa="Pronto! O capítulo foi processado.",
        aviso=" ".join(andamento["avisos"]) or None,
        resultados=resumo,
        feito=len(PASSOS),
        total=len(PASSOS),
    )

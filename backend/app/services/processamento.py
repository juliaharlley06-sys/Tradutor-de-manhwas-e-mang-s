"""O botão único "Processar capítulo": ler o texto → traduzir → limpar → colocar a tradução,
numa tarefa só. (Exportar é um botão separado.)

Cada etapa pula o que já está feito, então rodar de novo continua de onde parou.
"""

from app.services import tarefas
from app.services.insercao import colocar_traducao
from app.services.leitura import ler_capitulo
from app.services.limpeza import limpar_capitulo
from app.services.traducao import traduzir_capitulo

PASSOS = ["Ler o texto", "Traduzir", "Limpar as páginas", "Colocar a tradução"]


def processar_capitulo(tarefa_id: str, capitulo_id: int, idioma: str, motor: str) -> None:
    tarefas.atualizar(tarefa_id, encadeada=True, total_passos=len(PASSOS), capitulo_id=capitulo_id)
    etapas = [
        lambda: ler_capitulo(tarefa_id, capitulo_id, idioma, refazer=False),
        lambda: traduzir_capitulo(tarefa_id, capitulo_id, refazer=False, qual_motor=motor),
        lambda: limpar_capitulo(tarefa_id, capitulo_id, refazer=False),
        lambda: colocar_traducao(tarefa_id, capitulo_id, refazer=False),
    ]
    for numero, (nome, etapa) in enumerate(zip(PASSOS, etapas, strict=True), start=1):
        tarefas.atualizar(tarefa_id, passo=numero, nome_passo=nome, etapa="Começando…", feito=0, total=None)
        etapa()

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

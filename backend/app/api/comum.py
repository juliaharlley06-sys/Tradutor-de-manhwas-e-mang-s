"""Auxiliares compartilhados pelas rotas."""

from collections.abc import Callable

from fastapi import HTTPException, status

from app.models import schemas
from app.services import fila, ja_em_portugues, tarefas
from app.services.processamento import so_uma_etapa


def nao_ha_o_que_fazer() -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, "Este capítulo já está em português: não há o que fazer nele.")


def iniciar_tarefa_do_capitulo(trabalho: Callable[[str], None], capitulo_id: int) -> schemas.TarefaCriada:
    """Começa uma tarefa que mexe no capítulo, recusando se outra já estiver mexendo nele."""
    try:
        tarefa_id = tarefas.iniciar(trabalho, capitulo_id=capitulo_id)
    except tarefas.CapituloOcupado:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Este capítulo já está sendo processado. Espere terminar e tente de novo.",
        ) from None
    return schemas.TarefaCriada(tarefa_id=tarefa_id)


def iniciar_etapa(etapa: Callable[[str], bool | None], capitulo_id: int) -> schemas.TarefaCriada:
    """Uma etapa sozinha (ler, traduzir, limpar ou colocar a tradução), que espera a vez dela."""
    if ja_em_portugues.esta(capitulo_id):
        raise nao_ha_o_que_fazer()

    def trabalho(tarefa_id: str) -> None:
        if so_uma_etapa(tarefa_id, etapa):  # a leitura descobriu que ele já está em português: falta tirar os anúncios
            fila.adicionar([capitulo_id])

    return iniciar_tarefa_do_capitulo(trabalho, capitulo_id)

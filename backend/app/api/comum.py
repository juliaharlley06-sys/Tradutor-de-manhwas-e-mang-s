"""Auxiliares compartilhados pelas rotas."""

from collections.abc import Callable

from fastapi import HTTPException, status

from app.models import schemas
from app.services import tarefas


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

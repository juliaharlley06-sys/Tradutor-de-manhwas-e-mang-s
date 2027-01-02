"""Auxiliares compartilhados pelas rotas."""

from collections.abc import Callable

from fastapi import HTTPException, status

from app.core.db import SessionLocal
from app.models import schemas
from app.models.tabelas import Capitulo
from app.services import tarefas
from app.services.processamento import so_uma_etapa


def iniciar_tarefa_do_capitulo(trabalho: Callable[[str], None], capitulo_id: int) -> schemas.TarefaCriada:
    """Começa uma tarefa que mexe no capítulo, recusando se outra já estiver mexendo nele ou se não há o que fazer."""
    with SessionLocal() as db:
        if db.get(Capitulo, capitulo_id).em_portugues:
            raise HTTPException(status.HTTP_409_CONFLICT, "Este capítulo já está em português: não há o que fazer nele.")
    try:
        tarefa_id = tarefas.iniciar(trabalho, capitulo_id=capitulo_id)
    except tarefas.CapituloOcupado:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Este capítulo já está sendo processado. Espere terminar e tente de novo.",
        ) from None
    return schemas.TarefaCriada(tarefa_id=tarefa_id)


def iniciar_etapa(etapa: Callable[[str], None], capitulo_id: int) -> schemas.TarefaCriada:
    """Uma etapa sozinha (ler, traduzir, limpar ou colocar a tradução), que espera a vez dela."""
    return iniciar_tarefa_do_capitulo(lambda tid: so_uma_etapa(tid, etapa), capitulo_id)

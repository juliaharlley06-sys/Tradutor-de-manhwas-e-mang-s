"""Rotas para colocar a tradução nas páginas (escrever o texto traduzido nos balões)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.comum import iniciar_tarefa_do_capitulo
from app.core.db import get_db
from app.models import schemas
from app.models.tabelas import Capitulo, Pagina
from app.services.insercao import colocar_traducao

router = APIRouter(prefix="/api")


@router.post(
    "/capitulos/{capitulo_id}/colocar-traducao",
    response_model=schemas.TarefaCriada,
    status_code=status.HTTP_202_ACCEPTED,
)
def colocar(capitulo_id: int, dados: schemas.ColocarTraducao, db: Session = Depends(get_db)):
    """Escreve a tradução nas páginas já limpas. Acompanhe por GET /api/tarefas/{tarefa_id}."""
    if db.get(Capitulo, capitulo_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Capítulo não encontrado.")
    return iniciar_tarefa_do_capitulo(lambda tid: colocar_traducao(tid, capitulo_id, dados.refazer), capitulo_id)


@router.post(
    "/paginas/{pagina_id}/colocar-traducao",
    response_model=schemas.TarefaCriada,
    status_code=status.HTTP_202_ACCEPTED,
)
def colocar_numa_pagina(pagina_id: int, db: Session = Depends(get_db)):
    """Escreve (de novo) a tradução só nesta página, por exemplo depois de corrigir um texto."""
    pagina = db.get(Pagina, pagina_id)
    if pagina is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Página não encontrada.")
    capitulo_id = pagina.capitulo_id
    return iniciar_tarefa_do_capitulo(
        lambda tid: colocar_traducao(tid, capitulo_id, True, [pagina_id]), capitulo_id
    )

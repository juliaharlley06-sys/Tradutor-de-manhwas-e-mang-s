"""Rotas da limpeza das páginas (apagar o texto original e reconstruir o fundo)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.comum import iniciar_tarefa_do_capitulo
from app.core.db import get_db
from app.models import schemas
from app.models.tabelas import Capitulo, Pagina
from app.pipeline import limpeza as motor
from app.services.limpeza import limpar_capitulo

router = APIRouter(prefix="/api")


@router.post(
    "/capitulos/{capitulo_id}/limpar",
    response_model=schemas.TarefaCriada,
    status_code=status.HTTP_202_ACCEPTED,
)
def limpar(capitulo_id: int, dados: schemas.Limpar, db: Session = Depends(get_db)):
    """Apaga o texto original das páginas já lidas. Acompanhe por GET /api/tarefas/{tarefa_id}.

    Na primeira vez, baixa o modelo de limpeza (cerca de 200 MB).
    """
    if db.get(Capitulo, capitulo_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Capítulo não encontrado.")
    return iniciar_tarefa_do_capitulo(lambda tid: limpar_capitulo(tid, capitulo_id, dados.refazer), capitulo_id)


@router.post(
    "/paginas/{pagina_id}/limpar",
    response_model=schemas.TarefaCriada,
    status_code=status.HTTP_202_ACCEPTED,
)
def limpar_uma_pagina(pagina_id: int, db: Session = Depends(get_db)):
    """Limpa (de novo) só esta página, por exemplo depois de ajustar os textos dela."""
    pagina = db.get(Pagina, pagina_id)
    if pagina is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Página não encontrada.")
    capitulo_id = pagina.capitulo_id
    return iniciar_tarefa_do_capitulo(
        lambda tid: limpar_capitulo(tid, capitulo_id, True, [pagina_id]), capitulo_id
    )


@router.get("/limpeza/modelo")
def estado_do_modelo() -> dict:
    """Se o modelo de limpeza já foi baixado (e o tamanho do download, se não)."""
    return {"baixado": motor.esta_baixado(), "tamanho": motor.TAMANHO_DOWNLOAD}

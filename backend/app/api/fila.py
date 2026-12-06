"""Rotas para importar vários capítulos de uma vez e da fila de processamento."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.traducao import SEM_CHAVE, acesso_claude, motor_padrao
from app.core.db import get_db
from app.models import schemas
from app.models.tabelas import Capitulo, Obra
from app.pipeline.lote import planejar
from app.services import fila

router = APIRouter(prefix="/api")


@router.post("/obras/{obra_id}/capitulos/planejar-lote", response_model=list[schemas.CapituloDoLoteOut])
def planejar_lote(obra_id: int, dados: schemas.PlanejarLote, db: Session = Depends(get_db)):
    """Número de cada capítulo de uma pasta com várias subpastas, lido do nome ("Cap 12",
    "Chapter 012"), em ordem crescente. Os números que a obra já tem vêm marcados como repetidos.
    Depois, importe cada um por POST /api/obras/{id}/capitulos com o `numero` daqui."""
    if db.get(Obra, obra_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Obra não encontrada.")
    existentes = set(db.scalars(select(Capitulo.numero).where(Capitulo.obra_id == obra_id)))
    return [schemas.CapituloDoLoteOut(**vars(c)) for c in planejar(dados.nomes, existentes)]


@router.get("/fila", response_model=schemas.FilaOut)
def ver_fila():
    return fila.estado()


@router.post("/fila", response_model=schemas.AdicionadosNaFila, status_code=status.HTTP_202_ACCEPTED)
def adicionar_na_fila(dados: schemas.AdicionarNaFila, db: Session = Depends(get_db)):
    """Põe capítulos na fila do "Processar capítulo" (um de cada vez, na ordem em que entraram)."""
    configurada = acesso_claude()[0]
    if motor_padrao(configurada) == "claude" and not configurada:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, SEM_CHAVE)
    for capitulo_id in dados.capitulo_ids:
        capitulo = db.get(Capitulo, capitulo_id)
        if capitulo is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Capítulo não encontrado.")
        if not capitulo.obra.idioma_original:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "Escolha o idioma original da obra antes de processar."
            )
    return {"adicionados": fila.adicionar(dados.capitulo_ids)}


@router.delete("/fila/{capitulo_id}", status_code=status.HTTP_204_NO_CONTENT)
def tirar_da_fila(capitulo_id: int):
    """Tira da fila um capítulo que ainda está esperando."""
    if not fila.remover(capitulo_id):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Esse capítulo não está esperando na fila (ou já está sendo processado)."
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)

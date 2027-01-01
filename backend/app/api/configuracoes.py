"""Rotas do que o app faz sozinho: a pasta automática (services/pasta_automatica.py) e o que dá para desligar."""

import os

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import schemas
from app.models.tabelas import Obra
from app.services import configuracoes, pasta_automatica

router = APIRouter(prefix="/api")


@router.get("/configuracoes", response_model=schemas.Opcoes)
def ver_opcoes():
    return {nome: configuracoes.opcao(nome) for nome in schemas.Opcoes.model_fields}


@router.patch("/configuracoes", response_model=schemas.Opcoes)
def mudar_opcoes(dados: schemas.OpcoesAtualizar):
    for nome, ligada in dados.model_dump(exclude_none=True).items():
        configuracoes.escolher_opcao(nome, ligada)
    return ver_opcoes()


@router.get("/pasta-automatica", response_model=schemas.PastaAutomatica)
def ver_pasta_automatica():
    return pasta_automatica.estado()


@router.post("/obras/{obra_id}/abrir-pasta", status_code=status.HTTP_204_NO_CONTENT)
def abrir_pasta_da_obra(obra_id: int, db: Session = Depends(get_db)):
    """Abre a pasta da obra numa janela do Windows."""
    obra = db.get(Obra, obra_id)
    if obra is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Obra não encontrada.")
    os.startfile(pasta_automatica.pasta_da_obra(db, obra))
    return Response(status_code=status.HTTP_204_NO_CONTENT)

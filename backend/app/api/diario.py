"""Rotas do diário de leitura (services/diario.py)."""

import json
from collections import Counter
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.biblioteca import capa_da_obra_url
from app.core.db import get_db
from app.models import schemas
from app.models.tabelas import Capitulo, Diario, Obra
from app.services import diario

router = APIRouter(prefix="/api")


def _notas(db: Session, notas: list[Diario]) -> list[schemas.NotaDoDiario]:
    obras = {
        obra.id: obra
        for obra in db.scalars(
            select(Obra)
            .where(Obra.id.in_({n.obra_id for n in notas}))
            .options(selectinload(Obra.capitulos).selectinload(Capitulo.paginas))
        )
    }

    def capa(nota: Diario) -> str | None:
        if nota.obra_id in obras:
            return capa_da_obra_url(obras[nota.obra_id])
        return f"/api/diario/capas/{nota.obra_id}" if diario.capa_guardada(nota.obra_id).is_file() else None

    capas = {n.obra_id: capa(n) for n in notas}
    return [
        schemas.NotaDoDiario(
            id=n.id,
            dia=n.dia,
            obra_id=n.obra_id if n.obra_id in obras else None,
            obra_titulo=obras[n.obra_id].titulo if n.obra_id in obras else n.obra_titulo,
            capa_url=capas[n.obra_id],
            lidos=(lidos := json.loads(n.lidos_json)),
            baixados=[numero for numero in json.loads(n.baixados_json) if numero not in lidos],
            carimbos=json.loads(n.carimbos_json),
            terminou=n.terminou,
        )
        for n in notas
    ]


@router.get("/diario", response_model=schemas.DiarioDoMes)
def ver_mes(mes: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"), db: Session = Depends(get_db)):
    """O diário de um mês ("2026-12")."""
    notas = _notas(db, diario.do_mes(db, date.fromisoformat(f"{mes}-01")))
    com_leitura = [n for n in notas if n.lidos]
    por_obra = Counter()
    for nota in com_leitura:
        por_obra[nota.obra_titulo] += len(nota.lidos)
    return schemas.DiarioDoMes(
        notas=notas,
        resumo=schemas.ResumoDoMes(
            capitulos=por_obra.total(),
            dias=len({n.dia for n in com_leitura}),
            obras=len(por_obra),
            terminadas=sum(n.terminou for n in notas),
            preferida=por_obra.most_common(1)[0][0] if por_obra else None,
        ),
        primeiro_dia=diario.primeiro_dia(db),
    )


def _carregar(db: Session, nota_id: int) -> Diario:
    nota = db.get(Diario, nota_id)
    if nota is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esta anotação não está mais no diário.")
    return nota


@router.patch("/diario/{nota_id}", response_model=schemas.NotaDoDiario)
def mudar_nota(nota_id: int, dados: schemas.NotaAtualizar, db: Session = Depends(get_db)):
    """Carimba, ou passa para outro dia (junto com o que já houver dessa obra nele)."""
    nota = _carregar(db, nota_id)
    if dados.carimbos is not None:
        nota.carimbos_json = json.dumps(list(dict.fromkeys(dados.carimbos)))
    if dados.dia is not None:
        if dados.dia > date.today():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Esse dia ainda não chegou.")
        nota = diario.mudar_de_dia(db, nota, dados.dia)
    db.commit()
    return _notas(db, [nota])[0]


@router.delete("/diario/{nota_id}", status_code=status.HTTP_204_NO_CONTENT)
def apagar_nota(nota_id: int, db: Session = Depends(get_db)):
    """Some do diário; a lista de leitura não muda."""
    db.delete(_carregar(db, nota_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/diario/capas/{obra_id}")
def capa_de_obra_apagada(obra_id: int):
    arquivo = diario.capa_guardada(obra_id)
    if not arquivo.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esta capa não existe.")
    return FileResponse(arquivo, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})

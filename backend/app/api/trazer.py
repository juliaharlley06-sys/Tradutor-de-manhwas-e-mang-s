"""Rotas da busca de capítulos, já em português ou em inglês (services/trazer.py). Só respondem com o Suwayomi instalado."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import schemas
from app.models.tabelas import ATrazer, Obra
from app.pipeline import suwayomi
from app.pipeline.importacao import ler_imagem
from app.pipeline.suwayomi import CapituloLa, ObraLa, SuwayomiFora
from app.services import lista, trazer

router = APIRouter(prefix="/api")


def _carregar(db: Session, obra_id: int) -> Obra:
    obra = db.get(Obra, obra_id)
    if obra is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Obra não encontrada.")
    return obra


def _nao_deu(erro: SuwayomiFora) -> HTTPException:
    return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(erro))


def _obra_la(versoes: list[ObraLa]) -> schemas.ObraLa:
    primeira = versoes[0]
    return schemas.ObraLa(
        ids=[v.id for v in versoes],
        titulo=primeira.titulo,
        fonte=primeira.fonte,
        idiomas=[v.idioma for v in versoes],
        capa_url=f"/api/trazer/{primeira.id}/capa",
    )


def _da_obra(db: Session, obra: Obra, la: list[CapituloLa]) -> schemas.ObraParaTrazer:
    versoes = trazer.escolhida(obra)
    no_app = {c.numero for c in obra.capitulos}
    pedidos = set(db.scalars(select(ATrazer.numero).where(ATrazer.obra_id == obra.id, ATrazer.erro.is_(None))))
    return schemas.ObraParaTrazer(
        nome=trazer.nome_para_procurar(obra),
        idiomas=lista.idiomas_da_busca(obra),
        escolhida=_obra_la(versoes) if versoes else None,
        capitulos=[
            schemas.CapituloLa(
                numero=c.numero, em_portugues=c.idioma == "pt", no_app=c.numero in no_app, pedido=c.numero in pedidos
            )
            for c in la
        ],
    )


@router.get("/trazer", response_model=schemas.Trazendo)
def o_que_esta_vindo():
    return trazer.estado()


@router.get("/trazer/{id_la}/capa")
def capa(id_la: int):
    try:
        dados = suwayomi.capa(id_la)
    except SuwayomiFora as erro:
        raise _nao_deu(erro) from erro
    if (imagem := ler_imagem(dados)) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esta capa não existe.")
    tipo = "image/" + imagem.extensao[1:].replace("jpg", "jpeg")
    return Response(imagem.dados, media_type=tipo, headers={"Cache-Control": "private, max-age=86400"})


@router.get("/obras/{obra_id}/trazer/procurar", response_model=list[schemas.ObraLa])
def procurar(obra_id: int, nome: str = Query(min_length=2, max_length=300), db: Session = Depends(get_db)):
    obra = _carregar(db, obra_id)
    try:
        return [_obra_la(versoes) for versoes in trazer.procurar(obra, nome.strip())]
    except SuwayomiFora as erro:
        raise _nao_deu(erro) from erro


@router.get("/obras/{obra_id}/trazer", response_model=schemas.ObraParaTrazer)
def da_obra(obra_id: int, db: Session = Depends(get_db)):
    """A obra que ela escolheu e os capítulos que há lá agora. Antes de escolher, só o nome para procurar."""
    obra = _carregar(db, obra_id)
    try:
        la = trazer.capitulos(obra) if trazer.escolhida(obra) else []
    except SuwayomiFora as erro:
        raise _nao_deu(erro) from erro
    db.commit()
    return _da_obra(db, obra, la)


@router.put("/obras/{obra_id}/trazer", response_model=schemas.ObraParaTrazer)
def escolher(obra_id: int, dados: schemas.EscolherObraLa, db: Session = Depends(get_db)):
    obra = _carregar(db, obra_id)
    try:
        la = trazer.escolher(obra, dados.ids)
    except SuwayomiFora as erro:
        raise _nao_deu(erro) from erro
    db.commit()
    return _da_obra(db, obra, la)


@router.post("/obras/{obra_id}/trazer", response_model=schemas.Trazendo)
def pedir(obra_id: int, dados: schemas.TrazerCapitulos, db: Session = Depends(get_db)):
    obra = _carregar(db, obra_id)
    if not trazer.escolhida(obra):
        raise HTTPException(status.HTTP_409_CONFLICT, "Escolha primeiro qual é a obra.")
    try:
        trazer.pedir(db, obra, set(dados.numeros))
    except SuwayomiFora as erro:
        raise _nao_deu(erro) from erro
    return trazer.estado()


@router.delete("/obras/{obra_id}/trazer", response_model=schemas.Trazendo)
def desistir(obra_id: int, db: Session = Depends(get_db)):
    trazer.desistir(db, obra_id)
    return trazer.estado()

"""Rotas dos capítulos que já existem em português (services/em_portugues.py). Só respondem com o Suwayomi instalado."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import schemas
from app.models.tabelas import ATrazer, Obra
from app.pipeline import suwayomi
from app.pipeline.importacao import ler_imagem
from app.pipeline.suwayomi import CapituloLa, SuwayomiFora
from app.services import em_portugues

router = APIRouter(prefix="/api")


def _carregar(db: Session, obra_id: int) -> Obra:
    obra = db.get(Obra, obra_id)
    if obra is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Obra não encontrada.")
    return obra


def _nao_deu(erro: SuwayomiFora) -> HTTPException:
    return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(erro))


def _capa_url(id_la: int) -> str:
    return f"/api/em-portugues/{id_la}/capa"


def _da_obra(db: Session, obra: Obra, la: list[CapituloLa]) -> schemas.ObraEmPortugues:
    escolhida = em_portugues.escolhida(obra)
    no_app = {c.numero for c in obra.capitulos}
    pedidos = set(db.scalars(select(ATrazer.numero).where(ATrazer.obra_id == obra.id, ATrazer.erro.is_(None))))
    return schemas.ObraEmPortugues(
        nome=em_portugues.nome_para_procurar(obra),
        escolhida=escolhida and schemas.ObraLa(**escolhida, capa_url=_capa_url(escolhida["id"])),
        capitulos=[
            schemas.CapituloLa(numero=c.numero, no_app=c.numero in no_app, pedido=c.numero in pedidos) for c in la
        ],
    )


@router.get("/em-portugues", response_model=schemas.EmPortugues)
def o_que_esta_vindo():
    return em_portugues.estado()


@router.get("/em-portugues/procurar", response_model=list[schemas.ObraLa])
def procurar(nome: str = Query(min_length=2, max_length=300)):
    try:
        achadas = suwayomi.procurar(nome.strip())
    except SuwayomiFora as erro:
        raise _nao_deu(erro) from erro
    return [schemas.ObraLa(id=a.id, titulo=a.titulo, fonte=a.fonte, capa_url=_capa_url(a.id)) for a in achadas]


@router.get("/em-portugues/{id_la}/capa")
def capa(id_la: int):
    try:
        dados = suwayomi.capa(id_la)
    except SuwayomiFora as erro:
        raise _nao_deu(erro) from erro
    if (imagem := ler_imagem(dados)) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esta capa não existe.")
    tipo = "image/" + imagem.extensao[1:].replace("jpg", "jpeg")
    return Response(imagem.dados, media_type=tipo, headers={"Cache-Control": "private, max-age=86400"})


@router.get("/obras/{obra_id}/em-portugues", response_model=schemas.ObraEmPortugues)
def da_obra(obra_id: int, db: Session = Depends(get_db)):
    """A obra que ela escolheu e os capítulos que há lá agora. Antes de escolher, só o nome para procurar."""
    obra = _carregar(db, obra_id)
    try:
        la = em_portugues.capitulos(obra) if em_portugues.escolhida(obra) else []
    except SuwayomiFora as erro:
        raise _nao_deu(erro) from erro
    db.commit()
    return _da_obra(db, obra, la)


@router.put("/obras/{obra_id}/em-portugues", response_model=schemas.ObraEmPortugues)
def escolher(obra_id: int, dados: schemas.EscolherEmPortugues, db: Session = Depends(get_db)):
    obra = _carregar(db, obra_id)
    try:
        la = em_portugues.escolher(obra, dados.id)
    except SuwayomiFora as erro:
        raise _nao_deu(erro) from erro
    db.commit()
    return _da_obra(db, obra, la)


@router.post("/obras/{obra_id}/em-portugues/trazer", response_model=schemas.EmPortugues)
def trazer(obra_id: int, dados: schemas.TrazerEmPortugues, db: Session = Depends(get_db)):
    obra = _carregar(db, obra_id)
    if em_portugues.escolhida(obra) is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Escolha primeiro qual é a obra.")
    try:
        em_portugues.pedir(db, obra, set(dados.numeros))
    except SuwayomiFora as erro:
        raise _nao_deu(erro) from erro
    return em_portugues.estado()


@router.delete("/obras/{obra_id}/em-portugues/trazer", response_model=schemas.EmPortugues)
def desistir(obra_id: int, db: Session = Depends(get_db)):
    em_portugues.desistir(db, obra_id)
    return em_portugues.estado()

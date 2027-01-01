"""Rotas da lista de leitura (services/lista.py) e do catálogo de obras (services/catalogo.py). A lista em si vem em
`ObraResumo.leitura`, nas rotas da biblioteca."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.biblioteca import buscar_no_catalogo, obra_resumo
from app.core.db import get_db
from app.models import schemas
from app.models.tabelas import Obra
from app.pipeline import sites
from app.pipeline.catalogo import Achada, CatalogoFora
from app.services import catalogo, lista

router = APIRouter(prefix="/api")


def _carregar(db: Session, obra_id: int) -> Obra:
    obra = lista.carregar(db, obra_id)
    if obra is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Obra não encontrada.")
    return obra


def _salvar(db: Session, obra: Obra) -> schemas.ObraResumo:
    db.commit()
    return obra_resumo(obra)


# ---------- Até onde ela leu ----------

@router.post("/obras/{obra_id}/li", response_model=schemas.ObraResumo)
def li_ate(obra_id: int, dados: schemas.LidoAte, db: Session = Depends(get_db)):
    """ "Li até o capítulo…". Um número menor que o de antes corrige (e serve para desfazer)."""
    obra = _carregar(db, obra_id)
    lista.marcar_lido(db, obra, lista.NADA if dados.ate is None else dados.ate)
    return _salvar(db, obra)


@router.post("/obras/{obra_id}/ainda-nao-li", response_model=schemas.ObraResumo)
def ainda_nao_li(obra_id: int, db: Session = Depends(get_db)):
    """ "Já leu?" "Ainda não": a pergunta volta daqui a alguns dias."""
    obra = _carregar(db, obra_id)
    lista.ainda_nao_leu(obra)
    return _salvar(db, obra)


@router.post("/obras/{obra_id}/novidade-vista", response_model=schemas.ObraResumo)
def novidade_vista(obra_id: int, db: Session = Depends(get_db)):
    """Ela já sabe dos capítulos que saíram."""
    obra = _carregar(db, obra_id)
    obra.novidade_vista = lista.ler(obra).ultimo_lancado
    return _salvar(db, obra)


# ---------- Catálogo ----------

def _do_catalogo(achada: Achada) -> schemas.ObraDoCatalogo:
    return schemas.ObraDoCatalogo(
        serie_id=achada.id,
        titulo=achada.titulo,
        url=achada.url,
        tipo=achada.tipo,
        ano=achada.ano,
        adulta=achada.adulta,
        capa_url=f"/api/catalogo/{achada.id}/capa" if achada.capa else None,
    )


@router.get("/catalogo/procurar", response_model=list[schemas.ObraDoCatalogo])
def procurar_no_catalogo(nome: str = Query(min_length=2, max_length=300)):
    try:
        return [_do_catalogo(a) for a in catalogo.procurar(nome.strip())]
    except CatalogoFora as erro:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(erro)) from erro


@router.get("/obras/{obra_id}/nome-para-procurar")
def nome_para_procurar(obra_id: int, db: Session = Depends(get_db)) -> dict[str, str]:
    """O melhor palpite do nome da obra em inglês: o que está no link do site ou, sem ele, o título."""
    obra = _carregar(db, obra_id)
    return {"nome": (sites.nome_no_link(obra.site_url) if obra.site_url else None) or obra.titulo}


@router.get("/catalogo/{serie_id}/capa")
def capa_do_catalogo(serie_id: int):
    try:
        arquivo = catalogo.capa(serie_id)
    except CatalogoFora as erro:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(erro)) from erro
    return FileResponse(arquivo, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.put("/obras/{obra_id}/catalogo", response_model=schemas.ObraResumo)
def ligar_ao_catalogo(obra_id: int, dados: schemas.EscolherNoCatalogo, db: Session = Depends(get_db)):
    obra = _carregar(db, obra_id)
    catalogo.ligar(obra, buscar_no_catalogo(dados.serie_id))
    return _salvar(db, obra)


@router.delete("/obras/{obra_id}/catalogo", response_model=schemas.ObraResumo)
def desligar_do_catalogo(obra_id: int, db: Session = Depends(get_db)):
    """Era outra obra."""
    obra = _carregar(db, obra_id)
    catalogo.desligar(obra)
    return _salvar(db, obra)


@router.get("/obras/{obra_id}/parecidas", response_model=list[schemas.ObraDoCatalogo])
def parecidas(obra_id: int, db: Session = Depends(get_db)):
    """Até três obras que lembram esta (só nome e capa: o resumo pode contar a história)."""
    try:
        return [_do_catalogo(a) for a in catalogo.parecidas(db, _carregar(db, obra_id))]
    except CatalogoFora as erro:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(erro)) from erro

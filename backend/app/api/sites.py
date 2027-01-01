"""Rotas dos sites de onde ela pega capítulos: a lista deles (services/meus_sites.py) e o que há neles agora
(services/no_site.py)."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import schemas
from app.models.tabelas import Site
from app.pipeline import sites
from app.services import lista, meus_sites, no_site

router = APIRouter(prefix="/api")


def _site_out(db: Session, site: Site) -> schemas.SiteOut:
    obras = meus_sites.obras_do_site(db, site)
    vistos = [visto for obra in obras if (visto := lista.no_site(obra))]
    estados = ["ok" if visto["capitulos"] else visto["estado"] for visto in vistos]
    return schemas.SiteOut(
        id=site.id,
        nome=site.nome,
        dominio=site.dominio,
        url=site.url,
        obras=[schemas.ObraDoSite(id=obra.id, titulo=obra.titulo, url=obra.site_url) for obra in obras],
        estado="ok" if "ok" in estados else estados[0] if estados else None,
    )


def _carregar(db: Session, site_id: int) -> Site:
    site = db.get(Site, site_id)
    if site is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Este site não está mais na lista.")
    return site


def _link(link: str) -> str:
    arrumado = sites.arrumar(link)
    if arrumado is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Isto não parece o link de um site.")
    return arrumado


@router.get("/sites", response_model=list[schemas.SiteOut])
def listar_sites(db: Session = Depends(get_db)):
    return [_site_out(db, site) for site in db.scalars(select(Site).order_by(func.lower(Site.nome)))]


@router.post("/sites", response_model=schemas.SiteOut, status_code=status.HTTP_201_CREATED)
def acrescentar_site(dados: schemas.SiteCriar, db: Session = Depends(get_db)):
    try:
        return _site_out(db, meus_sites.acrescentar(db, _link(dados.url), dados.nome.strip()))
    except meus_sites.SiteRepetido as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro


@router.patch("/sites/{site_id}", response_model=schemas.SiteOut)
def mudar_site(site_id: int, dados: schemas.SiteAtualizar, db: Session = Depends(get_db)):
    """Com o endereço novo, os links das obras que usam o site mudam junto."""
    site = _carregar(db, site_id)
    link = None if dados.url is None else _link(dados.url)
    try:
        mudou = meus_sites.mudar(db, site, link, None if dados.nome is None else dados.nome.strip())
    except meus_sites.SiteRepetido as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro
    if mudou:
        no_site.comecar()
    return _site_out(db, site)


@router.delete("/sites/{site_id}", status_code=status.HTTP_204_NO_CONTENT)
def tirar_site(site_id: int, db: Session = Depends(get_db)):
    """Sai só da lista: as obras continuam com o link delas."""
    db.delete(_carregar(db, site_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/no-site", response_model=schemas.OlhadaNosSites)
def ver_olhada():
    return no_site.estado()


@router.post("/no-site", response_model=schemas.OlhadaNosSites)
def olhar_os_sites():
    """Ela abriu o app: vê se saiu algo novo (menos nas obras olhadas há poucos minutos)."""
    no_site.comecar()
    return no_site.estado()

"""A lista dos sites de onde ela pega capítulos.

O site do link de uma obra entra sozinho, e uma vez só: o que não se repete é o endereço (`sites.nome_do_site`). Ela também
acrescenta, muda e tira. Os sites de capítulos trocam de endereço de vez em quando: mudando aqui, os links das obras mudam
junto.
"""

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, object_session

from app.core.db import SessionLocal
from app.models.tabelas import Obra, Site
from app.pipeline import sites
from app.services import configuracoes


class SiteRepetido(Exception):
    """A mensagem já é para a usuária."""


def por_na_obra(db: Session, obra: Obra, link: str | None) -> None:
    """Onde ela pega os capítulos desta obra."""
    obra.site_url = link
    if link:
        _lembrar(db, link)


def _lembrar(db: Session, link: str) -> None:
    dominio = sites.nome_do_site(link)
    novo = {"dominio": dominio, "nome": dominio, "url": sites.pagina_inicial(link)}
    db.execute(insert(Site).values(novo).on_conflict_do_nothing())


def nome_para_ela(obra: Obra) -> str:
    """O nome que ela deu ao site desta obra; sem ele na lista, o endereço."""
    dominio = sites.nome_do_site(obra.site_url)
    return object_session(obra).scalar(select(Site.nome).where(Site.dominio == dominio)) or dominio


def obras_do_site(db: Session, site: Site) -> list[Obra]:
    com_link = db.scalars(select(Obra).where(Obra.site_url.is_not(None)).order_by(Obra.titulo))
    return [obra for obra in com_link if sites.nome_do_site(obra.site_url) == site.dominio]


def _exigir_novo(db: Session, dominio: str, menos: int | None = None) -> None:
    igual = db.scalar(select(Site).where(Site.dominio == dominio))
    if igual is not None and igual.id != menos:
        raise SiteRepetido(f"O {igual.nome} já está na sua lista.")


def acrescentar(db: Session, link: str, nome: str) -> Site:
    dominio = sites.nome_do_site(link)
    _exigir_novo(db, dominio)
    site = Site(dominio=dominio, nome=nome or dominio, url=link)
    db.add(site)
    db.commit()
    return site


def mudar(db: Session, site: Site, link: str | None, nome: str | None) -> bool:
    """Devolve se o endereço mudou (e, com ele, o link das obras)."""
    mudou = False
    if link is not None:
        dominio = sites.nome_do_site(link)
        _exigir_novo(db, dominio, menos=site.id)
        if mudou := dominio != site.dominio:
            for obra in obras_do_site(db, site):
                obra.site_url = sites.mudar_de_site(obra.site_url, link)
            if site.nome == site.dominio:
                site.nome = dominio
        site.dominio, site.url = dominio, link
    if nome is not None:
        site.nome = nome or site.dominio
    db.commit()
    return mudou


def comecar_a_lista() -> None:
    """Uma vez: os sites das obras que já tinham link antes de a lista existir."""
    if configuracoes.versao_feita("sites") < 1:
        with SessionLocal() as db:
            for link in db.scalars(select(Obra.site_url).where(Obra.site_url.is_not(None)).order_by(Obra.id)).all():
                _lembrar(db, link)
            db.commit()
        configuracoes.marcar_versao_feita("sites", 1)

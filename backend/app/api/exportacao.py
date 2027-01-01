"""Rotas da exportação (CBZ ou PDF). São GET para o navegador baixar direto, com a barra de download dele.

O que ela baixa entra na lista de leitura e no diário (ver services/lista.py)."""

import logging
import threading
import unicodedata
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.db import SessionLocal, get_db
from app.models.tabelas import Capitulo, Obra
from app.services import exportacao, lista

router = APIRouter(prefix="/api")
_uma_por_vez = threading.Lock()
_log = logging.getLogger(__name__)

_TIPOS = {"cbz": "application/vnd.comicbook+zip", "pdf": "application/pdf", "zip": "application/zip"}


def _para_baixar(nome: str) -> dict[str, str]:
    """Cabeçalho que faz o navegador baixar com o nome certo (com acentos)."""
    simples = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().replace('"', "")
    return {"Content-Disposition": f"attachment; filename=\"{simples}\"; filename*=UTF-8''{quote(nome)}"}


def _anotar(capitulos: list[Capitulo]) -> None:
    vao = {c.id for c in capitulos}
    try:
        with _uma_por_vez, SessionLocal() as db:
            obra = lista.carregar(db, capitulos[0].obra_id)
            lista.baixou(db, obra, [c for c in obra.capitulos if c.id in vao])
            db.commit()
    except Exception:  # noqa: BLE001  (um problema na lista não pode impedir o download)
        _log.exception("Não consegui anotar o download na lista de leitura")


def _arquivo_de_um(capitulo: Capitulo, formato: str) -> Response:
    try:
        preparado = exportacao.preparar(capitulo)
    except exportacao.NadaParaExportar as erro:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(erro)) from erro
    arquivo = exportacao.montar(preparado, formato)
    _anotar([capitulo])
    return Response(arquivo, media_type=_TIPOS[formato], headers=_para_baixar(f"{preparado.nome}.{formato}"))


@router.get("/capitulos/{capitulo_id}/exportar")
def exportar_capitulo(capitulo_id: int, formato: Literal["cbz", "pdf"] = "cbz", db: Session = Depends(get_db)):
    capitulo = db.get(Capitulo, capitulo_id)
    if capitulo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Capítulo não encontrado.")
    return _arquivo_de_um(capitulo, formato)


@router.get("/obras/{obra_id}/exportar")
def exportar_capitulos(
    obra_id: int,
    formato: Literal["cbz", "pdf"] = "cbz",
    capitulos: list[int] | None = Query(None, description="Ids dos capítulos; sem nenhum, todos da obra."),
    db: Session = Depends(get_db),
):
    """Vários capítulos: um .zip com um arquivo por capítulo (um capítulo só: o arquivo dele)."""
    obra = db.scalar(
        select(Obra).where(Obra.id == obra_id).options(selectinload(Obra.capitulos).selectinload(Capitulo.paginas))
    )
    if obra is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Obra não encontrada.")
    escolhidos = [c for c in obra.capitulos if not capitulos or c.id in set(capitulos)]  # em ordem de número
    if capitulos and len(escolhidos) != len(set(capitulos)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Algum desses capítulos não é desta obra.")
    if not escolhidos:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Esta obra ainda não tem capítulos.")
    if len(escolhidos) == 1:
        return _arquivo_de_um(escolhidos[0], formato)
    preparados, vao = [], []
    for capitulo in escolhidos:
        try:
            preparados.append(exportacao.preparar(capitulo))
            vao.append(capitulo)
        except exportacao.NadaParaExportar:
            continue  # capítulo sem páginas: fica de fora
    if not preparados:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Esses capítulos não têm páginas para exportar.")
    pasta = exportacao.nome_de_arquivo(obra.titulo)
    primeiro, ultimo = preparados[0].numero, preparados[-1].numero
    _anotar(vao)
    nome = f"{pasta} - Capítulos {exportacao.formatar_numero(primeiro)} a {exportacao.formatar_numero(ultimo)} ({formato.upper()}).zip"
    return StreamingResponse(
        exportacao.zip_de_varios(preparados, formato, pasta),
        media_type=_TIPOS["zip"],
        headers=_para_baixar(nome),
    )

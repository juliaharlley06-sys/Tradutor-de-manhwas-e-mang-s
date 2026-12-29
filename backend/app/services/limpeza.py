"""Limpeza (apagar o texto original) de capítulos ou páginas, como tarefa em segundo plano."""

from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.core.texto import plural
from app.models.tabelas import Capitulo, Pagina
from app.pipeline import limpeza as motor
from app.pipeline.importacao import ErroImportacao
from app.pipeline.marcas import e_anuncio, e_marca_dagua
from app.services import tarefas
from app.services.capitulos import paginas_da_historia, pasta_capitulo, sites_do_capitulo
from app.services.leitura import marcar_insercao_desatualizada


def _precisa_limpar(pagina: Pagina, refazer: bool) -> bool:
    if pagina.ocr_feito_em is None:
        return False
    return refazer or pagina.limpeza_feita_em is None or pagina.limpeza_desatualizada


def _o_que_apagar(
    pagina: Pagina, sites: frozenset[str]
) -> tuple[list[motor.AreaDeTexto], list[motor.AreaDeTexto], list[tuple[int, int]], list[motor.AreaDeTexto]]:
    """(textos a apagar, anúncios do grupo, faixas dos textos da história que protegem o painel, o que fica no
    desenho)."""
    areas, anuncios, protegidas, ficam = [], [], [], []
    for b in pagina.blocos:
        marca = e_marca_dagua(b.texto_original, sites)
        area = motor.AreaDeTexto.do_bloco(b.x, b.y, b.largura, b.altura, b.linhas_json, marca)
        if not motor.sera_apagado(b.apagar, b.texto_original, b.confianca, b.editado, sites):
            ficam.append(area)
            continue
        areas.append(area)
        if marca and b.apagar is None and e_anuncio(b.texto_original):
            anuncios.append(area)
        elif not marca:
            protegidas.append((b.y, b.y + b.altura))
    return areas, anuncios, protegidas, ficam


def limpar_capitulo(tarefa_id: str, capitulo_id: int, refazer: bool, pagina_ids: list[int] | None = None) -> None:
    """Limpa as páginas do capítulo (ou só `pagina_ids`) cujo texto já foi lido."""
    with SessionLocal() as db:
        capitulo = db.scalar(
            select(Capitulo)
            .where(Capitulo.id == capitulo_id)
            .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        )
        if capitulo is None:
            raise ErroImportacao("O capítulo não existe mais.")
        obra_id = capitulo.obra_id
        sites = sites_do_capitulo(capitulo)
        candidatas = [p for p in paginas_da_historia(capitulo) if pagina_ids is None or p.id in pagina_ids]
        if candidatas and all(p.ocr_feito_em is None for p in candidatas):
            raise ErroImportacao("Leia o texto do capítulo antes de limpar.")
        paginas = [
            (p.id, p.arquivo, *_o_que_apagar(p, sites))
            for p in candidatas
            if _precisa_limpar(p, refazer or pagina_ids is not None)
        ]

    if not paginas:
        tarefas.atualizar(
            tarefa_id, estado="concluida", etapa="As páginas deste capítulo já estão limpas.", capitulo_id=capitulo_id
        )
        return

    reconstrutor = motor.reconstrutor
    if not reconstrutor.trava.acquire(blocking=False):
        tarefas.atualizar(tarefa_id, etapa="Esperando outra limpeza terminar…")
        reconstrutor.trava.acquire()
    try:
        reconstrutor.baixar(lambda mensagem: tarefas.atualizar(tarefa_id, etapa=mensagem))
        tarefas.atualizar(tarefa_id, etapa="Preparando a limpeza…")
        reconstrutor.carregar()

        pasta = pasta_capitulo(obra_id, capitulo_id) / "limpas"
        pasta.mkdir(parents=True, exist_ok=True)
        areas_apagadas = 0
        paineis = 0
        for posicao, (pagina_id, arquivo, areas, anuncios, protegidas, ficam) in enumerate(paginas, start=1):
            tarefas.atualizar(
                tarefa_id,
                etapa=f"Apagando o texto da página {posicao} de {len(paginas)}…",
                feito=posicao - 1,
                total=len(paginas),
            )
            destino = None
            if areas:
                resultado = motor.limpar_pagina(
                    DATA_DIR / arquivo, areas, anuncios=anuncios, protegidas=protegidas, ficam=ficam
                )
                paineis += resultado.paineis
                caminho = pasta / f"{Path(arquivo).stem}.png"  # não a ordem: a usuária pode mudá-la
                resultado.imagem.save(caminho, format="PNG", optimize=False)
                destino = caminho.relative_to(DATA_DIR).as_posix()
                areas_apagadas += len(areas)
            with SessionLocal() as db:
                pagina = db.get(Pagina, pagina_id)
                if pagina is None:
                    raise ErroImportacao("O capítulo foi apagado durante a limpeza.")
                if destino is None and pagina.arquivo_limpo:
                    (DATA_DIR / pagina.arquivo_limpo).unlink(missing_ok=True)
                pagina.arquivo_limpo = destino
                pagina.limpeza_feita_em = datetime.now()
                pagina.limpeza_desatualizada = False
                pagina.regra_limpeza = motor.REGRA_LIMPEZA
                marcar_insercao_desatualizada(pagina)
                db.commit()
    finally:
        reconstrutor.descarregar()
        reconstrutor.trava.release()

    tarefas.atualizar(
        tarefa_id,
        estado="concluida",
        etapa=f"Pronto! Apaguei {plural(areas_apagadas, 'texto', 'textos')} em "
        f"{plural(len(paginas), 'página', 'páginas')}"
        + (f" e {plural(paineis, 'painel de anúncio', 'painéis de anúncio')} do grupo de tradução" if paineis else "")
        + ". O original continua guardado.",
        feito=len(paginas),
        total=len(paginas),
        capitulo_id=capitulo_id,
    )

"""Limpeza (apagar o texto original) de capítulos ou páginas, como tarefa em segundo plano."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.core.texto import plural
from app.models.tabelas import Capitulo, Pagina
from app.pipeline import limpeza as motor
from app.pipeline.importacao import ErroImportacao
from app.services import tarefas
from app.services.capitulos import pasta_capitulo
from app.services.leitura import marcar_insercao_desatualizada


def _precisa_limpar(pagina: Pagina, refazer: bool) -> bool:
    if pagina.ocr_feito_em is None:
        return False
    return refazer or pagina.limpeza_feita_em is None or pagina.limpeza_desatualizada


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
        candidatas = [p for p in capitulo.paginas if pagina_ids is None or p.id in pagina_ids]
        if candidatas and all(p.ocr_feito_em is None for p in candidatas):
            raise ErroImportacao("Leia o texto do capítulo antes de limpar.")
        paginas = [
            (
                p.id,
                p.ordem,
                p.arquivo,
                [
                    motor.AreaDeTexto.do_bloco(b.x, b.y, b.largura, b.altura, b.linhas_json)
                    for b in p.blocos
                    if motor.sera_apagado(b.apagar, b.texto_original, b.confianca, b.editado)
                ],
            )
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
        for posicao, (pagina_id, ordem, arquivo, areas) in enumerate(paginas, start=1):
            tarefas.atualizar(
                tarefa_id,
                etapa=f"Apagando o texto da página {posicao} de {len(paginas)}…",
                feito=posicao - 1,
                total=len(paginas),
            )
            destino = None
            if areas:
                resultado = motor.limpar_pagina(DATA_DIR / arquivo, areas)
                caminho = pasta / f"{ordem:04d}.png"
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
                marcar_insercao_desatualizada(pagina)
                db.commit()
    finally:
        reconstrutor.descarregar()
        reconstrutor.trava.release()

    tarefas.atualizar(
        tarefa_id,
        estado="concluida",
        etapa=f"Pronto! Apaguei {plural(areas_apagadas, 'texto', 'textos')} em "
        f"{plural(len(paginas), 'página', 'páginas')}. O original continua guardado.",
        feito=len(paginas),
        total=len(paginas),
        capitulo_id=capitulo_id,
    )

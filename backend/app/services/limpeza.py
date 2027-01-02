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
from app.pipeline.marcas import EM_PORTUGUES, creditos_da_pagina, e_marca_dagua, forca_do_anuncio, idioma_do_contexto
from app.services import tarefas
from app.services.capitulos import paginas_da_historia, pasta_capitulo, sites_do_capitulo
from app.services.leitura import marcar_insercao_desatualizada


def _precisa_limpar(pagina: Pagina, refazer: bool) -> bool:
    if pagina.ocr_feito_em is None:
        return False
    return refazer or pagina.limpeza_feita_em is None or pagina.limpeza_desatualizada


def o_que_apagar(
    pagina: Pagina, sites: frozenset[str]
) -> tuple[list[motor.AreaDeTexto], list[motor.AreaDeTexto]]:
    """(textos a apagar, os que ficam). Num capítulo que já veio em português, só se apaga o que é do grupo de tradução."""
    areas, ficam = [], []
    em_portugues = idioma_do_contexto(sites) == EM_PORTUGUES
    creditos = creditos_da_pagina([b.texto_original for b in pagina.blocos], sites)
    for i, b in enumerate(pagina.blocos):
        marca = i in creditos or e_marca_dagua(b.texto_original, sites)
        anuncio = max(forca_do_anuncio(b.texto_original), i in creditos) if marca and b.apagar is None else 0
        area = motor.AreaDeTexto.do_bloco(b.x, b.y, b.largura, b.altura, b.linhas_json, marca, anuncio)
        apagar = marca if em_portugues else motor.sera_apagado(b.apagar, b.texto_original, b.confianca, b.editado, sites)
        (areas if apagar else ficam).append(area)
    return areas, ficam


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
        # Num capítulo que já está em português, o que fica são as falas: nada pode passar por cima delas.
        em_portugues = bool(capitulo.em_portugues)
        o_que_fica = "falas" if em_portugues else "ficam"
        candidatas = [p for p in paginas_da_historia(capitulo) if pagina_ids is None or p.id in pagina_ids]
        if candidatas and all(p.ocr_feito_em is None for p in candidatas):
            raise ErroImportacao("Leia o texto do capítulo antes de limpar.")
        paginas = [
            (p.id, p.arquivo, *o_que_apagar(p, sites))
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
        if any(areas for *_, areas, _ in paginas):
            reconstrutor.baixar(lambda mensagem: tarefas.atualizar(tarefa_id, etapa=mensagem))
            tarefas.atualizar(tarefa_id, etapa="Preparando a limpeza…")
            reconstrutor.carregar()

        pasta = pasta_capitulo(obra_id, capitulo_id) / "limpas"
        pasta.mkdir(parents=True, exist_ok=True)
        areas_apagadas = 0
        anuncios = 0
        for posicao, (pagina_id, arquivo, areas, ficam) in enumerate(paginas, start=1):
            tarefas.atualizar(
                tarefa_id,
                etapa=f"{'Procurando anúncios na' if em_portugues else 'Apagando o texto da'} página {posicao} de {len(paginas)}…",
                feito=posicao - 1,
                total=len(paginas),
            )
            destino, faixas = None, []
            if areas:
                resultado = motor.limpar_pagina(DATA_DIR / arquivo, areas, **{o_que_fica: ficam})
                faixas = resultado.faixas
                anuncios += len(faixas) + len(resultado.selos)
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
                for bloco in pagina.blocos:
                    bloco.no_anuncio = any(faixa.tem(bloco.y, bloco.y + bloco.altura) for faixa in faixas)
                marcar_insercao_desatualizada(pagina)
                db.commit()
    finally:
        reconstrutor.descarregar()
        reconstrutor.trava.release()

    if em_portugues:
        fim = "Não há mais nada do grupo de tradução nas páginas."
        if areas_apagadas:
            fim = f"Apaguei {plural(areas_apagadas, 'texto', 'textos')} do grupo de tradução. O original continua guardado."
    else:
        fim = f"Pronto! Apaguei {plural(areas_apagadas, 'texto', 'textos')} em {plural(len(paginas), 'página', 'páginas')}"
        fim += f" e {plural(anuncios, 'anúncio', 'anúncios')} do grupo de tradução" if anuncios else ""
        fim += ". O original continua guardado."
    tarefas.atualizar(
        tarefa_id,
        estado="concluida",
        etapa=fim,
        feito=len(paginas),
        total=len(paginas),
        capitulo_id=capitulo_id,
    )

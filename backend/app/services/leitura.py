"""Leitura do texto (OCR) de capítulos inteiros, como tarefa em segundo plano."""

import json
from datetime import datetime
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.texto import plural
from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.models.tabelas import Bloco, Capitulo, Pagina
from app.pipeline import ja_em_portugues
from app.pipeline.importacao import ErroImportacao
from app.pipeline.ocr import IDIOMAS, REGRA_LEITURA, BlocoDetectado, leitor
from app.pipeline.ordem_leitura import e_manga, e_tira, ordenar
from app.services import tarefas
from app.services.capitulos import falta_ler, usuaria_mexeu


def _linhas_para_json(bloco: BlocoDetectado) -> str:
    return json.dumps(
        [{"texto": l.texto, "confianca": round(l.confianca, 3), "caixa": l.caixa} for l in bloco.linhas],
        ensure_ascii=False,
    )


def novo_bloco(pagina_id: int, ordem: int, detectado: BlocoDetectado, editado: bool = False) -> Bloco:
    return Bloco(
        pagina_id=pagina_id,
        ordem=ordem,
        x=detectado.x,
        y=detectado.y,
        largura=detectado.largura,
        altura=detectado.altura,
        texto_original=detectado.texto,
        confianca=detectado.confianca,
        vertical=detectado.vertical,
        linhas_json=_linhas_para_json(detectado),
        editado=editado,
    )


def marcar_insercao_desatualizada(pagina: Pagina) -> None:
    """A tradução (ou o fundo) da página mudou: se ela já estava pronta, vale colocar de novo."""
    if pagina.insercao_feita_em is not None:
        pagina.insercao_desatualizada = True


def marcar_limpeza_desatualizada(pagina: Pagina) -> None:
    """Os textos da página mudaram: se ela já foi limpa (ou ficou pronta), vale refazer."""
    if pagina.limpeza_feita_em is not None:
        pagina.limpeza_desatualizada = True
    marcar_insercao_desatualizada(pagina)


@lru_cache(maxsize=64)
def _e_manga(arquivos: tuple[str, ...]) -> bool:
    return e_manga([DATA_DIR / a for a in arquivos])


def na_ordem_de_leitura(pagina: Pagina, blocos: list, idioma: str | None) -> list:
    """Os textos (blocos do banco ou recém-lidos) na ordem em que se lê a página. Mangá é lido da direita para a
    esquerda, também em inglês."""
    da_direita = idioma == "ja"
    if idioma == "en" and len(blocos) > 1 and not e_tira(pagina.largura, pagina.altura):
        da_direita = _e_manga(tuple(p.arquivo for p in pagina.capitulo.paginas if not p.propaganda))
    return ordenar(blocos, da_direita)


def renumerar_blocos(db: Session, pagina_id: int, idioma: str | None) -> None:
    """Recalcula a ordem de leitura dos blocos de uma página."""
    blocos = list(db.scalars(select(Bloco).where(Bloco.pagina_id == pagina_id)).all())
    for posicao, bloco in enumerate(na_ordem_de_leitura(db.get(Pagina, pagina_id), blocos, idioma), start=1):
        bloco.ordem = posicao


def ler_capitulo(tarefa_id: str, capitulo_id: int, idioma: str, refazer: bool) -> bool:
    """Lê o texto de todas as páginas do capítulo (pulando as já lidas, se refazer=False, e as
    páginas repetidas). As lidas antes de a leitura melhorar são lidas de novo. No fim, confere a ordem das páginas e tira
    as que não são da história.

    Devolve True se ela descobre que o capítulo já está em português: aí para no meio, porque o caminho dele é outro (ver
    ja_em_portugues.py)."""
    from app.services import ordem_paginas
    from app.services.ja_em_portugues import preparar
    from app.services.propaganda import aprender_grupo, marcar_propaganda, tirar_as_das_pontas, tirar_paginas_do_grupo

    with SessionLocal() as db:
        capitulo = db.get(Capitulo, capitulo_id)
        if capitulo is None:
            raise ErroImportacao("O capítulo não existe mais.")
        obra_id = capitulo.obra_id
    tarefas.atualizar(tarefa_id, etapa="Procurando páginas de propaganda repetidas…")
    marcar_propaganda(obra_id, capitulo_liberado=capitulo_id)
    with SessionLocal() as db:
        capitulo = db.scalar(
            select(Capitulo)
            .where(Capitulo.id == capitulo_id)
            .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        )
        if capitulo is None:
            raise ErroImportacao("O capítulo não existe mais.")
        paginas = [
            (p.id, p.arquivo)
            for p in capitulo.paginas
            if not p.propaganda and (refazer or falta_ler(p))
        ]
        total = len(capitulo.paginas)
        propagandas = sum(1 for p in capitulo.paginas if p.propaganda)
        ja_sei = bool(capitulo.em_portugues)
        pode_estar_em_portugues = capitulo.em_portugues is None and not any(usuaria_mexeu(p) for p in capitulo.paginas)
    pulei = (
        f" Pulei {plural(propagandas, 'página que não é da história', 'páginas que não são da história')}."
        if propagandas
        else ""
    )

    if not paginas:
        tarefas.atualizar(
            tarefa_id,
            estado="concluida",
            etapa=f"O texto deste capítulo já foi lido.{pulei}",
            feito=total,
            total=total,
        )
        return False

    if not leitor.trava.acquire(blocking=False):
        tarefas.atualizar(tarefa_id, etapa="Esperando outra leitura terminar…")
        leitor.trava.acquire()
    try:
        tarefas.atualizar(
            tarefa_id, etapa=f"Preparando o leitor de {IDIOMAS[idioma]} (na primeira vez, baixa os modelos)…"
        )
        leitor.preparar(idioma)

        textos: list[str] = []
        em_portugues = False
        for posicao, (pagina_id, arquivo) in enumerate(paginas, start=1):
            tarefas.atualizar(
                tarefa_id,
                etapa=f"Lendo o texto da página {posicao} de {len(paginas)}…",
                feito=posicao - 1,
                total=len(paginas),
            )
            detectados = leitor.ler_pagina(DATA_DIR / arquivo, idioma, so_uma_vez=ja_sei)
            with SessionLocal() as db:
                pagina = db.get(Pagina, pagina_id)
                if pagina is None:  # capítulo apagado no meio da leitura
                    raise ErroImportacao("O capítulo foi apagado durante a leitura.")
                detectados = na_ordem_de_leitura(pagina, detectados, idioma)
                for antigo in db.scalars(select(Bloco).where(Bloco.pagina_id == pagina_id)).all():
                    db.delete(antigo)
                for ordem, detectado in enumerate(detectados, start=1):
                    db.add(novo_bloco(pagina_id, ordem, detectado))
                pagina.ocr_feito_em = datetime.now()
                pagina.regra_leitura = REGRA_LEITURA
                marcar_limpeza_desatualizada(pagina)
                db.commit()
            textos += [detectado.texto for detectado in detectados]
            if em_portugues := pode_estar_em_portugues and ja_em_portugues.parece(textos):
                break
    finally:
        leitor.trava.release()
    if em_portugues:
        preparar(capitulo_id)
        tarefas.atualizar(
            tarefa_id,
            estado="concluida",
            etapa="Este capítulo já está em português: não precisa de tradução.",
            feito=total,
            total=total,
            capitulo_id=capitulo_id,
        )
        return True
    tarefas.atualizar(tarefa_id, etapa="Conferindo a ordem das páginas…")
    aprender_grupo(obra_id)
    tiradas = tirar_paginas_do_grupo(capitulo_id)
    ordem_paginas.conferir(capitulo_id)
    tiradas += tirar_as_das_pontas(capitulo_id)
    if tiradas:
        pulei += f" Tirei {plural(tiradas, 'página que não é da história', 'páginas que não são da história')}."

    lidas = plural(len(paginas), "página", "páginas")
    tarefas.atualizar(
        tarefa_id,
        estado="concluida",
        etapa=(f"Li {lidas}." if ja_sei else f"Pronto! Encontrei {plural(len(textos), 'texto', 'textos')} em {lidas}.") + pulei,
        feito=len(paginas),
        total=len(paginas),
        capitulo_id=capitulo_id,
    )
    return False

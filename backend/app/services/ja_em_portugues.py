"""Os capítulos que já vêm em português. Não há o que traduzir: o app só lê o texto para achar o que é do grupo de tradução (a
página de créditos, o convite, o "leia em…" por cima dos quadros) e tira isso, como nos que ele traduz. O resto fica como veio.

`Capitulo.em_portugues`: True = já veio em português; False = ela disse que não; None = o app vê quando lê o texto (ver
leitura.ler_capitulo).
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Pagina
from app.pipeline.limpeza import REGRA_LIMPEZA
from app.pipeline.ocr import REGRA_LEITURA
from app.services import capas, fila, pasta_automatica
from app.services.capitulos import paginas_da_historia
from app.services.propaganda import deixar_como_veio, desfazer

LEITOR = "en"  # o de inglês lê as letras todas, e só erra um acento ou outro


def esta(capitulo_id: int) -> bool:
    with SessionLocal() as db:
        return bool(db.scalar(select(Capitulo.em_portugues).where(Capitulo.id == capitulo_id)))


def preparar(capitulo_id: int) -> None:
    """O capítulo está em português: as páginas voltam a ser as que vieram, e falta só tirar delas o que é do grupo."""
    with SessionLocal() as db:
        capitulo = _com_as_paginas(db, capitulo_id)
        if capitulo is None:  # ela o apagou enquanto isso
            return
        capitulo.em_portugues = True
        for pagina in paginas_da_historia(capitulo):
            desfazer(db, pagina)
        db.commit()


def terminar(capitulo_id: int) -> None:
    """O que era do grupo já saiu: o capítulo está pronto."""
    capas.gerar([capitulo_id])  # antes de os textos saírem: a capa foge dos balões
    with SessionLocal() as db:
        capitulo = _com_as_paginas(db, capitulo_id)
        if capitulo is None:
            return
        for pagina in paginas_da_historia(capitulo):
            for bloco in list(pagina.blocos):
                db.delete(bloco)
            pagina.insercao_feita_em = datetime.now()
            pagina.insercao_desatualizada = False
        db.commit()
    pasta_automatica.trocar_copia(capitulo_id)


def deixar_pronto(capitulo_id: int) -> None:
    """Não deu para procurar o que é do grupo: ela lê o capítulo como ele veio."""
    with SessionLocal() as db:
        capitulo = _com_as_paginas(db, capitulo_id)
        if capitulo is None:
            return
        for pagina in paginas_da_historia(capitulo):
            deixar_como_veio(db, pagina)
            pagina.regra_leitura, pagina.regra_limpeza = REGRA_LEITURA, REGRA_LIMPEZA
        db.commit()


def mudar(capitulo_id: int, em_portugues: bool) -> None:
    """Ela disse se o capítulo já está em português. Dos dois jeitos ele vai para a fila: para perder os anúncios, ou para ser
    traduzido, como os outros."""
    tem_idioma = True
    if em_portugues:
        fila.remover(capitulo_id)
        preparar(capitulo_id)
    else:
        with SessionLocal() as db:
            capitulo = _com_as_paginas(db, capitulo_id)
            capitulo.em_portugues = False
            for pagina in paginas_da_historia(capitulo):
                desfazer(db, pagina)
            db.commit()
            tem_idioma = bool(capitulo.obra.idioma_original)
    if tem_idioma:
        fila.adicionar([capitulo_id])


def _com_as_paginas(db: Session, capitulo_id: int) -> Capitulo | None:
    return db.scalar(
        select(Capitulo)
        .where(Capitulo.id == capitulo_id)
        .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
    )

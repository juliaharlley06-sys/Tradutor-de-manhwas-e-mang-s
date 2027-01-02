"""Os capítulos que já vêm em português: não há o que traduzir, e eles ficam prontos na hora, com as páginas como vieram.

`Capitulo.em_portugues`: True = já veio em português; False = ela disse que não; None = o app vê quando lê o texto (ver
leitura.ler_capitulo).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Pagina
from app.pipeline.limpeza import REGRA_LIMPEZA
from app.pipeline.ocr import REGRA_LEITURA
from app.services import fila, ordem_paginas
from app.services.capitulos import paginas_da_historia
from app.services.propaganda import deixar_como_veio, marcar_propaganda, tirar_as_das_pontas


def deixar_pronto(capitulo_id: int) -> None:
    with SessionLocal() as db:
        capitulo = _com_as_paginas(db, capitulo_id)
        if capitulo is None:  # ela o apagou enquanto isso
            return
        capitulo.em_portugues = True
        for pagina in paginas_da_historia(capitulo):
            deixar_como_veio(db, pagina)
            pagina.regra_leitura, pagina.regra_limpeza = REGRA_LEITURA, REGRA_LIMPEZA
        db.commit()
    # O que dá para conferir sem ler o texto.
    marcar_propaganda(capitulo.obra_id, capitulo_liberado=capitulo_id)
    ordem_paginas.conferir(capitulo_id)
    tirar_as_das_pontas(capitulo_id)


def mudar(capitulo_id: int, em_portugues: bool) -> None:
    """Ela disse se o capítulo já está em português. Se não está, ele vai para a fila, como os outros."""
    if em_portugues:
        fila.remover(capitulo_id)
        return deixar_pronto(capitulo_id)
    with SessionLocal() as db:
        capitulo = _com_as_paginas(db, capitulo_id)
        capitulo.em_portugues = False
        for pagina in paginas_da_historia(capitulo):
            pagina.ocr_feito_em = pagina.limpeza_feita_em = pagina.insercao_feita_em = None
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

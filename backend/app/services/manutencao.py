"""Ajustes feitos quando o app abre, para dados criados por versões anteriores."""

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Pagina
from app.pipeline.limpeza import REGRA_LIMPEZA, sera_apagado
from app.pipeline.marcas import e_marca_dagua
from app.services.capitulos import sites_do_capitulo
from app.services.leitura import marcar_limpeza_desatualizada


def rever_paginas_limpas_com_regra_antiga() -> int:
    """Páginas limpas antes das regras atuais: se a regra nova apaga algo que a antiga deixava
    (marcas d'água e créditos), a página fica "desatualizada", e o "Processar capítulo" a limpa
    de novo sozinho. Roda uma vez por página. Devolve quantas páginas foram marcadas."""
    marcadas = 0
    with SessionLocal() as db:
        antigas = db.scalars(
            select(Pagina).where(Pagina.regra_limpeza < REGRA_LIMPEZA).options(selectinload(Pagina.blocos))
        ).all()
        if not antigas:
            return 0
        sites_por_capitulo: dict[int, frozenset[str]] = {}
        for pagina in antigas:
            if pagina.limpeza_feita_em is not None:
                if pagina.capitulo_id not in sites_por_capitulo:
                    capitulo = db.scalar(
                        select(Capitulo)
                        .where(Capitulo.id == pagina.capitulo_id)
                        .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
                    )
                    sites_por_capitulo[pagina.capitulo_id] = sites_do_capitulo(capitulo)
                sites = sites_por_capitulo[pagina.capitulo_id]
                mudou = any(
                    b.apagar is None
                    and e_marca_dagua(b.texto_original, sites)
                    and sera_apagado(b.apagar, b.texto_original, b.confianca, b.editado, sites)
                    for b in pagina.blocos
                )
                if mudou and not pagina.limpeza_desatualizada:
                    marcar_limpeza_desatualizada(pagina)
                    marcadas += 1
            pagina.regra_limpeza = REGRA_LIMPEZA
        db.commit()
    return marcadas

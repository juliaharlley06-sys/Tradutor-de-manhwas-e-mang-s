"""Colocar a tradução nas páginas (capítulo inteiro ou páginas avulsas), como tarefa em segundo plano."""

from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.core.texto import plural
from app.models.tabelas import Capitulo, Pagina
from app.pipeline import insercao as motor
from app.pipeline.importacao import ErroImportacao
from app.pipeline.limpeza import AreaDeTexto, sera_apagado
from app.services import tarefas
from app.services.capitulos import paginas_da_historia, pasta_capitulo, precisa_traduzir, sites_do_capitulo


def _precisa_colocar(pagina: Pagina, refazer: bool) -> bool:
    if pagina.ocr_feito_em is None:
        return False
    return refazer or pagina.insercao_feita_em is None or pagina.insercao_desatualizada


def colocar_traducao(tarefa_id: str, capitulo_id: int, refazer: bool, pagina_ids: list[int] | None = None) -> None:
    """Escreve a tradução nos balões das páginas do capítulo (ou só de `pagina_ids`).

    Só entram os textos que foram apagados na limpeza; os que ficam no desenho (marcas d'água,
    pedaços do desenho, os marcados "Manter") não são cobertos.
    """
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
            raise ErroImportacao("Leia o texto do capítulo antes de colocar a tradução.")

        paginas = []
        sem_traducao = 0
        por_limpar = 0
        for pagina in candidatas:
            if not _precisa_colocar(pagina, refazer or pagina_ids is not None):
                continue
            textos, outras_areas, marcas = [], [], []
            for b in pagina.blocos:
                if not sera_apagado(b.apagar, b.texto_original, b.confianca, b.editado, sites):
                    outras_areas.append((b.x, b.y, b.x + b.largura, b.y + b.altura))
                elif b.no_anuncio or not precisa_traduzir(b.texto_original, sites):  # apagadas, nada a escrever no lugar
                    marcas.append(AreaDeTexto.do_bloco(b.x, b.y, b.largura, b.altura, b.linhas_json, marca_dagua=True))
                elif (b.traducao or "").strip():
                    textos.append(
                        motor.TextoParaColocar.do_bloco(
                            b.x, b.y, b.largura, b.altura, b.traducao, b.linhas_json, b.vertical,
                            igual=motor.mesmo_texto(b.texto_original, b.traducao),
                        )
                    )
                else:
                    sem_traducao += 1
            if textos and (pagina.limpeza_feita_em is None or pagina.limpeza_desatualizada):
                por_limpar += 1
            paginas.append(
                (pagina.id, pagina.arquivo_limpo or pagina.arquivo, pagina.arquivo, textos, outras_areas, marcas)
            )

    if por_limpar:
        raise ErroImportacao(
            f"Limpe as páginas antes de colocar a tradução ({plural(por_limpar, 'página precisa', 'páginas precisam')} de limpeza)."
        )
    if not paginas:
        tarefas.atualizar(
            tarefa_id, estado="concluida", etapa="A tradução já está em todas as páginas.", capitulo_id=capitulo_id
        )
        return
    if sem_traducao and not any(textos for *_, textos, _, _ in paginas):
        raise ErroImportacao("Traduza o capítulo antes de colocar a tradução.")

    pasta = pasta_capitulo(obra_id, capitulo_id) / "traduzidas"
    pasta.mkdir(parents=True, exist_ok=True)
    colocados = apertados = 0
    for posicao, (pagina_id, arquivo_base, arquivo_original, textos, outras_areas, marcas) in enumerate(paginas, 1):
        tarefas.atualizar(
            tarefa_id,
            etapa=f"Escrevendo a tradução na página {posicao} de {len(paginas)}…",
            feito=posicao - 1,
            total=len(paginas),
        )
        destino = None
        if textos:
            # Com a página original, cada texto sai no estilo dele (cor, contorno, itálico).
            resultado = motor.colocar_na_pagina(
                DATA_DIR / arquivo_base, textos, outras_areas, DATA_DIR / arquivo_original, marcas
            )
            caminho = pasta / f"{Path(arquivo_original).stem}.png"
            resultado.imagem.save(caminho, format="PNG")
            destino = caminho.relative_to(DATA_DIR).as_posix()
            colocados += len(resultado.colocacoes)
            apertados += resultado.apertados
        with SessionLocal() as db:
            pagina = db.get(Pagina, pagina_id)
            if pagina is None:
                raise ErroImportacao("O capítulo foi apagado enquanto a tradução era colocada.")
            if destino is None and pagina.arquivo_traduzido:
                (DATA_DIR / pagina.arquivo_traduzido).unlink(missing_ok=True)
            pagina.arquivo_traduzido = destino
            pagina.insercao_feita_em = datetime.now()
            pagina.insercao_desatualizada = False
            db.commit()

    avisos = []
    if apertados:
        avisos.append(
            f"{plural(apertados, 'texto ficou apertado', 'textos ficaram apertados')} no balão: "
            "vale conferir (dá para encurtar a tradução na revisão)."
        )
    if sem_traducao:
        avisos.append(f"{plural(sem_traducao, 'texto ainda sem tradução ficou', 'textos ainda sem tradução ficaram')} de fora.")
    tarefas.atualizar(
        tarefa_id,
        estado="concluida",
        etapa=f"Pronto! Coloquei a tradução de {plural(colocados, 'texto', 'textos')} "
        f"em {plural(len(paginas), 'página', 'páginas')}.",
        aviso=" ".join(avisos) or None,
        feito=len(paginas),
        total=len(paginas),
        capitulo_id=capitulo_id,
    )

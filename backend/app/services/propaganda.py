"""Páginas de propaganda repetidas: capas de outras obras, página de créditos e anúncios do grupo
que vêm IGUAIS (mesmo arquivo, byte por byte) em vários capítulos da obra.

Elas não fazem parte da história: o app não lê, não traduz, não limpa e não escreve nada nelas
(a imagem original fica como está, na mesma posição). Economiza muito tempo (numa obra real eram 9
páginas por capítulo, quase metade de todas) e evita estragar a arte dessas páginas.

Página igual em pelo menos `MINIMO_DE_CAPITULOS` capítulos diferentes conta como propaganda: páginas
da história nunca se repetem idênticas em capítulos diferentes.
"""

import hashlib
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Obra, Pagina
from app.services import tarefas

MINIMO_DE_CAPITULOS = 3


def impressao_digital(dados: bytes) -> str:
    return hashlib.sha1(dados).hexdigest()


def _preencher(db: Session, obra_id: int) -> None:
    """Calcula a impressão digital das páginas que ainda não têm (as importadas antes desta versão)."""
    faltando = db.scalars(
        select(Pagina).join(Capitulo).where(Capitulo.obra_id == obra_id, Pagina.hash_imagem.is_(None))
    ).all()
    for pagina in faltando:
        caminho: Path = DATA_DIR / pagina.arquivo
        if caminho.exists():
            pagina.hash_imagem = impressao_digital(caminho.read_bytes())
    if faltando:
        db.commit()


def repetidas(db: Session, obra_id: int) -> set[str]:
    """Impressões digitais das páginas que aparecem iguais em vários capítulos da obra."""
    return set(
        db.scalars(
            select(Pagina.hash_imagem)
            .join(Capitulo)
            .where(Capitulo.obra_id == obra_id, Pagina.hash_imagem.is_not(None))
            .group_by(Pagina.hash_imagem)
            .having(func.count(func.distinct(Pagina.capitulo_id)) >= MINIMO_DE_CAPITULOS)
        )
    )


def _usuaria_mexeu(pagina: Pagina) -> bool:
    return any(b.editado or b.traducao_editada or b.apagar is not None for b in pagina.blocos)


def marcar_propaganda(obra_id: int, capitulo_liberado: int | None = None) -> int:
    """Marca as páginas repetidas da obra como propaganda. As que já tinham sido processadas perdem
    os textos lidos e as versões limpa/traduzida (o original nunca muda) e passam a contar como
    prontas. Pula capítulos com outra tarefa em andamento (exceto `capitulo_liberado`, o da tarefa
    que chamou) e páginas em que a usuária mexeu. Devolve quantas páginas foram marcadas agora."""
    marcadas = 0
    with SessionLocal() as db:
        _preencher(db, obra_id)
        iguais = repetidas(db, obra_id)
        if not iguais:
            return 0
        paginas = db.scalars(
            select(Pagina)
            .join(Capitulo)
            .where(Capitulo.obra_id == obra_id, Pagina.hash_imagem.in_(iguais), Pagina.propaganda.is_(False))
            .options(selectinload(Pagina.blocos))
        ).all()
        agora = datetime.now()
        for pagina in paginas:
            if pagina.capitulo_id != capitulo_liberado and tarefas.capitulo_ocupado(pagina.capitulo_id):
                continue
            if _usuaria_mexeu(pagina):
                continue
            for bloco in list(pagina.blocos):
                db.delete(bloco)
            for arquivo in (pagina.arquivo_limpo, pagina.arquivo_traduzido):
                if arquivo:
                    (DATA_DIR / arquivo).unlink(missing_ok=True)
            pagina.arquivo_limpo = None
            pagina.arquivo_traduzido = None
            pagina.ocr_feito_em = pagina.ocr_feito_em or agora
            pagina.limpeza_feita_em = agora
            pagina.insercao_feita_em = agora
            pagina.limpeza_desatualizada = False
            pagina.insercao_desatualizada = False
            pagina.propaganda = True
            marcadas += 1
        db.commit()
    return marcadas


def rever_todas_as_obras() -> int:
    """Ao abrir o app: procura propaganda repetida em todas as obras (inclusive capítulos antigos)."""
    with SessionLocal() as db:
        obras = db.scalars(select(Obra.id)).all()
    return sum(marcar_propaganda(obra_id) for obra_id in obras)

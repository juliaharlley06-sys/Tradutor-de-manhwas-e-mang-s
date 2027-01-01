"""O diário de leitura: o que ela leu ou baixou para ler em cada dia. Enche sozinho (ver services/lista.py); ela só
carimba, se quiser."""

import json
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path

from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR
from app.models.tabelas import Diario, Obra

CAPAS = DATA_DIR / "diario"  # as das obras que foram apagadas
TAMANHO_DA_CAPA = (360, 480)


def _juntar(antes: str, novos: Iterable[float]) -> str:
    return json.dumps(sorted({*json.loads(antes), *(float(n) for n in novos)}))


def anotar(
    db: Session,
    obra: Obra,
    dia: date,
    lidos: Iterable[float] = (),
    baixados: Iterable[float] = (),
    terminou: bool = False,
) -> Diario:
    """Junta no que já há dessa obra nesse dia."""
    db.flush()
    nota = db.scalar(select(Diario).where(Diario.dia == dia, Diario.obra_id == obra.id))
    if nota is None:
        nota = Diario(
            dia=dia, obra_id=obra.id, lidos_json="[]", baixados_json="[]", carimbos_json="[]", terminou=False
        )
        db.add(nota)
    nota.obra_titulo = obra.titulo
    nota.lidos_json = _juntar(nota.lidos_json, lidos)
    nota.baixados_json = _juntar(nota.baixados_json, baixados)
    nota.terminou = nota.terminou or terminou
    return nota


def _da_obra(db: Session, obra_id: int) -> list[Diario]:
    db.flush()
    return list(db.scalars(select(Diario).where(Diario.obra_id == obra_id).order_by(Diario.dia)))


def tirar_depois_de(db: Session, obra_id: int, ate: float) -> None:
    """Ela corrigiu: só leu até o capítulo `ate`."""
    for nota in _da_obra(db, obra_id):
        lidos = json.loads(nota.lidos_json)
        ficam = [n for n in lidos if n <= ate]
        if ficam == lidos:
            continue
        nota.lidos_json = json.dumps(ficam)
        nota.terminou = False
        if not ficam and nota.baixados_json == "[]":
            db.delete(nota)


def ultimo_dia(db: Session, obra_id: int) -> date | None:
    db.flush()
    return db.scalar(select(func.max(Diario.dia)).where(Diario.obra_id == obra_id))


def marcar_fim(db: Session, obra_id: int, terminou: bool) -> None:
    """Ela disse que terminou a obra (ou que não): o fim fica no último dia em que ela a leu."""
    notas = _da_obra(db, obra_id)
    for nota in notas:
        nota.terminou = False
    if notas and terminou:
        notas[-1].terminou = True


def mudar_de_dia(db: Session, nota: Diario, dia: date) -> Diario:
    """Para outro dia, junto com o que já houver dessa obra nele."""
    if nota.dia == dia:
        return nota
    outra = db.scalar(select(Diario).where(Diario.dia == dia, Diario.obra_id == nota.obra_id))
    if outra is None:
        nota.dia = dia
        return nota
    outra.lidos_json = _juntar(outra.lidos_json, json.loads(nota.lidos_json))
    outra.baixados_json = _juntar(outra.baixados_json, json.loads(nota.baixados_json))
    outra.carimbos_json = json.dumps(list(dict.fromkeys([*json.loads(outra.carimbos_json), *json.loads(nota.carimbos_json)])))
    outra.terminou = outra.terminou or nota.terminou
    db.delete(nota)
    return outra


def do_mes(db: Session, primeiro_dia: date) -> list[Diario]:
    depois = (primeiro_dia.replace(day=1) + timedelta(days=32)).replace(day=1)
    return list(
        db.scalars(
            select(Diario)
            .where(Diario.dia >= primeiro_dia.replace(day=1), Diario.dia < depois)
            .order_by(Diario.dia, Diario.id)
        )
    )


def primeiro_dia(db: Session) -> date | None:
    return db.scalar(select(func.min(Diario.dia)))


# ---------- Obras apagadas ----------

def capa_guardada(obra_id: int) -> Path:
    return CAPAS / f"{obra_id}.jpg"


def guardar_capa(db: Session, obra: Obra, capa: Path | None) -> None:
    """A obra vai ser apagada: o diário fica com o título e a capa dela."""
    notas = _da_obra(db, obra.id)
    for nota in notas:
        nota.obra_titulo = obra.titulo
    if notas and capa is not None and capa.is_file():
        CAPAS.mkdir(parents=True, exist_ok=True)
        with Image.open(capa) as imagem:
            pequena = imagem.convert("RGB")
        pequena.thumbnail(TAMANHO_DA_CAPA)
        pequena.save(capa_guardada(obra.id), format="JPEG", quality=88)

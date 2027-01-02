"""Capas: a automática de cada capítulo (gerada em segundo plano) e a da obra, que é a que ela escolheu ou a original."""

import io
import logging
import os
import threading
from collections import Counter
from pathlib import Path

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.arquivos import por_no_lugar
from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Obra, Pagina
from app.pipeline.capas import escolher_capa, gravar_capa
from app.services import catalogo
from app.services.capitulos import paginas_da_historia, pasta_capitulo, pasta_obra

# Sobe quando o jeito de escolher a capa melhora: as capas antigas são feitas de novo ao abrir o app.
REGRA_CAPA = 1
REPETICOES_DE_PROPAGANDA = 3  # o mesmo arquivo em 3+ capítulos é propaganda (ver services/propaganda.py)
MAIOR_CAPA = 1200  # pixels no lado maior da capa original

_trava = threading.Lock()  # uma capa por vez (o detector usa CPU e memória)
_log = logging.getLogger(__name__)


def gerar_capa(capitulo_id: int) -> bool:
    """Gera (ou refaz) a capa automática do capítulo. False se não há página para usar."""
    with SessionLocal() as db:
        capitulo = db.scalar(
            select(Capitulo).where(Capitulo.id == capitulo_id)
            .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        )
        if capitulo is None:
            return False
        # Páginas de propaganda ainda não marcadas (capas de outras obras têm rostos grandes!):
        # o mesmo arquivo em vários capítulos da obra.
        repeticoes = Counter(
            hash_ for hash_, _capitulo in db.execute(
                select(Pagina.hash_imagem, Pagina.capitulo_id).join(Capitulo)
                .where(Capitulo.obra_id == capitulo.obra_id, Pagina.hash_imagem.is_not(None))
                .distinct()
            )
        )
        paginas = [
            p for p in paginas_da_historia(capitulo)
            if not p.hash_imagem or repeticoes[p.hash_imagem] < REPETICOES_DE_PROPAGANDA
        ]
        candidatas = [
            # A limpa, se já há: nela não estão os personagens dos anúncios do grupo de tradução.
            (p.id, DATA_DIR / (p.arquivo_limpo or p.arquivo), [(b.x, b.y, b.x + b.largura, b.y + b.altura) for b in p.blocos])
            for p in paginas
        ]
        destino = pasta_capitulo(capitulo.obra_id, capitulo.id) / "capa.jpg"

    # A parte demorada fica fora da conversa com o banco.
    escolha = escolher_capa([(caminho, textos) for _id, caminho, textos in candidatas])
    if escolha is not None:
        pagina_id, caminho, _textos = candidatas[escolha.indice]
        gravar_capa(caminho, escolha.caixa, destino)
    with SessionLocal() as db:
        capitulo = db.get(Capitulo, capitulo_id)
        if capitulo is None:  # apagado enquanto a capa era feita
            destino.unlink(missing_ok=True)
            return False
        capitulo.capa_regra = REGRA_CAPA
        if escolha is None:
            capitulo.capa_arquivo = capitulo.capa_pagina_id = None
        else:
            capitulo.capa_arquivo = destino.relative_to(DATA_DIR).as_posix()
            capitulo.capa_pagina_id = pagina_id
        db.commit()
    return escolha is not None


def original(obra: Obra) -> Path | None:
    """A capa com que a obra foi publicada: a do catálogo ou a do lugar de onde vêm os capítulos."""
    return catalogo.arquivo_da_capa(obra.catalogo_id) or _no_disco(_do_lugar_dela(obra))


def arquivo_da_obra(obra: Obra) -> Path | None:
    """A capa que ela vê na obra: a que escolheu ou a original. Só se não há nenhuma, a do primeiro capítulo."""
    return (
        _no_disco(obra.capa_arquivo) or original(obra) or _no_disco(next((c.capa_arquivo for c in obra.capitulos), None))
    )


def guardar_original(obra: Obra, dados: bytes) -> None:
    """A do lugar de onde vêm os capítulos. Se não for uma imagem, a obra fica como estava."""
    destino = _do_lugar_dela(obra)
    try:
        with Image.open(io.BytesIO(dados)) as imagem:
            capa = imagem.convert("RGB")
    except Exception:  # noqa: BLE001
        _log.warning("A capa original não abriu", exc_info=True)
        return
    capa.thumbnail((MAIOR_CAPA, MAIOR_CAPA))
    destino.parent.mkdir(parents=True, exist_ok=True)
    nova = destino.with_suffix(".nova")
    capa.save(nova, format="JPEG", quality=90)
    por_no_lugar(nova, destino)


def _do_lugar_dela(obra: Obra) -> Path:
    return pasta_obra(obra.id) / "capa-original.jpg"


def _no_disco(arquivo: str | Path | None) -> Path | None:
    """`arquivo`: inteiro ou relativo a data/."""
    return DATA_DIR / arquivo if arquivo and (DATA_DIR / arquivo).is_file() else None


def capitulos_sem_capa() -> list[int]:
    """Capítulos sem capa, com capa de regra antiga, cuja página virou propaganda ou cujo arquivo sumiu."""
    with SessionLocal() as db:
        capitulos = db.scalars(select(Capitulo).order_by(Capitulo.obra_id, Capitulo.numero)).all()
        propaganda = set(db.scalars(select(Pagina.id).where(Pagina.propaganda.is_(True))))
        return [
            c.id for c in capitulos
            if c.capa_regra < REGRA_CAPA
            or (c.capa_arquivo and not (DATA_DIR / c.capa_arquivo).is_file())
            or (c.capa_pagina_id is not None and c.capa_pagina_id in propaganda)
        ]


def gerar(capitulos: list[int]) -> None:
    """Desligado nos testes, como as outras: o detector de rostos seria baixado."""
    if os.environ.get("TRADUTOR_SEM_AJUSTES"):
        return
    with _trava:
        for capitulo_id in capitulos:
            try:
                gerar_capa(capitulo_id)
            except Exception:  # noqa: BLE001  (uma capa que falhou não impede as outras)
                _log.exception("Falha ao gerar a capa do capítulo %s", capitulo_id)


def gerar_em_segundo_plano(capitulos: list[int]) -> None:
    """Gera as capas numa thread, sem atrasar quem chamou."""
    threading.Thread(target=gerar, args=(list(capitulos),), daemon=True).start()


def gerar_as_que_faltam() -> None:
    """Ao abrir o app: as capas que faltam ou estão desatualizadas (numa thread)."""
    threading.Thread(target=lambda: gerar(capitulos_sem_capa()), daemon=True).start()

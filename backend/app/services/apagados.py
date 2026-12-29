"""O que ela apaga (um capítulo ou uma obra) fica guardado por `DIAS`, e dá para devolver.

As linhas do banco vão para um arquivinho em data/apagados/ (as mesmas tabelas de uma cópia de segurança, só com o que
foi apagado). As imagens não saem do lugar: a pasta continua em data/obras/, e o número dela não é dado a outro capítulo
(`capitulos.reservar_pasta`). Passado o prazo, ou com o disco quase cheio, o app apaga os dois de vez.
"""

import logging
import re
import shutil
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app.core.arquivos import por_no_lugar
from app.core.config import DATA_DIR, DB_PATH
from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Obra
from app.services import copias
from app.services.capitulos import NumeroRepetido, pasta_capitulo, pasta_obra

PASTA = DATA_DIR / "apagados"
DIAS = 30
DISCO_QUASE_CHEIO = 5_000_000_000  # bytes livres

_log = logging.getLogger(__name__)


class SemImagens(Exception):
    """As imagens do que foi apagado não estão mais no disco."""


@dataclass(frozen=True)
class Apagado:
    id: str
    quando: datetime
    obra_id: int
    obra_titulo: str
    capitulos: list[tuple[int, float, str | None]]  # (id, número, título)
    obra_inteira: bool
    bytes: int  # quanto as imagens ocupam

    @property
    def some_em(self) -> datetime:
        return self.quando + timedelta(days=DIAS)


def _arquivo(id_: str) -> Path:
    return PASTA / f"{id_}.db"


def existe(id_: str) -> bool:
    return bool(re.fullmatch(r"[\w-]+", id_)) and _arquivo(id_).is_file()


def guardar(obra_id: int, capitulo_id: int | None = None) -> str:
    """Guarda as linhas do capítulo (ou da obra inteira) antes de elas serem apagadas do banco."""
    que_voltaram = {item.id for item in _todos()} - {item.id for item in listar()}
    agora = datetime.now()
    id_ = f"{agora:%Y%m%d-%H%M%S-%f}-" + (f"obra-{obra_id}" if capitulo_id is None else f"capitulo-{capitulo_id}")
    PASTA.mkdir(parents=True, exist_ok=True)
    novo = _arquivo(id_).with_suffix(".novo")
    with closing(sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)) as conexao:
        conexao.execute("ATTACH ? AS copia", (str(novo),))
        conexao.execute("BEGIN")
        for tabela, quais in (
            ("obras", f"id = {obra_id}"),
            ("termos", f"obra_id = {obra_id}"),
            ("capitulos", f"obra_id = {obra_id}" if capitulo_id is None else f"id = {capitulo_id}"),
            ("paginas", "capitulo_id IN (SELECT id FROM copia.capitulos)"),
            ("blocos", "pagina_id IN (SELECT id FROM copia.paginas)"),
        ):
            conexao.execute(f"CREATE TABLE copia.{tabela} AS SELECT * FROM main.{tabela} WHERE {quais}")
        conexao.execute("COMMIT")
        pastas = [pasta_capitulo(obra_id, numero) for (numero,) in conexao.execute("SELECT id FROM copia.capitulos")]
        ocupam = sum(f.stat().st_size for pasta in pastas for f in pasta.rglob("*") if f.is_file())
        conexao.execute("CREATE TABLE copia.imagens AS SELECT ? AS bytes", (ocupam,))
    copias.anotar(novo)
    por_no_lugar(novo, _arquivo(id_))
    # O que já tinha voltado com uma cópia de segurança: se for apagado de novo, vale o de agora.
    for item_id in que_voltaram:
        _arquivo(item_id).unlink(missing_ok=True)
    return id_


def _todos() -> list[Apagado]:
    itens = []
    for arquivo in PASTA.glob("*.db"):
        try:
            with closing(sqlite3.connect(arquivo)) as conexao:
                quando = conexao.execute("SELECT quando FROM sobre_a_copia").fetchone()[0]
                obra_id, titulo = conexao.execute("SELECT id, titulo FROM obras").fetchone()
                capitulos = conexao.execute("SELECT id, numero, titulo FROM capitulos ORDER BY numero").fetchall()
                ocupam = conexao.execute("SELECT bytes FROM imagens").fetchone()[0]
        except sqlite3.DatabaseError:
            _log.exception("Não consegui abrir o que foi apagado: %s", arquivo.name)
            continue
        itens.append(
            Apagado(
                arquivo.stem, datetime.fromisoformat(quando), obra_id, titulo, capitulos, "-obra-" in arquivo.stem, ocupam
            )
        )
    return sorted(itens, key=lambda item: item.id, reverse=True)


def _na_biblioteca() -> tuple[set[int], set[int]]:
    with SessionLocal() as db:
        return set(db.scalars(select(Obra.id))), set(db.scalars(select(Capitulo.id)))


def listar() -> list[Apagado]:
    """O que dá para devolver, do mais novo para o mais antigo. O que já voltou (com uma cópia de segurança) não conta."""
    obras, capitulos = _na_biblioteca()
    return [
        item for item in _todos()
        if any(c[0] not in capitulos for c in item.capitulos) or (item.obra_inteira and item.obra_id not in obras)
    ]


def devolver(id_: str) -> int:
    """Põe de volta na biblioteca, como estava. Devolve a obra. Se a obra também tinha sido apagada, ela volta junto."""
    with copias.ao_lado(_arquivo(id_)) as conexao:
        versoes = copias.versoes_da_copia(conexao)
        obra_id = conexao.execute("SELECT id FROM copia.obras").fetchone()[0]
        apagados = conexao.execute(
            "SELECT id, numero FROM copia.capitulos WHERE id NOT IN (SELECT id FROM main.capitulos) ORDER BY numero"
        ).fetchall()
        usados = {n for (n,) in conexao.execute("SELECT numero FROM main.capitulos WHERE obra_id = ?", (obra_id,))}
        for _id, numero in apagados:
            if numero in usados:
                raise NumeroRepetido(numero)
        com_imagens = set(copias.com_as_imagens(conexao))
        voltam = [capitulo_id for capitulo_id, _numero in apagados if capitulo_id in com_imagens]
        if apagados and not voltam:
            raise SemImagens
        copias.trazer(conexao, voltam)
    copias.depois_de_trazer(voltam, versoes)
    _arquivo(id_).unlink(missing_ok=True)
    return obra_id


def apagar_de_vez(id_: str) -> None:
    """Agora sim: as imagens saem do disco (menos as do que voltou para a biblioteca, ou foi apagado de novo depois)."""
    todos = {item.id: item for item in _todos()}
    item = todos.pop(id_)
    obras, capitulos = _na_biblioteca()
    obras |= {outro.obra_id for outro in todos.values()}
    capitulos |= {c[0] for outro in todos.values() for c in outro.capitulos}
    for capitulo_id, _numero, _titulo in item.capitulos:
        if capitulo_id not in capitulos:
            shutil.rmtree(pasta_capitulo(item.obra_id, capitulo_id), ignore_errors=True)
    if item.obra_id not in obras:
        shutil.rmtree(pasta_obra(item.obra_id), ignore_errors=True)
    _arquivo(id_).unlink(missing_ok=True)


def esvaziar() -> None:
    """Apaga de vez o que passou do prazo e, se o disco está quase cheio, o que foi apagado há mais tempo."""
    for item in reversed(_todos()):
        if item.some_em < datetime.now() or shutil.disk_usage(DATA_DIR).free < DISCO_QUASE_CHEIO:
            apagar_de_vez(item.id)

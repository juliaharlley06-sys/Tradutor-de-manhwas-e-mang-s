"""Cópias de segurança da biblioteca, feitas sozinhas em data/copias/: obras, capítulos, ordem das páginas, textos,
traduções, glossários, a lista de leitura e o diário (o banco inteiro).

- `2026-12-29.db`: uma por dia, na primeira vez que o app abre, antes de qualquer ajuste. Ficam as `GUARDAR` últimas.
- `recente.db`: refeita a cada `INTERVALO`, se algo mudou.
- `antes-de-voltar.db`: como a biblioteca estava antes de ela voltar para uma cópia.

As imagens não entram (quase 10 GB): as originais nunca mudam, e as de um capítulo apagado continuam no disco por um
tempo (ver `apagados.py`). Voltar para uma cópia traz as linhas dela para o banco aberto, numa transação só: o app não
precisa fechar, e o que entrou na biblioteca depois da cópia continua lá.

Ao abrir, o app confere o banco. Se estiver estragado (o computador desligou numa hora ruim), ele volta sozinho para a
cópia boa mais nova e avisa.
"""

import hashlib
import json
import logging
import os
import shutil
import sqlite3
import threading
import time
from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.arquivos import por_no_lugar
from app.core.config import DATA_DIR, DB_PATH
from app.core.db import SessionLocal, engine, por_colunas_novas
from app.models.tabelas import Capitulo, Obra, Pagina
from app.services import configuracoes, tarefas
from app.services.leitura import marcar_insercao_desatualizada, marcar_limpeza_desatualizada
from app.services.propaganda import desfazer

PASTA = DATA_DIR / "copias"
RECENTE, ANTES_DE_VOLTAR = "recente", "antes-de-voltar"
GUARDAR = 7  # cópias diárias
INTERVALO = 600.0  # segundos entre uma cópia recente e outra

_trava = threading.RLock()  # uma cópia por vez
_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Copia:
    nome: str
    quando: datetime
    obras: int
    capitulos: int


def arquivo_da_copia(nome: str) -> Path:
    return PASTA / f"{nome}.db"


# ---------- Fazer ----------

def fazer(nome: str) -> None:
    """Copia o banco, confere a cópia e só então a põe no lugar da anterior."""
    with _trava:
        PASTA.mkdir(parents=True, exist_ok=True)
        nova = PASTA / f"{nome}.nova"
        nova.unlink(missing_ok=True)
        with closing(sqlite3.connect(DB_PATH, timeout=30)) as conexao:
            conexao.execute("VACUUM INTO ?", (str(nova),))
        anotar(nova)
        if estragado(nova):
            raise RuntimeError("A cópia de segurança saiu estragada.")
        por_no_lugar(nova, arquivo_da_copia(nome))


def anotar(arquivo: Path) -> None:
    """Quando a cópia foi feita e quais ajustes os dados dela já tinham."""
    with closing(sqlite3.connect(arquivo)) as conexao:
        conexao.execute("DROP TABLE IF EXISTS sobre_a_copia")
        conexao.execute(
            "CREATE TABLE sobre_a_copia AS SELECT ? AS quando, ? AS versoes",
            (datetime.now().isoformat(timespec="milliseconds"), json.dumps(configuracoes.versoes())),
        )
        conexao.commit()


def estragado(arquivo: Path) -> bool:
    """O arquivo não é mais uma biblioteca inteira. Outro tipo de erro (banco ocupado, sem permissão) segue adiante:
    ele não quer dizer isso."""
    if not arquivo.is_file():
        return True
    try:
        with closing(sqlite3.connect(arquivo, timeout=30)) as conexao:
            inteiro = conexao.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            return not inteiro or not conexao.execute("SELECT 1 FROM sqlite_master WHERE name = 'obras'").fetchone()
    except sqlite3.DatabaseError as erro:
        if erro.sqlite_errorcode & 0xFF in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
            return True
        raise


def listar() -> list[Copia]:
    """As cópias que dá para abrir, da mais nova para a mais antiga."""
    copias = []
    for arquivo in PASTA.glob("*.db"):
        try:
            with closing(sqlite3.connect(arquivo)) as conexao:
                quando, obras, capitulos = conexao.execute(
                    "SELECT quando, (SELECT count(*) FROM obras), (SELECT count(*) FROM capitulos) FROM sobre_a_copia"
                ).fetchone()
            copias.append(Copia(arquivo.stem, datetime.fromisoformat(quando), obras, capitulos))
        except sqlite3.DatabaseError:
            _log.warning("Cópia de segurança que não abre: %s", arquivo.name)
    return sorted(copias, key=lambda c: c.quando, reverse=True)


def _a_do_dia() -> None:
    if arquivo_da_copia(str(date.today())).exists():
        return
    fazer(str(date.today()))
    diarias = sorted(PASTA.glob("????-??-??.db"), reverse=True)
    for antiga in diarias[GUARDAR:]:
        antiga.unlink(missing_ok=True)


def conferir_ao_abrir() -> bool:
    """Antes de tudo, quando o app abre: a cópia do dia ou, se o banco está estragado, a volta para a última cópia boa.
    Devolve se voltou. Um problema com as cópias nunca impede o app de abrir."""
    try:
        if estragado(DB_PATH):
            return _recuperar()
        _a_do_dia()
    except Exception:  # noqa: BLE001
        _log.exception("Falha na cópia de segurança ao abrir o app")
    return False


def comecar_a_vigiar() -> None:
    if not os.environ.get("TRADUTOR_SEM_AJUSTES"):  # nos testes
        threading.Thread(target=_vigiar, daemon=True).start()


def _vigiar() -> None:
    from app.services import apagados

    with closing(sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)) as conexao:
        copiado = None
        while True:
            try:
                apagados.esvaziar()
                _a_do_dia()
                agora = conexao.execute("PRAGMA data_version").fetchone()[0]  # muda quando alguém grava
                if agora != copiado:
                    fazer(RECENTE)
                    copiado = agora
            except Exception:  # noqa: BLE001  (o disco encheu, por exemplo: tenta de novo na próxima volta)
                _log.exception("Falha na cópia de segurança")
            time.sleep(INTERVALO)


# ---------- Voltar ----------

def _recuperar() -> bool:
    """O banco está estragado: põe no lugar dele a cópia boa mais nova. O estragado fica guardado ao lado das cópias."""
    for copia in listar():
        origem = arquivo_da_copia(copia.nome)
        if estragado(origem):
            continue
        engine.dispose()
        guardado = PASTA / f"estragada-{datetime.now():%Y-%m-%d-%H%M%S}"
        guardado.mkdir(exist_ok=True)
        # O "-wal" é a parte do banco ainda não gravada nele: não pode cair em cima da cópia.
        ao_redor = [Path(f"{DB_PATH}{fim}") for fim in ("-wal", "-shm")]
        for arquivo in (DB_PATH, *ao_redor):
            if arquivo.exists():
                shutil.copy2(arquivo, guardado)
        for arquivo in ao_redor:
            arquivo.unlink(missing_ok=True)
        nova = PASTA / "voltando.nova"
        shutil.copyfile(origem, nova)
        with closing(sqlite3.connect(nova)) as conexao:
            versoes = json.loads(conexao.execute("SELECT versoes FROM sobre_a_copia").fetchone()[0])
        por_no_lugar(nova, DB_PATH)
        configuracoes.voltar_versoes(versoes)
        configuracoes.avisar_que_recuperou(
            {"quando": datetime.now().isoformat(timespec="seconds"), "copia": copia.quando.isoformat()}
        )
        return True
    return False


@contextmanager
def ao_lado(arquivo: Path) -> Iterator[sqlite3.Connection]:
    """A biblioteca aberta com a cópia ao lado (`copia.obras`, `copia.capitulos`…), numa transação só. O que é aberto é
    uma duplicata da cópia: ela ganha as colunas que o app criou depois dela."""
    with _trava:
        duplicata = arquivo.with_suffix(".trazendo")
        shutil.copyfile(arquivo, duplicata)
        try:
            with closing(sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)) as conexao:
                conexao.execute("PRAGMA foreign_keys=ON")
                conexao.execute("ATTACH ? AS copia", (str(duplicata),))
                por_colunas_novas(conexao.execute, "copia")
                conexao.execute("BEGIN IMMEDIATE")
                try:
                    yield conexao
                except BaseException:
                    conexao.execute("ROLLBACK")
                    raise
                conexao.execute("COMMIT")
        finally:
            duplicata.unlink(missing_ok=True)


def com_as_imagens(conexao: sqlite3.Connection) -> list[int]:
    """Os capítulos da cópia cujas imagens ainda estão no disco e são as dele mesmo: a pasta de um capítulo apagado há
    muito tempo pode já ser de outro."""

    def e_a_mesma(arquivo: str, impressao: str | None) -> bool:
        caminho = DATA_DIR / arquivo
        return caminho.is_file() and impressao in (None, hashlib.sha1(caminho.read_bytes()).hexdigest())

    paginas: dict[int, list[tuple[str, str | None]]] = {}
    for capitulo_id, *pagina in conexao.execute("SELECT capitulo_id, arquivo, hash_imagem FROM copia.paginas ORDER BY ordem"):
        paginas.setdefault(capitulo_id, []).append(pagina)
    return [capitulo_id for capitulo_id, delas in paginas.items() if any(e_a_mesma(*p) for p in delas)]


def trazer(conexao: sqlite3.Connection, capitulos: Iterable[int], trocar: bool = False) -> None:
    """Traz da cópia estes capítulos, com as páginas e os textos, e as obras dela que não existem mais (com o
    glossário). As páginas e os textos ganham números novos: os da cópia podem já ser de outros. Com `trocar`, o que a
    biblioteca tem dos mesmos capítulos e obras dá lugar ao que está na cópia."""

    def ids(tabela: str) -> set[int]:
        return {id_ for (id_,) in conexao.execute(f"SELECT id FROM {tabela}")}

    def em(coluna: str, numeros: Iterable[int]) -> str:
        return f"{coluna} IN ({', '.join(map(str, numeros))})"

    def colunas(tabela: str) -> list[str]:
        da_copia, daqui = (
            [linha[1] for linha in conexao.execute(f"PRAGMA {banco}.table_info({tabela})")] for banco in ("copia", "main")
        )
        return [c for c in daqui if c in da_copia]

    def copiar(tabela: str, quais: str, **novos: str) -> None:
        nomes = colunas(tabela)
        valores = ", ".join(novos.get(nome, nome) for nome in nomes)
        conexao.execute(f"INSERT INTO main.{tabela} ({', '.join(nomes)}) SELECT {valores} FROM copia.{tabela} WHERE {quais}")

    obras = ids("copia.obras")
    com_glossario = faltam = obras - ids("main.obras")
    if trocar:
        com_glossario = obras
        conexao.execute(f"DELETE FROM main.capitulos WHERE {em('id', capitulos)}")
        conexao.execute(f"DELETE FROM main.termos WHERE {em('obra_id', obras)}")
        nomes = ", ".join(colunas("obras"))
        conexao.execute(
            f"UPDATE main.obras SET ({nomes}) = (SELECT {nomes} FROM copia.obras c WHERE c.id = obras.id) WHERE {em('id', obras)}"
        )
    termo, pagina, bloco = (
        conexao.execute(f"SELECT coalesce(max(id), 0) FROM main.{tabela}").fetchone()[0]
        for tabela in ("termos", "paginas", "blocos")
    )
    das_paginas = f"pagina_id IN (SELECT id FROM copia.paginas WHERE {em('capitulo_id', capitulos)})"
    copiar("obras", em("id", faltam))
    copiar("termos", em("obra_id", com_glossario), id=f"id + {termo}")
    copiar("capitulos", em("id", capitulos), capa_pagina_id=f"capa_pagina_id + {pagina}")
    copiar("paginas", em("capitulo_id", capitulos), id=f"id + {pagina}")
    copiar("blocos", das_paginas, id=f"id + {bloco}", pagina_id=f"pagina_id + {pagina}")
    # O diário dos dias que estão na cópia (as de antes de ele existir não o têm, nem o que foi apagado).
    if trocar and conexao.execute("SELECT 1 FROM copia.sqlite_master WHERE name = 'diario'").fetchone():
        nota = conexao.execute("SELECT coalesce(max(id), 0) FROM main.diario").fetchone()[0]
        conexao.execute("DELETE FROM main.diario WHERE (dia, obra_id) IN (SELECT dia, obra_id FROM copia.diario)")
        copiar("diario", "1", id=f"id + {nota}")


def acertar_imagens(capitulos: Iterable[int] | None = None) -> list[int]:
    """Confere no disco as imagens do que voltou de uma cópia: a que sumiu ou foi feita depois da cópia é feita de novo
    pela fila. Devolve os capítulos com algo para refazer."""

    def feita_depois(arquivo: str, feita_em: datetime) -> bool:
        return (DATA_DIR / arquivo).stat().st_mtime > feita_em.timestamp() + 1

    refazer = set()
    with SessionLocal() as db:
        for obra in db.scalars(select(Obra).where(Obra.capa_arquivo.is_not(None))):
            if not (DATA_DIR / obra.capa_arquivo).is_file():
                obra.capa_arquivo = None
        consulta = select(Pagina).options(selectinload(Pagina.blocos))
        if capitulos is not None:
            consulta = consulta.where(Pagina.capitulo_id.in_(list(capitulos)))
        for pagina in db.scalars(consulta).all():
            if not (DATA_DIR / pagina.arquivo).is_file():
                db.delete(pagina)
                continue
            sumiu = pagina.arquivo_limpo and not (DATA_DIR / pagina.arquivo_limpo).is_file()
            if sumiu or (pagina.arquivo_limpo and feita_depois(pagina.arquivo_limpo, pagina.limpeza_feita_em)):
                refazer.add(pagina.capitulo_id)
                if pagina.capitulo.em_portugues:  # os textos dele não ficam guardados: a página é lida de novo
                    desfazer(db, pagina)
                elif sumiu:
                    pagina.arquivo_limpo = pagina.limpeza_feita_em = None
                    marcar_insercao_desatualizada(pagina)
                else:
                    marcar_limpeza_desatualizada(pagina)
            if pagina.arquivo_traduzido and not (DATA_DIR / pagina.arquivo_traduzido).is_file():
                pagina.arquivo_traduzido = pagina.insercao_feita_em = None
                refazer.add(pagina.capitulo_id)
            elif pagina.arquivo_traduzido and feita_depois(pagina.arquivo_traduzido, pagina.insercao_feita_em):
                marcar_insercao_desatualizada(pagina)
                refazer.add(pagina.capitulo_id)
        db.commit()
    return sorted(refazer)


def depois_de_trazer(capitulos: Iterable[int], versoes: dict[str, int]) -> None:
    """O que voltou é posto em dia, como tudo o que o app faz sozinho: sem pressa, na fila."""
    from app.services import capas, fila
    from app.services.manutencao import ajustes_em_segundo_plano

    refazer = acertar_imagens(capitulos)
    fila.adicionar(refazer, sem_pressa=True)
    capas.gerar_as_que_faltam()
    if configuracoes.voltar_versoes(versoes):
        threading.Thread(target=ajustes_em_segundo_plano, daemon=True).start()
    else:
        fila.retomar()


def versoes_da_copia(conexao: sqlite3.Connection) -> dict[str, int]:
    return json.loads(conexao.execute("SELECT versoes FROM copia.sobre_a_copia").fetchone()[0])


def voltar(tarefa_id: str, nome: str) -> None:
    """A biblioteca volta a ser como era na cópia. O que entrou depois dela continua lá, e antes de mexer é feita uma
    cópia de como está agora."""
    tarefas.atualizar(tarefa_id, etapa="Voltando para a cópia…")
    with ao_lado(arquivo_da_copia(nome)) as conexao:
        fazer(ANTES_DE_VOLTAR)
        versoes = versoes_da_copia(conexao)
        capitulos = com_as_imagens(conexao)
        sem_imagens = conexao.execute("SELECT count(*) FROM copia.capitulos").fetchone()[0] - len(capitulos)
        trazer(conexao, capitulos, trocar=True)
    depois_de_trazer(capitulos, versoes)
    try:
        # Se o banco estragar, o app volta para a cópia mais nova: não pode ser a de antes de voltar.
        fazer(RECENTE)
    except Exception:  # noqa: BLE001  (a biblioteca já voltou)
        _log.exception("Falha na cópia de segurança")
    tarefas.atualizar(
        tarefa_id,
        estado="concluida",
        etapa="Pronto! A biblioteca voltou para a cópia.",
        aviso=f"Capítulos que não puderam voltar, porque as imagens já tinham sido apagadas de vez: {sem_imagens}."
        if sem_imagens
        else None,
    )

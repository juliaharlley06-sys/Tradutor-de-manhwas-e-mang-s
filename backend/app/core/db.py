from collections.abc import Callable, Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import DATA_DIR, DB_PATH

DATA_DIR.mkdir(parents=True, exist_ok=True)

# timeout: com a fila processando e a importação gravando ao mesmo tempo, um espera o outro (até
# 30 s) em vez de dar erro de "banco ocupado".
engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False, "timeout": 30})


@event.listens_for(engine, "connect")
def _ativar_chaves_estrangeiras(conexao, _registro) -> None:
    # Necessário no SQLite para que apagar uma obra apague seus capítulos e páginas.
    conexao.execute("PRAGMA foreign_keys=ON")
    # Modo WAL: ler e gravar ao mesmo tempo sem travar (a fila grava enquanto a tela consulta).
    conexao.execute("PRAGMA journal_mode=WAL")


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


# Colunas que versões novas do app criaram em tabelas que já existiam.
COLUNAS_NOVAS = {
    "obras": {
        "idioma_original": "VARCHAR(5)",
        "capa_arquivo": "VARCHAR(500)",
        "grupo_json": "TEXT NOT NULL DEFAULT '{}'",
        "situacao": "VARCHAR(10)",
        "lido_ate": "FLOAT",
        "perguntar_em": "DATE",
        "site_url": "VARCHAR(1000)",
        "site_json": "TEXT",
        "completa": "BOOLEAN",
        "ultimo_lancado": "FLOAT",
        "catalogo_dizia": "FLOAT",
        "catalogo_id": "BIGINT",
        "catalogo_json": "TEXT",
        "catalogo_em": "DATETIME",
        "novidade_vista": "FLOAT",
        "nota": "INTEGER",
        "pasta_nome": "VARCHAR(120)",
        "portugues_json": "TEXT",
        "ingles_json": "TEXT",
    },
    "termos": {"criado_em": "DATETIME"},
    "capitulos": {
        "fila_ordem": "INTEGER",
        "capa_arquivo": "VARCHAR(500)",
        "capa_pagina_id": "INTEGER",
        "capa_regra": "INTEGER NOT NULL DEFAULT 0",
        "baixado_em": "DATETIME",
        "ordem_json": "TEXT",
        "em_portugues": "BOOLEAN",
    },
    "paginas": {
        "nome_original": "VARCHAR(300)",
        "ocr_feito_em": "DATETIME",
        "regra_leitura": "INTEGER NOT NULL DEFAULT 0",
        "arquivo_limpo": "VARCHAR(500)",
        "limpeza_feita_em": "DATETIME",
        "limpeza_desatualizada": "BOOLEAN NOT NULL DEFAULT 0",
        "arquivo_traduzido": "VARCHAR(500)",
        "insercao_feita_em": "DATETIME",
        "insercao_desatualizada": "BOOLEAN NOT NULL DEFAULT 0",
        "regra_limpeza": "INTEGER NOT NULL DEFAULT 1",
        "hash_imagem": "VARCHAR(64)",
        "propaganda": "BOOLEAN NOT NULL DEFAULT 0",
    },
    "a_trazer": {"idioma": "VARCHAR(5) NOT NULL DEFAULT 'pt'"},
    "blocos": {
        "traducao": "TEXT",
        "traducao_editada": "BOOLEAN NOT NULL DEFAULT 0",
        "apagar": "BOOLEAN",
        "alertas_json": "TEXT NOT NULL DEFAULT '[]'",
        "conferido": "BOOLEAN NOT NULL DEFAULT 0",
        "motor_traducao": "VARCHAR(10)",
        "no_anuncio": "BOOLEAN NOT NULL DEFAULT 0",
    },
}


def por_colunas_novas(executar: Callable, banco: str = "main") -> None:
    for tabela, colunas in COLUNAS_NOVAS.items():
        existentes = {linha[1] for linha in executar(f"PRAGMA {banco}.table_info({tabela})")}
        for coluna, tipo in colunas.items():
            if existentes and coluna not in existentes:
                executar(f"ALTER TABLE {banco}.{tabela} ADD COLUMN {coluna} {tipo}")


def migrar() -> None:
    """Adiciona colunas novas em bancos criados por versões anteriores do app."""
    with engine.begin() as conexao:
        por_colunas_novas(conexao.exec_driver_sql)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

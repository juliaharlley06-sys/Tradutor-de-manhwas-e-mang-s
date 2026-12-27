import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import biblioteca, exportacao, fila, insercao, limpeza, processamento, textos, traducao
from app.core.db import Base, engine, migrar
from app.models import tabelas  # noqa: F401  (registra as tabelas)
from app.services import capas, tarefas
from app.services.manutencao import ajustes_em_segundo_plano, rever_paginas_limpas_com_regra_antiga


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    migrar()
    rever_paginas_limpas_com_regra_antiga()
    # Propaganda repetida, traduções antigas e a fila que ficou: numa thread, sem atrasar a abertura.
    threading.Thread(target=ajustes_em_segundo_plano, daemon=True).start()
    capas.gerar_as_que_faltam()  # capas automáticas dos capítulos (numa thread)
    yield


app = FastAPI(title="Tradutor de Manhwas e Mangás", lifespan=lifespan)
app.include_router(biblioteca.router)
app.include_router(textos.router)
app.include_router(traducao.router)
app.include_router(limpeza.router)
app.include_router(insercao.router)
app.include_router(processamento.router)
app.include_router(fila.router)
app.include_router(exportacao.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Verifica se o backend está no ar."""
    return {"status": "ok", "mensagem": "Backend do tradutor funcionando"}


@app.get("/api/ocupado")
def ocupado() -> dict[str, bool]:
    """Se o app está trabalhando agora (lendo, traduzindo, limpando…). O ícone do Mochi, perto do
    relógio, pergunta antes de fechar o app no meio de um capítulo."""
    return {"trabalhando": tarefas.em_andamento() > 0}

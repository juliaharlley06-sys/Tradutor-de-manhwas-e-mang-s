from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import biblioteca, fila, insercao, limpeza, processamento, textos, traducao
from app.core.db import Base, engine, migrar
from app.models import tabelas  # noqa: F401  (registra as tabelas)
from app.services import fila as servico_fila
from app.services.manutencao import rever_paginas_limpas_com_regra_antiga


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    migrar()
    rever_paginas_limpas_com_regra_antiga()
    servico_fila.retomar()  # a fila que ficou de quando o app foi fechado continua
    yield


app = FastAPI(title="Tradutor de Manhwas e Mangás", lifespan=lifespan)
app.include_router(biblioteca.router)
app.include_router(textos.router)
app.include_router(traducao.router)
app.include_router(limpeza.router)
app.include_router(insercao.router)
app.include_router(processamento.router)
app.include_router(fila.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Verifica se o backend está no ar."""
    return {"status": "ok", "mensagem": "Backend do tradutor funcionando"}

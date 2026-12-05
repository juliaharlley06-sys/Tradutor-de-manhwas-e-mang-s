from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import biblioteca
from app.core.db import Base, engine
from app.models import tabelas  # noqa: F401  (registra as tabelas)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Tradutor de Manhwas e Mangás", lifespan=lifespan)
app.include_router(biblioteca.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Verifica se o backend está no ar."""
    return {"status": "ok", "mensagem": "Backend do tradutor funcionando"}

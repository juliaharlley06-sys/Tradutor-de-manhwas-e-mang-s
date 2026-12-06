import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import acesso as rotas_acesso
from app.api import biblioteca, exportacao, fila, insercao, limpeza, processamento, textos, traducao
from app.core.db import Base, engine, migrar
from app.models import tabelas  # noqa: F401  (registra as tabelas)
from app.services import acesso, capas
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

LIVRES = ("/api/acesso", "/api/health")  # o iPad precisa delas antes de digitar o PIN


@app.middleware("http")
async def pedir_pin_a_outros_aparelhos(request: Request, chamar):
    """No computador, tudo liberado; de outro aparelho (iPad), só com o PIN (ver services/acesso.py)."""
    caminho = request.url.path
    if caminho.startswith("/api") and not caminho.startswith(LIVRES):
        do_computador = acesso.e_do_computador(
            request.client.host if request.client else None, request.headers.get("x-forwarded-for")
        )
        if not do_computador and not acesso.cookie_valido(request.cookies.get(acesso.COOKIE)):
            return JSONResponse(
                {"detail": "Digite o PIN para usar o app neste aparelho.", "codigo": "pin"}, status_code=401
            )
    return await chamar(request)


app.include_router(rotas_acesso.router)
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

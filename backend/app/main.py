import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import (
    biblioteca,
    configuracoes as rotas_das_configuracoes,
    diario,
    exportacao,
    fila,
    insercao,
    limpeza,
    lista,
    processamento,
    seguranca,
    textos,
    traducao,
)
from app.core.db import Base, engine, migrar
from app.models import tabelas  # noqa: F401  (registra as tabelas)
from app.services import capas, catalogo, configuracoes, copias, pasta_automatica, tarefas
from app.services.manutencao import ajustes_em_segundo_plano, rever_paginas_limpas_com_regra_antiga


@asynccontextmanager
async def lifespan(_app: FastAPI):
    recuperou = copias.conferir_ao_abrir()  # antes de mexer em qualquer coisa
    Base.metadata.create_all(engine)
    migrar()
    configuracoes.apagar_chave_do_claude()
    if recuperou:
        copias.acertar_imagens()
    rever_paginas_limpas_com_regra_antiga()
    # Propaganda repetida, traduções antigas e a fila que ficou: numa thread, sem atrasar a abertura.
    threading.Thread(target=ajustes_em_segundo_plano, daemon=True).start()
    capas.gerar_as_que_faltam()  # capas automáticas dos capítulos (numa thread)
    copias.comecar_a_vigiar()
    pasta_automatica.comecar_a_olhar()
    catalogo.comecar_a_conferir()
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
app.include_router(seguranca.router)
app.include_router(lista.router)
app.include_router(diario.router)
app.include_router(rotas_das_configuracoes.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Verifica se o backend está no ar."""
    return {"status": "ok", "mensagem": "Backend do tradutor funcionando"}


@app.get("/api/ocupado")
def ocupado() -> dict[str, bool]:
    """Se o app está trabalhando agora (lendo, traduzindo, limpando…). O ícone do Mochi, perto do
    relógio, pergunta antes de fechar o app no meio de um capítulo."""
    return {"trabalhando": tarefas.em_andamento() > 0}

import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import (
    biblioteca,
    configuracoes as rotas_das_configuracoes,
    diario,
    em_portugues as rotas_em_portugues,
    exportacao,
    fila,
    insercao,
    limpeza,
    lista,
    processamento,
    seguranca,
    sites,
    textos,
    traducao,
)
from app.core.arquivos import NOME_DO_APP
from app.core.db import Base, engine, migrar
from app.models import tabelas  # noqa: F401  (registra as tabelas)
from app.services import (
    capas,
    catalogo,
    configuracoes,
    copias,
    em_portugues,
    meus_sites,
    no_ipad,
    no_site,
    pasta_automatica,
    tarefas,
)
from app.services.manutencao import ajustes_em_segundo_plano, rever_paginas_limpas_com_regra_antiga


def _depois_de_abrir() -> None:
    """Propaganda repetida, traduções antigas e a fila que ficou. Os capítulos só vão para o iPad depois: os ajustes tiram
    páginas e conferem a ordem delas."""
    ajustes_em_segundo_plano()
    no_ipad.olhar_sempre()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    recuperou = copias.conferir_ao_abrir()  # antes de mexer em qualquer coisa
    Base.metadata.create_all(engine)
    migrar()
    configuracoes.apagar_chave_do_claude()
    meus_sites.comecar_a_lista()
    if recuperou:
        copias.acertar_imagens()
    rever_paginas_limpas_com_regra_antiga()
    threading.Thread(target=_depois_de_abrir, daemon=True).start()
    capas.gerar_as_que_faltam()  # capas automáticas dos capítulos (numa thread)
    copias.comecar_a_vigiar()
    pasta_automatica.comecar_a_olhar()
    catalogo.comecar_a_conferir()
    no_site.comecar_a_olhar()
    em_portugues.retomar()
    yield


app = FastAPI(title=NOME_DO_APP, lifespan=lifespan)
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
app.include_router(sites.router)
app.include_router(diario.router)
app.include_router(rotas_em_portugues.router)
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

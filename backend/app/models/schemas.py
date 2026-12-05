from datetime import datetime

from pydantic import BaseModel, Field


class ObraCriar(BaseModel):
    titulo: str = Field(min_length=1, max_length=300)


class ObraResumo(BaseModel):
    """Obra como aparece na biblioteca."""

    id: int
    titulo: str
    criado_em: datetime
    total_capitulos: int
    capa_url: str | None  # imagem da primeira página do primeiro capítulo


class CapituloResumo(BaseModel):
    id: int
    numero: float
    titulo: str | None
    total_paginas: int
    capa_url: str | None
    criado_em: datetime


class ObraDetalhe(ObraResumo):
    capitulos: list[CapituloResumo]


class PaginaOut(BaseModel):
    id: int
    ordem: int  # começa em 1
    largura: int
    altura: int
    imagem_url: str


class CapituloDetalhe(CapituloResumo):
    obra_id: int
    obra_titulo: str
    paginas: list[PaginaOut]
    capitulo_anterior_id: int | None
    proximo_capitulo_id: int | None


class ImportarPorLink(BaseModel):
    urls: list[str] = Field(min_length=1)
    numero: float | None = None
    titulo: str | None = None


class TarefaCriada(BaseModel):
    tarefa_id: str


class TarefaOut(BaseModel):
    id: str
    estado: str  # em_andamento | concluida | erro
    etapa: str  # texto amigável do que está acontecendo
    feito: int
    total: int | None
    capitulo_id: int | None
    erro: str | None
    aviso: str | None  # ex.: algumas imagens não puderam ser baixadas

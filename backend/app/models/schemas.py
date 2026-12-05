from datetime import datetime

from typing import Literal

from pydantic import BaseModel, Field


Idioma = Literal["ja", "ko", "zh", "en"]


class ObraCriar(BaseModel):
    titulo: str = Field(min_length=1, max_length=300)
    idioma_original: Idioma | None = None


class ObraAtualizar(BaseModel):
    """Só os campos enviados são alterados."""

    titulo: str | None = Field(default=None, min_length=1, max_length=300)
    idioma_original: Idioma | None = None


class ObraResumo(BaseModel):
    """Obra como aparece na biblioteca."""

    id: int
    titulo: str
    idioma_original: str | None  # ja, ko, zh, en ou None (ainda não escolhido)
    criado_em: datetime
    total_capitulos: int
    capa_url: str | None  # imagem da primeira página do primeiro capítulo


class CapituloResumo(BaseModel):
    id: int
    numero: float
    titulo: str | None
    total_paginas: int
    paginas_lidas: int  # páginas cujo texto já foi lido pelo OCR
    total_blocos: int  # quantidade de textos encontrados no capítulo
    capa_url: str | None
    criado_em: datetime


class ObraDetalhe(ObraResumo):
    capitulos: list[CapituloResumo]


class BlocoOut(BaseModel):
    id: int
    pagina_id: int
    ordem: int  # ordem de leitura na página, começa em 1
    x: int
    y: int
    largura: int
    altura: int
    texto_original: str
    confianca: float  # 0 a 1; abaixo de ~0.8 vale conferir
    vertical: bool
    editado: bool


class BlocoAtualizar(BaseModel):
    texto_original: str | None = Field(default=None, max_length=5000)
    x: int | None = Field(default=None, ge=0)
    y: int | None = Field(default=None, ge=0)
    largura: int | None = Field(default=None, gt=0)
    altura: int | None = Field(default=None, gt=0)


class AreaNova(BaseModel):
    """Retângulo desenhado pela usuária, em pixels da imagem original."""

    x: int = Field(ge=0)
    y: int = Field(ge=0)
    largura: int = Field(gt=4)
    altura: int = Field(gt=4)


class PaginaOut(BaseModel):
    id: int
    ordem: int  # começa em 1
    largura: int
    altura: int
    imagem_url: str
    ocr_feito: bool
    blocos: list[BlocoOut]


class LerTexto(BaseModel):
    idioma: Idioma | None = None  # se vazio, usa o idioma da obra
    refazer: bool = False  # True = lê de novo páginas já lidas (apaga correções)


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

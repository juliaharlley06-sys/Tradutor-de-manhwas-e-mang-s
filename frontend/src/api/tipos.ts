// Tipos das respostas da API do backend (datas em texto ISO).

export interface ObraResumo {
  id: number;
  titulo: string;
  criado_em: string;
  total_capitulos: number;
  capa_url: string | null;
}

export interface CapituloResumo {
  id: number;
  numero: number;
  titulo: string | null;
  total_paginas: number;
  capa_url: string | null;
  criado_em: string;
}

export interface ObraDetalhe extends ObraResumo {
  capitulos: CapituloResumo[];
}

export interface Pagina {
  id: number;
  ordem: number;
  largura: number;
  altura: number;
  imagem_url: string;
}

export interface CapituloDetalhe extends CapituloResumo {
  obra_id: number;
  obra_titulo: string;
  paginas: Pagina[];
  capitulo_anterior_id: number | null;
  proximo_capitulo_id: number | null;
}

/** Pedido de importação por link (POST /api/obras/{id}/capitulos/url). */
export interface PedidoImportacaoUrl {
  urls: string[];
  numero: number | null;
  titulo: string | null;
}

/** Resposta 202 da importação por link. */
export interface TarefaCriada {
  tarefa_id: string;
}

export type EstadoTarefa = "em_andamento" | "concluida" | "erro";

/** Andamento de uma tarefa demorada (GET /api/tarefas/{id}). */
export interface Tarefa {
  id: string;
  estado: EstadoTarefa;
  /** Texto amigável do que está acontecendo, ex.: "Baixando página 3 de 40". */
  etapa: string;
  feito: number;
  total: number | null;
  capitulo_id: number | null;
  erro: string | null;
  /** Recado gentil quando deu certo, mas com ressalvas (ex.: algumas imagens não baixaram). */
  aviso: string | null;
}

/** Um arquivo escolhido para importar, com o nome (ou caminho, no caso de pastas) a enviar. */
export interface ArquivoParaEnviar {
  arquivo: File;
  caminho: string;
}

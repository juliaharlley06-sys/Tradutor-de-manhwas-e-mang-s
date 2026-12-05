// Tipos das respostas da API do backend (datas em texto ISO).

/** Idioma original da obra: japonês, coreano, chinês ou inglês. */
export type Idioma = "ja" | "ko" | "zh" | "en";

export interface ObraResumo {
  id: number;
  titulo: string;
  /** null enquanto a usuária ainda não escolheu. */
  idioma_original: Idioma | null;
  criado_em: string;
  total_capitulos: number;
  capa_url: string | null;
}

export interface CapituloResumo {
  id: number;
  numero: number;
  titulo: string | null;
  total_paginas: number;
  /** Páginas cujo texto já foi lido (OCR). */
  paginas_lidas: number;
  /** Quantos textos (balões) foram encontrados no capítulo. */
  total_blocos: number;
  capa_url: string | null;
  criado_em: string;
}

export interface ObraDetalhe extends ObraResumo {
  capitulos: CapituloResumo[];
}

/**
 * Uma área de texto encontrada numa página (normalmente um balão).
 * Coordenadas em pixels da imagem original.
 */
export interface Bloco {
  id: number;
  pagina_id: number;
  /** Ordem de leitura na página (começa em 1). */
  ordem: number;
  x: number;
  y: number;
  largura: number;
  altura: number;
  texto_original: string;
  /** De 0 a 1; abaixo de 0.8 vale conferir. */
  confianca: number;
  vertical: boolean;
  /** true quando a usuária corrigiu ou desenhou a área. */
  editado: boolean;
}

export interface Pagina {
  id: number;
  ordem: number;
  largura: number;
  altura: number;
  imagem_url: string;
  /** true quando o texto desta página já foi lido. */
  ocr_feito: boolean;
  blocos: Bloco[];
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

/** Pedido para ler o texto de um capítulo (POST /api/capitulos/{id}/ler-texto). */
export interface PedidoLerTexto {
  /** Se vier, também vira o idioma da obra. */
  idioma?: Idioma | null;
  /** true = lê de novo as páginas já lidas (apaga as correções feitas à mão). */
  refazer?: boolean;
}

/** Retângulo desenhado pela usuária, em pixels da imagem original. */
export interface AreaNova {
  x: number;
  y: number;
  largura: number;
  altura: number;
}

/** Correção de um bloco: só o que for enviado muda. */
export interface CorrecaoBloco {
  texto_original?: string;
  x?: number;
  y?: number;
  largura?: number;
  altura?: number;
}

/** Resposta 202 das tarefas demoradas (importação por link, leitura de texto). */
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

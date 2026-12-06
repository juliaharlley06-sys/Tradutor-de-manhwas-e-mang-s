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
  /** Quantos textos (balões) do capítulo vão para a tradução (marcas d'água e créditos não contam). */
  total_blocos: number;
  /** Quantos desses textos já têm tradução. */
  blocos_traduzidos: number;
  /** Páginas com a limpeza feita e em dia (as "desatualizadas" não contam). */
  paginas_limpas: number;
  /** Páginas com a tradução colocada nos balões e em dia (as "desatualizadas" não contam). */
  paginas_prontas: number;
  /** Traduções com o aviso "Conferir" que a usuária ainda não conferiu. */
  textos_para_conferir: number;
  capa_url: string | null;
  criado_em: string;
}

export interface ObraDetalhe extends ObraResumo {
  capitulos: CapituloResumo[];
}

/**
 * Por que vale conferir uma tradução:
 * "ingles" = alguma palavra ficou em inglês; "sobra" = um pedaço ficou sem traduzir;
 * "a_mais" = a tradução tem coisa que não está no original; "a_menos" = pulou um pedaço;
 * "sentido" = traduzindo de volta, o sentido ficou diferente.
 */
export type TipoAlerta = "ingles" | "sobra" | "a_mais" | "a_menos" | "sentido";

/** Um aviso "Conferir" de uma tradução. */
export interface Alerta {
  tipo: TipoAlerta;
  /** Frase pronta, em português, para mostrar. */
  mensagem: string;
  /** Só no "ingles": as palavras que ficaram em inglês, como aparecem na tradução (ex.: ["REAPER"]). */
  palavras: string[];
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
  /** null = ainda não traduzido. */
  traducao: string | null;
  /** true quando a usuária corrigiu a tradução à mão (a IA nunca sobrescreve). */
  traducao_editada: boolean;
  /** Escolha da usuária para a limpeza: apagar do desenho (true), manter (false) ou automático (null). */
  apagar: boolean | null;
  /** O app acha que é um pedaço do desenho lido por engano (ex.: "公", "000"): o automático não apaga. */
  parece_desenho: boolean;
  /** Marca d'água, endereço de site ou crédito do grupo (ex.: "VISIT OUR WEBSITE"): nunca é traduzido;
   * o automático apaga da imagem e não escreve nada no lugar. */
  marca_dagua: boolean;
  /** Decisão final: este texto vai ser apagado na limpeza? */
  sera_apagado: boolean;
  /** Avisos "Conferir" da tradução. Vem vazio se já foi conferida, se não tem tradução ou se fica no desenho. */
  alertas: Alerta[];
  /** A usuária disse que a tradução "Está certa". */
  conferido: boolean;
}

/** Limpeza de uma página: não feita, feita, ou feita mas os textos mudaram depois ("desatualizada"). */
export type EstadoLimpeza = "nao_feita" | "feita" | "desatualizada";

/**
 * Tradução colocada nos balões: não feita, feita, ou feita mas depois mudou a tradução,
 * os textos ou a limpeza da página ("desatualizada": vale colocar de novo).
 */
export type EstadoInsercao = "nao_feita" | "feita" | "desatualizada";

export interface Pagina {
  id: number;
  ordem: number;
  largura: number;
  altura: number;
  imagem_url: string;
  /** true quando o texto desta página já foi lido. */
  ocr_feito: boolean;
  /** Imagem sem o texto original (já com "?versao=limpa&v=…"); null enquanto não foi limpa. */
  imagem_limpa_url: string | null;
  limpeza: EstadoLimpeza;
  /** Imagem com a tradução nos balões (já com "?versao=traduzida&v=…"); null enquanto não foi feita. */
  imagem_traduzida_url: string | null;
  insercao: EstadoInsercao;
  blocos: Bloco[];
}

export interface CapituloDetalhe extends CapituloResumo {
  obra_id: number;
  obra_titulo: string;
  /** Só as páginas da história: as de propaganda repetida (capas de outras séries, créditos do grupo) são tiradas. */
  paginas: Pagina[];
  /** Quantas páginas de propaganda repetida foram tiradas do capítulo. */
  paginas_propaganda: number;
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
  /** Tradução corrigida à mão (marca `traducao_editada`). */
  traducao?: string;
  /** Na limpeza: "sim" = apagar do desenho, "nao" = manter, "auto" = o app decide. */
  apagar?: EscolhaApagar;
  /** true = "Está certo" (o aviso "Conferir" some); false = volta a mostrar o aviso. */
  conferido?: boolean;
  x?: number;
  y?: number;
  largura?: number;
  altura?: number;
}

/** Escolha de apagar ou manter um texto na limpeza. */
export type EscolhaApagar = "sim" | "nao" | "auto";

/** Pedido do "Processar capítulo" (ler → traduzir → limpar → colocar a tradução, numa tarefa só). */
export interface PedidoProcessar {
  /** Só quando a obra ainda não tem idioma (ele passa a ser o da obra). */
  idioma?: Idioma;
  /** Tradutor desta vez; vazio = o padrão das Configurações. */
  motor?: Motor;
}

/** Pedido para limpar um capítulo (POST /api/capitulos/{id}/limpar). */
export interface PedidoLimpar {
  /** true = limpa de novo todas as páginas lidas; sem ele, só as que faltam ou mudaram. */
  refazer?: boolean;
}

/** Pedido para colocar a tradução nos balões (POST /api/capitulos/{id}/colocar-traducao). */
export interface PedidoColocarTraducao {
  /** true = escreve de novo em todas as páginas; false = só nas que faltam ou mudaram. */
  refazer: boolean;
}

/** Situação do modelo de limpeza (GET /api/limpeza/modelo). */
export interface ModeloLimpeza {
  baixado: boolean;
  /** Tamanho do download, ex.: "200 MB". */
  tamanho: string;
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
  /** Só no "Processar capítulo": passo atual (começa em 1), quantos são e o nome do passo. */
  passo?: number | null;
  total_passos?: number | null;
  nome_passo?: string | null;
  /** Só no "Processar capítulo", no fim: o resumo de cada etapa que fez alguma coisa. */
  resultados?: string[];
}

/** Um arquivo escolhido para importar, com o nome (ou caminho, no caso de pastas) a enviar. */
export interface ArquivoParaEnviar {
  arquivo: File;
  caminho: string;
}

// ---------- Tradução com IA ----------

/**
 * Quem traduz: "claude" (pago, melhor qualidade, precisa da chave) ou
 * "local" (tradutor gratuito que roda no computador, sem internet depois do primeiro download).
 */
export type Motor = "claude" | "local";

/** De onde vem o acesso ao Claude: chave salva no app ou credencial do computador. */
export type OrigemChave = "app" | "computador";

/** Situação do acesso ao Claude (GET /api/configuracoes/ia). Nunca traz a chave inteira. */
export interface ConfiguracaoIA {
  configurada: boolean;
  origem: OrigemChave | null;
  /** Os 4 últimos caracteres da chave salva no app, para conferir. */
  final_da_chave: string | null;
  /** Modelo usado nas traduções, ex.: "claude-opus-5-5". */
  modelo: string;
  /** Tradutor padrão. Sem escolha salva: o Claude se houver chave, senão o do computador. */
  motor: Motor;
  /** O tradutor gratuito já foi baixado? */
  local_baixado: boolean;
  /** Tamanho do download do tradutor gratuito, ex.: "1,4 GB". */
  tamanho_local: string;
}

/** Resultado de "Testar conexão" (não gasta créditos). */
export interface ResultadoTesteIA {
  ok: boolean;
  mensagem: string;
}

/** Pedido para traduzir um capítulo (POST /api/capitulos/{id}/traduzir). */
export interface PedidoTraduzir {
  /** true = traduz de novo o que já foi traduzido automaticamente (as correções feitas à mão ficam). */
  refazer?: boolean;
  /** Tradutor desta vez; vazio = o padrão das Configurações. */
  motor?: Motor;
  /** Só estes textos (ex.: depois de ensinar uma palavra no glossário), menos os corrigidos à mão. */
  blocos?: number[];
}

// ---------- Glossário da obra ----------

/**
 * De onde veio o termo: "usuaria" = escrito ou editado à mão (o app nunca troca);
 * "ia" = sugerido pelo Claude ao traduzir; "auto" = aprendido sozinho pelo tradutor gratuito.
 */
export type OrigemTermo = "usuaria" | "ia" | "auto";

export interface Termo {
  id: number;
  original: string;
  traducao: string;
  /** Texto livre, pode ser vazio (ex.: "Nome: fica igual.", "Aprendido sozinho."). */
  observacao: string;
  origem: OrigemTermo;
  /** Quando entrou no glossário (texto ISO); null em termos antigos. */
  criado_em: string | null;
}

/** O glossário de uma obra na "biblioteca de termos" (GET /api/glossarios). */
export interface GlossarioDaObra {
  obra: ObraResumo;
  /** Em ordem alfabética. */
  termos: Termo[];
  /** Quantos termos o app aprendeu sozinho (origem "ia" ou "auto"). */
  aprendidos_sozinho: number;
}

export interface TermoNovo {
  original: string;
  traducao: string;
  observacao?: string;
}

/** Correção de um termo: só o que for enviado muda (e ele passa a ser "usuaria"). */
export type CorrecaoTermo = Partial<TermoNovo>;

// ---------- Vários capítulos de uma vez e fila de processamento ----------

/** Um capítulo do lote, como o servidor planejou (POST /api/obras/{id}/capitulos/planejar-lote). */
export interface CapituloDoLote {
  /** Nome da subpasta (ou do arquivo CBZ/ZIP/PDF). */
  nome: string;
  numero: number;
  /** O nome não tinha número: ele vira o próximo depois do maior. */
  numero_adivinhado: boolean;
  /** A obra já tem esse número (ou ele se repete no lote): vai ser pulado. */
  repetido: boolean;
}

/** Um capítulo na fila: sendo processado agora ou esperando a vez. */
export interface ItemDaFila {
  capitulo_id: number;
  obra_id: number;
  obra_titulo: string;
  numero: number;
  titulo: string | null;
  estado: "processando" | "esperando";
  /** Só no que está sendo processado: acompanhe por GET /api/tarefas/{id}. */
  tarefa_id: string | null;
}

/** Um capítulo que a fila terminou há pouco (deu certo ou parou com erro). */
export interface ResultadoDaFila {
  capitulo_id: number;
  obra_id: number;
  obra_titulo: string;
  numero: number;
  titulo: string | null;
  estado: "concluida" | "erro";
  mensagem: string;
  tarefa_id: string | null;
}

/** A fila (GET /api/fila): o que está sendo processado vem primeiro; os recentes, do mais novo ao mais antigo. */
export interface Fila {
  itens: ItemDaFila[];
  recentes: ResultadoDaFila[];
}

/** Resposta 202 de POST /api/fila. */
export interface AdicionadosNaFila {
  adicionados: number;
}

// ---------- Exportação ----------

/** "cbz" = zip de imagens para apps de leitura de mangá (mais rápido); "pdf" = abre em qualquer lugar. */
export type FormatoExportacao = "cbz" | "pdf";

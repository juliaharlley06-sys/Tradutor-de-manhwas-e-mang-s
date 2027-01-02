// Tipos das respostas da API do backend (datas em texto ISO).

/** O idioma das páginas que ela baixa, e não o do país da obra: um manhwa pode vir em inglês. */
export type Idioma = "ja" | "ko" | "zh" | "en";

export interface ObraResumo {
  id: number;
  titulo: string;
  /** null enquanto a usuária ainda não escolheu. */
  idioma_original: Idioma | null;
  criado_em: string;
  total_capitulos: number;
  /** A que ela escolheu ou a original da obra; se o app não tem a original, a do 1º capítulo. Muda quando a capa muda. */
  capa_url: string | null;
  /** true = a usuária escolheu a capa (dá para voltar à original). */
  capa_personalizada: boolean;
  /** As estrelas dela, de 0 a 5. null = ainda não deu. */
  nota: number | null;
  /** De onde o app traz os capítulos, e o último que havia lá quando ela olhou. null = ela ainda não a escolheu na busca. */
  onde_buscar: { fonte: string; olhado_em: string; em_portugues: number | null; em_ingles: number | null } | null;
  leitura: LeituraDaObra;
}

// ---------- A lista de leitura ----------

/**
 * As partes da lista. O app põe cada obra na parte certa sozinho, pelo que ela baixa e diz que leu; só "quero_ler",
 * "terminei" e "tempo" (dei um tempo) também podem ser escolhidas por ela.
 */
export type Situacao = "lendo" | "em_dia" | "quero_ler" | "terminei" | "tempo";

/** Do capítulo `de` ao capítulo `ate` (os dois contam). */
export interface Faixa {
  de: number;
  ate: number;
}

export interface CapitulosDaLista extends Faixa {
  quantos: number;
  /** Os ids, na ordem dos números (ex.: para baixar). */
  ids: number[];
}

/** Uma obra na lista de leitura. Ela lê no iPad: o app não vê a leitura, vê o que ela baixou (ou o que ele pôs lá). */
export interface LeituraDaObra {
  situacao: Situacao;
  /** true = ela escolheu a situação; false = o app decidiu. */
  situacao_escolhida: boolean;
  /** null = ainda não começou. */
  lido_ate: number | null;
  /** false = é só um palpite (o capítulo antes do primeiro que ela trouxe para o app): vale a pena confirmar. */
  lido_ate_confirmado: boolean;
  /** Já baixados ou no iPad, e ela ainda não leu. */
  com_ela: CapitulosDaLista | null;
  /** Foi o app que pôs os `com_ela` no iPad: isso não diz nada do que ela já leu. */
  no_ipad: boolean;
  /** O iCloud os está mandando para o iPad, ou eles esperam a vez. */
  a_caminho: CapitulosDaLista | null;
  /** Prontos (traduzidos), ainda não baixados nem a caminho do iPad. */
  para_baixar: CapitulosDaLista | null;
  /** Os próximos desta obra também vão para o iPad, sem ela baixar. */
  vao_sozinhos: boolean;
  /** Quantos estão no app ainda sem a tradução pronta. */
  em_preparo: number;
  /** Ela ainda não leu, e podem estar com páginas fora do lugar ou faltando. */
  em_duvida: { id: number; numero: number; ordem: OrdemDasPaginas }[];
  ultimo_no_app: number | null;
  /** Buracos no meio: capítulos que ela ainda não leu e que o app não tem. */
  faltando: Faixa[];
  /** A história já terminou, no original? null = não dá para saber. */
  completa: boolean | null;
  /** Quantos capítulos são no original, só quando ainda há os que não chegaram para ela. null = nada a dizer. */
  total_no_original: number | null;
  /** O último capítulo que ela consegue pegar, no site ou pela busca. null = não dá para saber. */
  ultimo_lancado: number | null;
  /**
   * Quem disse o último: o site dela ou a busca, em português ou em inglês (certos), ela mesma ou o catálogo (aproximado:
   * costuma estar atrasado).
   */
  ultimo_de: "site" | "portugues" | "ingles" | "ela" | "catalogo" | null;
  /** Quantos já saíram depois do último que o app tem. null = não dá para saber. */
  faltam_no_site: number | null;
  /** Dos que ela não leu e o app não tem, quantos já existem em português. */
  em_portugues: number;
  /** E quantos a busca achou, também em inglês. */
  para_trazer: number;
  /** Os que já estão no site, mas ele cobra (só os de depois do último que o app tem). */
  trancados: number[];
  /** Quantos já saíram e ela ainda não leu (os do app e os que faltam). */
  faltam_ler: number;
  /** Capítulos que saíram e ela ainda não sabe (some com `novidadeVista`). */
  novidade: Faixa | null;
  /** O Mochi deve perguntar "Você baixou do 27 ao 33 (`com_ela`). Já leu?". */
  perguntar: boolean;
  /** A página da obra no site de onde ela tira os capítulos. */
  site_url: string | null;
  /** O nome que ela deu ao site ou, sem ele, o endereço curto. */
  site_nome: string | null;
  /** O que o app viu na página do link. null = ainda não olhou. */
  no_site: {
    estado: EstadoDoSite;
    olhado_em: string;
    /** A última vez em que ele viu a lista de capítulos. */
    visto_em: string | null;
    /** O último capítulo que ele viu lá, sem contar os que o site cobra. */
    ultimo: number | null;
  } | null;
  /** A obra no catálogo; null = ela ainda não escolheu qual é (ou o catálogo não a tem). */
  catalogo: NoCatalogo | null;
}

/** A obra no catálogo (MangaUpdates). Onde os dados dele aparecem, tem que ter o nome dele com o link (`url`). */
export interface NoCatalogo {
  /** O nome dela lá (em inglês ou no original). */
  titulo: string;
  url: string;
  estado: EstadoDaObra | null;
  /** O idioma do original. null = outro. */
  idioma: Idioma | null;
  /** Quem a publica oficialmente no original (pode ser vazio). */
  originais: string[];
  /** A light novel em que ela foi inspirada. null = o app ainda não sabe. */
  novel: NovelDaObra | null;
}

export type EstadoDaObra = "completa" | "em_andamento" | "em_pausa" | "cancelada";

export interface NovelDaObra {
  /** false = a obra não veio de uma light novel (e o resto é null). */
  veio: boolean;
  estado: EstadoDaObra | null;
  volumes: number | null;
  /** Só quando o catálogo não conta os volumes. */
  capitulos: number | null;
}

/** O que ela muda na lista à mão (PATCH /api/obras/{id}): só o que for enviado. */
export interface MudancaNaLista {
  /** null = volta a ser o app que decide. */
  situacao?: "quero_ler" | "terminei" | "tempo" | null;
  /** Vazio ou null tira o link. 422 = não é um link. */
  site_url?: string | null;
  /** Só para a obra que não está ligada ao catálogo. */
  completa?: boolean | null;
  /** Vale quando o app não consegue ver o site dela. */
  ultimo_lancado?: number | null;
  /** De 0 a 5 estrelas; null tira. */
  nota?: number | null;
}

/** Uma obra achada no catálogo (na busca ou em "Parecidas com esta"). */
export interface ObraDoCatalogo {
  serie_id: number;
  titulo: string;
  /** A página dela no catálogo. */
  url: string;
  /** "Manga", "Manhwa", "Manhua"… */
  tipo: string;
  ano: string;
  adulta: boolean;
  capa_url: string | null;
}

// ---------- Os sites de onde ela pega os capítulos ----------

/** "ok" = o app vê os capítulos; os outros dizem por que não. */
export type EstadoDoSite = "ok" | "nao_deixa" | "sem_lista" | "sumiu";

export interface Site {
  id: number;
  nome: string;
  /** O que não se repete na lista ("exemplo.com"). */
  dominio: string;
  url: string;
  /** As que ela pega nele, com o link de cada uma. */
  obras: { id: number; titulo: string; url: string }[];
  /** null = o app ainda não olhou (ou nenhuma obra usa este site). */
  estado: EstadoDoSite | null;
}

/** GET /api/no-site: o app olhando os sites, em segundo plano. */
export interface OlhadaNosSites {
  olhando: boolean;
  /** Aumenta quando chega a resposta de um site. */
  mudancas: number;
}

// ---------- Diário de leitura ----------

export type Carimbo = "amei" | "chorei" | "ri" | "quero_mais" | "que_raiva";

/** Uma obra num dia do diário. */
export interface NotaDoDiario {
  id: number;
  /** "2026-12-31" */
  dia: string;
  /** null = a obra não está mais na biblioteca. */
  obra_id: number | null;
  obra_titulo: string;
  capa_url: string | null;
  /** Os números dos capítulos que ela leu. Vazio = só baixou. */
  lidos: number[];
  /** Os que baixou nesse dia e não leu no mesmo dia. */
  baixados: number[];
  carimbos: Carimbo[];
  /** Nesse dia ela terminou a obra. */
  terminou: boolean;
}

/** GET /api/diario?mes=2026-12 */
export interface DiarioDoMes {
  /** Em ordem de dia. */
  notas: NotaDoDiario[];
  resumo: {
    /** Capítulos lidos. */
    capitulos: number;
    /** Dias com leitura. */
    dias: number;
    obras: number;
    terminadas: number;
    /** O título da obra com mais capítulos lidos. */
    preferida: string | null;
  };
  /** A nota mais antiga do diário inteiro (até onde dá para voltar). null = o diário está vazio. */
  primeiro_dia: string | null;
}

export interface EdicaoNota {
  carimbos?: Carimbo[];
  /** Passa para outro dia. 422 = o dia ainda não chegou. */
  dia?: string;
}

// ---------- O que o app faz sozinho ----------

/** O que ela pode desligar nas Configurações. */
export interface Opcoes {
  /** Procurar as obras na internet (só o nome da obra sai do computador). */
  catalogo: boolean;
  /** Olhar no site de cada obra se saiu capítulo novo. */
  no_site: boolean;
  pasta_automatica: boolean;
  /** Pôr os capítulos prontos no iCloud Drive, para o iPad. */
  no_ipad: boolean;
}

/** GET /api/no-ipad: os capítulos que o app põe no iCloud Drive. */
export interface NoIpad {
  /** null = este computador não tem o iCloud Drive. */
  pasta: string | null;
  /** null = ainda falta dizer qual ela costuma baixar (ver `useSincronizarIpad`): sem ele, nada vai. */
  formato: FormatoExportacao | null;
  /** Quanto eles podem ocupar lá, em bytes. */
  espaco: number;
  ocupado: number;
  /** Quantos estão lá. */
  capitulos: number;
  /** Desses, quantos o iCloud ainda não mandou: só existem neste computador. */
  subindo: number;
  /** Quantos vão em seguida, quando o iCloud mandar os que estão subindo. */
  na_vez: number;
  /** Quantos esperam ela ler os que estão lá. */
  sem_espaco: number;
  mandando: { obra_titulo: string; numero: number } | null;
  /** Aumenta quando um capítulo vai ou sai. */
  mudancas: number;
  /** Por que não está conseguindo, já em português. */
  problema: string | null;
}

/** Um capítulo que chegou pela pasta automática. */
export interface ChegouNaPasta {
  obra_id: number;
  obra_titulo: string;
  /** O nome do arquivo (ou da pasta). */
  nome: string;
  numero: number;
  capitulo_id: number | null;
  /** "repetido" = a obra já tinha esse número: o arquivo só foi para "Já no app". */
  estado: "entrou" | "repetido" | "problema";
  quando: string;
}

/** GET /api/pasta-automatica */
export interface PastaAutomatica {
  /** O caminho da pasta no computador. */
  pasta: string;
  /** Quantos entraram desde que o app abriu. */
  entraram: number;
  /** Do mais novo para o mais antigo. */
  recentes: ChegouNaPasta[];
  /** O que está na pasta e não entrou, e por quê. */
  problemas: { obra_id: number; obra_titulo: string; nome: string; mensagem: string }[];
}

/** O que o app sabe da ordem das páginas de um capítulo. */
export interface OrdemDasPaginas {
  /**
   * "igual" = ela trouxe o capítulo de novo e veio igual (é assim que o site o tem); "dela" = ela mesma pôs em ordem;
   * "duvida" = se ela trouxer o capítulo de novo, o novo entra no lugar deste.
   */
  estado: "certa" | "arrumada" | "duvida" | "igual" | "dela";
  /** Da dúvida: nomes sem número, páginas que faltam, páginas soltas ou tudo embaralhado. */
  motivo: "nomes" | "faltam" | "soltas" | "embaralhadas" | null;
  /** Quantas o app mudou de lugar, quantas faltam ou quantas estão soltas. */
  quantas: number;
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
  /**
   * Quanto falta (em segundos) para o capítulo ficar pronto pelo "Processar capítulo"; 0 = pronto.
   * Medido neste computador: fica mais certo a cada capítulo processado.
   */
  segundos_estimados: number;
  /**
   * A capa automática do capítulo (recorte 3:4 com o rosto de um personagem, feita em segundo plano);
   * enquanto ela não fica pronta, a primeira página.
   */
  capa_url: string | null;
  /** Já veio em português: só perde os anúncios do grupo de tradução. */
  em_portugues: boolean;
  /** O app o mandou para o iPad, ele chegou, e ela ainda não o apagou de lá. */
  no_ipad: boolean;
  /** null = nada diz se as páginas estão em ordem. */
  ordem: OrdemDasPaginas | null;
  criado_em: string;
}

/** Correção de um capítulo (PATCH /api/capitulos/{id}): só o que for enviado muda. */
export interface EdicaoCapitulo {
  numero?: number;
  /** Vazio ou null tira o título. */
  titulo?: string | null;
  /** Se mudou, ele vai para a fila: para perder os anúncios ou, com false, para ser traduzido. */
  em_portugues?: boolean;
}

export interface ObraDetalhe extends ObraResumo {
  capitulos: CapituloResumo[];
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
  /** Lugar guardado no banco, com buracos (as páginas escondidas ocupam lugares). Para mostrar, use a posição na lista. */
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
  /** JPEG de 240 px de largura, da versão mais pronta da página (de uma tira alta, só o começo). */
  miniatura_url: string;
}

export interface CapituloDetalhe extends CapituloResumo {
  obra_id: number;
  obra_titulo: string;
  /** Só as páginas da história: propaganda, créditos do grupo e páginas repetidas são tiradas. */
  paginas: Pagina[];
  /** Quantas páginas que não são da história foram tiradas do capítulo. */
  paginas_propaganda: number;
  capitulo_anterior_id: number | null;
  proximo_capitulo_id: number | null;
}

/** Pedido de importação por link (POST /api/obras/{id}/capitulos/url). */
export interface PedidoImportacaoUrl {
  urls: string[];
  numero: number | null;
  titulo: string | null;
  em_portugues: boolean;
}

/** Pedido para ler o texto de um capítulo (POST /api/capitulos/{id}/ler-texto). */
export interface PedidoLerTexto {
  /** Se vier, também vira o idioma da obra. */
  idioma?: Idioma | null;
  /** true = lê de novo as páginas já lidas, do zero. */
  refazer?: boolean;
}

/** Pedido do "Processar capítulo" (ler → traduzir → limpar → colocar a tradução, numa tarefa só). */
export interface PedidoProcessar {
  /** Só quando a obra ainda não tem idioma (ele passa a ser o da obra). */
  idioma?: Idioma;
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

/** O que o app baixa na primeira vez: o tradutor (GET /api/traducao/modelo) e a limpeza (GET /api/limpeza/modelo). */
export interface Download {
  baixado: boolean;
  /** Ex.: "200 MB". */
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

// ---------- Tradução ----------

/** Pedido para traduzir um capítulo (POST /api/capitulos/{id}/traduzir). */
export interface PedidoTraduzir {
  /** true = traduz de novo o que já foi traduzido automaticamente. */
  refazer?: boolean;
}

// ---------- Glossário da obra ----------

/**
 * De onde veio o termo: "usuaria" = escrito ou editado à mão (o app nunca troca);
 * "auto" = aprendido sozinho pelo tradutor.
 */
export type OrigemTermo = "usuaria" | "auto";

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
  /** Quantos termos o app aprendeu sozinho. */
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
  /** A obra já tem esse número, e ele não está em dúvida (ou o número se repete no lote): vai ser pulado. */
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
  /** Quanto falta (em segundos) para este capítulo ficar pronto. */
  segundos_estimados: number;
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
  /** Tempo estimado (em segundos) para a fila toda terminar. */
  segundos_total: number;
}

/** Resposta 202 de POST /api/fila. */
export interface AdicionadosNaFila {
  adicionados: number;
}

// ---------- A busca de capítulos ----------

/** Os em português chegam quase prontos; os em inglês, o app traduz. */
export type IdiomaDaBusca = "pt" | "en";

/** Uma obra que a busca achou. */
export interface ObraLa {
  /** O da versão de cada idioma. */
  ids: number[];
  titulo: string;
  fonte: string;
  /** Em que há capítulos; o português vem primeiro. */
  idiomas: IdiomaDaBusca[];
  capa_url: string;
}

export interface CapituloLa {
  numero: number;
  em_portugues: boolean;
  no_app: boolean;
  /** Está a caminho. */
  pedido: boolean;
}

/** GET /api/obras/{id}/trazer */
export interface ObraParaTrazer {
  /** O melhor palpite do nome, para já vir escrito na busca. */
  nome: string;
  /** Em que o app procura: em inglês, só se é de lá que ele traduz a obra. */
  idiomas: IdiomaDaBusca[];
  /** null = ela ainda não escolheu qual é. */
  escolhida: ObraLa | null;
  /** Os que há lá agora, em ordem. Um que existe nos dois idiomas vem em português. */
  capitulos: CapituloLa[];
}

export interface CapituloVindo {
  obra_id: number;
  numero: number;
  em_portugues: boolean;
  estado: "esperando" | "vindo" | "erro";
  /** Páginas. */
  feitas: number;
  /** 0 = ainda não se sabe. */
  paginas: number;
  /** Do erro. */
  mensagem: string | null;
}

export interface CapituloQueChegou {
  obra_id: number;
  obra_titulo: string;
  numero: number;
  em_portugues: boolean;
  quando: string;
}

/** GET /api/trazer */
export interface Trazendo {
  /** false = falta o programa que busca: nada disto aparece. */
  instalado: boolean;
  /** Na ordem em que vão chegar. */
  pedidos: CapituloVindo[];
  /** Desde que o app abriu, do mais novo para o mais antigo. */
  chegaram: CapituloQueChegou[];
}

// ---------- Cópias de segurança e o que foi apagado ----------

/** Uma cópia de segurança da biblioteca (o app faz sozinho). */
export interface Copia {
  /** "recente" (refeita ao longo do dia), "2026-12-29" (a do dia) ou "antes-de-voltar" (antes de ela voltar para uma cópia). */
  nome: string;
  /** Data e hora daqui, sem fuso. */
  quando: string;
  obras: number;
  capitulos: number;
}

/** GET /api/copias */
export interface Copias {
  /** Da mais nova para a mais antiga. */
  copias: Copia[];
  /** A biblioteca estava danificada ao abrir, e o app voltou sozinho para a cópia feita em `copia`. null = nada a contar. */
  recuperada: { quando: string; copia: string } | null;
}

/** Resposta de apagar um capítulo ou uma obra. */
export interface Apagou {
  /** Para desfazer. */
  apagado_id: string;
}

/** Um capítulo (ou uma obra inteira) apagado que ainda dá para devolver. */
export interface Apagado {
  id: string;
  quando: string;
  /** Quando o app apaga de vez. */
  some_em: string;
  obra_id: number;
  obra_titulo: string;
  obra_inteira: boolean;
  /** Os números dos capítulos. */
  numeros: number[];
  /** O título do capítulo, quando é um só. */
  titulo: string | null;
  megabytes: number;
}

// ---------- Exportação ----------

/** "pdf" = abre em qualquer lugar (o iPad dela não abre CBZ); "cbz" = zip de imagens para apps de leitura de mangá. */
export type FormatoExportacao = "cbz" | "pdf";

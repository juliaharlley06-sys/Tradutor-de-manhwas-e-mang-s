// Cliente da API do backend (rotas em /api, encaminhadas pelo Vite).
import type {
  AdicionadosNaFila,
  ArquivoParaEnviar,
  CapituloDetalhe,
  CapituloDoLote,
  CapituloResumo,
  ConfiguracaoIA,
  CorrecaoTermo,
  EdicaoCapitulo,
  Fila,
  FormatoExportacao,
  GlossarioDaObra,
  Idioma,
  ModeloLimpeza,
  Motor,
  ObraDetalhe,
  ObraResumo,
  PedidoColocarTraducao,
  PedidoImportacaoUrl,
  PedidoLerTexto,
  PedidoLimpar,
  PedidoProcessar,
  PedidoTraduzir,
  ResultadoTesteIA,
  SituacaoNuvem,
  Tarefa,
  TarefaCriada,
  Termo,
  TermoNovo,
} from "./tipos";

const MENSAGEM_GENERICA = "Algo deu errado. Tente de novo em instantes.";

/** Erro vindo da API, já com uma mensagem amigável em português. */
export class ErroApi extends Error {
  readonly status: number;
  /** true quando o app (backend) parece estar desligado. */
  readonly desconectado: boolean;
  /** No site da internet: "nuvem" (pedido que só o computador faz) ou "login" (o login venceu). */
  readonly codigo: string | null;

  constructor(mensagem: string, status: number, desconectado = false, codigo: string | null = null) {
    super(mensagem);
    this.name = "ErroApi";
    this.status = status;
    this.desconectado = desconectado;
    this.codigo = codigo;
  }
}

// ---------- Site na internet (modo "só leitura") ----------
// O mesmo app abre no computador e no site da internet. No site, o login (com o código no e-mail)
// vence de tempos em tempos: aí os pedidos voltam 401 ou falham como erro de rede (o Cloudflare
// manda para a tela de login). Recarregar a página, uma vez, leva até o login.

let modoNuvem = false;

/** Chamado por useModo() quando descobre onde o app está aberto. */
export function definirModoNuvem(nuvem: boolean) {
  modoNuvem = nuvem;
}

/** true quando a página foi aberta pelo endereço do site, não pelo computador. */
export function abertoPelaInternet(): boolean {
  const host = window.location.hostname;
  return !(host === "localhost" || host === "[::1]" || host.startsWith("127."));
}

const CHAVE_RECARREGOU = "tradutor.recarregouParaEntrar";
/** Se já recarregou há menos que isso e o login continua vencido, para de tentar (evita um laço). */
const ESPERA_ENTRE_RECARGAS = 2 * 60_000;

let precisaEntrar = false;
const ouvintesEntrar = new Set<() => void>();

/** Para o App mostrar a tela "Entre de novo" (useSyncExternalStore). */
export const assinarPrecisaEntrar = (ouvinte: () => void) => {
  ouvintesEntrar.add(ouvinte);
  return () => {
    ouvintesEntrar.delete(ouvinte);
  };
};
export const lerPrecisaEntrar = () => precisaEntrar;

/** O login venceu: recarrega a página uma vez (leva ao login); se já tentou há pouco, pede para entrar de novo. */
function loginVenceu() {
  let ultima = 0;
  try {
    ultima = Number(sessionStorage.getItem(CHAVE_RECARREGOU) ?? 0);
  } catch {
    ultima = 0;
  }
  if (Date.now() - ultima > ESPERA_ENTRE_RECARGAS) {
    try {
      sessionStorage.setItem(CHAVE_RECARREGOU, String(Date.now()));
    } catch {
      // sem armazenamento: recarrega mesmo assim (o login quase sempre resolve)
    }
    window.location.reload();
    return;
  }
  if (!precisaEntrar) {
    precisaEntrar = true;
    ouvintesEntrar.forEach((ouvinte) => ouvinte());
  }
}

/** Botão "Recarregar" da tela "Entre de novo": esquece a tentativa anterior e recarrega. */
export function recarregarParaEntrar() {
  try {
    sessionStorage.removeItem(CHAVE_RECARREGOU);
  } catch {
    // nada a esquecer
  }
  window.location.reload();
}

/** Um pedido deu certo no site: o login está valendo (a próxima vez que vencer, pode recarregar de novo). */
function loginValendo() {
  try {
    sessionStorage.removeItem(CHAVE_RECARREGOU);
  } catch {
    // nada a esquecer
  }
}

const MENSAGEM_SO_NO_COMPUTADOR =
  "No site da internet dá só para ler. Para mudar alguma coisa, use o app no computador.";
const MENSAGEM_SEM_INTERNET = "Não consegui abrir agora. Confira a internet e tente de novo.";

function extrairCodigo(corpo: unknown): string | null {
  if (corpo && typeof corpo === "object" && "codigo" in corpo) {
    const codigo = (corpo as { codigo: unknown }).codigo;
    return typeof codigo === "string" ? codigo : null;
  }
  return null;
}

function extrairDetalhe(corpo: unknown): string | null {
  if (corpo && typeof corpo === "object" && "detail" in corpo) {
    const detalhe = (corpo as { detail: unknown }).detail;
    // Erros de validação do FastAPI vêm como lista: mostramos uma mensagem genérica.
    if (typeof detalhe === "string" && detalhe.trim()) return detalhe;
    return "Alguma informação não está certa. Confira os campos e tente de novo.";
  }
  return null;
}

/** Monta o ErroApi a partir do status e do texto da resposta. */
function erroDaResposta(status: number, texto: string): ErroApi {
  let corpo: unknown = null;
  try {
    corpo = texto ? JSON.parse(texto) : null;
  } catch {
    corpo = null;
  }
  const codigo = extrairCodigo(corpo);
  if (codigo === "nuvem") return new ErroApi(MENSAGEM_SO_NO_COMPUTADOR, status, false, codigo);
  const detalhe = extrairDetalhe(corpo);
  if (detalhe) return new ErroApi(detalhe, status, false, codigo);
  // Sem "detail" e com erro de servidor: quase sempre o backend está desligado
  // (o Vite responde no lugar dele).
  if (status >= 500) return new ErroApi(MENSAGEM_GENERICA, status, true);
  if (status === 404) return new ErroApi("Não encontrei o que você procurava.", status);
  return new ErroApi(MENSAGEM_GENERICA, status);
}

async function requisitar<T>(caminho: string, opcoes: RequestInit = {}): Promise<T> {
  let resposta: Response;
  try {
    resposta = await fetch(caminho, {
      ...opcoes,
      headers: { Accept: "application/json", ...opcoes.headers },
    });
  } catch {
    // No site, erro de rede quase sempre é o login que venceu (o pedido foi mandado para a tela de login).
    // (Sem internet nenhuma, recarregar não adianta: fica só a mensagem.)
    if (modoNuvem && navigator.onLine !== false) loginVenceu();
    throw new ErroApi(MENSAGEM_GENERICA, 0, true);
  }

  if (!resposta.ok) {
    const erro = erroDaResposta(resposta.status, await resposta.text().catch(() => ""));
    if (modoNuvem && erro.status === 401 && erro.codigo === "login") loginVenceu();
    throw erro;
  }
  if (modoNuvem) loginValendo();
  if (resposta.status === 204) return undefined as T;
  return (await resposta.json()) as T;
}

/**
 * Onde o app está aberto: no computador (`nuvem: false`, o app completo) ou no site da internet
 * (`nuvem: true`, só para ler). Se não der para saber, é o computador; mas, aberto pelo endereço
 * do site, um erro de rede ou de login quer dizer que o login venceu (recarrega para entrar).
 */
export async function buscarModo(): Promise<{ nuvem: boolean }> {
  try {
    const modo = await requisitar<{ nuvem?: unknown }>("/api/modo");
    return { nuvem: modo?.nuvem === true };
  } catch (erro) {
    // 401 "login" só o site responde: é o site, e o login venceu.
    if (erro instanceof ErroApi && erro.status === 401 && erro.codigo === "login") {
      loginVenceu();
      return { nuvem: true };
    }
    // Erro de rede pelo endereço do site: quase sempre o login que venceu (mandou para a tela de login).
    if (erro instanceof ErroApi && erro.desconectado && abertoPelaInternet() && navigator.onLine !== false) {
      loginVenceu();
      return { nuvem: true };
    }
    return { nuvem: false };
  }
}

// ---------- Site na internet (configurado no computador) ----------

export const buscarSituacaoNuvem = () => requisitar<SituacaoNuvem>("/api/nuvem");

/** Cria (ou refaz) o site na conta do Cloudflare. 400 = algo errado, com a explicação em `detail`. Leva ~10 s. */
export const ligarNuvem = (conta: string, token: string) =>
  enviarJson<SituacaoNuvem>("/api/nuvem", "PUT", { conta, token });

/** Confere e envia agora o que falta (responde na hora; o envio segue sozinho). */
export const enviarParaNuvem = () => requisitar<unknown>("/api/nuvem/enviar", { method: "POST" });

/** Desliga: para de enviar e esquece o token. Com `apagarTudo`, também tira tudo do site (aos poucos). */
export const desligarNuvem = (apagarTudo = false) =>
  requisitar<void>(apagarTudo ? "/api/nuvem?apagar_tudo=true" : "/api/nuvem", { method: "DELETE" });

function enviarJson<T>(caminho: string, metodo: string, dados: unknown): Promise<T> {
  return requisitar<T>(caminho, {
    method: metodo,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(dados),
  });
}

// ---------- Obras ----------

export const listarObras = () => requisitar<ObraResumo[]>("/api/obras");

export const buscarObra = (id: number) => requisitar<ObraDetalhe>(`/api/obras/${id}`);

export const criarObra = (titulo: string) =>
  enviarJson<ObraResumo>("/api/obras", "POST", { titulo });

/** Altera só o que for enviado (título e/ou idioma original). */
export const atualizarObra = (id: number, dados: { titulo?: string; idioma_original?: Idioma }) =>
  enviarJson<ObraResumo>(`/api/obras/${id}`, "PATCH", dados);

export const renomearObra = (id: number, titulo: string) => atualizarObra(id, { titulo });

export const definirIdiomaObra = (id: number, idioma: Idioma) => atualizarObra(id, { idioma_original: idioma });

/** Troca a capa da obra por uma imagem do computador (PNG, JPEG, WEBP, GIF ou BMP, até 25 MB). 422 = não é imagem. */
export function trocarCapaObra(id: number, arquivo: File) {
  const formulario = new FormData();
  formulario.append("arquivo", arquivo, arquivo.name);
  return requisitar<ObraResumo>(`/api/obras/${id}/capa`, { method: "POST", body: formulario });
}

/** Tira a capa escolhida: volta a ser a automática (a do 1º capítulo). */
export const voltarCapaAutomatica = (id: number) =>
  requisitar<ObraResumo>(`/api/obras/${id}/capa`, { method: "DELETE" });

export const apagarObra = (id: number) =>
  requisitar<void>(`/api/obras/${id}`, { method: "DELETE" });

// ---------- Capítulos ----------

export const buscarCapitulo = (id: number) =>
  requisitar<CapituloDetalhe>(`/api/capitulos/${id}`);

/**
 * Corrige o número e/ou o título do capítulo (só muda o que for enviado; título vazio ou null tira o título).
 * 409 = a obra já tem um capítulo com esse número.
 */
export const atualizarCapitulo = (id: number, dados: EdicaoCapitulo) =>
  enviarJson<CapituloResumo>(`/api/capitulos/${id}`, "PATCH", dados);

export const apagarCapitulo = (id: number) =>
  requisitar<void>(`/api/capitulos/${id}`, { method: "DELETE" });

export interface OpcoesImportacao {
  arquivos: ArquivoParaEnviar[];
  numero?: number;
  titulo?: string;
  /** Chamado durante o envio, com um valor de 0 a 1. */
  aoProgredir?: (fracao: number) => void;
  /** Chamado quando o envio termina e o servidor começa a organizar as páginas. */
  aoEnviar?: () => void;
  sinal?: AbortSignal;
}

/**
 * Importa um capítulo. Usa XMLHttpRequest (e não fetch) porque só ele
 * informa o progresso do envio dos arquivos.
 */
export function importarCapitulo(
  obraId: number,
  { arquivos, numero, titulo, aoProgredir, aoEnviar, sinal }: OpcoesImportacao,
): Promise<CapituloResumo> {
  const formulario = new FormData();
  for (const { arquivo, caminho } of arquivos) {
    formulario.append("arquivos", arquivo, caminho);
  }
  if (numero !== undefined) formulario.append("numero", String(numero));
  if (titulo) formulario.append("titulo", titulo);

  return new Promise((resolver, rejeitar) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/obras/${obraId}/capitulos`);
    xhr.setRequestHeader("Accept", "application/json");

    xhr.upload.onprogress = (evento) => {
      if (evento.lengthComputable) aoProgredir?.(evento.loaded / evento.total);
    };
    xhr.upload.onload = () => {
      aoProgredir?.(1);
      aoEnviar?.();
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolver(JSON.parse(xhr.responseText) as CapituloResumo);
        } catch {
          rejeitar(new ErroApi(MENSAGEM_GENERICA, xhr.status));
        }
      } else {
        rejeitar(erroDaResposta(xhr.status, xhr.responseText));
      }
    };
    xhr.onerror = () => rejeitar(new ErroApi(MENSAGEM_GENERICA, 0, true));
    xhr.onabort = () => rejeitar(new DOMException("Envio cancelado", "AbortError"));

    if (sinal) {
      if (sinal.aborted) {
        rejeitar(new DOMException("Envio cancelado", "AbortError"));
        return;
      }
      sinal.addEventListener("abort", () => xhr.abort(), { once: true });
    }
    xhr.send(formulario);
  });
}

// ---------- Vários capítulos de uma vez ----------

/** Lê o número de cada capítulo pelo nome da subpasta (ou arquivo), em ordem. Os repetidos vêm marcados. */
export const planejarLote = (obraId: number, nomes: string[]) =>
  enviarJson<CapituloDoLote[]>(`/api/obras/${obraId}/capitulos/planejar-lote`, "POST", { nomes });

// ---------- Fila de processamento ----------

export const buscarFila = () => requisitar<Fila>("/api/fila");

/**
 * Põe capítulos na fila do "Processar capítulo" (um de cada vez, na ordem em que entraram).
 * 422 = a obra não tem idioma ou falta a chave do Claude (a mensagem explica).
 */
export const adicionarNaFila = (capituloIds: number[]) =>
  enviarJson<AdicionadosNaFila>("/api/fila", "POST", { capitulo_ids: capituloIds });

/** Tira da fila um capítulo que ainda está esperando (409 se já está sendo processado). */
export const tirarDaFila = (capituloId: number) =>
  requisitar<void>(`/api/fila/${capituloId}`, { method: "DELETE" });

// ---------- Importação por link ----------

/** Começa a importar um capítulo a partir de links. O servidor responde na hora com o id da tarefa. */
export const importarCapituloPorUrl = (obraId: number, pedido: PedidoImportacaoUrl) =>
  enviarJson<TarefaCriada>(`/api/obras/${obraId}/capitulos/url`, "POST", pedido);

export const buscarTarefa = (tarefaId: string) =>
  requisitar<Tarefa>(`/api/tarefas/${encodeURIComponent(tarefaId)}`);

const esperar = (ms: number, sinal?: AbortSignal) =>
  new Promise<void>((resolver, rejeitar) => {
    const relogio = setTimeout(resolver, ms);
    sinal?.addEventListener(
      "abort",
      () => {
        clearTimeout(relogio);
        rejeitar(new DOMException("Consulta cancelada", "AbortError"));
      },
      { once: true },
    );
  });

/**
 * Consulta a tarefa a cada `intervaloMs` até ela terminar (concluída ou com erro).
 * Para quando o `sinal` for cancelado (ex.: o diálogo foi fechado).
 */
export async function acompanharTarefa(
  tarefaId: string,
  { aoAtualizar, sinal, intervaloMs = 800 }: {
    aoAtualizar?: (tarefa: Tarefa) => void;
    sinal?: AbortSignal;
    intervaloMs?: number;
  } = {},
): Promise<Tarefa> {
  for (;;) {
    if (sinal?.aborted) throw new DOMException("Consulta cancelada", "AbortError");
    const tarefa = await buscarTarefa(tarefaId);
    if (sinal?.aborted) throw new DOMException("Consulta cancelada", "AbortError");
    aoAtualizar?.(tarefa);
    if (tarefa.estado !== "em_andamento") return tarefa;
    await esperar(intervaloMs, sinal);
  }
}

// ---------- Leitura do texto (OCR) ----------

/** Começa a ler o texto do capítulo. Responde na hora com o id da tarefa (acompanhe com acompanharTarefa). */
export const lerTextoDoCapitulo = (capituloId: number, pedido: PedidoLerTexto) =>
  enviarJson<TarefaCriada>(`/api/capitulos/${capituloId}/ler-texto`, "POST", pedido);

// ---------- Tradução com IA ----------

/** Diz se há acesso ao Claude. Nunca devolve a chave inteira (só os 4 últimos caracteres). */
export const buscarConfiguracaoIA = () => requisitar<ConfiguracaoIA>("/api/configuracoes/ia");

/** Guarda a chave de acesso do Claude neste computador. */
export const salvarChaveIA = (chave: string) =>
  enviarJson<ConfiguracaoIA>("/api/configuracoes/ia", "PUT", { chave });

export const removerChaveIA = () =>
  requisitar<ConfiguracaoIA>("/api/configuracoes/ia", { method: "DELETE" });

/** Escolhe o tradutor padrão: o Claude (pago) ou o gratuito do computador. */
export const escolherMotor = (motor: Motor) =>
  enviarJson<ConfiguracaoIA>("/api/configuracoes/ia/motor", "PUT", { motor });

/** Confere se o Claude aceita a chave (não gasta créditos). */
export const testarConexaoIA = () =>
  requisitar<ResultadoTesteIA>("/api/configuracoes/ia/testar", { method: "POST" });

/**
 * Começa a traduzir o capítulo. Responde na hora com o id da tarefa (acompanhe com acompanharTarefa).
 * 422 = falta a chave do Claude (só com o motor "claude"); 409 = o capítulo já está sendo traduzido.
 */
export const traduzirCapitulo = (capituloId: number, pedido: PedidoTraduzir) =>
  enviarJson<TarefaCriada>(`/api/capitulos/${capituloId}/traduzir`, "POST", pedido);

// ---------- Limpeza (apagar o texto original e reconstruir o fundo) ----------

/** Começa a limpar as páginas lidas do capítulo. Responde na hora com o id da tarefa. */
export const limparCapitulo = (capituloId: number, pedido: PedidoLimpar) =>
  enviarJson<TarefaCriada>(`/api/capitulos/${capituloId}/limpar`, "POST", pedido);

/** Processa o capítulo: lê o texto, traduz, limpa e coloca a tradução, pulando o que já está feito. Responde na hora. */
export const processarCapitulo = (capituloId: number, pedido: PedidoProcessar) =>
  enviarJson<TarefaCriada>(`/api/capitulos/${capituloId}/processar`, "POST", pedido);

/** Se o modelo de limpeza já foi baixado (na primeira vez são cerca de 200 MB). */
export const buscarModeloLimpeza = () => requisitar<ModeloLimpeza>("/api/limpeza/modelo");

// ---------- Colocar a tradução (escrever o texto traduzido nos balões) ----------

/** Escreve a tradução nas páginas já limpas. Responde na hora com o id da tarefa. */
export const colocarTraducaoNoCapitulo = (capituloId: number, pedido: PedidoColocarTraducao) =>
  enviarJson<TarefaCriada>(`/api/capitulos/${capituloId}/colocar-traducao`, "POST", pedido);

// ---------- Exportação (CBZ ou PDF) ----------
// São endereços para o navegador baixar direto, com a barra de download dele (os arquivos podem ter
// vários GB: nada de fetch para a memória). Use num <a href download> ou com baixarArquivo().

/** Endereço do arquivo de um capítulo. 404 = não existe; 422 = sem páginas. */
export const urlExportarCapitulo = (capituloId: number, formato: FormatoExportacao) =>
  `/api/capitulos/${capituloId}/exportar?formato=${formato}`;

/**
 * Endereço de vários capítulos da obra: um .zip com um arquivo por capítulo, numa pasta com o nome da obra.
 * Sem `capituloIds` (ou lista vazia), vai a obra inteira; com um só, vem o arquivo dele direto.
 */
export function urlExportarObra(obraId: number, formato: FormatoExportacao, capituloIds?: number[]): string {
  const busca = new URLSearchParams({ formato });
  for (const id of capituloIds ?? []) busca.append("capitulos", String(id));
  return `/api/obras/${obraId}/exportar?${busca}`;
}

/** Começa o download pelo navegador (com um <a download> criado na hora), sem sair da página. */
export function baixarArquivo(url: string) {
  const link = document.createElement("a");
  link.href = url;
  link.download = "";
  link.rel = "noopener";
  document.body.appendChild(link);
  link.click();
  link.remove();
}

// ---------- Glossário da obra ----------

export const listarGlossario = (obraId: number) => requisitar<Termo[]>(`/api/obras/${obraId}/glossario`);

/** Os glossários de todas as obras (a "biblioteca de termos"), obras em ordem alfabética. */
export const listarGlossarios = () => requisitar<GlossarioDaObra[]>("/api/glossarios");

export const criarTermo = (obraId: number, termo: TermoNovo) =>
  enviarJson<Termo>(`/api/obras/${obraId}/glossario`, "POST", termo);

export const corrigirTermo = (termoId: number, correcao: CorrecaoTermo) =>
  enviarJson<Termo>(`/api/termos/${termoId}`, "PATCH", correcao);

export const apagarTermo = (termoId: number) =>
  requisitar<void>(`/api/termos/${termoId}`, { method: "DELETE" });

// ---------- Mensagens ----------

export const MENSAGEM_DESLIGADO =
  "Parece que o app foi desligado. Feche esta aba e abra o Tradutor de novo pelo atalho “Abrir Tradutor”.";

/** Texto amigável para mostrar na tela a partir de qualquer erro. */
/** true quando o capítulo já tem outra tarefa rodando (ler, traduzir, limpar, colocar ou processar): 409. */
export function capituloOcupado(erro: unknown): boolean {
  return erro instanceof ErroApi && erro.status === 409;
}

export function mensagemDeErro(erro: unknown): string {
  if (erro instanceof ErroApi) {
    if (!erro.desconectado) return erro.message;
    // No site, "desligado" não faz sentido: o computador nem precisa estar ligado.
    return modoNuvem ? MENSAGEM_SEM_INTERNET : MENSAGEM_DESLIGADO;
  }
  return MENSAGEM_GENERICA;
}

/** true no site da internet (para as telas escolherem as palavras certas). */
export const estaNoSite = () => modoNuvem;

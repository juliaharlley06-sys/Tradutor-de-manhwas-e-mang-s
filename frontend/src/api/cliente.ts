// Cliente da API do backend (rotas em /api, encaminhadas pelo Vite).
import type {
  AdicionadosNaFila,
  Apagado,
  Apagou,
  ArquivoParaEnviar,
  CapituloDetalhe,
  CapituloDoLote,
  CapituloResumo,
  Copias,
  CorrecaoTermo,
  DiarioDoMes,
  Download,
  EdicaoCapitulo,
  EdicaoNota,
  EmPortugues,
  Fila,
  FormatoExportacao,
  GlossarioDaObra,
  Idioma,
  MudancaNaLista,
  NoIpad,
  NotaDoDiario,
  ObraDetalhe,
  ObraDoCatalogo,
  ObraEmPortugues,
  ObraLa,
  ObraResumo,
  OlhadaNosSites,
  Opcoes,
  PastaAutomatica,
  PedidoColocarTraducao,
  PedidoImportacaoUrl,
  PedidoLerTexto,
  PedidoLimpar,
  PedidoProcessar,
  PedidoTraduzir,
  Site,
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

  constructor(mensagem: string, status: number, desconectado = false) {
    super(mensagem);
    this.name = "ErroApi";
    this.status = status;
    this.desconectado = desconectado;
  }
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
  const detalhe = extrairDetalhe(corpo);
  if (detalhe) return new ErroApi(detalhe, status);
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
    throw new ErroApi(MENSAGEM_GENERICA, 0, true);
  }

  if (!resposta.ok) {
    throw erroDaResposta(resposta.status, await resposta.text().catch(() => ""));
  }
  if (resposta.status === 204) return undefined as T;
  return (await resposta.json()) as T;
}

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

/** Com `serie_id`, já fica ligada ao catálogo (503 = ele não respondeu, e a obra não foi criada). */
export const criarObra = (dados: { titulo: string; serie_id?: number }) =>
  enviarJson<ObraResumo>("/api/obras", "POST", dados);

/** Altera só o que for enviado. */
export const atualizarObra = (id: number, dados: { titulo?: string; idioma_original?: Idioma } & MudancaNaLista) =>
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

/**
 * Sai da biblioteca e fica guardada por 30 dias (ver devolverApagado). Com `manterNaLista`, só os capítulos saem: a obra
 * continua na lista de leitura.
 */
export const apagarObra = (id: number, manterNaLista = false) =>
  requisitar<Apagou>(`/api/obras/${id}${manterNaLista ? "?manter_na_lista=true" : ""}`, { method: "DELETE" });

// ---------- A lista de leitura ----------

/** "Li até o capítulo…" (null = ainda não comecei). Para desfazer, mande o número de antes. */
export const liAte = (id: number, ate: number | null) =>
  enviarJson<ObraResumo>(`/api/obras/${id}/li`, "POST", { ate });

/** "Já leu?" "Ainda não": a pergunta volta daqui a 3 dias. */
export const aindaNaoLi = (id: number) => requisitar<ObraResumo>(`/api/obras/${id}/ainda-nao-li`, { method: "POST" });

/** Ela já sabe dos capítulos que saíram. */
export const novidadeVista = (id: number) =>
  requisitar<ObraResumo>(`/api/obras/${id}/novidade-vista`, { method: "POST" });

// ---------- Os sites de onde ela pega os capítulos ----------

/** Em ordem alfabética. O site do link de uma obra entra na lista sozinho. */
export const listarSites = () => requisitar<Site[]>("/api/sites");

/** Sem nome, ele fica com o endereço. 409 = já está na lista; 422 = não é um link. */
export const acrescentarSite = (dados: { url: string; nome: string }) => enviarJson<Site>("/api/sites", "POST", dados);

/** Com outro endereço, os links das obras que usam o site mudam junto. */
export const mudarSite = (id: number, dados: { url: string; nome: string }) =>
  enviarJson<Site>(`/api/sites/${id}`, "PATCH", dados);

/** Sai só da lista: as obras continuam com o link delas. */
export const tirarSite = (id: number) => requisitar<void>(`/api/sites/${id}`, { method: "DELETE" });

/** Vê se saiu capítulo novo nos sites das obras (menos nas olhadas há poucos minutos). Responde na hora. */
export const olharOsSites = () => requisitar<OlhadaNosSites>("/api/no-site", { method: "POST" });

export const verOlhada = () => requisitar<OlhadaNosSites>("/api/no-site");

// ---------- Catálogo de obras ----------
// 503 = o catálogo não respondeu ou está desligado nas Configurações (a mensagem diz qual).

/** Até 6 obras com esse nome. Só o nome sai do computador. */
export const procurarNoCatalogo = (nome: string) =>
  requisitar<ObraDoCatalogo[]>(`/api/catalogo/procurar?${new URLSearchParams({ nome })}`);

/** O melhor palpite do nome da obra em inglês (pelo link do site), para já vir escrito na busca. */
export const nomeParaProcurar = (obraId: number) =>
  requisitar<{ nome: string }>(`/api/obras/${obraId}/nome-para-procurar`);

/** "É esta": o app passa a saber se ela terminou e quantos capítulos tem. */
export const ligarAoCatalogo = (obraId: number, serieId: number) =>
  enviarJson<ObraResumo>(`/api/obras/${obraId}/catalogo`, "PUT", { serie_id: serieId });

/** "Não era esta." */
export const desligarDoCatalogo = (obraId: number) =>
  requisitar<ObraResumo>(`/api/obras/${obraId}/catalogo`, { method: "DELETE" });

/** Até 3 obras que lembram esta e não estão na lista. Vazia se ela não está ligada ao catálogo. */
export const buscarParecidas = (obraId: number) => requisitar<ObraDoCatalogo[]>(`/api/obras/${obraId}/parecidas`);

// ---------- Diário de leitura ----------

/** `mes`: "2026-12". */
export const buscarDiario = (mes: string) => requisitar<DiarioDoMes>(`/api/diario?mes=${mes}`);

/** Carimba, ou passa para outro dia (junta com o que já houver da mesma obra nesse dia). */
export const mudarNota = (id: number, dados: EdicaoNota) =>
  enviarJson<NotaDoDiario>(`/api/diario/${id}`, "PATCH", dados);

/** Sai do diário; a lista de leitura não muda. */
export const apagarNota = (id: number) => requisitar<void>(`/api/diario/${id}`, { method: "DELETE" });

// ---------- O que o app faz sozinho ----------

export const buscarOpcoes = () => requisitar<Opcoes>("/api/configuracoes");

export const mudarOpcoes = (dados: Partial<Opcoes>) => enviarJson<Opcoes>("/api/configuracoes", "PATCH", dados);

export const buscarPastaAutomatica = () => requisitar<PastaAutomatica>("/api/pasta-automatica");

/** Abre a pasta da obra numa janela do Windows. */
export const abrirPastaDaObra = (obraId: number) =>
  requisitar<void>(`/api/obras/${obraId}/abrir-pasta`, { method: "POST" });

export const buscarNoIpad = () => requisitar<NoIpad>("/api/no-ipad");

export const mudarNoIpad = (dados: Partial<Pick<NoIpad, "formato" | "espaco">>) =>
  enviarJson<NoIpad>("/api/no-ipad", "PATCH", dados);

/** Abre a pasta do iPad (no iCloud Drive) numa janela do Windows. */
export const abrirPastaDoIpad = () => requisitar<void>("/api/no-ipad/abrir-pasta", { method: "POST" });

// ---------- Capítulos ----------

export const buscarCapitulo = (id: number) =>
  requisitar<CapituloDetalhe>(`/api/capitulos/${id}`);

/**
 * Corrige o número e/ou o título do capítulo (só muda o que for enviado; título vazio ou null tira o título).
 * 409 = a obra já tem um capítulo com esse número.
 */
export const atualizarCapitulo = (id: number, dados: EdicaoCapitulo) =>
  enviarJson<CapituloResumo>(`/api/capitulos/${id}`, "PATCH", dados);

/** Sai da biblioteca e fica guardado por 30 dias (ver devolverApagado). */
export const apagarCapitulo = (id: number) =>
  requisitar<Apagou>(`/api/capitulos/${id}`, { method: "DELETE" });

/**
 * Põe as páginas do capítulo em outra ordem (mande todas as que aparecem). Devolve o capítulo já na ordem nova.
 * 409 = as páginas mudaram enquanto ela organizava (a mensagem explica).
 */
export const ordenarPaginas = (id: number, paginaIds: number[]) =>
  enviarJson<CapituloDetalhe>(`/api/capitulos/${id}/paginas`, "PUT", { pagina_ids: paginaIds });

/** "Deixar assim": a ordem de hoje passa a ser a que ela escolheu, e o app não tem mais dúvida. */
export async function deixarNaOrdem(id: number) {
  const { paginas } = await buscarCapitulo(id);
  return ordenarPaginas(
    id,
    paginas.map((p) => p.id),
  );
}

export interface OpcoesImportacao {
  arquivos: ArquivoParaEnviar[];
  numero?: number;
  titulo?: string;
  /** Fica pronto na hora, com as páginas como vieram. */
  emPortugues?: boolean;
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
  { arquivos, numero, titulo, emPortugues, aoProgredir, aoEnviar, sinal }: OpcoesImportacao,
): Promise<CapituloResumo> {
  const formulario = new FormData();
  for (const { arquivo, caminho } of arquivos) {
    formulario.append("arquivos", arquivo, caminho);
  }
  if (numero !== undefined) formulario.append("numero", String(numero));
  if (titulo) formulario.append("titulo", titulo);
  if (emPortugues) formulario.append("em_portugues", "true");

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
 * 422 = a obra não tem idioma.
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

// ---------- Capítulos que já existem em português ----------
// 503 = não deu para procurar lá (a mensagem diz por quê).

/** O que está vindo, o que não deu certo e o que chegou. */
export const verEmPortugues = () => requisitar<EmPortugues>("/api/em-portugues");

export const procurarEmPortugues = (nome: string) =>
  requisitar<ObraLa[]>(`/api/em-portugues/procurar?${new URLSearchParams({ nome })}`);

/** A que ela escolheu e os capítulos que há lá agora. Antes de escolher, só o nome para procurar. */
export const buscarObraEmPortugues = (obraId: number) =>
  requisitar<ObraEmPortugues>(`/api/obras/${obraId}/em-portugues`);

export const escolherEmPortugues = (obraId: number, id: number) =>
  enviarJson<ObraEmPortugues>(`/api/obras/${obraId}/em-portugues`, "PUT", { id });

/** O servidor traz um de cada vez. Um que já está no app dá lugar ao que vem. */
export const trazerEmPortugues = (obraId: number, numeros: number[]) =>
  enviarJson<EmPortugues>(`/api/obras/${obraId}/em-portugues/trazer`, "POST", { numeros });

/** Desiste dos que ainda não chegaram desta obra. */
export const pararEmPortugues = (obraId: number) =>
  requisitar<EmPortugues>(`/api/obras/${obraId}/em-portugues/trazer`, { method: "DELETE" });

// ---------- Leitura do texto (OCR) ----------

/** Começa a ler o texto do capítulo. Responde na hora com o id da tarefa (acompanhe com acompanharTarefa). */
export const lerTextoDoCapitulo = (capituloId: number, pedido: PedidoLerTexto) =>
  enviarJson<TarefaCriada>(`/api/capitulos/${capituloId}/ler-texto`, "POST", pedido);

// ---------- Tradução ----------

/** Se o tradutor já foi baixado (na primeira vez são alguns GB). */
export const buscarTradutor = () => requisitar<Download>("/api/traducao/modelo");

/**
 * Começa a traduzir o capítulo. Responde na hora com o id da tarefa (acompanhe com acompanharTarefa).
 * 409 = o capítulo já está sendo traduzido.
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
export const buscarModeloLimpeza = () => requisitar<Download>("/api/limpeza/modelo");

// ---------- Colocar a tradução (escrever o texto traduzido nos balões) ----------

/** Escreve a tradução nas páginas já limpas. Responde na hora com o id da tarefa. */
export const colocarTraducaoNoCapitulo = (capituloId: number, pedido: PedidoColocarTraducao) =>
  enviarJson<TarefaCriada>(`/api/capitulos/${capituloId}/colocar-traducao`, "POST", pedido);

// ---------- Exportação (CBZ ou PDF) ----------
// São endereços para o navegador baixar direto, com a barra de download dele (os arquivos podem ter
// vários GB: nada de fetch para a memória). Use com useBaixar() (consultas.ts): o que ela baixa muda a lista de leitura.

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

// ---------- Cópias de segurança e o que foi apagado ----------

export const buscarCopias = () => requisitar<Copias>("/api/copias");

/** A biblioteca volta a ser como era na cópia. Responde na hora com o id da tarefa. 404 = a cópia não existe mais. */
export const voltarParaCopia = (nome: string) =>
  requisitar<TarefaCriada>(`/api/copias/${encodeURIComponent(nome)}/voltar`, { method: "POST" });

/** Ela leu o aviso de que a biblioteca foi recuperada (`Copias.recuperada`). */
export const marcarAvisoLido = () => requisitar<void>("/api/copias/aviso", { method: "DELETE" });

/** Do apagado mais novo para o mais antigo. */
export const listarApagados = () => requisitar<Apagado[]>("/api/apagados");

/**
 * Devolve à biblioteca, como estava. 409 = a obra já tem um capítulo com esse número; 410 = as imagens sumiram;
 * 404 = não está mais entre os apagados (a mensagem explica cada um).
 */
export const devolverApagado = (id: string) =>
  requisitar<{ obra_id: number }>(`/api/apagados/${encodeURIComponent(id)}/devolver`, { method: "POST" });

/** Agora sim, sem volta: as imagens saem do computador. */
export const apagarDeVez = (id: string) =>
  requisitar<void>(`/api/apagados/${encodeURIComponent(id)}`, { method: "DELETE" });

// ---------- Mensagens ----------

export const MENSAGEM_DESLIGADO =
  "Parece que o app foi desligado. Feche esta aba e abra o Mangá Lab de novo pelo ícone da Área de Trabalho.";

/** Texto amigável para mostrar na tela a partir de qualquer erro. */
/** true quando o capítulo já tem outra tarefa rodando (ler, traduzir, limpar, colocar ou processar): 409. */
export function capituloOcupado(erro: unknown): boolean {
  return erro instanceof ErroApi && erro.status === 409;
}

export function mensagemDeErro(erro: unknown): string {
  if (erro instanceof ErroApi) return erro.desconectado ? MENSAGEM_DESLIGADO : erro.message;
  return MENSAGEM_GENERICA;
}

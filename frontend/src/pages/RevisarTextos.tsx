import {
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
  type PointerEvent as EventoPonteiro,
  type ReactNode,
} from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { capituloOcupado, ErroApi, mensagemDeErro } from "../api/cliente";
import {
  useAdicionarBloco,
  useApagarBloco,
  useCapitulo,
  useCorrigirBloco,
  useCorrigirTermo,
  useCriarTermo,
  useGlossario,
  useObra,
} from "../api/consultas";
import {
  erroDaInsercao,
  esquecerInsercao,
  iniciarInsercao,
  insercaoEmAndamento,
  insercaoTerminou,
  useInsercao,
  type Insercao,
} from "../api/insercoes";
import { leituraEmAndamento, useLeitura, type Leitura } from "../api/leituras";
import { limpezaEmAndamento, useLimpeza, type Limpeza } from "../api/limpezas";
import { processamentoEmAndamento, useProcessamento } from "../api/processamentos";
import {
  erroDaTraducao,
  esquecerTraducao,
  iniciarTraducao,
  traducaoEmAndamento,
  traducaoTerminou,
  useTraducao,
  type Traducao,
} from "../api/traducoes";
import type { Alerta, AreaNova, Bloco, CapituloDetalhe, EscolhaApagar, Idioma, Pagina } from "../api/tipos";
import { BarraProgresso } from "../components/BarraProgresso";
import { Botao, BotaoIcone, classesBotao } from "../components/Botao";
import { classesEntrada } from "../components/Campo";
import { AvisoErro } from "../components/Dialogo";
import { Carregando, EstadoComMascote, EstadoErro } from "../components/Estados";
import {
  IconeAnterior,
  IconeArea,
  IconeBalao,
  IconeBorracha,
  IconeEscrever,
  IconeFechar,
  IconeGlossario,
  IconeLivro,
  IconeLixeira,
  IconeProcessar,
  IconeProximo,
  IconeRecomecar,
  IconeTraduzir,
  IconeVisto,
  IconeVoltar,
} from "../components/Icones";
import { LerTexto, type PedidoLeitura } from "../components/LerTexto";
import { TraduzirCapitulo, type PedidoTraducao } from "../components/TraduzirCapitulo";
import { EXPLICACAO_LIMPEZA, LimparCapitulo, type PedidoLimpeza } from "../components/LimparCapitulo";
import { ColocarTraducao, EXPLICACAO_COLOCAR, type PedidoColocar } from "../components/ColocarTraducao";
import {
  capituloPronto,
  estadoDoCapitulo,
  EXPLICACAO_PROCESSAR,
  ProcessarCapitulo,
  type PedidoProcessamento,
} from "../components/ProcessarCapitulo";
import { TrocaVersao, VERSOES, type Versao } from "../components/TrocaVersao";
import { Mascote } from "../components/Mascote";
import { SeloPropaganda } from "../components/SeloPropaganda";
import { formatarNumero, plural } from "../utils/formatar";
import { useTituloDaAba } from "../utils/useTituloDaAba";

/**
 * Revisar textos: uma página por vez, com as caixas dos textos lidos sobre a arte
 * (à esquerda, em fundo neutro e liso) e a lista dos textos para corrigir (à direita).
 * É o começo do "Painel de tradução e revisão".
 */
export function RevisarTextos() {
  const id = Number(useParams().id);
  const capitulo = useCapitulo(id);
  const dados = capitulo.data;
  const obra = useObra(dados?.obra_id ?? 0, dados != null);
  const leitura = useLeitura(id);
  const [busca, setBusca] = useSearchParams();
  const [pedidoLeitura, setPedidoLeitura] = useState<PedidoLeitura | null>(null);
  const traducao = useTraducao(id);
  const traduzindo = traducaoEmAndamento(traducao);
  const [pedidoTraducao, setPedidoTraducao] = useState<PedidoTraducao | null>(null);
  const limpeza = useLimpeza(id);
  const limpando = limpezaEmAndamento(limpeza);
  const [pedidoLimpeza, setPedidoLimpeza] = useState<PedidoLimpeza | null>(null);
  const insercao = useInsercao(id);
  const colocando = insercaoEmAndamento(insercao);
  const [pedidoColocar, setPedidoColocar] = useState<PedidoColocar | null>(null);
  const processando = processamentoEmAndamento(useProcessamento(id));
  const [pedidoProcessar, setPedidoProcessar] = useState<PedidoProcessamento | null>(null);
  // Original, limpa ou traduzida: vale para todas as páginas enquanto a tela estiver aberta
  // (a página que ainda não tem a versão escolhida aparece na mais pronta que tiver).
  const [versao, setVersao] = useState<Versao>("original");

  const total = dados?.paginas.length ?? 0;
  const pedida = Math.trunc(Number(busca.get("pagina")) || 1);
  const numero = Math.min(Math.max(pedida, 1), Math.max(total, 1));
  const pagina = dados?.paginas[numero - 1];

  useTituloDaAba(dados ? `Revisar textos · ${dados.obra_titulo} · Capítulo ${formatarNumero(dados.numero)}` : "Revisar textos");

  // "Próximo para conferir": o texto que deve ser selecionado (mesmo se estiver em outra página).
  const [alvo, setAlvo] = useState<AlvoTexto | null>(null);
  // O texto selecionado agora na página (para saber de onde partir o "Próximo").
  const selecionadoAgora = useRef<number | null>(null);
  const paraConferir = dados ? textosParaConferir(dados) : [];

  function irPara(n: number) {
    if (n < 1 || n > total || n === numero) return;
    setAlvo(null);
    setBusca({ pagina: String(n) }, { replace: true });
    window.scrollTo({ top: 0 });
  }

  /** Vai para o próximo texto com aviso "Conferir", depois do selecionado (volta ao começo no fim). */
  function proximoParaConferir() {
    if (paraConferir.length === 0) return;
    const atual = pagina?.blocos.find((b) => b.id === selecionadoAgora.current);
    const ordemAtual = atual?.ordem ?? 0;
    const proximo =
      paraConferir.find((x) => x.numero > numero || (x.numero === numero && x.bloco.ordem > ordemAtual)) ??
      paraConferir[0];
    setAlvo({ blocoId: proximo.bloco.id, vez: Date.now() });
    if (proximo.numero !== numero) setBusca({ pagina: String(proximo.numero) }, { replace: true });
  }

  // Veio da página da obra pelo "N para conferir" (?conferir): já abre no primeiro.
  const pediuConferir = busca.has("conferir");
  useEffect(() => {
    if (!pediuConferir || !dados) return;
    const primeiro = textosParaConferir(dados)[0];
    if (primeiro) setAlvo({ blocoId: primeiro.bloco.id, vez: Date.now() });
    setBusca({ pagina: String(primeiro?.numero ?? numero) }, { replace: true });
  }, [pediuConferir, dados]); // só uma vez, quando os dados chegam

  // Deixa a próxima página já baixada, para a troca ser rápida.
  const proxima = dados?.paginas[numero];
  useEffect(() => {
    if (proxima) new Image().src = proxima.imagem_url;
  }, [proxima]);

  return (
    <div className="min-h-dvh bg-leitor text-espresso">
      <BarraRevisao
        capitulo={dados}
        numero={numero}
        total={total}
        irPara={irPara}
        lendo={leituraEmAndamento(leitura)}
        traduzindo={traduzindo}
        aoTraduzir={(refazer) => dados && setPedidoTraducao({ capituloId: dados.id, numero: dados.numero, refazer })}
        limpando={limpando}
        aoLimpar={(refazer) => dados && setPedidoLimpeza({ capituloId: dados.id, numero: dados.numero, refazer })}
        colocando={colocando}
        aoColocar={(refazer) => dados && setPedidoColocar({ capituloId: dados.id, numero: dados.numero, refazer })}
        processando={processando}
        aoProcessar={() =>
          dados &&
          setPedidoProcessar({ capituloId: dados.id, numero: dados.numero, feito: estadoDoCapitulo(dados) })
        }
        paraConferir={paraConferir.length}
        aoConferir={proximoParaConferir}
      />

      <main>
        {capitulo.isPending && <Carregando texto="Abrindo os textos…" />}

        {capitulo.isError && (
          <div className="px-5 pt-12">
            {capitulo.error instanceof ErroApi && [404, 422].includes(capitulo.error.status) ? (
              <EstadoComMascote
                humor="preocupado"
                titulo="Não encontrei este capítulo"
                acao={
                  <Link to="/" className={classesBotao("primario")}>
                    Voltar para a biblioteca
                  </Link>
                }
              >
                <p>Talvez ele tenha sido apagado.</p>
              </EstadoComMascote>
            ) : (
              <EstadoErro erro={capitulo.error} aoTentarDeNovo={() => capitulo.refetch()} />
            )}
          </div>
        )}

        {dados && !pagina && <p className="px-5 py-16 text-center text-cacau">Este capítulo não tem páginas.</p>}

        {dados && pagina && (
          <RevisaoDaPagina
            key={pagina.id}
            capitulo={dados}
            pagina={pagina}
            numero={numero}
            total={total}
            irPara={irPara}
            idioma={obra.data?.idioma_original ?? null}
            leitura={leituraEmAndamento(leitura) ? leitura : null}
            traducao={traduzindo ? traducao : null}
            limpeza={limpando ? limpeza : null}
            insercao={insercao}
            versao={versao}
            aoTrocarVersao={setVersao}
            podeLer={obra.data != null}
            aoLerTexto={() => setPedidoLeitura({ capituloId: dados.id, numero: dados.numero, refazer: false })}
            alvo={alvo}
            aoMudarSelecao={(blocoId) => {
              selecionadoAgora.current = blocoId;
            }}
            paraConferir={paraConferir}
            aoProximoConferir={proximoParaConferir}
            // Depois de traduzir de novo: escreve a tradução nova nas páginas que mudaram.
            aoAtualizarImagens={() => setPedidoColocar({ capituloId: dados.id, numero: dados.numero, refazer: false })}
          />
        )}
      </main>

      {dados && (
        <LerTexto
          pedido={pedidoLeitura}
          obraId={dados.obra_id}
          idiomaObra={obra.data?.idioma_original ?? null}
          aoFechar={() => setPedidoLeitura(null)}
          oferecerRevisao={false}
        />
      )}

      {dados && (
        <TraduzirCapitulo
          pedido={pedidoTraducao}
          obraId={dados.obra_id}
          aoFechar={() => setPedidoTraducao(null)}
          oferecerRevisao={false}
        />
      )}

      {dados && (
        <LimparCapitulo
          pedido={pedidoLimpeza}
          obraId={dados.obra_id}
          aoFechar={() => {
            setPedidoLimpeza(null);
            // Depois de limpar, já mostra o resultado.
            if (dados.paginas.some((p) => p.imagem_limpa_url)) setVersao("limpa");
          }}
          oferecerLeitor={false}
        />
      )}

      {dados && (
        <ColocarTraducao
          pedido={pedidoColocar}
          obraId={dados.obra_id}
          aoFechar={() => {
            setPedidoColocar(null);
            // Depois de colocar a tradução, já mostra o resultado.
            if (dados.paginas.some((p) => p.imagem_traduzida_url)) setVersao("traduzida");
          }}
          oferecerLeitor={false}
        />
      )}

      {dados && (
        <ProcessarCapitulo
          pedido={pedidoProcessar}
          obraId={dados.obra_id}
          idiomaObra={obra.data?.idioma_original ?? null}
          aoFechar={() => {
            setPedidoProcessar(null);
            // Depois de processar, já mostra a versão mais pronta.
            if (dados.paginas.some((p) => p.imagem_traduzida_url)) setVersao("traduzida");
            else if (dados.paginas.some((p) => p.imagem_limpa_url)) setVersao("limpa");
          }}
          oferecerRevisao={false}
        />
      )}
    </div>
  );
}

// ---------- Barra de cima ----------

function BarraRevisao({
  capitulo,
  numero,
  total,
  irPara,
  lendo,
  traduzindo,
  aoTraduzir,
  limpando,
  aoLimpar,
  colocando,
  aoColocar,
  processando,
  aoProcessar,
  paraConferir,
  aoConferir,
}: {
  capitulo?: CapituloDetalhe;
  numero: number;
  total: number;
  irPara: (n: number) => void;
  lendo: boolean;
  traduzindo: boolean;
  aoTraduzir: (refazer: boolean) => void;
  limpando: boolean;
  aoLimpar: (refazer: boolean) => void;
  colocando: boolean;
  aoColocar: (refazer: boolean) => void;
  processando: boolean;
  aoProcessar: () => void;
  /** Quantos textos do capítulo têm o aviso "Conferir". */
  paraConferir: number;
  aoConferir: () => void;
}) {
  // "Processar" é a ação principal enquanto faltar alguma etapa (ou enquanto roda).
  const mostrarProcessar = capitulo != null && !lendo && (processando || !capituloPronto(estadoDoCapitulo(capitulo)));
  const temTextoLido = capitulo?.paginas.some((p) => p.blocos.some((b) => b.texto_original.trim())) ?? false;
  return (
    <header className="sticky top-0 z-30 h-barra border-b border-borda/80 bg-leitor/95 backdrop-blur-sm">
      <nav aria-label="Revisão" className="mx-auto flex h-full max-w-[90rem] items-center gap-0.5 px-2 sm:gap-3 sm:px-4">
        <Link
          to={capitulo ? `/obras/${capitulo.obra_id}` : "/"}
          aria-label={capitulo ? `Voltar para ${capitulo.obra_titulo}` : "Voltar"}
          title="Voltar para a obra"
          className="inline-flex size-10 shrink-0 items-center justify-center rounded-full text-cacau transition-colors hover:bg-rosa-bebe hover:text-rosa-escuro"
        >
          <IconeVoltar tamanho={20} />
        </Link>

        <div className="min-w-0 flex-1 leading-tight">
          {capitulo && (
            <>
              <p className="truncate text-xs text-cacau">
                {capitulo.obra_titulo} · Capítulo {formatarNumero(capitulo.numero)}
              </p>
              <h1 className="truncate text-[0.95rem] font-medium">Revisar textos</h1>
            </>
          )}
        </div>

        {capitulo && total > 0 && (
          <div className="flex shrink-0 items-center">
            <BotaoIcone aria-label="Página anterior" title="Página anterior (←)" disabled={numero <= 1} onClick={() => irPara(numero - 1)}>
              <IconeAnterior tamanho={20} />
            </BotaoIcone>
            <p className="rounded-full border border-borda bg-white/80 px-3 py-1 text-sm text-cacau tabular-nums" aria-live="polite">
              <span className="sr-only sm:not-sr-only">Página </span>
              {numero}
              <span className="sm:hidden">/</span>
              <span className="sr-only sm:not-sr-only"> de </span>
              {total}
            </p>
            <BotaoIcone aria-label="Próxima página" title="Próxima página (→)" disabled={numero >= total} onClick={() => irPara(numero + 1)}>
              <IconeProximo tamanho={20} />
            </BotaoIcone>
          </div>
        )}

        {/* "N para conferir": leva ao próximo texto com aviso, mesmo em outra página */}
        {paraConferir > 0 && (
          <button
            type="button"
            onClick={aoConferir}
            title="Ir para o próximo texto para conferir (tecla C)"
            aria-label={`${plural(paraConferir, "texto", "textos")} para conferir. Ir para o próximo`}
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full border border-peonia-forte/70 bg-rosa-bebe pr-1.5 pl-1.5 text-sm font-medium text-espresso transition-colors hover:bg-peonia lg:pr-3"
          >
            <ContadorConferir quantidade={paraConferir} />
            <span className="sr-only lg:not-sr-only">para conferir</span>
          </button>
        )}

        {mostrarProcessar && (
          <button
            type="button"
            onClick={aoProcessar}
            title={processando ? "Ver o andamento" : `Continuar: ${EXPLICACAO_PROCESSAR}`}
            aria-label={processando ? "Processando… ver o andamento" : "Continuar a processar o capítulo"}
            className={
              "inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full px-2.5 text-sm transition-colors md:px-3.5 " +
              (processando
                ? "text-cacau hover:bg-rosa-bebe hover:text-rosa-escuro"
                : "border border-peonia-forte/60 bg-peonia font-medium text-espresso hover:bg-peonia-forte")
            }
          >
            <IconeProcessar tamanho={18} className={processando ? "motion-safe:animate-brilho" : undefined} />
            <span className="sr-only md:not-sr-only">{processando ? "Processando…" : "Continuar"}</span>
          </button>
        )}

        {/* Traduzir e limpar avulsos: só depois que algum texto foi lido */}
        {capitulo && capitulo.total_blocos > 0 && !lendo && !processando && (
          <BotaoTraduzirBarra capitulo={capitulo} traduzindo={traduzindo} aoTraduzir={aoTraduzir} />
        )}
        {/* Limpar também vale para capítulo só com marcas d'água (elas não contam em total_blocos). */}
        {capitulo && temTextoLido && !lendo && !processando && (
          <BotaoLimparBarra capitulo={capitulo} limpando={limpando} aoLimpar={aoLimpar} />
        )}
        {/* Colocar a tradução avulso: só depois que alguma página foi limpa */}
        {capitulo && (capitulo.paginas_limpas > 0 || colocando) && !lendo && !processando && (
          <BotaoColocarBarra capitulo={capitulo} colocando={colocando} aoColocar={aoColocar} />
        )}

        {capitulo && (
          <Link
            to={`/capitulos/${capitulo.id}`}
            title="Ler capítulo"
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full px-2.5 text-sm text-cacau transition-colors hover:bg-rosa-bebe hover:text-rosa-escuro"
          >
            <IconeLivro tamanho={18} />
            <span className="sr-only md:not-sr-only">Ler capítulo</span>
          </Link>
        )}
      </nav>
    </header>
  );
}

/** Botão da barra de cima: "Traduzir", "Traduzir o resto", "Traduzir de novo" ou "Traduzindo…". */
function BotaoTraduzirBarra({
  capitulo,
  traduzindo,
  aoTraduzir,
}: {
  capitulo: CapituloDetalhe;
  traduzindo: boolean;
  aoTraduzir: (refazer: boolean) => void;
}) {
  const { blocos_traduzidos: traduzidos, total_blocos: totalBlocos } = capitulo;
  const tudo = traduzidos > 0 && traduzidos >= totalBlocos;
  const rotulo = traduzindo ? "Traduzindo…" : tudo ? "Traduzir de novo" : traduzidos > 0 ? "Traduzir o resto" : "Traduzir";
  // Etapa avulsa e discreta: o destaque da barra é o "Continuar" (processar).
  return (
    <button
      type="button"
      onClick={() => aoTraduzir(tudo && !traduzindo)}
      title={tudo ? "Traduz de novo o que foi traduzido automaticamente. As traduções corrigidas à mão ficam." : rotulo}
      aria-label={rotulo}
      className={CLASSES_BOTAO_BARRA}
    >
      <IconeTraduzir tamanho={18} className={traduzindo ? "motion-safe:animate-brilho" : undefined} />
      <span className="sr-only xl:not-sr-only">{rotulo}</span>
    </button>
  );
}

/** Botão da barra de cima: "Limpar capítulo", "Limpar de novo" ou "Limpando…". */
function BotaoLimparBarra({
  capitulo,
  limpando,
  aoLimpar,
}: {
  capitulo: CapituloDetalhe;
  limpando: boolean;
  aoLimpar: (refazer: boolean) => void;
}) {
  const tudo = capitulo.paginas_limpas > 0 && capitulo.paginas_limpas >= capitulo.total_paginas;
  const rotulo = limpando ? "Limpando…" : tudo ? "Limpar de novo" : "Limpar capítulo";
  return (
    <button
      type="button"
      onClick={() => aoLimpar(tudo && !limpando)}
      title={`${rotulo}. ${EXPLICACAO_LIMPEZA}`}
      aria-label={rotulo}
      className={CLASSES_BOTAO_BARRA}
    >
      <IconeBorracha tamanho={18} className={limpando ? "motion-safe:animate-brilho" : undefined} />
      <span className="sr-only xl:not-sr-only">{rotulo}</span>
    </button>
  );
}

/** Botão da barra de cima: "Colocar a tradução", "Colocar no resto", "Colocar de novo" ou "Colocando…". */
function BotaoColocarBarra({
  capitulo,
  colocando,
  aoColocar,
}: {
  capitulo: CapituloDetalhe;
  colocando: boolean;
  aoColocar: (refazer: boolean) => void;
}) {
  const { paginas_prontas: prontas, total_paginas: totalPaginas } = capitulo;
  const tudo = prontas > 0 && prontas >= totalPaginas;
  const rotulo = colocando
    ? "Colocando a tradução…"
    : tudo
      ? "Colocar de novo"
      : prontas > 0
        ? "Colocar no resto"
        : "Colocar a tradução";
  return (
    <button
      type="button"
      onClick={() => aoColocar(tudo && !colocando)}
      title={`${rotulo}. ${EXPLICACAO_COLOCAR}`}
      aria-label={colocando ? rotulo : `${rotulo} nos balões`}
      className={CLASSES_BOTAO_BARRA}
    >
      <IconeEscrever tamanho={18} className={colocando ? "motion-safe:animate-brilho" : undefined} />
      <span className="sr-only xl:not-sr-only">{rotulo}</span>
    </button>
  );
}

/** Etapas avulsas da barra: discretas (o destaque é o "Continuar"); o nome só aparece em telas bem largas. */
const CLASSES_BOTAO_BARRA =
  "inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full px-2.5 text-sm text-cacau transition-colors hover:bg-rosa-bebe hover:text-rosa-escuro xl:px-3.5";

// ---------- Uma página: arte + painel ----------

/** true no computador (duas colunas); false em telas estreitas (empilhado). */
const telaLarga = () => window.matchMedia("(min-width: 64rem)").matches;

/** Rola até o elemento só se ele não estiver visível. */
function mostrar(elemento: Element | null, onde: ScrollLogicalPosition = "center") {
  if (!elemento) return;
  const r = elemento.getBoundingClientRect();
  const topoUtil = 64; // abaixo da barra de cima
  if (r.top >= topoUtil && r.bottom <= window.innerHeight) return;
  elemento.scrollIntoView({ block: onde, behavior: "smooth" });
}

/** Rola só o painel dos textos (no computador ele tem a própria rolagem) até o item, se ele não estiver visível. */
function rolarPainelAte(item: HTMLElement) {
  const painel = item.closest("aside");
  if (!painel || painel.scrollHeight <= painel.clientHeight) return;
  const r = item.getBoundingClientRect();
  const p = painel.getBoundingClientRect();
  if (r.top >= p.top && r.bottom <= p.bottom) return;
  painel.scrollTo({ top: painel.scrollTop + r.top - p.top - 16, behavior: "smooth" });
}

/** Mostra um texto na página (a caixa) e no painel (o item), sem uma rolagem atrapalhar a outra. */
function mostrarTexto(blocoId: number) {
  const item = document.getElementById(`item-${blocoId}`);
  if (telaLarga()) {
    if (item) rolarPainelAte(item);
    mostrar(document.getElementById(`caixa-${blocoId}`));
  } else {
    // Em tela estreita, o painel fica embaixo da página: vai direto para o texto.
    item?.scrollIntoView({ block: "start", behavior: "smooth" });
  }
}

// ---------- Aviso "Conferir" ----------

/** Um pedido para selecionar um texto ("vez" muda a cada pedido, mesmo para o mesmo texto). */
interface AlvoTexto {
  blocoId: number;
  vez: number;
}

interface TextoParaConferir {
  /** Número da página no capítulo (começa em 1). */
  numero: number;
  bloco: Bloco;
}

const temAlerta = (bloco: Bloco) => (bloco.alertas?.length ?? 0) > 0;

/** Textos com aviso "Conferir", na ordem de leitura do capítulo (página por página). */
function textosParaConferir(capitulo: CapituloDetalhe): TextoParaConferir[] {
  return capitulo.paginas.flatMap((p, i) =>
    [...p.blocos]
      .sort((a, b) => a.ordem - b.ordem)
      .filter(temAlerta)
      .map((bloco) => ({ numero: i + 1, bloco })),
  );
}

/** Tira os acentos (o leitor às vezes lê "RÉAPER" em vez de "REAPER"). */
const semAcentos = (texto: string) => texto.normalize("NFD").replace(/\p{Diacritic}/gu, "");

const escaparRegex = (texto: string) => texto.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/**
 * O texto tem a palavra (ou expressão, ex.: "Grim Reaper") inteira? Sem diferenciar maiúsculas
 * nem acentos: "Reaper" acha "RÉAPER!", mas não "Reapers".
 */
function contemPalavra(texto: string, palavra: string): boolean {
  const partes = semAcentos(palavra).trim().split(/\s+/).filter(Boolean);
  if (partes.length === 0) return false;
  const padrao = partes.map(escaparRegex).join("\\s+");
  return new RegExp(`(?<![\\p{L}\\p{N}])${padrao}(?![\\p{L}\\p{N}])`, "iu").test(semAcentos(texto));
}

/**
 * Sugestão para o glossário: "REAPER" → "Reaper" (a troca não diferencia maiúsculas), e sem o acento
 * que o leitor às vezes inventa ("RÉAPER" → "Reaper"); a palavra é em inglês.
 */
function palavraParaGlossario(palavra: string): string {
  const limpa = semAcentos(palavra).trim();
  if (limpa.length > 1 && limpa === limpa.toUpperCase() && limpa !== limpa.toLowerCase()) {
    return limpa.toLowerCase().replace(/(^|\s)(\p{L})/gu, (_, espaco: string, letra: string) => espaco + letra.toUpperCase());
  }
  return limpa;
}

/** Bolinha com a quantidade de textos para conferir. */
function ContadorConferir({ quantidade }: { quantidade: number }) {
  return (
    <span
      aria-hidden="true"
      className="flex h-6 min-w-6 items-center justify-center rounded-full border-2 border-white bg-rosa-escuro px-1.5 text-xs font-bold text-white tabular-nums shadow-suave"
    >
      {quantidade}
    </span>
  );
}

/** Resumo no topo do painel: quantos textos para conferir e o botão "Próximo para conferir". */
function ResumoConferir({ total, naPagina, aoProximo }: { total: number; naPagina: number; aoProximo: () => void }) {
  return (
    <div className="mt-4 rounded-2xl border border-peonia-forte/70 bg-rosa-bebe/70 px-4 py-3">
      <div className="flex items-center gap-2.5">
        <ContadorConferir quantidade={total} />
        <p className="min-w-0 flex-1 leading-tight">
          <span className="block text-sm font-medium text-espresso">
            {total === 1 ? "texto para conferir" : "textos para conferir"}
          </span>
          <span className="block text-[0.75rem] text-cacau">
            {naPagina > 0 ? `${naPagina} nesta página` : "nenhum nesta página"}
          </span>
        </p>
        <Botao
          variante="secundario"
          tamanho="sm"
          onClick={aoProximo}
          title="Ir para o próximo (tecla C)"
          aria-label="Próximo texto para conferir"
        >
          Próximo
          <IconeProximo tamanho={16} />
        </Botao>
      </div>
      <p className="mt-2 text-[0.75rem] leading-relaxed text-cacau">
        São só os textos em que fiquei em dúvida; o resto já está pronto. Leia, corrija se precisar ou clique em “Está certo”.
      </p>
    </div>
  );
}

const ehCampoDeTexto = (alvo: EventTarget | null) =>
  alvo instanceof HTMLElement && (alvo.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(alvo.tagName));

function RevisaoDaPagina({
  capitulo,
  pagina,
  numero,
  total,
  irPara,
  idioma,
  leitura,
  traducao,
  limpeza,
  insercao,
  versao,
  aoTrocarVersao,
  podeLer,
  aoLerTexto,
  alvo,
  aoMudarSelecao,
  paraConferir,
  aoProximoConferir,
  aoAtualizarImagens,
}: {
  capitulo: CapituloDetalhe;
  pagina: Pagina;
  numero: number;
  total: number;
  irPara: (n: number) => void;
  idioma: Idioma | null;
  leitura: Leitura | null;
  traducao: Traducao | null;
  limpeza: Limpeza | null;
  /** A última vez que a tradução foi colocada (no capítulo ou numa página), rodando ou não. */
  insercao: Insercao | null;
  versao: Versao;
  aoTrocarVersao: (versao: Versao) => void;
  podeLer: boolean;
  aoLerTexto: () => void;
  /** Texto para selecionar e mostrar ao abrir (vindo do "Próximo para conferir"). */
  alvo: AlvoTexto | null;
  aoMudarSelecao: (blocoId: number | null) => void;
  /** Todos os textos do capítulo com aviso "Conferir", na ordem de leitura. */
  paraConferir: TextoParaConferir[];
  aoProximoConferir: () => void;
  /** Abre o "Colocar a tradução" nas páginas que mudaram. */
  aoAtualizarImagens: () => void;
}) {
  const [selecionado, setSelecionado] = useState<number | null>(null);
  const [desenhando, setDesenhando] = useState(false);
  const [areaPendente, setAreaPendente] = useState<AreaNova | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [dica, setDica] = useState<string | null>(null);
  const [digitarEm, setDigitarEm] = useState<number | null>(null);
  const adicionar = useAdicionarBloco(capitulo.id);
  const blocos = [...pagina.blocos].sort((a, b) => a.ordem - b.ordem);
  // Marcas d'água / créditos não são traduzidos (só apagados), então não entram na conta.
  const paraTraduzir = blocos.filter((b) => b.texto_original.trim() && !b.marca_dagua);
  const comTexto = paraTraduzir.length;
  const traduzidosNaPagina = paraTraduzir.filter((b) => b.traducao).length;
  const temLimpa = pagina.imagem_limpa_url != null;
  // Versões que esta página tem, e a que aparece (a escolhida, ou a mais pronta antes dela).
  const disponiveis = VERSOES.filter(
    (v) => v === "original" || (v === "limpa" ? temLimpa : pagina.imagem_traduzida_url != null),
  );
  const versaoNaTela: Versao = disponiveis.includes(versao)
    ? versao
    : versao === "traduzida" && temLimpa
      ? "limpa"
      : "original";
  const src =
    versaoNaTela === "traduzida"
      ? pagina.imagem_traduzida_url!
      : versaoNaTela === "limpa"
        ? pagina.imagem_limpa_url!
        : pagina.imagem_url;
  const limpezaDesatualizada = pagina.limpeza === "desatualizada";
  const precisaAtualizar = limpezaDesatualizada || pagina.insercao === "desatualizada";

  // "Atualizar esta página": limpa de novo (se precisar) e coloca a tradução de novo (se já tinha sido colocada).
  const cliente = useQueryClient();
  const [pediuAtualizar, setPediuAtualizar] = useState(false);
  const [erroAtualizar, setErroAtualizar] = useState<string | null>(null);
  const colocandoNoCapitulo = insercaoEmAndamento(insercao) && insercao.paginaId == null ? insercao : null;
  const atualizacao = pediuAtualizar && insercao?.paginaId === pagina.id ? insercao : null;
  const atualizando = insercaoEmAndamento(atualizacao);
  const atualizou = atualizacao != null && insercaoTerminou(atualizacao) && !erroDaInsercao(atualizacao);

  function atualizarPagina() {
    setErroAtualizar(null);
    setPediuAtualizar(true);
    esquecerInsercao(capitulo.id); // tira da memória uma atualização antiga que já terminou
    iniciarInsercao(cliente, {
      capituloId: capitulo.id,
      obraId: capitulo.obra_id,
      paginaId: pagina.id,
      limparAntes: limpezaDesatualizada,
      // Se a tradução ainda não tinha sido colocada nesta página, só limpa.
      colocar: pagina.insercao !== "nao_feita",
    }).catch((e) => {
      setPediuAtualizar(false);
      setErroAtualizar(mensagemDeErro(e));
    });
  }

  // Terminou de atualizar: já mostra o resultado.
  useEffect(() => {
    if (atualizou) aoTrocarVersao(atualizacao?.fase === "colocar" ? "traduzida" : "limpa");
  }, [atualizou]); // só quando termina

  // Conta para a tela de cima qual texto está selecionado (de onde parte o "Próximo para conferir").
  useEffect(() => {
    aoMudarSelecao(selecionado);
  }, [selecionado, aoMudarSelecao]);

  // "Próximo para conferir": seleciona o texto pedido e mostra ele na página e no painel.
  useEffect(() => {
    if (!alvo || !pagina.blocos.some((b) => b.id === alvo.blocoId)) return;
    setSelecionado(alvo.blocoId);
    requestAnimationFrame(() => mostrarTexto(alvo.blocoId));
  }, [alvo?.vez]); // só quando muda o pedido

  const conferirNaPagina = paraConferir.filter((x) => x.bloco.pagina_id === pagina.id).length;
  const algumConferido = capitulo.paginas.some((p) => p.blocos.some((b) => b.conferido));

  // Teclado: Esc cancela o desenho; ← → trocam de página (fora dos campos de texto).
  useEffect(() => {
    function aoTeclar(evento: KeyboardEvent) {
      if (evento.key === "Escape" && desenhando) {
        evento.preventDefault();
        setDesenhando(false);
        return;
      }
      const tecla = evento.key.toLowerCase();
      if (evento.key !== "ArrowLeft" && evento.key !== "ArrowRight" && tecla !== "l" && tecla !== "c") return;
      if (evento.altKey || evento.ctrlKey || evento.metaKey || evento.shiftKey) return;
      if (desenhando || ehCampoDeTexto(evento.target) || document.querySelector("dialog[open]")) return;
      evento.preventDefault();
      // C vai para o próximo texto para conferir.
      if (tecla === "c") {
        aoProximoConferir();
        return;
      }
      // L passa para a próxima versão que a página tem (original → limpa → traduzida → original).
      if (tecla === "l") {
        if (disponiveis.length > 1) {
          aoTrocarVersao(disponiveis[(disponiveis.indexOf(versaoNaTela) + 1) % disponiveis.length]);
        }
        return;
      }
      irPara(numero + (evento.key === "ArrowRight" ? 1 : -1));
    }
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  }, [desenhando, irPara, numero, disponiveis, versaoNaTela, aoTrocarVersao, aoProximoConferir]);

  /** Clique numa caixa da página: seleciona e mostra o texto no painel. */
  function selecionarPelaCaixa(bloco: Bloco) {
    setSelecionado(bloco.id);
    const item = document.getElementById(`item-${bloco.id}`);
    item?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    if (telaLarga()) item?.querySelector("textarea")?.focus({ preventScroll: true });
  }

  /** A partir do painel: seleciona e rola a página até a caixa. */
  function selecionarPeloPainel(bloco: Bloco, sempreRolar: boolean) {
    setSelecionado(bloco.id);
    // Em tela estreita, só rola quando pedido (senão o campo que está sendo editado sairia da tela).
    if (sempreRolar || telaLarga()) mostrar(document.getElementById(`caixa-${bloco.id}`));
  }

  function aoDesenhar(area: AreaNova | "pequena") {
    setDesenhando(false);
    if (area === "pequena") {
      setDica("Arraste um retângulo um pouco maior, cobrindo o texto todo.");
      return;
    }
    setErro(null);
    setDica(null);
    setAreaPendente(area);
    adicionar.mutate(
      { paginaId: pagina.id, area },
      {
        onSuccess: (bloco) => {
          setSelecionado(bloco.id);
          if (!bloco.texto_original.trim()) setDigitarEm(bloco.id);
          // Espera o item aparecer na lista para mostrá-lo.
          requestAnimationFrame(() =>
            document.getElementById(`item-${bloco.id}`)?.scrollIntoView({ block: "nearest", behavior: "smooth" }),
          );
        },
        onError: (e) => setErro(mensagemDeErro(e)),
        onSettled: () => setAreaPendente(null),
      },
    );
  }

  function alternarDesenho() {
    setErro(null);
    setDica(null);
    setDesenhando((d) => !d);
  }

  const podeAdicionar = pagina.ocr_feito && !leitura && !areaPendente;

  return (
    <div className="mx-auto grid max-w-[90rem] lg:grid-cols-[minmax(0,1fr)_var(--spacing-painel)]">
      {/* Coluna da página: fundo neutro e liso, sem enfeites sobre a arte */}
      <section aria-label={`Página ${numero} de ${total}`} className="min-w-0 px-3 pt-5 pb-10 sm:px-6">
        {desenhando && (
          <div className="sticky top-[calc(var(--spacing-barra)+0.75rem)] z-20 mx-auto mb-3 flex w-fit max-w-full animate-aparecer items-center gap-2 rounded-full border border-borda bg-white py-1.5 pr-1.5 pl-4 text-sm shadow-elevada">
            <IconeArea tamanho={18} className="shrink-0 text-rosa-escuro" />
            <span role="status">
              Arraste sobre a página para marcar o texto. <span className="text-cacau">Esc cancela.</span>
            </span>
            <Botao variante="fantasma" tamanho="sm" onClick={() => setDesenhando(false)}>
              Cancelar
            </Botao>
          </div>
        )}

        {temLimpa && (
          <div className="mx-auto mb-3 flex w-fit max-w-full flex-wrap items-center justify-center gap-x-3 gap-y-1.5">
            <TrocaVersao
              valor={versaoNaTela}
              aoTrocar={aoTrocarVersao}
              mostrar={disponiveis}
              dicas={{
                original: "Original: como a página foi importada.",
                limpa: "Limpa: sem o texto original, com o desenho reconstruído.",
                traduzida: "Traduzida: com a tradução nos balões.",
              }}
            />
            {precisaAtualizar ? (
              <span className="rounded-full bg-baunilha px-2.5 py-0.5 text-xs font-medium text-espresso">
                <span aria-hidden="true">⋆ </span>
                {limpezaDesatualizada ? "mudou depois da limpeza" : "a tradução mudou"}
              </span>
            ) : (
              <span className="text-xs text-cacau">
                Tecla <kbd className="rounded border border-borda bg-white px-1 font-sans">L</kbd> troca
              </span>
            )}
          </div>
        )}

        <QuadroPagina
          src={src}
          versao={versaoNaTela}
          pagina={pagina}
          numero={numero}
          total={total}
          blocos={blocos}
          selecionado={selecionado}
          desenhando={desenhando}
          areaPendente={areaPendente}
          aoSelecionar={selecionarPelaCaixa}
          aoDesenhar={aoDesenhar}
        />

        {/* No fim de uma tira comprida, já dá para seguir para a próxima página */}
        <nav aria-label="Trocar de página" className="mx-auto mt-6 flex max-w-md items-center justify-center gap-2.5">
          <Botao variante="secundario" tamanho="sm" disabled={numero <= 1} onClick={() => irPara(numero - 1)}>
            <IconeAnterior tamanho={17} />
            Anterior
          </Botao>
          <span className="px-2 text-sm text-cacau tabular-nums">
            Página {numero} de {total}
          </span>
          <Botao variante="secundario" tamanho="sm" disabled={numero >= total} onClick={() => irPara(numero + 1)}>
            Próxima
            <IconeProximo tamanho={17} />
          </Botao>
        </nav>
      </section>

      {/* Painel dos textos: fixo ao lado no computador; embaixo da página em telas estreitas */}
      <aside
        aria-label="Textos da página"
        className="border-t border-borda bg-creme lg:sticky lg:top-barra lg:h-[calc(100dvh-var(--spacing-barra))] lg:self-start lg:overflow-y-auto lg:border-t-0 lg:border-l"
      >
        <div className="px-4 pt-5 pb-8 sm:px-5">
          <div className="flex items-baseline justify-between gap-3">
            <h2 className="font-titulo text-[1.65rem] leading-tight font-semibold italic">
              <span className="marca-texto">Textos da página</span>
            </h2>
            {pagina.propaganda && blocos.length > 0 && <SeloPropaganda />}
            {pagina.ocr_feito && (
              <p className="shrink-0 text-right text-sm text-cacau">
                {plural(blocos.length, "texto", "textos")}
                {traduzidosNaPagina > 0 && (
                  <span className="block text-[0.75rem]">
                    {traduzidosNaPagina >= comTexto ? "todos traduzidos ✦" : `${traduzidosNaPagina} traduzidos`}
                  </span>
                )}
              </p>
            )}
          </div>

          {paraConferir.length > 0 ? (
            <ResumoConferir total={paraConferir.length} naPagina={conferirNaPagina} aoProximo={aoProximoConferir} />
          ) : (
            algumConferido &&
            !traducao && (
              <p className="mt-3 text-[0.8rem] text-cacau">
                <span aria-hidden="true" className="text-rosa-escuro">
                  ✦{" "}
                </span>
                Todas as traduções do capítulo foram conferidas ♡
              </p>
            )
          )}

          {pagina.propaganda && blocos.length === 0 ? (
            <PaginaPropaganda />
          ) : !pagina.ocr_feito ? (
            leitura ? (
              <LendoAgora leitura={leitura} />
            ) : (
              <PaginaNaoLida podeLer={podeLer} aoLerTexto={aoLerTexto} />
            )
          ) : (
            <>
              {leitura && (
                <div className="mt-4">
                  <LendoAgora leitura={leitura} compacto />
                </div>
              )}
              {traducao && (
                <div className="mt-4">
                  <TraduzindoAgora traducao={traducao} />
                </div>
              )}
              {limpeza && (
                <div className="mt-4">
                  <LimpandoAgora limpeza={limpeza} />
                </div>
              )}
              {colocandoNoCapitulo && (
                <div className="mt-4">
                  <ColocandoAgora insercao={colocandoNoCapitulo} />
                </div>
              )}
              {atualizacao && atualizando ? (
                <div className="mt-4">
                  <ColocandoAgora insercao={atualizacao} umaPagina />
                </div>
              ) : precisaAtualizar && !limpeza && !colocandoNoCapitulo ? (
                <AvisoAtualizar
                  ocupado={insercaoEmAndamento(insercao)}
                  limpezaMudou={limpezaDesatualizada}
                  traducaoColocada={pagina.insercao !== "nao_feita"}
                  erro={erroAtualizar ?? (atualizacao ? erroDaInsercao(atualizacao) : null)}
                  aoAtualizar={atualizarPagina}
                />
              ) : (
                atualizou && (
                  <p
                    role="status"
                    className="mt-4 animate-aparecer rounded-2xl border border-menta bg-menta/60 px-4 py-2.5 text-sm text-espresso"
                  >
                    <span aria-hidden="true">✦ </span>
                    Página atualizada ♡
                  </p>
                )
              )}

              <Botao
                variante={desenhando ? "fantasma" : "secundario"}
                tamanho="sm"
                className="mt-4 w-full"
                disabled={!podeAdicionar}
                aria-pressed={desenhando}
                onClick={alternarDesenho}
              >
                {desenhando ? <IconeFechar tamanho={17} /> : <IconeArea tamanho={17} />}
                {desenhando ? "Cancelar" : "Adicionar texto"}
              </Botao>
              {!desenhando && !areaPendente && (
                <p className="mt-1.5 text-center text-[0.75rem] text-cacau">
                  Para um texto que ficou de fora: marque a área na página.
                </p>
              )}

              {areaPendente && (
                <p role="status" className="mt-3 flex items-center justify-center gap-2 text-sm text-cacau">
                  <span className="size-1.5 rounded-full bg-rosa-escuro/70 motion-safe:animate-brilho" aria-hidden="true" />
                  Lendo a área que você marcou…
                </p>
              )}
              {dica && (
                <p role="status" className="mt-3 rounded-2xl bg-baunilha px-4 py-2.5 text-sm text-espresso">
                  <span aria-hidden="true">⋆ </span>
                  {dica}
                </p>
              )}
              {erro && <AvisoErro>{erro}</AvisoErro>}

              {blocos.length === 0 ? (
                <div className="mt-6 rounded-cartao border border-dashed border-peonia bg-white/70 px-5 py-6 text-center">
                  <p className="font-medium text-espresso">
                    Nenhum texto nesta página <span aria-hidden="true">( ˶ᵔ ᵕ ᵔ˶ )</span>
                  </p>
                  <p className="mt-1 text-sm text-cacau">Se algum texto ficou de fora, use “Adicionar texto”.</p>
                </div>
              ) : (
                <ol className="mt-5 grid gap-3">
                  {blocos.map((bloco) => (
                    <ItemBloco
                      key={bloco.id}
                      bloco={bloco}
                      capitulo={capitulo}
                      idioma={idioma}
                      aoAtualizarImagens={aoAtualizarImagens}
                      selecionado={bloco.id === selecionado}
                      pedirDigitacao={bloco.id === digitarEm}
                      aoSelecionar={(sempreRolar) => selecionarPeloPainel(bloco, sempreRolar)}
                      aoApagado={() => setSelecionado((s) => (s === bloco.id ? null : s))}
                    />
                  ))}
                </ol>
              )}

              {blocos.length > 0 && (
                <p className="mt-5 text-[0.75rem] leading-relaxed text-cacau">
                  <span aria-hidden="true" className="text-rosa-escuro">
                    ♡{" "}
                  </span>
                  Clique numa caixa da página para achar o texto aqui. As correções do original e da tradução são
                  salvas quando você sai do campo. As setas ← → trocam de página, a tecla L troca a versão da
                  página e a tecla C vai para o próximo texto para conferir. Caixas tracejadas ficam no desenho
                  na limpeza. {EXPLICACAO_LIMPEZA}
                </p>
              )}
            </>
          )}
        </div>
      </aside>
    </div>
  );
}

// ---------- A página com as caixas ----------

const porcento = (valor: number, totalPx: number) => `${(valor / totalPx) * 100}%`;

function posicao(area: AreaNova, pagina: Pagina) {
  return {
    left: porcento(area.x, pagina.largura),
    top: porcento(area.y, pagina.altura),
    width: porcento(area.largura, pagina.largura),
    height: porcento(area.altura, pagina.altura),
  };
}

const NOME_VERSAO: Record<Versao, string> = { original: "", limpa: " (limpa)", traduzida: " (com a tradução)" };

function QuadroPagina({
  src,
  versao,
  pagina,
  numero,
  total,
  blocos,
  selecionado,
  desenhando,
  areaPendente,
  aoSelecionar,
  aoDesenhar,
}: {
  src: string;
  versao: Versao;
  pagina: Pagina;
  numero: number;
  total: number;
  blocos: Bloco[];
  selecionado: number | null;
  desenhando: boolean;
  areaPendente: AreaNova | null;
  aoSelecionar: (bloco: Bloco) => void;
  aoDesenhar: (area: AreaNova | "pequena") => void;
}) {
  return (
    // Nunca estica a página além do tamanho original (esticar deixa a arte borrada).
    <div className="relative mx-auto w-full select-none" style={{ maxWidth: pagina.largura }}>
      <img
        src={src}
        width={pagina.largura}
        height={pagina.altura}
        alt={`Página ${pagina.ordem} de ${total}${NOME_VERSAO[versao]}`}
        draggable={false}
        className="block h-auto w-full"
      />

      {blocos.map((bloco) => (
        <CaixaBloco
          key={bloco.id}
          bloco={bloco}
          pagina={pagina}
          selecionado={bloco.id === selecionado}
          inativo={desenhando}
          aoClicar={() => aoSelecionar(bloco)}
        />
      ))}

      {areaPendente && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute rounded-[3px] border-2 border-dashed border-rosa-escuro bg-peonia/30 shadow-caixa motion-safe:animate-brilho"
          style={posicao(areaPendente, pagina)}
        />
      )}

      {desenhando && <CamadaDesenho key={numero} pagina={pagina} aoConcluir={aoDesenhar} />}
    </div>
  );
}

function CaixaBloco({
  bloco,
  pagina,
  selecionado,
  inativo,
  aoClicar,
}: {
  bloco: Bloco;
  pagina: Pagina;
  selecionado: boolean;
  inativo: boolean;
  aoClicar: () => void;
}) {
  const resumo = bloco.texto_original.trim();
  // Marca d'água / crédito não tem tradução: só é apagada (ou fica, se ela escolheu "Manter").
  const traducao = bloco.marca_dagua ? undefined : bloco.traducao?.trim();
  const conferir = temAlerta(bloco);
  const situacao = !bloco.sera_apagado
    ? "fica no desenho"
    : bloco.marca_dagua
      ? "marca d’água: é apagada, sem tradução"
      : "";
  return (
    <button
      type="button"
      id={`caixa-${bloco.id}`}
      onClick={aoClicar}
      tabIndex={inativo ? -1 : undefined}
      aria-pressed={selecionado}
      aria-label={
        `Texto ${bloco.ordem}: ${resumo ? resumo.slice(0, 80) : "sem texto"}` +
        (situacao ? ` (${situacao})` : "") +
        (conferir ? " (conferir a tradução)" : "")
      }
      title={
        (resumo || "Sem texto") +
        (traducao ? `\n→ ${traducao}` : "") +
        (situacao ? `\n(${situacao})` : "") +
        (conferir ? "\n(conferir a tradução)" : "")
      }
      className={
        "absolute rounded-[3px] border-rosa-escuro shadow-caixa transition-[background-color,border-width] duration-150 " +
        "scroll-my-24 focus-visible:outline-offset-1 " +
        (inativo ? "pointer-events-none " : "cursor-pointer ") +
        // Textos que ficam no desenho: tracejado e mais apagadinho.
        (bloco.sera_apagado ? "" : "border-dashed opacity-75 ") +
        (selecionado
          ? "z-10 border-[3px] bg-peonia/40"
          : bloco.sera_apagado
            ? "border-2 bg-rosa-escuro/[0.07] hover:bg-peonia/30"
            : "border-2 bg-transparent hover:bg-peonia/20")
      }
      style={posicao(bloco, pagina)}
    >
      {/* Selinhos acima do canto da caixa, para não cobrir as letras: o número e, se for o caso, o "conferir". */}
      <span aria-hidden="true" className="absolute bottom-full -left-[3px] mb-[3px] flex items-center gap-0.5">
        <span
          className={
            "flex min-w-[1.375rem] items-center justify-center rounded-full border-2 border-white px-1 " +
            "text-[0.7rem] leading-[1.1rem] font-bold text-white " +
            (selecionado ? "bg-rosa-escuro-forte" : "bg-rosa-escuro")
          }
        >
          {bloco.ordem}
        </span>
        {conferir && (
          <span className="flex size-[1.375rem] items-center justify-center rounded-full border-2 border-white bg-estrela text-[0.75rem] leading-none font-bold text-espresso">
            !
          </span>
        )}
      </span>
    </button>
  );
}

/** Camada para arrastar um retângulo sobre a página (o texto que o leitor não pegou). */
function CamadaDesenho({ pagina, aoConcluir }: { pagina: Pagina; aoConcluir: (area: AreaNova | "pequena") => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const [inicio, setInicio] = useState<{ x: number; y: number } | null>(null);
  const [fim, setFim] = useState<{ x: number; y: number } | null>(null);

  // Posição do ponteiro em frações (0 a 1) da página mostrada.
  function fracao(evento: EventoPonteiro<HTMLDivElement>) {
    const r = ref.current!.getBoundingClientRect();
    const limitar = (v: number) => Math.min(1, Math.max(0, v));
    return { x: limitar((evento.clientX - r.left) / r.width), y: limitar((evento.clientY - r.top) / r.height) };
  }

  function emPixels(a: { x: number; y: number }, b: { x: number; y: number }): AreaNova {
    // Converte para pixels da imagem original, sempre dentro da página.
    const x = Math.max(0, Math.floor(Math.min(a.x, b.x) * pagina.largura));
    const y = Math.max(0, Math.floor(Math.min(a.y, b.y) * pagina.altura));
    const x2 = Math.min(pagina.largura, Math.ceil(Math.max(a.x, b.x) * pagina.largura));
    const y2 = Math.min(pagina.altura, Math.ceil(Math.max(a.y, b.y) * pagina.altura));
    return { x, y, largura: x2 - x, altura: y2 - y };
  }

  const retangulo =
    inicio && fim
      ? {
          left: `${Math.min(inicio.x, fim.x) * 100}%`,
          top: `${Math.min(inicio.y, fim.y) * 100}%`,
          width: `${Math.abs(fim.x - inicio.x) * 100}%`,
          height: `${Math.abs(fim.y - inicio.y) * 100}%`,
        }
      : null;

  return (
    <div
      ref={ref}
      aria-hidden="true"
      className="absolute inset-0 z-20 cursor-crosshair touch-none bg-espresso/[0.06]"
      onPointerDown={(e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        e.currentTarget.setPointerCapture(e.pointerId);
        const p = fracao(e);
        setInicio(p);
        setFim(p);
      }}
      onPointerMove={(e) => {
        if (inicio) setFim(fracao(e));
      }}
      onPointerUp={(e) => {
        if (!inicio) return;
        const area = emPixels(inicio, fracao(e));
        setInicio(null);
        setFim(null);
        aoConcluir(area.largura > 4 && area.altura > 4 ? area : "pequena");
      }}
      onPointerCancel={() => {
        setInicio(null);
        setFim(null);
      }}
    >
      {retangulo && (
        <div
          className="absolute rounded-[3px] border-2 border-dashed border-rosa-escuro bg-peonia/30 shadow-caixa"
          style={retangulo}
        />
      )}
    </div>
  );
}

// ---------- Painel: estados da página ----------

/** Página repetida em vários capítulos (propaganda, créditos do grupo): o app pula. */
function PaginaPropaganda() {
  return (
    <div className="mt-6 rounded-cartao border border-dashed border-peonia bg-white/70 px-5 py-6 text-center">
      <SeloPropaganda />
      <p className="mt-3 text-sm leading-relaxed text-cacau">
        Esta página aparece igual em vários capítulos (propaganda ou créditos do grupo), então o app pula ela. A imagem
        original fica do jeito que está.
      </p>
    </div>
  );
}

function PaginaNaoLida({ podeLer, aoLerTexto }: { podeLer: boolean; aoLerTexto: () => void }) {
  return (
    <div className="mt-6 flex flex-col items-center rounded-cartao border border-borda bg-white/80 px-6 py-8 text-center shadow-suave">
      <Mascote humor="dormindo" tamanho={92} />
      <p className="mt-3 font-titulo text-[1.5rem] leading-tight font-semibold italic">
        O texto desta página ainda não foi lido
      </p>
      <p className="mt-1.5 text-sm leading-relaxed text-cacau">
        Peça para eu ler o capítulo. Depois, os textos aparecem aqui para você conferir.
      </p>
      <Botao variante="primario" className="mt-5" disabled={!podeLer} onClick={aoLerTexto}>
        <IconeBalao tamanho={18} />
        Ler texto
      </Botao>
    </div>
  );
}

function LendoAgora({ leitura, compacto = false }: { leitura: Leitura; compacto?: boolean }) {
  const tarefa = leitura.tarefa;
  const etapa = tarefa?.etapa || "Começando a ler…";
  const fracao = tarefa?.total ? tarefa.feito / tarefa.total : null;
  if (compacto) {
    return (
      <div className="rounded-2xl border border-borda bg-rosa-bebe/60 px-4 py-3">
        <p role="status" className="text-sm text-espresso">
          {etapa}
        </p>
        <div className="mt-2">
          <BarraProgresso fracao={fracao} rotulo={etapa} />
        </div>
        <p className="mt-1.5 text-[0.75rem] text-cacau">Os textos desta página vão ser trocados quando ela for lida.</p>
      </div>
    );
  }
  return (
    <div className="mt-6 flex flex-col items-center rounded-cartao border border-borda bg-white/80 px-6 py-8 text-center shadow-suave">
      <Mascote humor="pensando" tamanho={84} pulando />
      <p role="status" aria-live="polite" className="mt-3 font-medium text-espresso">
        {etapa}
      </p>
      <div className="mt-3 w-full">
        <BarraProgresso fracao={fracao} rotulo={etapa} />
      </div>
      <p className="mt-3 text-[0.8rem] leading-relaxed text-cacau">
        {/preparando/i.test(etapa)
          ? "Na primeira vez com cada idioma, eu baixo os arquivos que me ensinam a ler. Pode demorar alguns minutos, é normal ♡"
          : "Os textos aparecem aqui sozinhos quando esta página ficar pronta."}
      </p>
    </div>
  );
}

function TraduzindoAgora({ traducao }: { traducao: Traducao }) {
  const tarefa = traducao.tarefa;
  const etapa = tarefa?.etapa || "Começando a traduzir…";
  const fracao = tarefa?.total ? tarefa.feito / tarefa.total : null;
  return (
    <div className="rounded-2xl border border-lavanda bg-lavanda/45 px-4 py-3">
      <p role="status" className="flex items-center gap-1.5 text-sm text-espresso">
        <IconeTraduzir tamanho={16} className="shrink-0 text-rosa-escuro" />
        {etapa}
      </p>
      <div className="mt-2">
        <BarraProgresso fracao={fracao} rotulo={etapa} />
      </div>
      <p className="mt-1.5 text-[0.75rem] text-cacau">
        As traduções aparecem aqui sozinhas. O que você corrigir à mão fica como está.
      </p>
    </div>
  );
}

function LimpandoAgora({ limpeza }: { limpeza: Limpeza }) {
  const tarefa = limpeza.tarefa;
  const etapa = tarefa?.etapa || "Começando a limpar…";
  const baixando = /baixando/i.test(etapa);
  const fracao = !baixando && tarefa?.total ? tarefa.feito / tarefa.total : null;
  return (
    <div className="rounded-2xl border border-azul-bebe bg-azul-bebe/45 px-4 py-3">
      <p role="status" className="flex items-center gap-1.5 text-sm text-espresso">
        <IconeBorracha tamanho={16} className="shrink-0 text-rosa-escuro" />
        {etapa}
      </p>
      <div className="mt-2">
        <BarraProgresso fracao={fracao} rotulo={etapa} />
      </div>
      <p className="mt-1.5 text-[0.75rem] text-cacau">A versão limpa aparece aqui quando cada página ficar pronta.</p>
    </div>
  );
}

/** Recado de página desatualizada, com um botão só que faz o necessário (limpar e/ou colocar a tradução). */
function AvisoAtualizar({
  ocupado,
  limpezaMudou,
  traducaoColocada,
  erro,
  aoAtualizar,
}: {
  /** Outra página está sendo atualizada agora. */
  ocupado: boolean;
  limpezaMudou: boolean;
  traducaoColocada: boolean;
  erro: string | null;
  aoAtualizar: () => void;
}) {
  const oQueFaz =
    limpezaMudou && traducaoColocada
      ? "Eu limpo a página de novo e escrevo a tradução nos balões outra vez."
      : limpezaMudou
        ? "Eu limpo a página de novo."
        : "Eu escrevo a tradução nos balões outra vez.";
  return (
    <div className="mt-4 rounded-2xl border border-estrela bg-baunilha/80 px-4 py-3">
      <p className="text-sm font-medium text-espresso">
        <span aria-hidden="true" className="text-rosa-escuro">
          ⋆{" "}
        </span>
        {limpezaMudou ? "Esta página mudou depois da limpeza" : "A tradução desta página mudou"}
      </p>
      <p className="mt-0.5 text-[0.8rem] leading-relaxed text-cacau">
        {limpezaMudou
          ? "Os textos ou as escolhas de apagar e manter mudaram."
          : "Uma tradução foi corrigida ou a página foi limpa de novo."}{" "}
        {oQueFaz}
      </p>
      <Botao
        variante="secundario"
        tamanho="sm"
        className="mt-2.5"
        onClick={aoAtualizar}
        disabled={ocupado}
        title={ocupado ? "Espere terminar o que está rodando." : undefined}
      >
        <IconeRecomecar tamanho={16} />
        Atualizar esta página
      </Botao>
      {erro && <AvisoErro>{erro}</AvisoErro>}
    </div>
  );
}

/** Andamento de "colocar a tradução": do capítulo inteiro ou só desta página (com a limpeza antes, se precisar). */
function ColocandoAgora({ insercao, umaPagina = false }: { insercao: Insercao; umaPagina?: boolean }) {
  const tarefa = insercao.tarefa;
  const limpando = insercao.fase === "limpar";
  const etapa = umaPagina
    ? limpando
      ? "Limpando esta página…"
      : "Escrevendo a tradução nesta página…"
    : tarefa?.etapa || "Começando a escrever a tradução…";
  const fracao = tarefa?.total ? tarefa.feito / tarefa.total : null;
  return (
    <div
      className={
        "rounded-2xl border px-4 py-3 " +
        (limpando ? "border-azul-bebe bg-azul-bebe/45" : "border-peonia bg-rosa-bebe/70")
      }
    >
      <p role="status" className="flex items-center gap-1.5 text-sm text-espresso">
        {limpando ? (
          <IconeBorracha tamanho={16} className="shrink-0 text-rosa-escuro" />
        ) : (
          <IconeEscrever tamanho={16} className="shrink-0 text-rosa-escuro" />
        )}
        {etapa}
      </p>
      <div className="mt-2">
        <BarraProgresso fracao={fracao} rotulo={etapa} />
      </div>
      <p className="mt-1.5 text-[0.75rem] text-cacau">
        {umaPagina
          ? "Leva só alguns segundos. A imagem nova aparece sozinha."
          : "A versão traduzida aparece aqui quando cada página ficar pronta."}
      </p>
    </div>
  );
}

// ---------- Painel: cada texto ----------

function ItemBloco({
  bloco,
  capitulo,
  idioma,
  aoAtualizarImagens,
  selecionado,
  pedirDigitacao,
  aoSelecionar,
  aoApagado,
}: {
  bloco: Bloco;
  capitulo: CapituloDetalhe;
  idioma: Idioma | null;
  aoAtualizarImagens: () => void;
  selecionado: boolean;
  pedirDigitacao: boolean;
  aoSelecionar: (sempreRolar: boolean) => void;
  aoApagado: () => void;
}) {
  const capituloId = capitulo.id;
  const corrigir = useCorrigirBloco(capituloId);
  const conferir = useCorrigirBloco(capituloId);
  // "Está certo" acabou de ser clicado: mostra o "Desfazer" por alguns segundos.
  const [conferiuAgora, setConferiuAgora] = useState(false);
  // Palavra do "Ensinar no glossário" (null = fechado).
  const [ensinando, setEnsinando] = useState<string | null>(null);
  const corrigirTraducao = useCorrigirBloco(capituloId);
  const corrigirApagar = useCorrigirBloco(capituloId);
  const apagar = useApagarBloco(capituloId);
  const [rascunho, setRascunho] = useState(bloco.texto_original);
  const [focado, setFocado] = useState(false);
  const [rascunhoTraducao, setRascunhoTraducao] = useState(bloco.traducao ?? "");
  const [focadoTraducao, setFocadoTraducao] = useState(false);
  const [confirmando, setConfirmando] = useState(false);
  const [salvo, setSalvo] = useState(false);
  const campo = useRef<HTMLTextAreaElement>(null);
  const botaoApagar = useRef<HTMLButtonElement>(null);
  const idCampo = useId();
  const idAviso = useId();
  const idTraducao = useId();

  // Se o texto mudar no servidor (e não estiver sendo editado), mostra o novo.
  useEffect(() => {
    if (!focado) setRascunho(bloco.texto_original);
  }, [bloco.texto_original, focado]);

  // A tradução também chega do servidor (ex.: a IA terminou uma parte).
  useEffect(() => {
    if (!focadoTraducao) setRascunhoTraducao(bloco.traducao ?? "");
  }, [bloco.traducao, focadoTraducao]);

  // Área nova que o leitor não conseguiu ler: já deixa o campo pronto para digitar.
  useEffect(() => {
    if (pedirDigitacao) campo.current?.focus();
  }, [pedirDigitacao]);

  useEffect(() => {
    if (!salvo) return;
    const relogio = setTimeout(() => setSalvo(false), 2500);
    return () => clearTimeout(relogio);
  }, [salvo]);

  useEffect(() => {
    if (!conferiuAgora) return;
    const relogio = setTimeout(() => setConferiuAgora(false), 8000);
    return () => clearTimeout(relogio);
  }, [conferiuAgora]);

  function marcarConferido(conferido: boolean) {
    conferir.mutate({ bloco, correcao: { conferido } }, { onSuccess: () => setConferiuAgora(conferido) });
  }

  function salvar() {
    setFocado(false);
    if (rascunho.trim() === bloco.texto_original.trim()) return;
    corrigir.mutate({ bloco, correcao: { texto_original: rascunho } }, { onSuccess: () => setSalvo(true) });
  }

  function salvarTraducao() {
    setFocadoTraducao(false);
    if (rascunhoTraducao.trim() === (bloco.traducao ?? "").trim()) return;
    corrigirTraducao.mutate(
      { bloco, correcao: { traducao: rascunhoTraducao } },
      { onSuccess: () => setSalvo(true) },
    );
  }

  const duvida = !bloco.editado && bloco.confianca < 0.8;
  const vazio = !rascunho.trim();
  const semTraducao = bloco.traducao == null;
  const salvando = corrigir.isPending || corrigirTraducao.isPending || corrigirApagar.isPending;
  const etiqueta = "rounded-full px-2 py-0.5 text-[0.7rem] font-medium text-espresso";
  const alertas = bloco.alertas ?? [];
  const paraConferir = alertas.length > 0;
  // Palavras que ficaram em inglês (para ensinar no glossário), sem repetir.
  const palavrasEmIngles = [...new Set(alertas.filter((a) => a.tipo === "ingles").flatMap((a) => a.palavras))];

  return (
    <li
      id={`item-${bloco.id}`}
      className={
        "scroll-my-4 rounded-2xl border bg-white p-3 transition-[border-color,box-shadow] duration-150 " +
        (selecionado
          ? "border-rosa-escuro shadow-suave ring-3 ring-rosa-bebe"
          : paraConferir
            ? "border-peonia-forte hover:border-rosa-escuro/60"
            : "border-borda hover:border-peonia")
      }
    >
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => aoSelecionar(true)}
          aria-label={`Mostrar o texto ${bloco.ordem} na página`}
          title="Mostrar na página"
          className={
            "flex h-7 min-w-7 items-center justify-center rounded-full border-2 border-white px-1.5 text-xs font-bold text-white " +
            "shadow-suave transition-colors hover:bg-rosa-escuro-forte " +
            (selecionado ? "bg-rosa-escuro-forte" : "bg-rosa-escuro")
          }
        >
          {bloco.ordem}
        </button>
        {paraConferir && (
          // Adesivo "Conferir": o mesmo "!" amarelo que aparece na caixa da página.
          <span
            className="inline-flex items-center gap-1 rounded-full border-2 border-white bg-estrela py-0.5 pr-2.5 pl-2 text-[0.75rem] font-bold text-espresso shadow-suave"
            title="Vale conferir a tradução deste texto. Os motivos estão logo abaixo da tradução."
          >
            <span aria-hidden="true">!</span>
            Conferir
          </span>
        )}
        {duvida && (
          <span
            className={`${etiqueta} border border-estrela bg-baunilha`}
            title="O leitor ficou em dúvida neste texto. Confira se o original está certo."
          >
            confira o original
          </span>
        )}
        {bloco.editado && <span className={`${etiqueta} bg-menta`}>✓ original corrigido</span>}
        {bloco.conferido && !paraConferir && (
          <span className={`${etiqueta} bg-menta`} title="Você disse que esta tradução está certa.">
            ✓ conferida
          </span>
        )}
        <span className="flex-1" />
        <span aria-live="polite" className="text-xs text-rosa-escuro">
          {salvando ? <span className="text-cacau">Salvando…</span> : salvo ? "salvo ♡" : ""}
        </span>
        <BotaoIcone
          ref={botaoApagar}
          aria-label={`Apagar o texto ${bloco.ordem}`}
          title="Apagar texto"
          className="size-8"
          onClick={() => setConfirmando(true)}
          disabled={confirmando}
        >
          <IconeLixeira tamanho={16} />
        </BotaoIcone>
      </div>

      <label htmlFor={idCampo} className="mt-1.5 block text-[0.75rem] font-medium text-cacau">
        Original<span className="sr-only"> do texto {bloco.ordem}</span>
      </label>
      <textarea
        ref={campo}
        id={idCampo}
        lang={idioma ?? undefined}
        value={rascunho}
        rows={2}
        spellCheck={false}
        placeholder="Digite o texto deste balão"
        aria-describedby={pedirDigitacao && vazio ? idAviso : undefined}
        onChange={(e) => setRascunho(e.target.value)}
        onFocus={() => {
          setFocado(true);
          aoSelecionar(false);
        }}
        onBlur={salvar}
        className={`${classesEntrada} mt-1 min-h-[3.25rem] resize-y [field-sizing:content] px-3 py-2 text-[0.95rem] leading-relaxed`}
      />

      {pedirDigitacao && vazio && (
        <p id={idAviso} className="mt-1.5 text-[0.8rem] text-rosa-escuro">
          <span aria-hidden="true">⋆ </span>Não consegui ler; digite o texto.
        </p>
      )}
      {corrigir.isError && (
        <p role="alert" className="mt-1.5 text-[0.8rem] text-rosa-escuro">
          Não salvou: {mensagemDeErro(corrigir.error)}
        </p>
      )}

      {/* Tradução: lado a lado com o original, para comparar. Marca d'água / crédito não é traduzida. */}
      {bloco.marca_dagua ? (
        <div className="mt-2.5">
          <p className="text-[0.75rem] font-medium text-cacau">
            Tradução<span className="sr-only"> do texto {bloco.ordem}</span>
          </p>
          <p className="mt-1 rounded-xl border border-dashed border-borda bg-creme/70 px-3 py-2 text-[0.8rem] leading-relaxed text-cacau">
            Não precisa de tradução —{" "}
            {bloco.sera_apagado ? "é apagado da imagem." : "fica na imagem como está."}
          </p>
        </div>
      ) : (
        <>
          <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
            <label htmlFor={idTraducao} className="text-[0.75rem] font-medium text-cacau">
              Tradução<span className="sr-only"> do texto {bloco.ordem}</span>
            </label>
            {bloco.traducao_editada ? (
              <span className={`${etiqueta} bg-lavanda`} title="Você corrigiu esta tradução. A tradução automática não vai mudar ela.">
                ✎ corrigida à mão
              </span>
            ) : (
              semTraducao && <span className="text-[0.75rem] text-cacau/80 italic">ainda não traduzido</span>
            )}
          </div>
          <textarea
            id={idTraducao}
            lang="pt-BR"
            value={rascunhoTraducao}
            rows={2}
            placeholder={semTraducao ? "Use “Traduzir” lá em cima, ou escreva aqui" : "Sem tradução"}
            onChange={(e) => setRascunhoTraducao(e.target.value)}
            onFocus={() => {
              setFocadoTraducao(true);
              aoSelecionar(false);
            }}
            onBlur={salvarTraducao}
            className={
              `${classesEntrada} mt-1 min-h-[3.25rem] resize-y [field-sizing:content] px-3 py-2 text-[0.95rem] leading-relaxed ` +
              (semTraducao && !rascunhoTraducao ? "border-dashed" : "")
            }
          />
          {corrigirTraducao.isError && (
            <p role="alert" className="mt-1.5 text-[0.8rem] text-rosa-escuro">
              A tradução não salvou: {mensagemDeErro(corrigirTraducao.error)}
            </p>
          )}
        </>
      )}

      {paraConferir && (
        <AvisoConferir
          alertas={alertas}
          ocupado={conferir.isPending}
          erro={conferir.isError ? mensagemDeErro(conferir.error) : null}
          aoEstaCerto={() => marcarConferido(true)}
          aoEnsinar={palavrasEmIngles.length > 0 && ensinando === null ? () => setEnsinando(palavrasEmIngles[0]) : null}
        />
      )}
      {!paraConferir && conferiuAgora && (
        <p role="status" className="mt-2 flex animate-aparecer flex-wrap items-center gap-x-2 text-[0.8rem] text-cacau">
          <span>
            <span aria-hidden="true" className="text-rosa-escuro">
              ✓{" "}
            </span>
            Marquei como certa ♡
          </span>
          <button
            type="button"
            onClick={() => marcarConferido(false)}
            disabled={conferir.isPending}
            className="rounded-full px-1.5 font-medium text-rosa-escuro underline underline-offset-2 hover:text-rosa-escuro-forte disabled:opacity-55"
          >
            Desfazer
          </button>
        </p>
      )}
      {ensinando !== null && (
        <EnsinarGlossario
          capitulo={capitulo}
          bloco={bloco}
          palavras={palavrasEmIngles.length > 0 ? palavrasEmIngles : [ensinando]}
          palavraInicial={ensinando}
          aoFechar={() => setEnsinando(null)}
          aoAtualizarImagens={aoAtualizarImagens}
        />
      )}

      <EscolhaApagarBloco
        bloco={bloco}
        ocupado={corrigirApagar.isPending}
        aoEscolher={(apagar) =>
          corrigirApagar.mutate({ bloco, correcao: { apagar } }, { onSuccess: () => setSalvo(true) })
        }
      />
      {corrigirApagar.isError && (
        <p role="alert" className="mt-1.5 text-[0.8rem] text-rosa-escuro">
          Não salvou: {mensagemDeErro(corrigirApagar.error)}
        </p>
      )}

      {confirmando && (
        <ConfirmarApagar
          ocupado={apagar.isPending}
          erro={apagar.isError ? mensagemDeErro(apagar.error) : null}
          aoCancelar={() => {
            setConfirmando(false);
            apagar.reset();
            botaoApagar.current?.focus();
          }}
          aoConfirmar={() => apagar.mutate(bloco, { onSuccess: aoApagado })}
        />
      )}
    </li>
  );
}

/** Os motivos para conferir a tradução, com "Está certo" e (se ficou palavra em inglês) "Ensinar no glossário". */
function AvisoConferir({
  alertas,
  ocupado,
  erro,
  aoEstaCerto,
  aoEnsinar,
}: {
  alertas: Alerta[];
  ocupado: boolean;
  erro: string | null;
  aoEstaCerto: () => void;
  /** null = sem palavra para ensinar (ou o formulário já está aberto). */
  aoEnsinar: (() => void) | null;
}) {
  const idTitulo = useId();
  return (
    <div
      role="group"
      aria-labelledby={idTitulo}
      className="mt-2.5 animate-aparecer rounded-xl border border-peonia-forte/70 bg-rosa-bebe/60 px-3 py-2.5"
    >
      <p id={idTitulo} className="text-[0.8rem] font-semibold text-rosa-escuro-forte">
        <span aria-hidden="true">✦ </span>
        Vale conferir esta tradução
      </p>
      <ul className="mt-1 grid gap-1 text-[0.8rem] leading-relaxed text-espresso">
        {alertas.map((alerta, i) => (
          <li key={i} className="flex gap-1.5">
            <span aria-hidden="true" className="text-rosa-escuro">
              •
            </span>
            <span>{alerta.mensagem}</span>
          </li>
        ))}
      </ul>
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <Botao variante="secundario" tamanho="sm" onClick={aoEstaCerto} disabled={ocupado}>
          <IconeVisto tamanho={16} />
          {ocupado ? "Salvando…" : "Está certo"}
        </Botao>
        {aoEnsinar && (
          <Botao variante="fantasma" tamanho="sm" onClick={aoEnsinar}>
            <IconeGlossario tamanho={16} />
            Ensinar no glossário
          </Botao>
        )}
      </div>
      <p className="mt-1.5 text-[0.75rem] text-cacau">Se estiver errada, é só corrigir no campo da tradução.</p>
      {erro && (
        <p role="alert" className="mt-1.5 text-[0.8rem] text-rosa-escuro">
          Não salvou: {erro}
        </p>
      )}
    </div>
  );
}

/**
 * "Ensinar no glossário": a palavra que ficou em inglês e a tradução dela. Ao salvar, guarda no glossário
 * da obra e traduz de novo só os balões do capítulo que têm essa palavra.
 */
function EnsinarGlossario({
  capitulo,
  bloco,
  palavras,
  palavraInicial,
  aoFechar,
  aoAtualizarImagens,
}: {
  capitulo: CapituloDetalhe;
  bloco: Bloco;
  palavras: string[];
  palavraInicial: string;
  aoFechar: () => void;
  aoAtualizarImagens: () => void;
}) {
  const obraId = capitulo.obra_id;
  const cliente = useQueryClient();
  const glossario = useGlossario(obraId);
  const criarTermo = useCriarTermo(obraId);
  const corrigirTermo = useCorrigirTermo(obraId);
  const traducaoDoCapitulo = useTraducao(capitulo.id);
  const [original, setOriginal] = useState(() => palavraParaGlossario(palavraInicial));
  const [traducao, setTraducao] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  // Depois de salvar no glossário: o que foi ensinado e quais textos vão ser traduzidos de novo.
  const [ensinado, setEnsinado] = useState<{ original: string; traducao: string; blocos: number[] } | null>(null);
  const [pediuTraducao, setPediuTraducao] = useState(false);
  const [erroTraducao, setErroTraducao] = useState<string | null>(null);
  const idPalavra = useId();
  const idTraducao = useId();
  const idFrase = useId();

  const palavra = original.trim();
  const novaTraducao = traducao.trim();
  // Os balões deste capítulo com a palavra no original (e sempre este), menos os corrigidos à mão
  // e as marcas d'água / créditos (que não são traduzidos).
  const alvos = capitulo.paginas.flatMap((p) =>
    p.blocos.filter(
      (b) =>
        !b.traducao_editada &&
        !b.marca_dagua &&
        b.texto_original.trim() !== "" &&
        (b.id === bloco.id || (palavra !== "" && contemPalavra(b.texto_original, palavra))),
    ),
  );
  const existente = glossario.data?.find((t) => t.original.trim().toLowerCase() === palavra.toLowerCase());
  const outraTraducaoRodando = traducaoEmAndamento(traducaoDoCapitulo) && !pediuTraducao;
  const salvando = criarTermo.isPending || corrigirTermo.isPending;

  // Andamento da tradução que este formulário pediu.
  const execucao = pediuTraducao ? traducaoDoCapitulo : null;
  const traduzindo = traducaoEmAndamento(execucao) || (pediuTraducao && execucao == null);
  const terminou = execucao != null && traducaoTerminou(execucao);
  const erroExecucao = terminou ? erroDaTraducao(execucao) : null;
  const pronto = terminou && !erroExecucao;
  // Páginas desses balões em que a imagem com a tradução ficou para trás.
  const paginasDesatualizadas = ensinado
    ? capitulo.paginas.filter((p) => p.insercao === "desatualizada" && p.blocos.some((b) => ensinado.blocos.includes(b.id)))
        .length
    : 0;

  function traduzirDeNovo(blocos: number[]) {
    setErroTraducao(null);
    setPediuTraducao(true);
    esquecerTraducao(capitulo.id); // tira da memória uma tradução antiga que já terminou
    iniciarTraducao(cliente, { capituloId: capitulo.id, obraId, blocos }).catch((e) => {
      setPediuTraducao(false);
      setErroTraducao(
        capituloOcupado(e)
          ? "Já estou mexendo neste capítulo agora. Espere terminar e clique em “Tentar de novo”."
          : mensagemDeErro(e),
      );
    });
  }

  async function ensinar(evento: FormEvent) {
    evento.preventDefault();
    if (!palavra || !novaTraducao) {
      setErro("Escreva a palavra e a tradução dela.");
      return;
    }
    setErro(null);
    try {
      if (existente) {
        if (existente.traducao.trim() !== novaTraducao) {
          await corrigirTermo.mutateAsync({ termo: existente, correcao: { traducao: novaTraducao } });
        }
      } else {
        await criarTermo.mutateAsync({ original: palavra, traducao: novaTraducao });
      }
    } catch (e) {
      setErro(mensagemDeErro(e));
      return;
    }
    const blocos = alvos.map((b) => b.id);
    setEnsinado({ original: palavra, traducao: novaTraducao, blocos });
    traduzirDeNovo(blocos);
  }

  const caixa = "mt-2.5 animate-aparecer rounded-xl border border-borda bg-creme px-3 py-3";
  const titulo = (
    <p className="flex items-center gap-1.5 text-sm font-medium text-espresso">
      <IconeGlossario tamanho={16} className="shrink-0 text-rosa-escuro" />
      Ensinar no glossário
    </p>
  );

  // Depois de salvar: andamento, resultado ou erro da tradução.
  if (ensinado) {
    const resumo = `“${ensinado.original}” → “${ensinado.traducao}”`;
    const quantos = plural(ensinado.blocos.length, "balão", "balões");
    return (
      <div className={caixa}>
        {titulo}
        {traduzindo ? (
          <div className="mt-2">
            <p role="status" className="text-[0.8rem] text-espresso">
              Guardei {resumo} no glossário. Traduzindo de novo {quantos}…
            </p>
            <div className="mt-2">
              <BarraProgresso
                fracao={execucao?.tarefa?.total ? execucao.tarefa.feito / execucao.tarefa.total : null}
                rotulo={`Traduzindo de novo ${quantos}`}
              />
            </div>
          </div>
        ) : pronto ? (
          <div className="mt-2">
            <p role="status" className="text-[0.8rem] leading-relaxed text-espresso">
              <span aria-hidden="true" className="text-rosa-escuro">
                ✦{" "}
              </span>
              Pronto! Ensinei {resumo} e traduzi de novo {quantos} ♡
            </p>
            {paginasDesatualizadas > 0 && (
              <div className="mt-2 rounded-xl border border-estrela bg-baunilha/80 px-3 py-2">
                <p className="text-[0.8rem] leading-relaxed text-espresso">
                  <span aria-hidden="true" className="text-rosa-escuro">
                    ⋆{" "}
                  </span>
                  A imagem com a tradução{" "}
                  {paginasDesatualizadas === 1 ? "de 1 página ficou" : `de ${paginasDesatualizadas} páginas ficou`}{" "}
                  com o texto antigo. Atualize para escrever a tradução nova nos balões.
                </p>
                <Botao variante="secundario" tamanho="sm" className="mt-2" onClick={aoAtualizarImagens}>
                  <IconeEscrever tamanho={16} />
                  Atualizar as imagens
                </Botao>
              </div>
            )}
            <Botao variante="fantasma" tamanho="sm" className="mt-2" onClick={aoFechar}>
              Fechar
            </Botao>
          </div>
        ) : (
          <div className="mt-2">
            <p className="text-[0.8rem] leading-relaxed text-espresso">
              Guardei {resumo} no glossário, mas não consegui traduzir os balões de novo.
            </p>
            <AvisoErro>{erroTraducao ?? (execucao ? erroDaTraducao(execucao) : null) ?? "Tente de novo."}</AvisoErro>
            <div className="mt-2 flex flex-wrap gap-1.5">
              <Botao variante="secundario" tamanho="sm" onClick={() => traduzirDeNovo(ensinado.blocos)}>
                <IconeRecomecar tamanho={16} />
                Tentar de novo
              </Botao>
              <Botao variante="fantasma" tamanho="sm" onClick={aoFechar}>
                Fechar
              </Botao>
            </div>
          </div>
        )}
      </div>
    );
  }

  return (
    <form
      onSubmit={ensinar}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.stopPropagation();
          aoFechar();
        }
      }}
      className={caixa}
      aria-describedby={idFrase}
    >
      {titulo}

      {palavras.length > 1 && (
        <div role="group" aria-label="Qual palavra ensinar" className="mt-2 flex flex-wrap items-center gap-1.5">
          <span className="text-[0.75rem] text-cacau">Palavras em inglês:</span>
          {palavras.map((p) => {
            const escolhida = palavraParaGlossario(p).toLowerCase() === palavra.toLowerCase();
            return (
              <button
                key={p}
                type="button"
                aria-pressed={escolhida}
                onClick={() => setOriginal(palavraParaGlossario(p))}
                className={
                  "rounded-full border px-2.5 py-0.5 text-[0.75rem] transition-colors " +
                  (escolhida
                    ? "border-rosa-escuro bg-rosa-bebe font-medium text-espresso"
                    : "border-borda bg-white text-cacau hover:border-peonia hover:text-espresso")
                }
              >
                {p}
              </button>
            );
          })}
        </div>
      )}

      <div className="mt-2 grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-end gap-2">
        <div>
          <label htmlFor={idPalavra} className="block text-[0.75rem] font-medium text-cacau">
            Palavra
          </label>
          <input
            id={idPalavra}
            value={original}
            onChange={(e) => setOriginal(e.target.value)}
            spellCheck={false}
            className={`${classesEntrada} mt-1 h-9 px-3 py-1 text-sm`}
          />
        </div>
        <span aria-hidden="true" className="pb-2 text-rosa-escuro">
          →
        </span>
        <div>
          <label htmlFor={idTraducao} className="block text-[0.75rem] font-medium text-cacau">
            Tradução
          </label>
          <input
            id={idTraducao}
            lang="pt-BR"
            value={traducao}
            onChange={(e) => setTraducao(e.target.value)}
            placeholder="ex.: Ceifador"
            autoFocus
            className={`${classesEntrada} mt-1 h-9 px-3 py-1 text-sm`}
          />
        </div>
      </div>

      <p id={idFrase} className="mt-2 text-[0.8rem] leading-relaxed text-cacau">
        {existente && existente.traducao.trim() !== novaTraducao && (
          <>
            “{existente.original}” já está no glossário como “{existente.traducao}”; vou trocar pela tradução nova.{" "}
          </>
        )}
        Vou trocar “{palavra || "…"}” por “{novaTraducao || "…"}” em todos os balões deste capítulo e traduzir esses
        balões de novo ({plural(alvos.length, "balão", "balões")}).
      </p>

      {outraTraducaoRodando && (
        <p className="mt-1.5 text-[0.8rem] text-rosa-escuro">Espere a tradução que está rodando terminar.</p>
      )}
      {erro && <AvisoErro>{erro}</AvisoErro>}

      <div className="mt-2.5 flex flex-wrap gap-1.5">
        <Botao
          type="submit"
          variante="primario"
          tamanho="sm"
          disabled={salvando || outraTraducaoRodando || !palavra || !novaTraducao}
        >
          <IconeTraduzir tamanho={16} />
          {salvando ? "Guardando…" : "Ensinar e traduzir de novo"}
        </Botao>
        <Botao variante="fantasma" tamanho="sm" onClick={aoFechar}>
          Cancelar
        </Botao>
      </div>
    </form>
  );
}

/**
 * Na limpeza: apagar este texto do desenho, manter, ou deixar o app decidir (automático).
 * Rádios do navegador com cara de etiquetas (setas do teclado funcionam).
 */
function EscolhaApagarBloco({
  bloco,
  ocupado,
  aoEscolher,
}: {
  bloco: Bloco;
  ocupado: boolean;
  aoEscolher: (escolha: EscolhaApagar) => void;
}) {
  const nome = useId();
  const atual: EscolhaApagar = bloco.apagar == null ? "auto" : bloco.apagar ? "sim" : "nao";
  const opcoes: { valor: EscolhaApagar; texto: string }[] = [
    // No automático, o texto entre parênteses diz o que vai acontecer.
    { valor: "auto", texto: atual === "auto" ? `Automático (${bloco.sera_apagado ? "apaga" : "mantém"})` : "Automático" },
    { valor: "sim", texto: "Apagar do desenho" },
    { valor: "nao", texto: "Manter no desenho" },
  ];

  return (
    <fieldset disabled={ocupado} className="mt-3 border-t border-borda/80 pt-2.5">
      <legend className="sr-only">Na limpeza da página</legend>
      <div className="flex flex-wrap items-center gap-1.5">
        <span aria-hidden="true" className="mr-0.5 inline-flex items-center gap-1 text-[0.75rem] font-medium text-cacau">
          <IconeBorracha tamanho={14} className="text-rosa-escuro" />
          Na limpeza:
        </span>
        {opcoes.map((opcao) => {
          const escolhido = atual === opcao.valor;
          return (
            <label
              key={opcao.valor}
              className={
                "cursor-pointer rounded-full border px-2.5 py-1 text-[0.75rem] transition-colors " +
                "has-[:focus-visible]:outline-[2.5px] has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-rosa-escuro " +
                "has-[:disabled]:cursor-wait " +
                (escolhido
                  ? "border-rosa-escuro bg-rosa-bebe font-medium text-espresso"
                  : "border-borda bg-white text-cacau hover:border-peonia hover:text-espresso")
              }
            >
              <input
                type="radio"
                name={nome}
                value={opcao.valor}
                checked={escolhido}
                onChange={() => aoEscolher(opcao.valor)}
                className="sr-only"
              />
              {opcao.texto}
            </label>
          );
        })}
      </div>
      {atual === "auto" && bloco.marca_dagua ? (
        <p className="mt-2 rounded-xl bg-lavanda/60 px-3 py-2 text-[0.75rem] leading-relaxed text-espresso">
          <span aria-hidden="true">✦ </span>
          <strong className="font-medium">Parece marca d’água, endereço de site ou crédito do grupo</strong>, então
          eu apago da imagem e não traduzo, para a página ficar limpa. Se quiser que continue na imagem, escolha
          “Manter no desenho”.
        </p>
      ) : (
        atual === "auto" &&
        bloco.parece_desenho && (
        <p className="mt-2 rounded-xl bg-lavanda/60 px-3 py-2 text-[0.75rem] leading-relaxed text-espresso">
          <span aria-hidden="true">✦ </span>
          <strong className="font-medium">Parece parte do desenho</strong>, então não vou apagar. Se for um texto de
          verdade, escolha “Apagar do desenho”.
        </p>
        )
      )}
    </fieldset>
  );
}

function ConfirmarApagar({
  ocupado,
  erro,
  aoCancelar,
  aoConfirmar,
}: {
  ocupado: boolean;
  erro: string | null;
  aoCancelar: () => void;
  aoConfirmar: () => void;
}): ReactNode {
  return (
    <div
      role="group"
      aria-label="Confirmar apagar"
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.stopPropagation();
          aoCancelar();
        }
      }}
      className="mt-2 animate-aparecer rounded-2xl border border-rosa-escuro/25 bg-pessego/60 px-3 py-2.5"
    >
      <div className="flex flex-wrap items-center gap-2">
        <p className="flex-1 text-sm text-espresso">Apagar este texto?</p>
        <Botao variante="secundario" tamanho="sm" onClick={aoCancelar} disabled={ocupado} autoFocus>
          Cancelar
        </Botao>
        <Botao variante="perigo" tamanho="sm" onClick={aoConfirmar} disabled={ocupado}>
          {ocupado ? "Apagando…" : "Apagar"}
        </Botao>
      </div>
      {erro && <p className="mt-1.5 text-[0.8rem] text-rosa-escuro">{erro}</p>}
    </div>
  );
}

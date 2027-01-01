// Diálogo "Exportar": baixa capítulos em CBZ (apps de leitura de mangá) ou PDF (abre em qualquer lugar).
// Na obra: escolhe o formato e quais capítulos (já vêm marcados os novos, que ela ainda não baixou; sem eles, os
// prontos). Um capítulo só (menu "⋯" ou fim do leitor): só o formato. O download é feito pelo próprio navegador, com a
// barra de downloads dele (os arquivos podem ser enormes); aqui só mostramos "Preparando o arquivo…" enquanto ele não
// começa. O servidor anota o que ela baixou, e a lista de leitura muda sozinha.
import { useEffect, useId, useRef, useState } from "react";
import { urlExportarCapitulo, urlExportarObra } from "../api/cliente";
import { useBaixar } from "../api/consultas";
import type { CapituloResumo, FormatoExportacao } from "../api/tipos";
import { formatarNumero, plural } from "../utils/formatar";
import { useGuardado } from "../utils/useGuardado";
import { BarraProgresso } from "./BarraProgresso";
import { Botao } from "./Botao";
import { Dialogo, RodapeDialogo } from "./Dialogo";
import { Carregando } from "./Estados";
import { IconeBaixar } from "./Icones";
import { Mascote } from "./Mascote";

/** Todas as páginas da história têm a tradução colocada. */
const estaPronto = (c: CapituloResumo) => c.total_paginas > 0 && c.paginas_prontas >= c.total_paginas;
/** Páginas que vão sem a tradução (limpas ou no original). */
const semTraducao = (c: CapituloResumo) => Math.max(0, c.total_paginas - c.paginas_prontas);

const FORMATOS: { valor: FormatoExportacao; titulo: string; explicacao: string; recomendado?: boolean }[] = [
  {
    valor: "cbz",
    titulo: "CBZ",
    explicacao: "Para apps de leitura de mangá, como o Panels, no iPad. Fica pronto mais rápido.",
    recomendado: true,
  },
  {
    valor: "pdf",
    titulo: "PDF",
    explicacao: "Abre em qualquer lugar, até no app Livros do iPad. Demora uns segundos a mais.",
  },
];

/** Uns segundos até o download aparecer no navegador (o PDF leva uns 6 por capítulo para ficar pronto). */
const ESPERA_MS: Record<FormatoExportacao, number> = { cbz: 3000, pdf: 7000 };

interface PropsExportar {
  aberto: boolean;
  aoFechar: () => void;
  obraId: number;
  /** Os capítulos da obra (para escolher quais). null = ainda buscando. */
  capitulos?: CapituloResumo[] | null;
  /** Os ids dos prontos que ela ainda não baixou. */
  novos?: number[];
  /** Só este capítulo: o diálogo pergunta só o formato. */
  umCapitulo?: CapituloResumo | null;
  titulo?: string;
  descricao?: string;
}

export function ExportarCapitulos({
  aberto,
  aoFechar,
  obraId,
  capitulos = [],
  novos = [],
  umCapitulo,
  titulo = "Exportar capítulos",
  descricao = "Cada página vai na versão mais pronta: com a tradução, quando já tiver.",
}: PropsExportar) {
  return (
    <Dialogo
      aberto={aberto}
      aoFechar={aoFechar}
      titulo={umCapitulo ? `Baixar o capítulo ${formatarNumero(umCapitulo.numero)}` : titulo}
      descricao={descricao}
      largura="largo"
    >
      {capitulos ? (
        <Conteudo
          obraId={obraId}
          capitulos={capitulos}
          novos={novos}
          umCapitulo={umCapitulo ?? null}
          aoFechar={aoFechar}
        />
      ) : (
        <Carregando texto="Separando os capítulos…" />
      )}
    </Dialogo>
  );
}

/** O que foi pedido (para a tela "Preparando o arquivo…" e o "Baixar de novo"). */
interface Pedido {
  url: string;
  formato: FormatoExportacao;
  quantidade: number;
}

function Conteudo({
  obraId,
  capitulos,
  novos,
  umCapitulo,
  aoFechar,
}: {
  obraId: number;
  capitulos: CapituloResumo[];
  novos: number[];
  umCapitulo: CapituloResumo | null;
  aoFechar: () => void;
}) {
  const baixarPeloNavegador = useBaixar();
  const [formato, setFormato] = useGuardado<FormatoExportacao>("tradutor.formatoExportacao", ["cbz", "pdf"]);
  const comPaginas = umCapitulo ? [umCapitulo] : capitulos.filter((c) => c.total_paginas > 0);
  const prontos = comPaginas.filter(estaPronto).map((c) => c.id);
  // Os novos de quando a janela abriu: depois de baixar, eles deixam de ser novos.
  const [osNovos] = useState(() => new Set(novos));
  const [marcados, setMarcados] = useState<Set<number>>(() => new Set(osNovos.size > 0 ? osNovos : prontos));
  const [pedido, setPedido] = useState<Pedido | null>(null);

  const escolhidos = umCapitulo ? [umCapitulo] : comPaginas.filter((c) => marcados.has(c.id));
  const incompletos = escolhidos.filter((c) => !estaPronto(c));
  const paginasSemTraducao = incompletos.reduce((soma, c) => soma + semTraducao(c), 0);
  const totalPaginas = escolhidos.reduce((soma, c) => soma + c.total_paginas, 0);

  function baixar() {
    if (escolhidos.length === 0) return;
    const url =
      escolhidos.length === 1
        ? urlExportarCapitulo(escolhidos[0].id, formato)
        : escolhidos.length === capitulos.length
          ? urlExportarObra(obraId, formato) // a obra inteira
          : urlExportarObra(
              obraId,
              formato,
              escolhidos.map((c) => c.id),
            );
    baixarPeloNavegador(url);
    setPedido({ url, formato, quantidade: escolhidos.length });
  }

  if (pedido) return <Preparando pedido={pedido} aoBaixarDeNovo={baixarPeloNavegador} aoFechar={aoFechar} />;

  if (comPaginas.length === 0) {
    return (
      <>
        <div className="flex flex-col items-center pt-2 text-center">
          <Mascote humor="dormindo" tamanho={80} />
          <p className="mt-3 font-medium text-espresso">Ainda não há páginas para exportar</p>
          <p className="mt-1.5 max-w-sm text-[0.95rem] leading-relaxed text-cacau">
            Importe um capítulo primeiro. Depois é só voltar aqui ♡
          </p>
        </div>
        <RodapeDialogo>
          <Botao variante="primario" onClick={aoFechar}>
            Fechar
          </Botao>
        </RodapeDialogo>
      </>
    );
  }

  return (
    <>
      <EscolhaFormato valor={formato} aoEscolher={setFormato} />

      {umCapitulo ? (
        <ResumoCapitulo capitulo={umCapitulo} />
      ) : (
        <EscolhaCapitulos
          capitulos={comPaginas}
          marcados={marcados}
          aoMarcar={setMarcados}
          novos={osNovos}
          prontos={prontos}
        />
      )}

      {incompletos.length > 0 && (
        <p className="mt-4 rounded-2xl bg-baunilha px-4 py-2.5 text-[0.85rem] leading-relaxed text-espresso" role="note">
          <span aria-hidden="true">⋆ </span>
          {incompletos.length === 1
            ? `O capítulo ${formatarNumero(incompletos[0].numero)} ainda não está todo traduzido: vai com ${plural(paginasSemTraducao, "página", "páginas")} sem tradução.`
            : `${incompletos.length} dos capítulos escolhidos ainda não estão todos traduzidos: vão com ${plural(paginasSemTraducao, "página", "páginas")} sem tradução.`}{" "}
          <span className="text-cacau">Elas aparecem limpas ou como no original.</span>
        </p>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
        <p className="min-w-0 text-[0.8rem] leading-snug text-cacau" aria-live="polite">
          {escolhidos.length === 0
            ? "Marque pelo menos um capítulo."
            : escolhidos.length === 1
              ? `Vem 1 arquivo ${formato.toUpperCase()} com ${plural(totalPaginas, "página", "páginas")}.`
              : `Vem 1 arquivo .zip com ${escolhidos.length} arquivos ${formato.toUpperCase()}, um por capítulo (${totalPaginas} páginas).`}
        </p>
        <div className="ml-auto flex flex-wrap-reverse justify-end gap-2.5">
          <Botao variante="secundario" onClick={aoFechar}>
            Cancelar
          </Botao>
          {/* Com os novos já marcados, o foco começa aqui: é só confirmar. */}
          <Botao
            variante="primario"
            onClick={baixar}
            disabled={escolhidos.length === 0}
            data-autofocus={osNovos.size > 0 || undefined}
          >
            <IconeBaixar tamanho={18} />
            Baixar
          </Botao>
        </div>
      </div>
    </>
  );
}

/** CBZ (recomendado) ou PDF, em dois cartõezinhos de rádio (setas do teclado funcionam sozinhas). */
function EscolhaFormato({
  valor,
  aoEscolher,
}: {
  valor: FormatoExportacao;
  aoEscolher: (formato: FormatoExportacao) => void;
}) {
  const nome = useId();
  return (
    <fieldset className="min-w-0">
      <legend className="mb-2 text-sm font-medium text-espresso">Formato</legend>
      <div className="grid gap-2.5 sm:grid-cols-2">
        {FORMATOS.map((opcao) => {
          const escolhido = valor === opcao.valor;
          return (
            <label
              key={opcao.valor}
              className={
                "relative flex cursor-pointer gap-3 rounded-2xl border bg-white px-3.5 py-3 transition-[border-color,background-color,box-shadow] " +
                "has-[:focus-visible]:outline-[2.5px] has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-rosa-escuro " +
                (escolhido
                  ? "border-rosa-escuro bg-rosa-bebe/50 shadow-suave"
                  : "border-borda hover:border-peonia hover:bg-rosa-bebe/25")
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
              {/* Bolinha do rádio, desenhada */}
              <span
                aria-hidden="true"
                className={
                  "mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border-2 bg-white " +
                  (escolhido ? "border-rosa-escuro" : "border-peonia-forte")
                }
              >
                {escolhido && <span className="size-2.5 rounded-full bg-rosa-escuro" />}
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="font-medium text-espresso">{opcao.titulo}</span>
                  {opcao.recomendado && (
                    <span className="rounded-full border-2 border-white bg-peonia px-2 py-px text-[0.68rem] font-medium text-espresso shadow-suave">
                      recomendado
                    </span>
                  )}
                </span>
                <span className="mt-0.5 block text-[0.8rem] leading-snug text-cacau">{opcao.explicacao}</span>
              </span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

/** Etiqueta pequena com o quanto o capítulo está traduzido. */
function SeloTraducao({ capitulo }: { capitulo: CapituloResumo }) {
  const etiqueta = "inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium text-espresso";
  if (estaPronto(capitulo)) {
    return (
      <span className={`${etiqueta} bg-menta`}>
        <span aria-hidden="true">✓</span> pronto
      </span>
    );
  }
  if (capitulo.paginas_prontas === 0) {
    return (
      <span className={`${etiqueta} border border-borda bg-creme text-cacau`}>
        <span aria-hidden="true">○</span> sem tradução
      </span>
    );
  }
  return (
    <span className={`${etiqueta} bg-baunilha`}>
      <span aria-hidden="true">◐</span> {semTraducao(capitulo)} sem tradução
    </span>
  );
}

/** Um capítulo só: mostra qual é, quantas páginas tem e o quanto está traduzido. */
function ResumoCapitulo({ capitulo }: { capitulo: CapituloResumo }) {
  return (
    <div className="mt-5 flex items-center gap-3 rounded-2xl border border-borda bg-white px-4 py-3">
      <IconeBaixar tamanho={18} className="shrink-0 text-rosa-escuro" />
      <p className="min-w-0 flex-1 truncate text-sm text-espresso">
        <span className="font-medium">Capítulo {formatarNumero(capitulo.numero)}</span>
        {capitulo.titulo && <span className="text-cacau"> · {capitulo.titulo}</span>}
        <span className="ml-2 text-cacau">{plural(capitulo.total_paginas, "página", "páginas")}</span>
      </p>
      <SeloTraducao capitulo={capitulo} />
    </div>
  );
}

/** Lista de capítulos com caixinhas, e os atalhos "Só os novos", "Todos", "Só os prontos" e "Nenhum". */
function EscolhaCapitulos({
  capitulos,
  marcados,
  aoMarcar,
  novos,
  prontos,
}: {
  capitulos: CapituloResumo[];
  marcados: Set<number>;
  aoMarcar: (marcados: Set<number>) => void;
  /** Os que ela ainda não baixou. */
  novos: Set<number>;
  prontos: number[];
}) {
  const idTitulo = useId();
  // Numa obra comprida, os marcados podem estar lá embaixo: a lista já abre neles.
  const lista = useRef<HTMLUListElement>(null);
  useEffect(() => {
    const primeiro = lista.current?.querySelector<HTMLElement>("li:has(:checked)");
    if (lista.current && primeiro) lista.current.scrollTop = primeiro.offsetTop - 4;
  }, []);
  const quantos = capitulos.filter((c) => marcados.has(c.id)).length;
  const alternar = (id: number, marcar: boolean) => {
    const novos = new Set(marcados);
    if (marcar) novos.add(id);
    else novos.delete(id);
    aoMarcar(novos);
  };
  const atalho =
    "rounded-full px-2.5 py-1 text-xs font-medium text-rosa-escuro transition-colors hover:bg-rosa-bebe disabled:cursor-not-allowed disabled:text-cacau/50 disabled:hover:bg-transparent";

  return (
    <div className="mt-5 min-w-0" role="group" aria-labelledby={idTitulo}>
      <div className="mb-2 flex flex-wrap items-end justify-between gap-x-3 gap-y-1">
        <p id={idTitulo} className="text-sm font-medium text-espresso">
          Capítulos{" "}
          <span className="font-normal text-cacau tabular-nums">
            ({quantos} de {capitulos.length})
          </span>
        </p>
        <div className="flex flex-wrap items-center gap-0.5" role="group" aria-label="Marcar capítulos">
          {novos.size > 0 && (
            <button type="button" className={atalho} onClick={() => aoMarcar(new Set(novos))}>
              Só os novos
            </button>
          )}
          <button type="button" className={atalho} onClick={() => aoMarcar(new Set(capitulos.map((c) => c.id)))}>
            Todos
          </button>
          <button
            type="button"
            className={atalho}
            disabled={prontos.length === 0}
            title={prontos.length === 0 ? "Nenhum capítulo está todo traduzido ainda." : undefined}
            onClick={() => aoMarcar(new Set(prontos))}
          >
            Só os prontos
          </button>
          <button type="button" className={atalho} onClick={() => aoMarcar(new Set())}>
            Nenhum
          </button>
        </div>
      </div>

      {prontos.length === 0 && quantos === 0 && (
        <p className="mb-2 text-[0.8rem] leading-relaxed text-cacau">
          Nenhum capítulo está todo traduzido ainda. Marque os que quiser baixar mesmo assim.
        </p>
      )}

      <ul
        ref={lista}
        className="relative max-h-64 divide-y divide-borda overflow-y-auto rounded-2xl border border-borda bg-white"
      >
        {capitulos.map((capitulo) => (
          <li key={capitulo.id}>
            <label className="flex cursor-pointer items-center gap-3 px-3.5 py-2.5 transition-colors hover:bg-rosa-bebe/40">
              <input
                type="checkbox"
                checked={marcados.has(capitulo.id)}
                onChange={(e) => alternar(capitulo.id, e.target.checked)}
                className="size-[1.15rem] shrink-0 cursor-pointer accent-rosa-escuro"
              />
              <span className="min-w-0 flex-1 truncate text-sm text-espresso">
                <span className="font-medium">Capítulo {formatarNumero(capitulo.numero)}</span>
                {capitulo.titulo && <span className="text-cacau"> · {capitulo.titulo}</span>}
                <span className="ml-2 text-xs text-cacau">{plural(capitulo.total_paginas, "página", "páginas")}</span>
                {novos.has(capitulo.id) && <span className="ml-2 text-xs font-medium text-rosa-escuro">novo</span>}
              </span>
              <SeloTraducao capitulo={capitulo} />
            </label>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Depois do clique: o navegador está montando o arquivo; o download aparece na barra dele em uns segundos. */
function Preparando({
  pedido,
  aoBaixarDeNovo,
  aoFechar,
}: {
  pedido: Pedido;
  aoBaixarDeNovo: (url: string) => void;
  aoFechar: () => void;
}) {
  const [comecou, setComecou] = useState(false);
  const [tentativa, setTentativa] = useState(0);
  const pdf = pedido.formato === "pdf";
  // O botão "Baixar" sumiu com a troca de tela: o foco do teclado vai para o "Fechar".
  const fechar = useRef<HTMLButtonElement>(null);
  useEffect(() => fechar.current?.focus(), []);

  useEffect(() => {
    const relogio = setTimeout(() => setComecou(true), ESPERA_MS[pedido.formato]);
    return () => clearTimeout(relogio);
  }, [pedido.formato, tentativa]);

  return (
    <>
      <div className="flex flex-col items-center py-2 text-center">
        <Mascote humor={comecou ? "feliz" : "pensando"} tamanho={84} pulando={!comecou} />
        {comecou ? (
          <>
            <p role="status" className="mt-3 font-titulo text-[1.7rem] leading-tight font-semibold text-espresso italic">
              O download já deve ter começado{" "}
              <span aria-hidden="true" className="font-sans text-xl not-italic">
                ( ˶ᵔ ᵕ ᵔ˶ )
              </span>
            </p>
            <p className="mt-1.5 max-w-sm text-[0.95rem] leading-relaxed text-cacau">
              Ele aparece na barra de downloads do navegador
              {pedido.quantidade > 1 ? " e vai chegando aos poucos" : ""}. Normalmente o arquivo vai para a pasta
              Downloads. Já anotei na sua lista que{" "}
              {pedido.quantidade > 1 ? "esses capítulos estão" : "esse capítulo está"} com você ♡
            </p>
          </>
        ) : (
          <>
            <p role="status" aria-live="polite" className="mt-3 font-medium text-espresso">
              Preparando o arquivo…
            </p>
            <p className="mt-1 max-w-sm text-[0.95rem] leading-relaxed text-cacau">
              O download começa em alguns segundos.
              {pdf && " O PDF demora um pouquinho mais para ficar pronto."}
            </p>
            <div className="mt-4 w-full max-w-sm">
              <BarraProgresso rotulo="Preparando o arquivo" />
            </div>
          </>
        )}
        <p className="mt-4 text-[0.8rem] leading-relaxed text-cacau">
          Pode fechar esta janela: o download continua sozinho.
        </p>
      </div>
      <RodapeDialogo>
        {comecou && (
          <Botao
            variante="fantasma"
            onClick={() => {
              aoBaixarDeNovo(pedido.url);
              setComecou(false);
              setTentativa((t) => t + 1);
              fechar.current?.focus();
            }}
          >
            Não começou? Baixar de novo
          </Botao>
        )}
        <Botao ref={fechar} variante="primario" onClick={aoFechar}>
          Fechar
        </Botao>
      </RodapeDialogo>
    </>
  );
}

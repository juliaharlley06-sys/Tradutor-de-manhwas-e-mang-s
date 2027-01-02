// Diálogo "Processar capítulo": o botão único que lê o texto, traduz, limpa as páginas e coloca a
// tradução nos balões, em sequência. (Exportar é um botão separado.) O que já está em português tem só dois passos: ler e
// tirar os anúncios do grupo de tradução.
// Antes de começar: idioma (se a obra ainda não tem) e os downloads da primeira vez. Durante: a linha dos
// passos com a barra do passo atual. No fim: o resumo de cada passo.
// Se parar no meio, "Tentar de novo" continua de onde parou (o servidor pula o que já está pronto).
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { capituloOcupado, ErroApi, mensagemDeErro } from "../api/cliente";
import { useModeloLimpeza, useObra, useTradutor } from "../api/consultas";
import {
  erroDoProcessamento,
  esquecerProcessamento,
  iniciarProcessamento,
  processamentoEmAndamento,
  processamentoTerminou,
  useProcessamento,
  type Processamento,
} from "../api/processamentos";
import type { CapituloResumo, Download, Idioma, Tarefa } from "../api/tipos";
import { duracaoAmigavel, formatarNumero, horaPrevista, textoFalta } from "../utils/formatar";
import { BarraProgresso } from "./BarraProgresso";
import { Botao, classesBotao } from "./Botao";
import { CapituloOcupado } from "./CapituloOcupado";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { Carregando } from "./Estados";
import { IconeBaixar, IconeLivro, IconeProcessar, IconeRecomecar, IconeRelogio, IconeVisto } from "./Icones";
import { EscolhaIdioma } from "./Idioma";
import { Mascote } from "./Mascote";
import { RecadoConfereSozinho } from "./TraduzirCapitulo";

/** Nomes curtos dos passos, para a linha "Ler → Traduzir → Limpar → Escrever". */
const NOMES_CURTOS = ["Ler", "Traduzir", "Limpar", "Escrever"];
const NOMES_EM_PORTUGUES = ["Ler", "Limpar"];

const nomesDosPassos = (total: number | null | undefined) =>
  total === NOMES_EM_PORTUGUES.length ? NOMES_EM_PORTUGUES : NOMES_CURTOS;

/** Explicação de uma linha do que o "Processar" faz. */
export const EXPLICACAO_PROCESSAR =
  "Lê o texto, traduz, limpa as páginas e escreve a tradução nos balões, tudo em sequência. O que já estiver pronto é pulado.";
export const EXPLICACAO_EM_PORTUGUES = "Tira das páginas os anúncios do grupo de tradução. O resto fica como veio.";

/** O que já está pronto no capítulo. */
export interface EstadoCapitulo {
  texto: boolean;
  traducao: boolean;
  limpeza: boolean;
  /** A tradução está nos balões de todas as páginas (e em dia). */
  baloes: boolean;
}

type Contagens = Pick<
  CapituloResumo,
  "total_paginas" | "paginas_lidas" | "total_blocos" | "blocos_traduzidos" | "paginas_limpas" | "paginas_prontas"
>;

/** Lido, traduzido, limpo e com a tradução nos balões? (sem texto nenhum, não há o que traduzir: conta como pronto). */
export function estadoDoCapitulo(c: Contagens): EstadoCapitulo {
  const texto = c.total_paginas > 0 && c.paginas_lidas >= c.total_paginas;
  return {
    texto,
    traducao: texto && c.blocos_traduzidos >= c.total_blocos,
    limpeza: c.total_paginas > 0 && c.paginas_limpas >= c.total_paginas,
    baloes: c.total_paginas > 0 && c.paginas_prontas >= c.total_paginas,
  };
}

export const capituloPronto = (e: EstadoCapitulo) => e.texto && e.traducao && e.limpeza && e.baloes;

export interface PedidoProcessamento {
  capituloId: number;
  /** null quando ainda não se sabe (ex.: logo depois de importar por link). */
  numero: number | null;
  /** O que já está pronto, para mostrar ✓ antes de começar. */
  feito?: EstadoCapitulo;
  /** Já está em português: falta só tirar os anúncios. */
  emPortugues?: boolean;
  /** Começa assim que abre (ex.: logo depois de importar), sem a tela de preparo. */
  iniciarJa?: boolean;
  /** Idioma escolhido antes (na importação), quando a obra ainda não tinha. */
  idioma?: Idioma | null;
}

interface PropsProcessar {
  /** null = diálogo fechado. */
  pedido: PedidoProcessamento | null;
  obraId: number;
  idiomaObra: Idioma | null;
  aoFechar: () => void;
}

export function ProcessarCapitulo({ pedido, ...resto }: PropsProcessar) {
  // Só monta enquanto está aberto: cada abertura começa do zero.
  return pedido ? <JanelaProcessar key={pedido.capituloId} pedido={pedido} {...resto} /> : null;
}

type Fase = "preparar" | "acompanhar";
type ErroInicio = { mensagem: string; ocupado: boolean };

function JanelaProcessar({
  pedido,
  obraId,
  idiomaObra,
  aoFechar,
}: PropsProcessar & { pedido: PedidoProcessamento }) {
  const { capituloId, numero, feito, emPortugues = false, iniciarJa = false } = pedido;
  const cliente = useQueryClient();
  const tradutor = useTradutor();
  const limpeza = useModeloLimpeza();
  const processamento = useProcessamento(capituloId);
  // Tempo estimado do capítulo: a lista da obra é relida a cada página pronta, então ele vai diminuindo.
  const obra = useObra(obraId);
  const segundos = obra.data?.capitulos.find((c) => c.id === capituloId)?.segundos_estimados ?? null;

  // Se o capítulo já está sendo processado, a janela só mostra o andamento.
  const [jaProcessando] = useState(() => processamentoEmAndamento(processamento));
  const [fase, setFase] = useState<Fase>(jaProcessando || iniciarJa ? "acompanhar" : "preparar");
  const [idioma, setIdioma] = useState<Idioma | null>(idiomaObra ?? pedido.idioma ?? null);
  const [pedirIdioma, setPedirIdioma] = useState(!idiomaObra && !pedido.idioma && !emPortugues);
  const [erroInicio, setErroInicio] = useState<ErroInicio | null>(null);
  // O processamento guardado só vale para esta janela depois que ele começou (ou se já estava em andamento).
  const [acompanhando, setAcompanhando] = useState(jaProcessando);
  const iniciou = useRef(false);

  function comecar() {
    setErroInicio(null);
    setFase("acompanhar");
    setAcompanhando(true);
    esquecerProcessamento(capituloId); // tira da memória um processamento antigo que já terminou
    iniciarProcessamento(cliente, {
      capituloId,
      obraId,
      // Só manda o idioma quando a obra ainda não tinha um (ele vira o idioma da obra).
      idioma: idiomaObra ? null : idioma,
    }).catch((erro) => {
      setAcompanhando(false);
      setErroInicio({ mensagem: mensagemDeErro(erro), ocupado: capituloOcupado(erro) });
      if (erro instanceof ErroApi && erro.status === 422 && /idioma/i.test(erro.message)) {
        // Falta o idioma: volta para a preparação, pedindo ele.
        setPedirIdioma(true);
        setFase("preparar");
      }
    });
  }

  // Logo depois de importar: começa assim que abre.
  useEffect(() => {
    if (iniciarJa && !jaProcessando && !iniciou.current) {
      iniciou.current = true;
      comecar();
    }
  }, []); // só na abertura da janela

  function fechar() {
    // Se ainda estiver processando, continua no servidor e a lista se atualiza sozinha.
    if (processamento && processamentoTerminou(processamento)) esquecerProcessamento(capituloId);
    aoFechar();
  }

  const atual = acompanhando ? processamento : null;
  const terminou = atual != null && processamentoTerminou(atual);
  const erroProcessamento = atual && terminou ? erroDoProcessamento(atual) : null;
  const sucesso = terminou && !erroProcessamento;
  const downloads = downloadsNecessarios(feito, emPortugues, tradutor.data, limpeza.data);
  const capituloTexto = numero != null ? `Capítulo ${formatarNumero(numero)}` : "Capítulo novo";

  return (
    <Dialogo aberto aoFechar={fechar} titulo="Processar capítulo" descricao={capituloTexto}>
      {fase === "preparar" &&
        (tradutor.isPending || limpeza.isPending ? (
          <Carregando texto="Preparando…" />
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (pedirIdioma && !idioma) return;
              comecar();
            }}
          >
            <p className="text-[0.95rem] leading-relaxed text-cacau">
              {emPortugues
                ? "Ele já está em português: vou só tirar os anúncios do grupo de tradução."
                : "Vou fazer tudo em sequência. O que já estiver pronto, eu pulo."}
            </p>
            {segundos != null && segundos > 0 && (
              <p className="mt-2 flex items-start gap-1.5 text-[0.9rem] leading-snug text-espresso">
                <IconeRelogio tamanho={16} className="mt-0.5 shrink-0 text-rosa-escuro" />
                <span>
                  Deve levar <strong className="font-medium">{duracaoAmigavel(segundos)}</strong>
                  {downloads.length > 0
                    ? ", fora os downloads da primeira vez."
                    : ` (fica pronto ${horaPrevista(segundos)}).`}
                </span>
              </p>
            )}
            <div className="mt-4">
              <Passos estados={estadosAntes(feito, emPortugues)} />
            </div>

            {pedirIdioma && (
              <div className="mt-5">
                <p aria-hidden="true" className="mb-2 text-sm font-medium text-espresso">
                  Em que idioma estão as páginas?
                </p>
                <EscolhaIdioma
                  valor={idioma}
                  aoEscolher={setIdioma}
                  rotulo="Em que idioma estão as páginas?"
                />
              </div>
            )}

            {downloads.length > 0 && <AvisoDownloads downloads={downloads} />}

            {erroInicio && <AvisoErro>{erroInicio.mensagem}</AvisoErro>}

            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar}>
                Cancelar
              </Botao>
              <Botao variante="primario" type="submit" disabled={pedirIdioma && !idioma}>
                {downloads.length > 0 ? (
                  <>
                    <IconeBaixar tamanho={18} />
                    Baixar e processar
                  </>
                ) : (
                  <>
                    <IconeProcessar tamanho={18} />
                    Processar
                  </>
                )}
              </Botao>
            </RodapeDialogo>
          </form>
        ))}

      {fase === "acompanhar" &&
        (erroInicio?.ocupado ? (
          <CapituloOcupado aoFechar={fechar} />
        ) : erroInicio || erroProcessamento ? (
          <>
            <Parou processamento={atual} mensagem={erroInicio?.mensagem ?? erroProcessamento ?? ""} />
            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar}>
                Fechar
              </Botao>
              <Botao variante="primario" onClick={comecar}>
                <IconeRecomecar tamanho={18} />
                Tentar de novo
                <span className="hidden font-normal sm:inline">(continua de onde parou)</span>
              </Botao>
            </RodapeDialogo>
          </>
        ) : sucesso && atual ? (
          <>
            <Concluido processamento={atual} />
            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar}>
                Fechar
              </Botao>
              <Link
                to={`/capitulos/${capituloId}?versao=traduzida`}
                onClick={() => esquecerProcessamento(capituloId)}
                className={classesBotao("primario")}
                data-autofocus
              >
                <IconeLivro tamanho={18} />
                Ver o capítulo
              </Link>
            </RodapeDialogo>
          </>
        ) : (
          <>
            <Andamento processamento={atual} segundos={segundos} />
            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar}>
                Fechar
              </Botao>
            </RodapeDialogo>
          </>
        ))}
    </Dialogo>
  );
}

// ---------- Recados antes de começar ----------

interface DownloadNecessario {
  nome: string;
  /** "para o tradutor", usado quando é um download só. */
  para: string;
  tamanho: string;
}

/** O que precisa ser baixado na primeira vez (tradutor e/ou limpeza). */
function downloadsNecessarios(
  feito: EstadoCapitulo | undefined,
  emPortugues: boolean,
  tradutor: Download | undefined,
  limpeza: Download | undefined,
): DownloadNecessario[] {
  const lista: DownloadNecessario[] = [];
  if (!emPortugues && !feito?.traducao && tradutor && !tradutor.baixado) {
    lista.push({ nome: "Tradutor", para: "para o tradutor", tamanho: tradutor.tamanho });
  }
  if (!feito?.limpeza && limpeza && !limpeza.baixado) {
    lista.push({ nome: "Limpeza das páginas", para: "para a limpeza das páginas", tamanho: limpeza.tamanho });
  }
  return lista;
}

function AvisoDownloads({ downloads }: { downloads: DownloadNecessario[] }) {
  return (
    <div className="mt-4 rounded-2xl border border-estrela bg-baunilha/80 px-4 py-3 text-sm leading-relaxed text-espresso">
      <p className="font-medium">
        <span aria-hidden="true" className="text-rosa-escuro">
          ⋆{" "}
        </span>
        {downloads.length === 1
          ? `Primeiro, um download de ${downloads[0].tamanho} ${downloads[0].para}`
          : "Primeiro, alguns downloads"}
      </p>
      {downloads.length > 1 && (
        <ul className="mt-1 space-y-0.5">
          {downloads.map((d) => (
            <li key={d.nome} className="flex justify-between gap-3 text-cacau">
              <span>{d.nome}</span>
              <span className="font-medium text-espresso tabular-nums">{d.tamanho}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-1 text-cacau">
        Na primeira vez, eu baixo o que preciso para trabalhar. É uma vez só e pode levar alguns minutos, dependendo
        da internet. É grátis.
      </p>
    </div>
  );
}

// ---------- A linha dos passos ----------

type EstadoPasso = "feito" | "atual" | "erro" | "pendente";

function estadosAntes(feito: EstadoCapitulo | undefined, emPortugues: boolean): EstadoPasso[] {
  const passos = emPortugues
    ? [feito?.texto, feito?.baloes]
    : [feito?.texto, feito?.traducao, feito?.limpeza, feito?.baloes];
  return passos.map((ok) => (ok ? "feito" : "pendente"));
}

function estadosDurante(tarefa: Tarefa | null | undefined, parou = false): EstadoPasso[] {
  const atual = tarefa?.passo ?? 1;
  return nomesDosPassos(tarefa?.total_passos).map((_, i) => {
    const n = i + 1;
    if (n < atual) return "feito";
    if (n === atual) return parou ? "erro" : "atual";
    return "pendente";
  });
}

const DESCRICAO_ESTADO: Record<EstadoPasso, string> = {
  feito: "pronto",
  atual: "fazendo agora",
  erro: "parou aqui",
  pendente: "ainda não",
};

/** Ler → Traduzir → Limpar → Escrever (ou só Ler → Limpar): o passo atual em destaque, os prontos com ✓. */
function Passos({ estados }: { estados: EstadoPasso[] }) {
  return (
    <ol aria-label="Etapas" className="flex items-start justify-center">
      {nomesDosPassos(estados.length).map((nome, i) => {
        const estado = estados[i];
        return (
          <li
            key={nome}
            aria-current={estado === "atual" ? "step" : undefined}
            className="flex items-start"
          >
            {i > 0 && (
              <span
                aria-hidden="true"
                className={
                  "mx-1 mt-3.5 h-0.5 w-5 rounded-full sm:w-8 " +
                  (estado === "feito" || estado === "atual" || estado === "erro" ? "bg-peonia-forte" : "bg-borda")
                }
              />
            )}
            <span className="flex w-16 flex-col items-center gap-1">
              <span
                aria-hidden="true"
                className={
                  "flex size-7 items-center justify-center rounded-full text-[0.8rem] font-semibold transition-colors " +
                  (estado === "feito"
                    ? "bg-menta text-espresso"
                    : estado === "atual"
                      ? "bg-peonia text-espresso ring-2 ring-rosa-escuro/50 ring-offset-2 ring-offset-white"
                      : estado === "erro"
                        ? "bg-pessego text-rosa-escuro"
                        : "border border-borda bg-white text-cacau")
                }
              >
                {estado === "feito" ? <IconeVisto tamanho={15} /> : estado === "erro" ? "!" : i + 1}
              </span>
              <span
                className={
                  "text-[0.8rem] leading-tight " +
                  (estado === "atual" || estado === "erro" ? "font-semibold text-espresso" : "text-cacau")
                }
              >
                {nome}
                <span className="sr-only"> ({DESCRICAO_ESTADO[estado]})</span>
              </span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}

// ---------- Andamento, fim e erro ----------

/** "Faltam uns 3 min · pronto por volta das 15h20", numa etiqueta discreta. */
export function TempoQueFalta({ segundos, className = "" }: { segundos: number | null | undefined; className?: string }) {
  if (segundos == null) return null;
  const falta = textoFalta(segundos);
  return (
    <p
      className={`inline-flex flex-wrap items-center justify-center gap-x-1.5 rounded-2xl bg-baunilha px-3 py-1 text-[0.8rem] text-espresso ${className}`}
      title="Estimativa medida neste computador: fica mais certa a cada capítulo"
    >
      <IconeRelogio tamanho={14} className="shrink-0 text-rosa-escuro" />
      {segundos > 0 ? (
        <>
          <span>{`${falta.charAt(0).toUpperCase()}${falta.slice(1)}`}</span>
          <span aria-hidden="true">·</span>
          <span className="whitespace-nowrap">pronto {horaPrevista(segundos)}</span>
        </>
      ) : (
        "Quase pronto ♡"
      )}
    </p>
  );
}

function Andamento({ processamento, segundos }: { processamento: Processamento | null; segundos: number | null }) {
  const tarefa = processamento?.tarefa;
  const etapa = tarefa?.etapa || "Começando…";
  const baixando = /baixando|preparando/i.test(etapa);
  const fracao = !baixando && tarefa?.total ? tarefa.feito / tarefa.total : null;

  return (
    <div className="flex flex-col items-center py-1 text-center">
      <Passos estados={estadosDurante(tarefa)} />
      <Mascote humor="pensando" tamanho={76} pulando className="mt-4" />
      {tarefa?.passo && (
        <p className="mt-2 text-[0.8rem] text-cacau">
          Passo {tarefa.passo} de {tarefa.total_passos} · {tarefa.nome_passo}
        </p>
      )}
      <p role="status" aria-live="polite" className="mt-0.5 font-medium text-espresso">
        {etapa}
      </p>
      <div className="mt-3 w-full max-w-sm">
        <BarraProgresso fracao={fracao} rotulo={etapa} />
      </div>
      {!baixando && <TempoQueFalta segundos={segundos} className="mt-3" />}
      {baixando ? (
        <p className="mt-4 rounded-2xl bg-baunilha px-4 py-2.5 text-[0.8rem] leading-relaxed text-cacau">
          <span aria-hidden="true">⋆ </span>
          Na primeira vez, eu baixo e preparo o que preciso. Pode levar alguns minutos, dependendo da internet.{" "}
          <strong className="font-medium text-espresso">É normal ♡</strong>
        </p>
      ) : (
        <p className="mt-3 text-[0.8rem] leading-relaxed text-cacau">
          Pode fechar esta janela: o trabalho continua sozinho e a lista se atualiza quando terminar.
        </p>
      )}
    </div>
  );
}

/**
 * O andamento de um "Processar capítulo" em poucas linhas (sem o mascote): a linha dos passos,
 * "Passo 2 de 4 · Traduzir", o que está fazendo agora e a barrinha. Usado na página da Fila.
 */
export function ProgressoProcessamento({ tarefa, segundos }: { tarefa: Tarefa | null; segundos?: number | null }) {
  const etapa = tarefa?.etapa || "Começando…";
  const baixando = /baixando|preparando/i.test(etapa);
  const fracao = !baixando && tarefa?.total ? tarefa.feito / tarefa.total : null;
  return (
    <div className="flex flex-col items-center text-center">
      <Passos estados={estadosDurante(tarefa)} />
      {tarefa?.passo && (
        <p className="mt-3 text-[0.8rem] text-cacau">
          Passo {tarefa.passo} de {tarefa.total_passos} · {tarefa.nome_passo}
        </p>
      )}
      <p role="status" aria-live="polite" className={(tarefa?.passo ? "mt-0.5" : "mt-3") + " font-medium text-espresso"}>
        {etapa}
      </p>
      <div className="mt-3 w-full max-w-sm">
        <BarraProgresso fracao={fracao} rotulo={etapa} />
      </div>
      {!baixando && <TempoQueFalta segundos={segundos} className="mt-3" />}
      {baixando && (
        <p className="mt-3 text-[0.8rem] leading-relaxed text-cacau">
          Na primeira vez, eu baixo e preparo o que preciso. Pode levar alguns minutos. <strong className="font-medium text-espresso">É normal ♡</strong>
        </p>
      )}
    </div>
  );
}

function Concluido({ processamento }: { processamento: Processamento }) {
  const resultados = processamento.tarefa?.resultados ?? [];
  const aviso = processamento.tarefa?.aviso;
  const passos = nomesDosPassos(processamento.tarefa?.total_passos);
  return (
    <div className="flex flex-col items-center py-1 text-center">
      <Mascote humor="feliz" tamanho={80} />
      <p role="status" className="mt-2 font-titulo text-[1.7rem] leading-tight font-semibold text-espresso italic">
        Capítulo pronto!{" "}
        {/* Kaomoji na fonte arredondada: na serifada itálica os sinais ficam tortos */}
        <span aria-hidden="true" className="font-sans text-xl not-italic">
          ( ˶ᵔ ᵕ ᵔ˶ )
        </span>
      </p>
      <div className="mt-4">
        <Passos estados={passos.map(() => "feito")} />
      </div>
      {resultados.length > 0 ? (
        <ul className="mt-4 w-full space-y-1.5 rounded-2xl border border-borda bg-white px-4 py-3 text-left text-[0.9rem] leading-snug text-espresso">
          {resultados.map((r) => (
            <li key={r} className="flex gap-2">
              <IconeVisto tamanho={16} className="mt-0.5 shrink-0 text-rosa-escuro" />
              <span>{r}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-[0.95rem] text-cacau">Estava tudo pronto: não precisei fazer nada.</p>
      )}
      {aviso && (
        <p className="mt-3 rounded-2xl bg-baunilha px-4 py-2.5 text-[0.85rem] leading-relaxed text-espresso">
          <span aria-hidden="true">⋆ </span>
          {aviso}
        </p>
      )}
      {passos === NOMES_CURTOS && <RecadoConfereSozinho />}
    </div>
  );
}

function Parou({ processamento, mensagem }: { processamento: Processamento | null; mensagem: string }) {
  const tarefa = processamento?.tarefa;
  const passo = tarefa?.passo;
  return (
    <>
      <div className="flex flex-col items-center pt-1 text-center">
        {passo && <Passos estados={estadosDurante(tarefa, true)} />}
        <Mascote humor="preocupado" tamanho={72} className={passo ? "mt-4" : undefined} />
        <p className="mt-2 font-medium text-espresso">
          {passo ? `Parei no passo ${passo}: ${tarefa.nome_passo?.toLowerCase()}` : "Não consegui processar"}
        </p>
      </div>
      <AvisoErro>{mensagem}</AvisoErro>
      <p className="mt-3 text-[0.8rem] leading-relaxed text-cacau">
        <span aria-hidden="true">♡ </span>
        Ao tentar de novo, eu continuo de onde parei: o que já ficou pronto não é feito outra vez.
      </p>
    </>
  );
}

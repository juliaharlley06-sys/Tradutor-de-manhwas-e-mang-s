// Diálogo "Processar capítulo": o botão único que lê o texto, traduz, limpa as páginas e coloca a
// tradução nos balões, em sequência. (Exportar é um botão separado.)
// Antes de começar: idioma (se a obra ainda não tem), quem traduz (só desta vez) e os downloads da
// primeira vez. Durante: a linha de 4 passos com a barra do passo atual. No fim: o resumo de cada passo.
// Se parar no meio, "Tentar de novo" continua de onde parou (o servidor pula o que já está pronto).
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { capituloOcupado, ErroApi, mensagemDeErro } from "../api/cliente";
import { useConfiguracaoIA, useModeloLimpeza, useObra } from "../api/consultas";
import {
  erroDoProcessamento,
  esquecerProcessamento,
  iniciarProcessamento,
  PASSOS_PROCESSAR,
  processamentoEmAndamento,
  processamentoTerminou,
  useProcessamento,
  type Processamento,
} from "../api/processamentos";
import { faltaChave } from "../api/traducoes";
import type { CapituloResumo, Idioma, Motor, Tarefa } from "../api/tipos";
import { duracaoAmigavel, formatarNumero, horaPrevista, textoFalta } from "../utils/formatar";
import { BarraProgresso } from "./BarraProgresso";
import { Botao, classesBotao } from "./Botao";
import { CapituloOcupado } from "./CapituloOcupado";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { EscolhaMotor, nomeDoMotor } from "./EscolhaMotor";
import { Carregando } from "./Estados";
import { IconeBaixar, IconeLivro, IconeProcessar, IconeRecomecar, IconeRelogio, IconeVisto } from "./Icones";
import { EscolhaIdioma } from "./Idioma";
import { Mascote } from "./Mascote";
import { RecadoConfereSozinho, SemChave } from "./TraduzirCapitulo";

/** Nomes curtos dos 4 passos, para a linha "Ler → Traduzir → Limpar → Escrever". */
const NOMES_CURTOS = ["Ler", "Traduzir", "Limpar", "Escrever"] as const;

/** Explicação de uma linha do que o "Processar" faz. */
export const EXPLICACAO_PROCESSAR =
  "Lê o texto, traduz, limpa as páginas e escreve a tradução nos balões, tudo em sequência. O que já estiver pronto é pulado.";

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
type ErroInicio = { mensagem: string; tipo: "semChave" | "ocupado" | "outro" };

function JanelaProcessar({
  pedido,
  obraId,
  idiomaObra,
  aoFechar,
}: PropsProcessar & { pedido: PedidoProcessamento }) {
  const { capituloId, numero, feito, iniciarJa = false } = pedido;
  const cliente = useQueryClient();
  const configuracao = useConfiguracaoIA();
  const modelo = useModeloLimpeza();
  const processamento = useProcessamento(capituloId);
  // Tempo estimado do capítulo: a lista da obra é relida a cada página pronta, então ele vai diminuindo.
  const obra = useObra(obraId);
  const segundos = obra.data?.capitulos.find((c) => c.id === capituloId)?.segundos_estimados ?? null;

  // Se o capítulo já está sendo processado, a janela só mostra o andamento.
  const [jaProcessando] = useState(() => processamentoEmAndamento(processamento));
  const [fase, setFase] = useState<Fase>(jaProcessando || iniciarJa ? "acompanhar" : "preparar");
  const [idioma, setIdioma] = useState<Idioma | null>(idiomaObra ?? pedido.idioma ?? null);
  const [pedirIdioma, setPedirIdioma] = useState(!idiomaObra && !pedido.idioma);
  // Escolha só desta vez; sem ela, vale o padrão das Configurações.
  const [motorEscolhido, setMotorEscolhido] = useState<Motor | null>(null);
  const [erroInicio, setErroInicio] = useState<ErroInicio | null>(null);
  // O processamento guardado só vale para esta janela depois que ele começou (ou se já estava em andamento).
  const [acompanhando, setAcompanhando] = useState(jaProcessando);
  const iniciou = useRef(false);

  const config = configuracao.data;
  const motor: Motor | null = motorEscolhido ?? config?.motor ?? null;

  function comecar(motorAgora: Motor | null) {
    setErroInicio(null);
    setFase("acompanhar");
    setAcompanhando(true);
    esquecerProcessamento(capituloId); // tira da memória um processamento antigo que já terminou
    iniciarProcessamento(cliente, {
      capituloId,
      obraId,
      // Só manda o idioma quando a obra ainda não tinha um (ele vira o idioma da obra).
      idioma: idiomaObra ? null : idioma,
      motor: motorAgora,
    }).catch((erro) => {
      setAcompanhando(false);
      const mensagem = mensagemDeErro(erro);
      if (capituloOcupado(erro)) {
        setErroInicio({ mensagem, tipo: "ocupado" });
      } else if (faltaChave(erro)) {
        setErroInicio({ mensagem, tipo: "semChave" });
      } else if (erro instanceof ErroApi && erro.status === 422 && /idioma/i.test(erro.message)) {
        // Falta o idioma: volta para a preparação, pedindo ele.
        setPedirIdioma(true);
        setFase("preparar");
        setErroInicio({ mensagem, tipo: "outro" });
      } else {
        setErroInicio({ mensagem, tipo: "outro" });
      }
    });
  }

  // Logo depois de importar: começa assim que abre.
  useEffect(() => {
    if (iniciarJa && !jaProcessando && !iniciou.current) {
      iniciou.current = true;
      comecar(null);
    }
  }, []); // só na abertura da janela

  /** Sem chave do Claude: troca para o gratuito (avisando do download, se ainda não baixou). */
  function usarGratuito() {
    setMotorEscolhido("local");
    if (config?.local_baixado) {
      comecar("local");
    } else {
      setErroInicio(null);
      setFase("preparar");
    }
  }

  function fechar() {
    // Se ainda estiver processando, continua no servidor e a lista se atualiza sozinha.
    if (processamento && processamentoTerminou(processamento)) esquecerProcessamento(capituloId);
    aoFechar();
  }

  const atual = acompanhando ? processamento : null;
  const terminou = atual != null && processamentoTerminou(atual);
  const erroProcessamento = atual && terminou ? erroDoProcessamento(atual) : null;
  const sucesso = terminou && !erroProcessamento;
  const capituloTexto = numero != null ? `Capítulo ${formatarNumero(numero)}` : "Capítulo novo";

  return (
    <Dialogo aberto aoFechar={fechar} titulo="Processar capítulo" descricao={capituloTexto}>
      {fase === "preparar" &&
        (configuracao.isPending || modelo.isPending ? (
          <Carregando texto="Preparando…" />
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (pedirIdioma && !idioma) return;
              // Sem escolha desta vez, não manda o motor: o servidor usa o padrão.
              comecar(motorEscolhido);
            }}
          >
            <p className="text-[0.95rem] leading-relaxed text-cacau">
              Vou fazer tudo em sequência. O que já estiver pronto, eu pulo.
            </p>
            {segundos != null && segundos > 0 && (
              <p className="mt-2 flex items-start gap-1.5 text-[0.9rem] leading-snug text-espresso">
                <IconeRelogio tamanho={16} className="mt-0.5 shrink-0 text-rosa-escuro" />
                <span>
                  Deve levar <strong className="font-medium">{duracaoAmigavel(segundos)}</strong>
                  {downloadsNecessarios(feito, motor, config ?? null, modelo.data ?? null).length > 0
                    ? ", fora os downloads da primeira vez."
                    : ` (fica pronto ${horaPrevista(segundos)}).`}
                </span>
              </p>
            )}
            <div className="mt-4">
              <Passos estados={feito ? estadosAntes(feito) : NOMES_CURTOS.map(() => "pendente")} />
            </div>

            {pedirIdioma && (
              <div className="mt-5">
                <p aria-hidden="true" className="mb-2 text-sm font-medium text-espresso">
                  Em que idioma esta obra foi escrita?
                </p>
                <EscolhaIdioma
                  valor={idioma}
                  aoEscolher={setIdioma}
                  rotulo="Em que idioma esta obra foi escrita?"
                />
              </div>
            )}

            {feito?.traducao ? null : config && motor ? (
              <div className="mt-5">
                <EscolhaMotor
                  nome={`motor-processar-${capituloId}`}
                  rotulo="Quem vai traduzir"
                  valor={motor}
                  aoEscolher={setMotorEscolhido}
                  configuracao={config}
                  compacto
                />
                {motor !== config.motor && (
                  <p className="mt-2 text-[0.75rem] text-cacau">
                    Só desta vez. O padrão continua o {nomeDoMotor(config.motor)} (dá para mudar nas{" "}
                    <Link to="/configuracoes" className="font-medium text-rosa-escuro underline underline-offset-2">
                      Configurações
                    </Link>
                    ).
                  </p>
                )}
              </div>
            ) : (
              configuracao.isError && (
                <AvisoErro>
                  Não consegui ver os tradutores ({mensagemDeErro(configuracao.error)}). Se continuar, uso o tradutor
                  padrão.
                </AvisoErro>
              )
            )}

            <Recados
              feito={feito}
              motor={motor}
              downloads={downloadsNecessarios(feito, motor, config ?? null, modelo.data ?? null)}
              claudeSemChave={!feito?.traducao && motor === "claude" && config != null && !config.configurada}
            />

            {erroInicio && <AvisoErro>{erroInicio.mensagem}</AvisoErro>}

            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar}>
                Cancelar
              </Botao>
              <Botao variante="primario" type="submit" disabled={pedirIdioma && !idioma}>
                {downloadsNecessarios(feito, motor, config ?? null, modelo.data ?? null).length > 0 ? (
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
        (erroInicio?.tipo === "ocupado" ? (
          <CapituloOcupado aoFechar={fechar} />
        ) : erroInicio?.tipo === "semChave" ? (
          <SemChave mensagem={erroInicio.mensagem} aoUsarGratuito={usarGratuito} />
        ) : erroInicio || erroProcessamento ? (
          <>
            <Parou processamento={atual} mensagem={erroInicio?.mensagem ?? erroProcessamento ?? ""} />
            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar}>
                Fechar
              </Botao>
              <Botao variante="primario" onClick={() => comecar(atual?.motor ?? motorEscolhido)}>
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

interface Download {
  nome: string;
  /** "para o tradutor do computador", usado quando é um download só. */
  para: string;
  tamanho: string;
}

/** O que precisa ser baixado na primeira vez (tradutor do computador e/ou limpeza). */
function downloadsNecessarios(
  feito: EstadoCapitulo | undefined,
  motor: Motor | null,
  config: { local_baixado: boolean; tamanho_local: string } | null,
  modelo: { baixado: boolean; tamanho: string } | null,
): Download[] {
  const lista: Download[] = [];
  if (!feito?.traducao && motor === "local" && config && !config.local_baixado) {
    lista.push({ nome: "Tradutor do computador", para: "para o tradutor do computador", tamanho: config.tamanho_local });
  }
  if (!feito?.limpeza && modelo && !modelo.baixado) {
    lista.push({ nome: "Limpeza das páginas", para: "para a limpeza das páginas", tamanho: modelo.tamanho });
  }
  return lista;
}

function Recados({
  feito,
  motor,
  downloads,
  claudeSemChave,
}: {
  feito: EstadoCapitulo | undefined;
  motor: Motor | null;
  downloads: Download[];
  claudeSemChave: boolean;
}) {
  return (
    <>
      {downloads.length > 0 && (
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
      )}

      {claudeSemChave ? (
        <p className="mt-4 rounded-2xl bg-baunilha px-4 py-2.5 text-[0.8rem] leading-relaxed text-cacau">
          <span aria-hidden="true">⋆ </span>
          Para usar o Claude, falta colar a chave de acesso nas{" "}
          <Link to="/configuracoes" className="font-medium text-rosa-escuro underline underline-offset-2">
            Configurações
          </Link>
          . Ou escolha o tradutor do computador, que é grátis.
        </p>
      ) : !feito?.traducao && motor === "claude" ? (
        <p className="mt-4 rounded-2xl bg-baunilha px-4 py-2.5 text-[0.8rem] leading-relaxed text-cacau">
          <span aria-hidden="true">⋆ </span>O Claude é pago: costuma custar centavos por capítulo. A leitura e a limpeza
          são grátis.
        </p>
      ) : null}
    </>
  );
}

// ---------- A linha dos 4 passos ----------

type EstadoPasso = "feito" | "atual" | "erro" | "pendente";

function estadosAntes(feito: EstadoCapitulo): EstadoPasso[] {
  return [feito.texto, feito.traducao, feito.limpeza, feito.baloes].map((ok) => (ok ? "feito" : "pendente"));
}

function estadosDurante(passo: number | null, parou: boolean): EstadoPasso[] {
  const atual = passo ?? 1;
  return NOMES_CURTOS.map((_, i) => {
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

/** Ler → Traduzir → Limpar → Escrever: o passo atual em destaque, os prontos com ✓. */
function Passos({ estados }: { estados: EstadoPasso[] }) {
  return (
    <ol aria-label="Etapas" className="flex items-start justify-center">
      {NOMES_CURTOS.map((nome, i) => {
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
  const passo = tarefa?.passo ?? null;
  const etapa = tarefa?.etapa || "Começando…";
  const baixando = /baixando|preparando/i.test(etapa);
  const fracao = !baixando && tarefa?.total ? tarefa.feito / tarefa.total : null;
  const nomePasso = tarefa?.nome_passo ?? (passo ? PASSOS_PROCESSAR[passo - 1] : null);

  return (
    <div className="flex flex-col items-center py-1 text-center">
      <Passos estados={estadosDurante(passo, false)} />
      <Mascote humor="pensando" tamanho={76} pulando className="mt-4" />
      {passo && nomePasso && (
        <p className="mt-2 text-[0.8rem] text-cacau">
          Passo {passo} de {tarefa?.total_passos ?? PASSOS_PROCESSAR.length} · {nomePasso}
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
 * O andamento de um "Processar capítulo" em poucas linhas (sem o mascote): a linha dos 4 passos,
 * "Passo 2 de 4 · Traduzir", o que está fazendo agora e a barrinha. Usado na página da Fila.
 */
export function ProgressoProcessamento({ tarefa, segundos }: { tarefa: Tarefa | null; segundos?: number | null }) {
  const passo = tarefa?.passo ?? null;
  const etapa = tarefa?.etapa || "Começando…";
  const baixando = /baixando|preparando/i.test(etapa);
  const fracao = !baixando && tarefa?.total ? tarefa.feito / tarefa.total : null;
  const nomePasso = tarefa?.nome_passo ?? (passo ? PASSOS_PROCESSAR[passo - 1] : null);
  return (
    <div className="flex flex-col items-center text-center">
      <Passos estados={estadosDurante(passo, false)} />
      {passo && nomePasso && (
        <p className="mt-3 text-[0.8rem] text-cacau">
          Passo {passo} de {tarefa?.total_passos ?? PASSOS_PROCESSAR.length} · {nomePasso}
        </p>
      )}
      <p role="status" aria-live="polite" className={(passo ? "mt-0.5" : "mt-3") + " font-medium text-espresso"}>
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
        <Passos estados={NOMES_CURTOS.map(() => "feito")} />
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
      <RecadoConfereSozinho />
    </div>
  );
}

function Parou({ processamento, mensagem }: { processamento: Processamento | null; mensagem: string }) {
  const tarefa = processamento?.tarefa;
  const passo = tarefa?.passo ?? null;
  const nomePasso = tarefa?.nome_passo ?? (passo ? PASSOS_PROCESSAR[passo - 1] : null);
  return (
    <>
      <div className="flex flex-col items-center pt-1 text-center">
        {passo && <Passos estados={estadosDurante(passo, true)} />}
        <Mascote humor="preocupado" tamanho={72} className={passo ? "mt-4" : undefined} />
        <p className="mt-2 font-medium text-espresso">
          {passo && nomePasso ? `Parei no passo ${passo}: ${nomePasso.toLowerCase()}` : "Não consegui processar"}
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

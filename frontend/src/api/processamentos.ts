// "Processar capítulo" em andamento (ler o texto → traduzir → limpar → colocar a tradução, numa tarefa só),
// guardado fora das telas igual às leituras, traduções e limpezas: continua sendo acompanhado
// com o diálogo fechado, e as listas se atualizam a cada passo e a cada página pronta.
import { useSyncExternalStore } from "react";
import type { QueryClient } from "@tanstack/react-query";
import { acompanharTarefa, ErroApi, mensagemDeErro, processarCapitulo } from "./cliente";
import { chaves } from "./consultas";
import type { Idioma, Motor, PedidoProcessar, Tarefa } from "./tipos";

/** Os quatro passos, na ordem em que o servidor faz. (Exportar fica num botão separado.) */
export const PASSOS_PROCESSAR = ["Ler o texto", "Traduzir", "Limpar as páginas", "Colocar a tradução"] as const;

export interface Processamento {
  capituloId: number;
  obraId: number;
  /** Tradutor desta vez (null = o padrão das Configurações). */
  motor: Motor | null;
  /** null logo no começo, antes da primeira resposta do servidor. */
  tarefa: Tarefa | null;
  /** Erro ao acompanhar (ex.: o app foi desligado no meio). */
  erro: string | null;
}

let processamentos: Readonly<Record<number, Processamento>> = {};
const ouvintes = new Set<() => void>();

function definir(capituloId: number, processamento: Processamento | null) {
  const novos = { ...processamentos };
  if (processamento) novos[capituloId] = processamento;
  else delete novos[capituloId];
  processamentos = novos;
  ouvintes.forEach((ouvinte) => ouvinte());
}

function assinar(ouvinte: () => void) {
  ouvintes.add(ouvinte);
  return () => ouvintes.delete(ouvinte);
}

/** Todos os processamentos conhecidos, por id do capítulo. */
export function useProcessamentos(): Readonly<Record<number, Processamento>> {
  return useSyncExternalStore(assinar, () => processamentos);
}

export function useProcessamento(capituloId: number): Processamento | null {
  return useProcessamentos()[capituloId] ?? null;
}

export function processamentoTerminou(processamento: Processamento): boolean {
  return (
    processamento.erro != null || (processamento.tarefa != null && processamento.tarefa.estado !== "em_andamento")
  );
}

export function processamentoEmAndamento(
  processamento: Processamento | null | undefined,
): processamento is Processamento {
  return processamento != null && !processamentoTerminou(processamento);
}

/** Mensagem de erro de um processamento que parou, ou null se não houve erro. */
export function erroDoProcessamento(processamento: Processamento): string | null {
  if (processamento.erro) return processamento.erro;
  if (processamento.tarefa?.estado === "erro") return processamento.tarefa.erro || "Não consegui processar o capítulo.";
  return null;
}

/** Passo atual (de 1 a 4), ou null antes de começar. */
export function passoAtual(processamento: Processamento | null | undefined): number | null {
  return processamento?.tarefa?.passo ?? null;
}

/** Esquece um processamento que já terminou (ex.: o diálogo foi fechado). */
export function esquecerProcessamento(capituloId: number) {
  const processamento = processamentos[capituloId];
  if (processamento && processamentoTerminou(processamento)) definir(capituloId, null);
}

/**
 * Pede ao servidor para processar o capítulo e acompanha a tarefa até o fim.
 * Se o pedido for recusado (422 sem idioma ou sem chave, 409 capítulo ocupado), o erro volta para quem chamou.
 */
export async function iniciarProcessamento(
  cliente: QueryClient,
  {
    capituloId,
    obraId,
    idioma = null,
    motor = null,
  }: { capituloId: number; obraId: number; idioma?: Idioma | null; motor?: Motor | null },
): Promise<void> {
  const atual = processamentos[capituloId];
  if (atual && !processamentoTerminou(atual)) return; // já está processando

  // Marca na hora (evita pedir duas vezes se o botão for clicado de novo).
  definir(capituloId, { capituloId, obraId, motor, tarefa: null, erro: null });

  const pedido: PedidoProcessar = {};
  if (idioma) pedido.idioma = idioma;
  if (motor) pedido.motor = motor;

  let tarefaId: string;
  try {
    ({ tarefa_id: tarefaId } = await processarCapitulo(capituloId, pedido));
  } catch (erro) {
    definir(capituloId, null);
    throw erro;
  }

  const atualizarListas = () => {
    cliente.invalidateQueries({ queryKey: chaves.obra(obraId) });
    cliente.invalidateQueries({ queryKey: chaves.capitulo(capituloId) });
    // A tradução aprende termos novos para o glossário (o Claude sugere; o gratuito aprende sozinho).
    cliente.invalidateQueries({ queryKey: chaves.glossario(obraId) });
    cliente.invalidateQueries({ queryKey: chaves.glossarios });
  };
  // O idioma pode ter virado o da obra agora.
  if (idioma) {
    cliente.invalidateQueries({ queryKey: chaves.obra(obraId) });
    cliente.invalidateQueries({ queryKey: chaves.obras });
  }

  let antes: string | null = null;
  try {
    await acompanharTarefa(tarefaId, {
      intervaloMs: 1000,
      aoAtualizar: (tarefa) => {
        definir(capituloId, { capituloId, obraId, motor, tarefa, erro: null });
        // A cada página/parte pronta (ou passo novo), a lista mostra o andamento.
        const agora = `${tarefa.passo ?? 0}:${tarefa.feito}`;
        if (antes !== null && agora !== antes) atualizarListas();
        antes = agora;
      },
    });
  } catch (erro) {
    const mensagem =
      erro instanceof ErroApi && erro.status === 404
        ? "O processamento foi interrompido (talvez o app tenha sido fechado). Tente de novo: continua de onde parou."
        : mensagemDeErro(erro);
    const anterior = processamentos[capituloId];
    definir(capituloId, { capituloId, obraId, motor, tarefa: anterior?.tarefa ?? null, erro: mensagem });
  }
  atualizarListas();
  cliente.invalidateQueries({ queryKey: chaves.obras });
  // O tradutor gratuito e o modelo de limpeza podem ter sido baixados agora.
  cliente.invalidateQueries({ queryKey: chaves.configuracaoIA });
  cliente.invalidateQueries({ queryKey: chaves.modeloLimpeza });
}

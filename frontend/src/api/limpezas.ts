// Limpezas em andamento (apagar o texto original e reconstruir o fundo), guardadas fora das telas,
// igual às leituras e traduções: a limpeza continua sendo acompanhada mesmo com o diálogo fechado,
// e as listas se atualizam a cada página pronta.
import { useSyncExternalStore } from "react";
import type { QueryClient } from "@tanstack/react-query";
import { acompanharTarefa, ErroApi, limparCapitulo, limparPagina, mensagemDeErro } from "./cliente";
import { chaves } from "./consultas";
import type { Tarefa } from "./tipos";

export interface Limpeza {
  capituloId: number;
  obraId: number;
  /** Página limpa sozinha; null = o capítulo inteiro. */
  paginaId: number | null;
  /** null logo no começo, antes da primeira resposta do servidor. */
  tarefa: Tarefa | null;
  /** Erro ao acompanhar (ex.: o app foi desligado no meio). */
  erro: string | null;
}

let limpezas: Readonly<Record<number, Limpeza>> = {};
const ouvintes = new Set<() => void>();

function definir(capituloId: number, limpeza: Limpeza | null) {
  const novas = { ...limpezas };
  if (limpeza) novas[capituloId] = limpeza;
  else delete novas[capituloId];
  limpezas = novas;
  ouvintes.forEach((ouvinte) => ouvinte());
}

function assinar(ouvinte: () => void) {
  ouvintes.add(ouvinte);
  return () => ouvintes.delete(ouvinte);
}

/** Todas as limpezas conhecidas, por id do capítulo. */
export function useLimpezas(): Readonly<Record<number, Limpeza>> {
  return useSyncExternalStore(assinar, () => limpezas);
}

export function useLimpeza(capituloId: number): Limpeza | null {
  return useLimpezas()[capituloId] ?? null;
}

export function limpezaTerminou(limpeza: Limpeza): boolean {
  return limpeza.erro != null || (limpeza.tarefa != null && limpeza.tarefa.estado !== "em_andamento");
}

export function limpezaEmAndamento(limpeza: Limpeza | null | undefined): limpeza is Limpeza {
  return limpeza != null && !limpezaTerminou(limpeza);
}

/** Mensagem de erro de uma limpeza que parou, ou null se não houve erro. */
export function erroDaLimpeza(limpeza: Limpeza): string | null {
  if (limpeza.erro) return limpeza.erro;
  if (limpeza.tarefa?.estado === "erro") return limpeza.tarefa.erro || "Não consegui limpar as páginas.";
  return null;
}

/** Esquece uma limpeza que já terminou (ex.: o diálogo foi fechado). */
export function esquecerLimpeza(capituloId: number) {
  const limpeza = limpezas[capituloId];
  if (limpeza && limpezaTerminou(limpeza)) definir(capituloId, null);
}

/**
 * Pede ao servidor para limpar o capítulo (ou só uma página) e acompanha a tarefa até o fim.
 * Se o pedido for recusado, o erro volta para quem chamou.
 */
export async function iniciarLimpeza(
  cliente: QueryClient,
  {
    capituloId,
    obraId,
    refazer = false,
    paginaId = null,
  }: { capituloId: number; obraId: number; refazer?: boolean; paginaId?: number | null },
): Promise<void> {
  const atual = limpezas[capituloId];
  if (atual && !limpezaTerminou(atual)) return; // já está limpando

  // Marca na hora (evita pedir duas vezes se o botão for clicado de novo).
  definir(capituloId, { capituloId, obraId, paginaId, tarefa: null, erro: null });

  let tarefaId: string;
  try {
    ({ tarefa_id: tarefaId } = await (paginaId != null
      ? limparPagina(paginaId)
      : limparCapitulo(capituloId, { refazer })));
  } catch (erro) {
    definir(capituloId, null);
    throw erro;
  }

  const atualizarListas = () => {
    cliente.invalidateQueries({ queryKey: chaves.obra(obraId) });
    cliente.invalidateQueries({ queryKey: chaves.capitulo(capituloId) });
  };

  let feitoAntes: number | null = null;
  try {
    await acompanharTarefa(tarefaId, {
      intervaloMs: 1000,
      aoAtualizar: (tarefa) => {
        definir(capituloId, { capituloId, obraId, paginaId, tarefa, erro: null });
        // A cada página pronta, a lista mostra "X de Y páginas limpas".
        if (feitoAntes !== null && tarefa.feito !== feitoAntes) atualizarListas();
        feitoAntes = tarefa.feito;
      },
    });
  } catch (erro) {
    const mensagem =
      erro instanceof ErroApi && erro.status === 404
        ? "A limpeza foi interrompida (talvez o app tenha sido fechado). Tente de novo."
        : mensagemDeErro(erro);
    const anterior = limpezas[capituloId];
    definir(capituloId, { capituloId, obraId, paginaId, tarefa: anterior?.tarefa ?? null, erro: mensagem });
  }
  atualizarListas();
  // O modelo de limpeza pode ter sido baixado agora.
  cliente.invalidateQueries({ queryKey: chaves.modeloLimpeza });
}

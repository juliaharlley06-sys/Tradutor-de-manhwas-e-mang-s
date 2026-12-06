// "Colocar a tradução" em andamento (escrever o texto traduzido nos balões da página limpa),
// guardado fora das telas igual às leituras, traduções e limpezas: continua sendo acompanhado
// mesmo com o diálogo fechado, e as listas se atualizam a cada página pronta.
import { useSyncExternalStore } from "react";
import type { QueryClient } from "@tanstack/react-query";
import { acompanharTarefa, colocarTraducaoNoCapitulo, ErroApi, mensagemDeErro } from "./cliente";
import { chaves } from "./consultas";
import type { Tarefa } from "./tipos";

export interface Insercao {
  capituloId: number;
  obraId: number;
  /** null logo no começo, antes da primeira resposta do servidor. */
  tarefa: Tarefa | null;
  /** Erro ao acompanhar (ex.: o app foi desligado no meio). */
  erro: string | null;
}

let insercoes: Readonly<Record<number, Insercao>> = {};
const ouvintes = new Set<() => void>();

function definir(capituloId: number, insercao: Insercao | null) {
  const novas = { ...insercoes };
  if (insercao) novas[capituloId] = insercao;
  else delete novas[capituloId];
  insercoes = novas;
  ouvintes.forEach((ouvinte) => ouvinte());
}

function assinar(ouvinte: () => void) {
  ouvintes.add(ouvinte);
  return () => ouvintes.delete(ouvinte);
}

/** Todas as inserções conhecidas, por id do capítulo. */
export function useInsercoes(): Readonly<Record<number, Insercao>> {
  return useSyncExternalStore(assinar, () => insercoes);
}

export function useInsercao(capituloId: number): Insercao | null {
  return useInsercoes()[capituloId] ?? null;
}

export function insercaoTerminou(insercao: Insercao): boolean {
  return insercao.erro != null || (insercao.tarefa != null && insercao.tarefa.estado !== "em_andamento");
}

export function insercaoEmAndamento(insercao: Insercao | null | undefined): insercao is Insercao {
  return insercao != null && !insercaoTerminou(insercao);
}

/** Mensagem de erro de uma inserção que parou, ou null se não houve erro. */
export function erroDaInsercao(insercao: Insercao): string | null {
  if (insercao.erro) return insercao.erro;
  if (insercao.tarefa?.estado === "erro") return insercao.tarefa.erro || "Não consegui colocar a tradução.";
  return null;
}

/** Esquece uma inserção que já terminou (ex.: o diálogo foi fechado). */
export function esquecerInsercao(capituloId: number) {
  const insercao = insercoes[capituloId];
  if (insercao && insercaoTerminou(insercao)) definir(capituloId, null);
}

/**
 * Pede ao servidor para colocar a tradução no capítulo e acompanha até o fim.
 * Se o pedido for recusado (ex.: 409 capítulo ocupado), o erro volta para quem chamou.
 */
export async function iniciarInsercao(
  cliente: QueryClient,
  { capituloId, obraId, refazer = false }: { capituloId: number; obraId: number; refazer?: boolean },
): Promise<void> {
  const atual = insercoes[capituloId];
  if (atual && !insercaoTerminou(atual)) return; // já está colocando

  /** Pede as listas de novo; a promessa termina quando os dados novos chegaram. */
  const atualizarListas = () =>
    Promise.all([
      cliente.invalidateQueries({ queryKey: chaves.obra(obraId) }),
      cliente.invalidateQueries({ queryKey: chaves.capitulo(capituloId) }),
    ]);

  // Marca na hora (evita pedir duas vezes se o botão for clicado de novo).
  definir(capituloId, { capituloId, obraId, tarefa: null, erro: null });
  let tarefaId: string;
  try {
    ({ tarefa_id: tarefaId } = await colocarTraducaoNoCapitulo(capituloId, { refazer }));
  } catch (erro) {
    definir(capituloId, null);
    throw erro;
  }

  let feitoAntes: number | null = null;
  try {
    const fim = await acompanharTarefa(tarefaId, {
      intervaloMs: 1000,
      aoAtualizar: (tarefa) => {
        if (tarefa.estado !== "em_andamento") return; // o fim só é mostrado com os dados novos (abaixo)
        definir(capituloId, { capituloId, obraId, tarefa, erro: null });
        // A cada página pronta, a lista mostra "X de Y páginas prontas".
        if (feitoAntes !== null && tarefa.feito !== feitoAntes) atualizarListas();
        feitoAntes = tarefa.feito;
      },
    });
    // Espera os dados novos chegarem antes de dizer que terminou.
    await atualizarListas();
    definir(capituloId, { capituloId, obraId, tarefa: fim, erro: null });
  } catch (erro) {
    const mensagem =
      erro instanceof ErroApi && erro.status === 404
        ? "O trabalho foi interrompido (talvez o app tenha sido fechado). Tente de novo."
        : mensagemDeErro(erro);
    const anterior = insercoes[capituloId];
    definir(capituloId, { capituloId, obraId, tarefa: anterior?.tarefa ?? null, erro: mensagem });
  } finally {
    void atualizarListas();
  }
}

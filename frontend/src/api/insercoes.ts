// "Colocar a tradução" em andamento (escrever o texto traduzido nos balões da página limpa),
// guardado fora das telas igual às leituras, traduções e limpezas: continua sendo acompanhado
// mesmo com o diálogo fechado, e as listas se atualizam a cada página pronta.
//
// Também faz o "Atualizar esta página" da revisão: se a limpeza da página ficou desatualizada,
// limpa primeiro e só depois coloca a tradução (as duas tarefas, uma depois da outra). Se a tradução
// ainda não tinha sido colocada naquela página, só limpa.
import { useSyncExternalStore } from "react";
import type { QueryClient } from "@tanstack/react-query";
import {
  acompanharTarefa,
  colocarTraducaoNaPagina,
  colocarTraducaoNoCapitulo,
  ErroApi,
  limparPagina,
  mensagemDeErro,
} from "./cliente";
import { chaves } from "./consultas";
import type { Tarefa } from "./tipos";

/** Em que parte está: limpando a página antes (só no "Atualizar esta página") ou escrevendo a tradução. */
export type FaseInsercao = "limpar" | "colocar";

export interface Insercao {
  capituloId: number;
  obraId: number;
  /** Página feita sozinha; null = o capítulo inteiro. */
  paginaId: number | null;
  fase: FaseInsercao;
  /** Na fase "limpar": depois vem a fase "colocar"? */
  colocarDepois: boolean;
  /** null logo no começo de cada fase, antes da primeira resposta do servidor. */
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
  if (insercao.erro != null) return true;
  const tarefa = insercao.tarefa;
  if (tarefa == null || tarefa.estado === "em_andamento") return false;
  // A limpeza que vem antes terminou bem: ainda falta colocar a tradução.
  return !(insercao.fase === "limpar" && insercao.colocarDepois && tarefa.estado === "concluida");
}

export function insercaoEmAndamento(insercao: Insercao | null | undefined): insercao is Insercao {
  return insercao != null && !insercaoTerminou(insercao);
}

/** Mensagem de erro de uma inserção que parou, ou null se não houve erro. */
export function erroDaInsercao(insercao: Insercao): string | null {
  if (insercao.erro) return insercao.erro;
  if (insercao.tarefa?.estado === "erro") {
    return (
      insercao.tarefa.erro ||
      (insercao.fase === "limpar" ? "Não consegui limpar a página." : "Não consegui colocar a tradução.")
    );
  }
  return null;
}

/** Esquece uma inserção que já terminou (ex.: o diálogo foi fechado). */
export function esquecerInsercao(capituloId: number) {
  const insercao = insercoes[capituloId];
  if (insercao && insercaoTerminou(insercao)) definir(capituloId, null);
}

/**
 * Pede ao servidor para colocar a tradução (no capítulo ou só numa página) e acompanha até o fim.
 * Com `limparAntes` (só para uma página), limpa a página primeiro e espera terminar;
 * com `colocar: false` também, só limpa.
 * Se o pedido for recusado (ex.: 409 capítulo ocupado), o erro volta para quem chamou.
 */
export async function iniciarInsercao(
  cliente: QueryClient,
  {
    capituloId,
    obraId,
    refazer = false,
    paginaId = null,
    limparAntes = false,
    colocar = true,
  }: {
    capituloId: number;
    obraId: number;
    refazer?: boolean;
    paginaId?: number | null;
    limparAntes?: boolean;
    colocar?: boolean;
  },
): Promise<void> {
  const atual = insercoes[capituloId];
  if (atual && !insercaoTerminou(atual)) return; // já está colocando

  const limpar = paginaId != null && limparAntes;
  const colocarDepois = limpar && colocar;

  /** Pede as listas de novo; a promessa termina quando os dados novos chegaram. */
  const atualizarListas = () =>
    Promise.all([
      cliente.invalidateQueries({ queryKey: chaves.obra(obraId) }),
      cliente.invalidateQueries({ queryKey: chaves.capitulo(capituloId) }),
    ]);

  /** Uma fase: pede a tarefa e acompanha. Devolve false se parou com erro. */
  async function rodar(fase: FaseInsercao, pedir: () => Promise<{ tarefa_id: string }>): Promise<boolean> {
    // Marca na hora (evita pedir duas vezes se o botão for clicado de novo).
    definir(capituloId, { capituloId, obraId, paginaId, fase, colocarDepois, tarefa: null, erro: null });
    let tarefaId: string;
    try {
      ({ tarefa_id: tarefaId } = await pedir());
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
          definir(capituloId, { capituloId, obraId, paginaId, fase, colocarDepois, tarefa, erro: null });
          // A cada página pronta, a lista mostra "X de Y páginas prontas".
          if (feitoAntes !== null && tarefa.feito !== feitoAntes) atualizarListas();
          feitoAntes = tarefa.feito;
        },
      });
      // Espera a página nova chegar antes de dizer que terminou (senão o recado
      // "esta página mudou" pisca de volta por um instante).
      await atualizarListas();
      definir(capituloId, { capituloId, obraId, paginaId, fase, colocarDepois, tarefa: fim, erro: null });
      return fim.estado === "concluida";
    } catch (erro) {
      const mensagem =
        erro instanceof ErroApi && erro.status === 404
          ? "O trabalho foi interrompido (talvez o app tenha sido fechado). Tente de novo."
          : mensagemDeErro(erro);
      const anterior = insercoes[capituloId];
      definir(capituloId, {
        capituloId,
        obraId,
        paginaId,
        fase,
        colocarDepois,
        tarefa: anterior?.tarefa ?? null,
        erro: mensagem,
      });
      return false;
    }
  }

  try {
    if (limpar) {
      const limpou = await rodar("limpar", () => limparPagina(paginaId));
      if (!limpou || !colocar) return;
    }
    await rodar("colocar", () =>
      paginaId != null ? colocarTraducaoNaPagina(paginaId) : colocarTraducaoNoCapitulo(capituloId, { refazer }),
    );
  } finally {
    void atualizarListas();
  }
}

// Traduções com IA em andamento, guardadas fora das telas (igual às leituras de texto).
// Assim a tradução continua sendo acompanhada mesmo se a usuária fechar o diálogo
// ou trocar de tela, e as listas se atualizam sozinhas a cada parte traduzida.
import { useSyncExternalStore } from "react";
import type { QueryClient } from "@tanstack/react-query";
import { acompanharTarefa, ErroApi, mensagemDeErro, traduzirCapitulo } from "./cliente";
import { chaves } from "./consultas";
import type { Motor, Tarefa } from "./tipos";

export interface Traducao {
  capituloId: number;
  obraId: number;
  /** Tradutor usado (null = o padrão, quando não se sabe qual é). */
  motor: Motor | null;
  /** null logo no começo, antes da primeira resposta do servidor. */
  tarefa: Tarefa | null;
  /** Erro ao acompanhar (ex.: o app foi desligado no meio). */
  erro: string | null;
}

let traducoes: Readonly<Record<number, Traducao>> = {};
const ouvintes = new Set<() => void>();

function definir(capituloId: number, traducao: Traducao | null) {
  const novas = { ...traducoes };
  if (traducao) novas[capituloId] = traducao;
  else delete novas[capituloId];
  traducoes = novas;
  ouvintes.forEach((ouvinte) => ouvinte());
}

function assinar(ouvinte: () => void) {
  ouvintes.add(ouvinte);
  return () => ouvintes.delete(ouvinte);
}

/** Todas as traduções conhecidas, por id do capítulo. */
export function useTraducoes(): Readonly<Record<number, Traducao>> {
  return useSyncExternalStore(assinar, () => traducoes);
}

export function useTraducao(capituloId: number): Traducao | null {
  return useTraducoes()[capituloId] ?? null;
}

export function traducaoTerminou(traducao: Traducao): boolean {
  return traducao.erro != null || (traducao.tarefa != null && traducao.tarefa.estado !== "em_andamento");
}

export function traducaoEmAndamento(traducao: Traducao | null | undefined): traducao is Traducao {
  return traducao != null && !traducaoTerminou(traducao);
}

/** Mensagem de erro de uma tradução que parou, ou null se não houve erro. */
export function erroDaTraducao(traducao: Traducao): string | null {
  if (traducao.erro) return traducao.erro;
  if (traducao.tarefa?.estado === "erro") return traducao.tarefa.erro || "Não consegui traduzir este capítulo.";
  return null;
}

/** Esquece uma tradução que já terminou (ex.: o diálogo foi fechado). */
export function esquecerTraducao(capituloId: number) {
  const traducao = traducoes[capituloId];
  if (traducao && traducaoTerminou(traducao)) definir(capituloId, null);
}

/** true quando o pedido foi recusado por falta da chave do Claude (422, só com o motor "claude"). */
export function faltaChave(erro: unknown): boolean {
  return erro instanceof ErroApi && erro.status === 422 && /chave/i.test(erro.message);
}

/**
 * Pede ao servidor para traduzir o capítulo e acompanha a tarefa até o fim.
 * Se o pedido for recusado (422 sem chave, 409 já traduzindo), o erro volta para quem chamou.
 */
export async function iniciarTraducao(
  cliente: QueryClient,
  {
    capituloId,
    obraId,
    refazer = false,
    motor = null,
    blocos,
  }: {
    capituloId: number;
    obraId: number;
    refazer?: boolean;
    motor?: Motor | null;
    /** Só estes textos (ex.: depois de ensinar uma palavra no glossário). */
    blocos?: number[];
  },
): Promise<void> {
  const atual = traducoes[capituloId];
  if (atual && !traducaoTerminou(atual)) return; // já está traduzindo

  // Marca na hora (evita pedir duas vezes se o botão for clicado de novo).
  definir(capituloId, { capituloId, obraId, motor, tarefa: null, erro: null });

  let tarefaId: string;
  try {
    ({ tarefa_id: tarefaId } = await traduzirCapitulo(capituloId, {
      refazer,
      ...(motor ? { motor } : {}),
      ...(blocos ? { blocos } : {}),
    }));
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

  let feitoAntes: number | null = null;
  try {
    await acompanharTarefa(tarefaId, {
      intervaloMs: 1200,
      aoAtualizar: (tarefa) => {
        definir(capituloId, { capituloId, obraId, motor, tarefa, erro: null });
        // A cada parte pronta, a lista mostra "X de Y textos traduzidos".
        if (feitoAntes !== null && tarefa.feito !== feitoAntes) atualizarListas();
        feitoAntes = tarefa.feito;
      },
    });
  } catch (erro) {
    const mensagem =
      erro instanceof ErroApi && erro.status === 404
        ? "A tradução foi interrompida (talvez o app tenha sido fechado). Tente de novo."
        : mensagemDeErro(erro);
    const anterior = traducoes[capituloId];
    definir(capituloId, { capituloId, obraId, motor, tarefa: anterior?.tarefa ?? null, erro: mensagem });
  }
  atualizarListas();
  // O tradutor gratuito pode ter sido baixado agora.
  if (motor !== "claude") cliente.invalidateQueries({ queryKey: chaves.configuracaoIA });
}

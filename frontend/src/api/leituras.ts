// Leituras de texto (OCR) em andamento, guardadas fora das telas.
// Assim a leitura continua sendo acompanhada mesmo se a usuária fechar o diálogo
// ou trocar de tela, e as listas se atualizam sozinhas quando cada página fica pronta.
import { useSyncExternalStore } from "react";
import type { QueryClient } from "@tanstack/react-query";
import { acompanharTarefa, ErroApi, lerTextoDoCapitulo, mensagemDeErro } from "./cliente";
import { chaves } from "./consultas";
import type { Idioma, Tarefa } from "./tipos";

export interface Leitura {
  capituloId: number;
  obraId: number;
  /** null logo no começo, antes da primeira resposta do servidor. */
  tarefa: Tarefa | null;
  /** Erro ao acompanhar (ex.: o app foi desligado no meio). */
  erro: string | null;
}

let leituras: Readonly<Record<number, Leitura>> = {};
const ouvintes = new Set<() => void>();

function definir(capituloId: number, leitura: Leitura | null) {
  const novas = { ...leituras };
  if (leitura) novas[capituloId] = leitura;
  else delete novas[capituloId];
  leituras = novas;
  ouvintes.forEach((ouvinte) => ouvinte());
}

function assinar(ouvinte: () => void) {
  ouvintes.add(ouvinte);
  return () => ouvintes.delete(ouvinte);
}

/** Todas as leituras conhecidas, por id do capítulo. */
export function useLeituras(): Readonly<Record<number, Leitura>> {
  return useSyncExternalStore(assinar, () => leituras);
}

export function useLeitura(capituloId: number): Leitura | null {
  return useLeituras()[capituloId] ?? null;
}

export function leituraTerminou(leitura: Leitura): boolean {
  return leitura.erro != null || (leitura.tarefa != null && leitura.tarefa.estado !== "em_andamento");
}

export function leituraEmAndamento(leitura: Leitura | null | undefined): leitura is Leitura {
  return leitura != null && !leituraTerminou(leitura);
}

/** Mensagem de erro de uma leitura que parou, ou null se não houve erro. */
export function erroDaLeitura(leitura: Leitura): string | null {
  if (leitura.erro) return leitura.erro;
  if (leitura.tarefa?.estado === "erro") return leitura.tarefa.erro || "Não consegui ler o texto deste capítulo.";
  return null;
}

/** Esquece uma leitura que já terminou (ex.: o diálogo foi fechado). */
export function esquecerLeitura(capituloId: number) {
  const leitura = leituras[capituloId];
  if (leitura && leituraTerminou(leitura)) definir(capituloId, null);
}

/**
 * Pede ao servidor para ler o texto do capítulo e acompanha a tarefa até o fim
 * (com o mesmo `acompanharTarefa` da importação por link).
 * Se o pedido for recusado (ex.: 422, obra sem idioma), o erro volta para quem chamou.
 */
export async function iniciarLeitura(
  cliente: QueryClient,
  { capituloId, obraId, idioma, refazer = false }: {
    capituloId: number;
    obraId: number;
    idioma?: Idioma | null;
    refazer?: boolean;
  },
): Promise<void> {
  const atual = leituras[capituloId];
  if (atual && !leituraTerminou(atual)) return; // já está lendo

  // Marca na hora (evita pedir duas vezes se o botão for clicado de novo).
  definir(capituloId, { capituloId, obraId, tarefa: null, erro: null });

  let tarefaId: string;
  try {
    ({ tarefa_id: tarefaId } = await lerTextoDoCapitulo(capituloId, { idioma: idioma ?? null, refazer }));
  } catch (erro) {
    definir(capituloId, null);
    throw erro;
  }

  if (idioma) {
    // O idioma escolhido vira o idioma da obra.
    cliente.invalidateQueries({ queryKey: chaves.obra(obraId) });
    cliente.invalidateQueries({ queryKey: chaves.obras });
  }

  const atualizarListas = () => {
    cliente.invalidateQueries({ queryKey: chaves.obra(obraId) });
    cliente.invalidateQueries({ queryKey: chaves.capitulo(capituloId) });
  };

  let feitoAntes: number | null = null;
  try {
    await acompanharTarefa(tarefaId, {
      aoAtualizar: (tarefa) => {
        definir(capituloId, { capituloId, obraId, tarefa, erro: null });
        // A cada página pronta, a lista mostra "Lido em X de Y páginas".
        if (feitoAntes !== null && tarefa.feito !== feitoAntes) atualizarListas();
        feitoAntes = tarefa.feito;
      },
    });
  } catch (erro) {
    const mensagem =
      erro instanceof ErroApi && erro.status === 404
        ? "A leitura foi interrompida (talvez o app tenha sido fechado). Tente de novo."
        : mensagemDeErro(erro);
    const anterior = leituras[capituloId];
    definir(capituloId, { capituloId, obraId, tarefa: anterior?.tarefa ?? null, erro: mensagem });
  }
  atualizarListas();
  cliente.invalidateQueries({ queryKey: chaves.obras });
}

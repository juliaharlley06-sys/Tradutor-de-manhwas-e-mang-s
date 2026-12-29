// A volta para uma cópia de segurança, guardada fora das telas igual às leituras e às limpezas: continua sendo
// acompanhada se ela sair das Configurações, e no fim tudo o que as telas guardaram é buscado de novo.
import { useSyncExternalStore } from "react";
import type { QueryClient } from "@tanstack/react-query";
import { acompanharTarefa, ErroApi, mensagemDeErro, voltarParaCopia } from "./cliente";
import { buscarTudoDeNovo } from "./consultas";
import type { Copia, Tarefa } from "./tipos";

/** A cópia que o app faz logo antes de voltar para outra: serve para desfazer. */
export const ANTES_DE_VOLTAR = "antes-de-voltar";

export interface Volta {
  copia: Copia;
  /** null logo no começo, antes da primeira resposta do servidor. */
  tarefa: Tarefa | null;
  erro: string | null;
}

let volta: Volta | null = null;
const ouvintes = new Set<() => void>();

function definir(nova: Volta | null) {
  volta = nova;
  ouvintes.forEach((ouvinte) => ouvinte());
}

function assinar(ouvinte: () => void) {
  ouvintes.add(ouvinte);
  return () => ouvintes.delete(ouvinte);
}

export function useVolta(): Volta | null {
  return useSyncExternalStore(assinar, () => volta);
}

export function voltaEmAndamento(volta: Volta | null): boolean {
  return volta !== null && volta.erro === null && volta.tarefa?.estado !== "concluida";
}

/** Esquece a volta que já terminou (ela fechou o aviso). */
export function esquecerVolta() {
  if (!voltaEmAndamento(volta)) definir(null);
}

/** Pede ao servidor para voltar para a cópia e acompanha até o fim. Se der errado, o motivo fica em `erro`. */
export async function voltarPara(cliente: QueryClient, copia: Copia): Promise<void> {
  if (voltaEmAndamento(volta)) return;
  definir({ copia, tarefa: null, erro: null });
  let aceito = false;
  try {
    const { tarefa_id } = await voltarParaCopia(copia.nome);
    aceito = true;
    await acompanharTarefa(tarefa_id, {
      aoAtualizar: (tarefa) =>
        definir({
          copia,
          tarefa,
          erro: tarefa.estado === "erro" ? tarefa.erro || "Aconteceu um erro inesperado. Tente de novo." : null,
        }),
    });
  } catch (erro) {
    const interrompida = aceito && erro instanceof ErroApi && erro.status === 404;
    definir({
      copia,
      tarefa: null,
      erro: interrompida ? "O app foi fechado antes de terminar. Tente de novo." : mensagemDeErro(erro),
    });
  }
  buscarTudoDeNovo(cliente);
}

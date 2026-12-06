// Ganchos do TanStack Query: buscam e guardam em memória os dados da API.
import { useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  adicionarNaFila,
  apagarCapitulo,
  apagarObra,
  apagarTermo,
  atualizarCapitulo,
  buscarCapitulo,
  buscarConfiguracaoIA,
  buscarFila,
  buscarModeloLimpeza,
  buscarObra,
  buscarSituacaoNuvem,
  buscarTarefa,
  corrigirTermo,
  criarObra,
  criarTermo,
  definirIdiomaObra,
  desligarNuvem,
  enviarParaNuvem,
  escolherMotor,
  ligarNuvem,
  listarGlossario,
  listarGlossarios,
  listarObras,
  removerChaveIA,
  renomearObra,
  salvarChaveIA,
  testarConexaoIA,
  tirarDaFila,
  trocarCapaObra,
  voltarCapaAutomatica,
} from "./cliente";
import { useModo } from "./modo";
import type {
  ConfiguracaoIA,
  CorrecaoTermo,
  EdicaoCapitulo,
  Fila,
  Idioma,
  ObraDetalhe,
  ObraResumo,
  SituacaoNuvem,
  Termo,
  TermoNovo,
} from "./tipos";

export const chaves = {
  obras: ["obras"] as const,
  obra: (id: number) => ["obra", id] as const,
  capitulo: (id: number) => ["capitulo", id] as const,
  configuracaoIA: ["configuracao-ia"] as const,
  glossario: (obraId: number) => ["glossario", obraId] as const,
  /** Os glossários de todas as obras (página "Glossários"). */
  glossarios: ["glossarios"] as const,
  modeloLimpeza: ["modelo-limpeza"] as const,
  /** A fila de processamento (capítulos um depois do outro). */
  fila: ["fila"] as const,
  tarefa: (id: string) => ["tarefa", id] as const,
  /** O site na internet (para ler no iPad e no celular). */
  nuvem: ["nuvem"] as const,
};

/** O modelo de limpeza já foi baixado? */
export function useModeloLimpeza() {
  return useQuery({ queryKey: chaves.modeloLimpeza, queryFn: buscarModeloLimpeza });
}

/** A capa automática do capítulo já ficou pronta? (Antes dela, a capa é a 1ª página.) */
export function capaDoCapituloPronta(capitulo: { id: number; capa_url: string | null }): boolean {
  return capitulo.capa_url?.startsWith(`/api/capitulos/${capitulo.id}/capa`) ?? false;
}

/** Capa da obra ainda provisória: nem escolhida pela usuária nem a automática de um capítulo. */
const capaDaObraProvisoria = (obra: ObraResumo) =>
  !obra.capa_personalizada && obra.capa_url != null && !/\/api\/capitulos\/\d+\/capa/.test(obra.capa_url);

const INTERVALO_CAPAS = 6_000;
/** Por quanto tempo esperar as capas automáticas (algumas páginas não têm rosto nenhum: ficam com a 1ª página). */
const ESPERA_MAXIMA_CAPAS = 3 * 60_000;

/**
 * As capas automáticas dos capítulos são feitas em segundo plano: enquanto houver capa provisória,
 * consulta de novo de vez em quando, por no máximo 3 minutos depois que a lista de provisórias mudou.
 */
function useEsperarCapas<T>(provisorias: (dados: T) => string) {
  const marca = useRef<{ chave: string; desde: number } | null>(null);
  // No site da internet as capas já chegam prontas (e com outro endereço): nada a esperar.
  const { nuvem } = useModo();
  return (dados: T | undefined): number | false => {
    if (!dados || nuvem) return false;
    const chave = provisorias(dados);
    if (!chave) return false;
    const agora = Date.now();
    if (marca.current?.chave !== chave) marca.current = { chave, desde: agora };
    return agora - marca.current.desde < ESPERA_MAXIMA_CAPAS ? INTERVALO_CAPAS : false;
  };
}

export function useObras() {
  const esperarCapas = useEsperarCapas<ObraResumo[]>((obras) =>
    obras.filter(capaDaObraProvisoria).map((o) => o.id).join(","),
  );
  return useQuery({
    queryKey: chaves.obras,
    queryFn: listarObras,
    refetchInterval: (consulta) => esperarCapas(consulta.state.data),
  });
}

export function useObra(id: number, ativo = true) {
  const esperarCapas = useEsperarCapas<ObraDetalhe>((obra) =>
    obra.capitulos
      .filter((c) => c.total_paginas > 0 && !capaDoCapituloPronta(c))
      .map((c) => c.id)
      .join(","),
  );
  return useQuery({
    queryKey: chaves.obra(id),
    queryFn: () => buscarObra(id),
    enabled: ativo,
    refetchInterval: (consulta) => esperarCapas(consulta.state.data),
  });
}

/** Depois de trocar a capa: mostra a nova na hora e atualiza a biblioteca e os glossários. */
function useAoMudarCapa(obraId: number) {
  const cliente = useQueryClient();
  return (obra: ObraResumo) => {
    cliente.setQueryData<ObraDetalhe>(chaves.obra(obraId), (antiga) =>
      antiga ? { ...antiga, capa_url: obra.capa_url, capa_personalizada: obra.capa_personalizada } : antiga,
    );
    cliente.setQueryData<ObraResumo[]>(chaves.obras, (obras) =>
      obras?.map((o) => (o.id === obraId ? { ...o, ...obra } : o)),
    );
    cliente.invalidateQueries({ queryKey: chaves.obra(obraId) });
    cliente.invalidateQueries({ queryKey: chaves.obras });
    cliente.invalidateQueries({ queryKey: chaves.glossarios });
  };
}

/** Troca a capa da obra por uma imagem do computador. */
export function useTrocarCapa(obraId: number) {
  const aoMudar = useAoMudarCapa(obraId);
  return useMutation({ mutationFn: (arquivo: File) => trocarCapaObra(obraId, arquivo), onSuccess: aoMudar });
}

/** Volta à capa automática (a do 1º capítulo). */
export function useVoltarCapaAutomatica(obraId: number) {
  const aoMudar = useAoMudarCapa(obraId);
  return useMutation({ mutationFn: () => voltarCapaAutomatica(obraId), onSuccess: aoMudar });
}

export function useCapitulo(id: number) {
  return useQuery({ queryKey: chaves.capitulo(id), queryFn: () => buscarCapitulo(id) });
}

export function useCriarObra() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: criarObra,
    onSuccess: () => {
      cliente.invalidateQueries({ queryKey: chaves.obras });
      cliente.invalidateQueries({ queryKey: chaves.glossarios });
    },
  });
}

export function useRenomearObra(id: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: (titulo: string) => renomearObra(id, titulo),
    onSuccess: () => {
      cliente.invalidateQueries({ queryKey: chaves.obras });
      cliente.invalidateQueries({ queryKey: chaves.obra(id) });
      // O título da obra também aparece no leitor e nos glossários
      cliente.invalidateQueries({ queryKey: ["capitulo"] });
      cliente.invalidateQueries({ queryKey: chaves.glossarios });
    },
  });
}

export function useApagarObra() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: apagarObra,
    onSuccess: (_resultado, id) => {
      cliente.removeQueries({ queryKey: chaves.obra(id) });
      cliente.removeQueries({ queryKey: chaves.glossario(id) });
      cliente.invalidateQueries({ queryKey: chaves.obras });
      cliente.invalidateQueries({ queryKey: chaves.glossarios });
    },
  });
}

export function useApagarCapitulo(obraId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: apagarCapitulo,
    onSuccess: (_resultado, id) => {
      cliente.removeQueries({ queryKey: chaves.capitulo(id) });
      cliente.invalidateQueries({ queryKey: chaves.obra(obraId) });
      cliente.invalidateQueries({ queryKey: chaves.obras });
      cliente.invalidateQueries({ queryKey: chaves.glossarios });
      // Os capítulos vizinhos mudam de "anterior/próximo"
      cliente.invalidateQueries({ queryKey: ["capitulo"] });
    },
  });
}

/** Corrige o número e/ou o título de um capítulo; a lista da obra se reorganiza sozinha. */
export function useEditarCapitulo(obraId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: ({ id, dados }: { id: number; dados: EdicaoCapitulo }) => atualizarCapitulo(id, dados),
    onSuccess: () => {
      cliente.invalidateQueries({ queryKey: chaves.obra(obraId) });
      cliente.invalidateQueries({ queryKey: chaves.obras });
      // O número e o título aparecem no leitor (e nos vizinhos "anterior/próximo") e na fila.
      cliente.invalidateQueries({ queryKey: ["capitulo"] });
      cliente.invalidateQueries({ queryKey: chaves.fila });
    },
  });
}

export function useDefinirIdioma(obraId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: (idioma: Idioma) => definirIdiomaObra(obraId, idioma),
    onSuccess: (obra) => {
      // Mostra o idioma novo na hora, sem esperar a lista recarregar.
      cliente.setQueryData<ObraDetalhe>(chaves.obra(obraId), (antiga) =>
        antiga ? { ...antiga, idioma_original: obra.idioma_original } : antiga,
      );
      cliente.invalidateQueries({ queryKey: chaves.obras });
    },
  });
}

// ---------- Configuração do acesso ao Claude ----------

export function useConfiguracaoIA() {
  return useQuery({ queryKey: chaves.configuracaoIA, queryFn: buscarConfiguracaoIA });
}

/** Salvar e remover a chave devolvem a situação nova: ela vai direto para a memória. */
function useMudarConfiguracaoIA<T>(mudar: (dados: T) => Promise<ConfiguracaoIA>) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: mudar,
    onSuccess: (configuracao) => cliente.setQueryData(chaves.configuracaoIA, configuracao),
  });
}

export const useSalvarChaveIA = () => useMudarConfiguracaoIA(salvarChaveIA);

export const useRemoverChaveIA = () => useMudarConfiguracaoIA((_: void) => removerChaveIA());

export const useEscolherMotor = () => useMudarConfiguracaoIA(escolherMotor);

export function useTestarConexaoIA() {
  return useMutation({ mutationFn: testarConexaoIA });
}

// ---------- Glossário da obra ----------

export function useGlossario(obraId: number, ativo = true) {
  return useQuery({ queryKey: chaves.glossario(obraId), queryFn: () => listarGlossario(obraId), enabled: ativo });
}

/** Os glossários de todas as obras: a "biblioteca de termos". */
export function useGlossarios() {
  return useQuery({ queryKey: chaves.glossarios, queryFn: listarGlossarios });
}

/** Mantém a lista em ordem alfabética, como o servidor devolve. */
const emOrdem = (termos: Termo[]) =>
  [...termos].sort((a, b) => a.original.localeCompare(b.original, "pt-BR", { sensitivity: "base" }));

export function useCriarTermo(obraId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: (termo: TermoNovo) => criarTermo(obraId, termo),
    onSuccess: (novo) => {
      cliente.setQueryData<Termo[]>(chaves.glossario(obraId), (termos) => (termos ? emOrdem([...termos, novo]) : termos));
      cliente.invalidateQueries({ queryKey: chaves.glossario(obraId) });
      cliente.invalidateQueries({ queryKey: chaves.glossarios });
    },
  });
}

export function useCorrigirTermo(obraId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: ({ termo, correcao }: { termo: Termo; correcao: CorrecaoTermo }) => corrigirTermo(termo.id, correcao),
    onSuccess: (novo) => {
      cliente.setQueryData<Termo[]>(chaves.glossario(obraId), (termos) =>
        termos ? emOrdem(termos.map((t) => (t.id === novo.id ? novo : t))) : termos,
      );
      cliente.invalidateQueries({ queryKey: chaves.glossarios });
    },
  });
}

export function useApagarTermo(obraId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: (termo: Termo) => apagarTermo(termo.id),
    onSuccess: (_resultado, termo) => {
      cliente.setQueryData<Termo[]>(chaves.glossario(obraId), (termos) =>
        termos ? termos.filter((t) => t.id !== termo.id) : termos,
      );
      cliente.invalidateQueries({ queryKey: chaves.glossarios });
    },
  });
}

// ---------- Fila de processamento ----------

/**
 * A fila de processamento. Com capítulos na fila, consulta a cada 3 s (para o andamento e o número
 * no cabeçalho); vazia, só a cada 15 s (caso algo entre por outra aba).
 */
export function useFila(ativo = true) {
  return useQuery({
    queryKey: chaves.fila,
    queryFn: buscarFila,
    // No site da internet não há fila (é só para ler).
    enabled: ativo,
    staleTime: 2_000,
    refetchInterval: (consulta) => ((consulta.state.data?.itens.length ?? 0) > 0 ? 3_000 : 15_000),
  });
}

/** Põe capítulos na fila (422 = falta o idioma da obra ou a chave do Claude: a mensagem explica). */
export function useAdicionarNaFila() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: adicionarNaFila,
    onSuccess: () => cliente.invalidateQueries({ queryKey: chaves.fila }),
  });
}

export function useTirarDaFila() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: tirarDaFila,
    onSuccess: (_resultado, capituloId) => {
      // Some da lista na hora, sem esperar a próxima consulta.
      cliente.setQueryData<Fila>(chaves.fila, (fila) =>
        fila ? { ...fila, itens: fila.itens.filter((item) => item.capitulo_id !== capituloId) } : fila,
      );
      cliente.invalidateQueries({ queryKey: chaves.fila });
    },
    // 409: já começou a ser processado (ou já saiu): a lista é recarregada para mostrar como está.
    onError: () => cliente.invalidateQueries({ queryKey: chaves.fila }),
  });
}

/** Andamento de uma tarefa (ex.: o capítulo que a fila está processando), consultado a cada 1 s até terminar. */
export function useTarefa(tarefaId: string | null) {
  return useQuery({
    queryKey: chaves.tarefa(tarefaId ?? ""),
    queryFn: () => buscarTarefa(tarefaId ?? ""),
    enabled: tarefaId != null,
    staleTime: 0,
    refetchInterval: (consulta) => {
      if (consulta.state.status === "error") return false; // ex.: 404 depois de reabrir o app
      const tarefa = consulta.state.data;
      return !tarefa || tarefa.estado === "em_andamento" ? 1_000 : false;
    },
  });
}

/**
 * Mantém as telas em dia enquanto a fila trabalha (chame uma vez só, no App): a obra do capítulo
 * em processamento é recarregada a cada consulta da fila, e quando um capítulo termina, ele e a
 * biblioteca também.
 */
export function useSincronizarFila() {
  const cliente = useQueryClient();
  const fila = useFila();
  const ultimoRecente = useRef<string | null>(null);

  const processando = fila.data?.itens.find((item) => item.estado === "processando");
  const recente = fila.data?.recentes[0];
  const marcaRecente = recente ? `${recente.capitulo_id}:${recente.estado}:${recente.tarefa_id ?? ""}` : "";

  // A cada consulta, a lista de capítulos da obra mostra o andamento.
  useEffect(() => {
    if (processando) cliente.invalidateQueries({ queryKey: chaves.obra(processando.obra_id) });
  }, [cliente, processando, fila.dataUpdatedAt]);

  // Um capítulo terminou: recarrega ele, a obra, a biblioteca e os glossários (aprendem termos novos).
  useEffect(() => {
    if (!fila.data) return;
    const antes = ultimoRecente.current;
    ultimoRecente.current = marcaRecente;
    if (antes === null || antes === marcaRecente || !recente) return;
    cliente.invalidateQueries({ queryKey: chaves.capitulo(recente.capitulo_id) });
    cliente.invalidateQueries({ queryKey: chaves.obra(recente.obra_id) });
    cliente.invalidateQueries({ queryKey: chaves.obras });
    cliente.invalidateQueries({ queryKey: chaves.glossario(recente.obra_id) });
    cliente.invalidateQueries({ queryKey: chaves.glossarios });
    // O tradutor gratuito e o modelo de limpeza podem ter sido baixados agora.
    cliente.invalidateQueries({ queryKey: chaves.configuracaoIA });
    cliente.invalidateQueries({ queryKey: chaves.modeloLimpeza });
  }, [cliente, fila.data, marcaRecente, recente]);
}

// ---------- Site na internet (configurado no computador) ----------

/**
 * Situação do site. Enquanto envia (ou espera a vez), consulta a cada 5 s; sem a proteção ligada,
 * a cada 10 s (para notar logo quando ela trancar o site); no resto, a cada 30 s.
 */
export function useSituacaoNuvem() {
  return useQuery({
    queryKey: chaves.nuvem,
    queryFn: buscarSituacaoNuvem,
    staleTime: 2_000,
    refetchInterval: (consulta) => {
      const situacao = consulta.state.data;
      if (!situacao) return 30_000;
      if (situacao.estado === "enviando" || situacao.estado === "esperando") return 5_000;
      if (situacao.ligada && !situacao.protecao_ligada) return 10_000;
      return 30_000;
    },
  });
}

/** Cria (ou refaz, com outro token) o site. Pode levar uns 10 s. */
export function useLigarNuvem() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: ({ conta, token }: { conta: string; token: string }) => ligarNuvem(conta, token),
    onSuccess: (situacao) => cliente.setQueryData<SituacaoNuvem>(chaves.nuvem, situacao),
  });
}

/** Confere e envia agora (depois de um erro). */
export function useEnviarParaNuvem() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: enviarParaNuvem,
    onSettled: () => cliente.invalidateQueries({ queryKey: chaves.nuvem }),
  });
}

/** Desliga o envio (o site fica com o que já tem) ou, com `true`, também esvazia o site. */
export function useDesligarNuvem() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: (apagarTudo: boolean) => desligarNuvem(apagarTudo),
    onSuccess: () => cliente.invalidateQueries({ queryKey: chaves.nuvem }),
  });
}

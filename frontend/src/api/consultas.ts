// Ganchos do TanStack Query: buscam e guardam em memória os dados da API.
import { useCallback, useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useGuardado } from "../utils/useGuardado";
import {
  abrirPastaDaObra,
  abrirPastaDoIpad,
  acrescentarSite,
  adicionarNaFila,
  aindaNaoLi,
  apagarCapitulo,
  apagarDeVez,
  apagarNota,
  apagarObra,
  apagarTermo,
  atualizarCapitulo,
  atualizarObra,
  baixarArquivo,
  buscarCapitulo,
  buscarCopias,
  buscarDiario,
  buscarFila,
  buscarModeloLimpeza,
  buscarNoIpad,
  buscarObra,
  buscarObraEmPortugues,
  buscarOpcoes,
  buscarParecidas,
  buscarPastaAutomatica,
  buscarTarefa,
  buscarTradutor,
  corrigirTermo,
  criarObra,
  criarTermo,
  definirIdiomaObra,
  deixarNaOrdem,
  desligarDoCatalogo,
  devolverApagado,
  escolherEmPortugues,
  liAte,
  ligarAoCatalogo,
  listarApagados,
  listarGlossario,
  listarGlossarios,
  listarObras,
  listarSites,
  marcarAvisoLido,
  mudarNoIpad,
  mudarNota,
  mudarOpcoes,
  mudarSite,
  nomeParaProcurar,
  novidadeVista,
  olharOsSites,
  ordenarPaginas,
  pararEmPortugues,
  procurarEmPortugues,
  procurarNoCatalogo,
  renomearObra,
  tirarDaFila,
  tirarSite,
  trazerEmPortugues,
  trocarCapaObra,
  verEmPortugues,
  verOlhada,
  voltarCapaAutomatica,
} from "./cliente";
import type {
  Apagado,
  Copias,
  CorrecaoTermo,
  EdicaoCapitulo,
  EdicaoNota,
  EmPortugues,
  Fila,
  FormatoExportacao,
  Idioma,
  MudancaNaLista,
  NoIpad,
  ObraDetalhe,
  ObraResumo,
  Opcoes,
  Site,
  Termo,
  TermoNovo,
} from "./tipos";

export const chaves = {
  obras: ["obras"] as const,
  obra: (id: number) => ["obra", id] as const,
  capitulo: (id: number) => ["capitulo", id] as const,
  glossario: (obraId: number) => ["glossario", obraId] as const,
  /** Os glossários de todas as obras (página "Glossários"). */
  glossarios: ["glossarios"] as const,
  tradutor: ["tradutor"] as const,
  modeloLimpeza: ["modelo-limpeza"] as const,
  /** A fila de processamento (capítulos um depois do outro). */
  fila: ["fila"] as const,
  tarefa: (id: string) => ["tarefa", id] as const,
  /** As cópias de segurança da biblioteca. */
  copias: ["copias"] as const,
  /** O que ela apagou e ainda dá para devolver. */
  apagados: ["apagados"] as const,
  /** O diário de leitura, um mês de cada vez ("2026-12"). */
  diario: (mes: string) => ["diario", mes] as const,
  /** O que o app faz sozinho e ela pode desligar. */
  opcoes: ["opcoes"] as const,
  pastaAutomatica: ["pasta-automatica"] as const,
  sites: ["sites"] as const,
  /** O app olhando os sites. */
  olhada: ["olhada"] as const,
  noIpad: ["no-ipad"] as const,
  /** Os capítulos em português que estão vindo ou chegaram. */
  emPortugues: ["em-portugues"] as const,
  /** Uma obra já em português e os capítulos que há lá. */
  obraEmPortugues: (obraId: number) => ["obra-em-portugues", obraId] as const,
};

/** Um número que o servidor aumenta quando algo muda sem ela fazer nada: quando ele muda, as telas se atualizam. */
function useQuandoMudar(numero: number | undefined, aoMudar: () => void) {
  const antes = useRef(0);
  useEffect(() => {
    if (numero === undefined || numero === antes.current) return;
    antes.current = numero;
    aoMudar();
  });
}

/** O tradutor já foi baixado? */
export function useTradutor() {
  return useQuery({ queryKey: chaves.tradutor, queryFn: buscarTradutor });
}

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
  return (dados: T | undefined): number | false => {
    if (!dados) return false;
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
    // O app fica aberto por dias: ao voltar para ele, pode ter saído capítulo novo ou ser hora de perguntar se ela já leu.
    refetchOnWindowFocus: true,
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

/** A obra como o servidor acabou de devolver: muda na hora na biblioteca e na página dela. */
function mostrarObra(cliente: QueryClient, obra: ObraResumo) {
  cliente.setQueryData<ObraDetalhe>(chaves.obra(obra.id), (antiga) => (antiga ? { ...antiga, ...obra } : antiga));
  cliente.setQueryData<ObraResumo[]>(chaves.obras, (obras) => obras?.map((o) => (o.id === obra.id ? obra : o)));
}

/** Depois de trocar a capa: mostra a nova na hora e atualiza a biblioteca e os glossários. */
function useAoMudarCapa(obraId: number) {
  const cliente = useQueryClient();
  return (obra: ObraResumo) => {
    mostrarObra(cliente, obra);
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

/** Com `buscarAoAbrir`, busca de novo ao abrir a tela mesmo que o capítulo já esteja guardado na memória. */
export function useCapitulo(id: number, buscarAoAbrir = false) {
  return useQuery({
    queryKey: chaves.capitulo(id),
    queryFn: () => buscarCapitulo(id),
    refetchOnMount: buscarAoAbrir ? "always" : true,
  });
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

/** Com `manterNaLista`, só os capítulos saem, e a obra continua na lista de leitura. */
export function useApagarObra() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: ({ id, manterNaLista }: { id: number; manterNaLista?: boolean }) => apagarObra(id, manterNaLista),
    onSuccess: (_resultado, { id, manterNaLista }) => {
      if (manterNaLista) {
        cliente.invalidateQueries({ queryKey: chaves.obra(id) });
        cliente.invalidateQueries({ queryKey: chaves.fila });
      } else {
        cliente.removeQueries({ queryKey: chaves.obra(id) });
        cliente.removeQueries({ queryKey: chaves.glossario(id) });
        // Some da estante na hora, sem esperar a lista recarregar.
        cliente.setQueryData<ObraResumo[]>(chaves.obras, (obras) => obras?.filter((o) => o.id !== id));
      }
      cliente.invalidateQueries({ queryKey: chaves.obras });
      cliente.invalidateQueries({ queryKey: chaves.glossarios });
      cliente.invalidateQueries({ queryKey: chaves.apagados });
      cliente.invalidateQueries({ queryKey: ["diario"] });
    },
  });
}

export function useApagarCapitulo(obraId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: apagarCapitulo,
    onSuccess: (_resultado, id) => {
      cliente.removeQueries({ queryKey: chaves.capitulo(id) });
      // Some da lista na hora, sem esperar ela recarregar.
      cliente.setQueryData<ObraDetalhe>(chaves.obra(obraId), (obra) =>
        obra ? { ...obra, capitulos: obra.capitulos.filter((c) => c.id !== id) } : obra,
      );
      cliente.invalidateQueries({ queryKey: chaves.obra(obraId) });
      cliente.invalidateQueries({ queryKey: chaves.obras });
      cliente.invalidateQueries({ queryKey: chaves.glossarios });
      cliente.invalidateQueries({ queryKey: chaves.apagados });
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

/** Grava a ordem nova das páginas de um capítulo (sem ela: "deixar assim", e a de hoje passa a ser a que ela escolheu). */
export function useOrdenarPaginas(capituloId: number, obraId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: (paginaIds?: number[]) => (paginaIds ? ordenarPaginas(capituloId, paginaIds) : deixarNaOrdem(capituloId)),
    onSuccess: (capitulo) => {
      // A resposta já é o capítulo na ordem nova: o leitor muda na hora.
      cliente.setQueryData(chaves.capitulo(capituloId), capitulo);
      cliente.invalidateQueries({ queryKey: chaves.obra(obraId) });
      cliente.invalidateQueries({ queryKey: chaves.obras });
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

// ---------- A lista de leitura ----------
// As mudanças recebem o id da obra na hora (e não no gancho): a lista e o Mochi falam de várias obras.

/** Depois de algo que muda até onde ela leu: a obra muda na hora, e o diário é buscado de novo. */
function useAoMudarLeitura() {
  const cliente = useQueryClient();
  return (obra: ObraResumo) => {
    mostrarObra(cliente, obra);
    cliente.invalidateQueries({ queryKey: ["diario"] });
  };
}

/** "Li até o capítulo…" (null = ainda não comecei). Para desfazer, mande o `lido_ate` de antes. */
export function useLiAte() {
  const aoMudar = useAoMudarLeitura();
  return useMutation({
    mutationFn: ({ obraId, ate }: { obraId: number; ate: number | null }) => liAte(obraId, ate),
    onSuccess: aoMudar,
  });
}

/** "Já leu?" "Ainda não". */
export function useAindaNaoLi() {
  const aoMudar = useAoMudarLeitura();
  return useMutation({ mutationFn: (obraId: number) => aindaNaoLi(obraId), onSuccess: aoMudar });
}

/** Ela já viu que saiu capítulo novo. */
export function useNovidadeVista() {
  const aoMudar = useAoMudarLeitura();
  return useMutation({ mutationFn: (obraId: number) => novidadeVista(obraId), onSuccess: aoMudar });
}

/** Muda a situação, o link do site ou o que ela sabe da obra (se terminou, qual foi o último capítulo). */
export function useMudarLista() {
  const cliente = useQueryClient();
  const aoMudar = useAoMudarLeitura();
  return useMutation({
    mutationFn: ({ obraId, ...dados }: { obraId: number } & MudancaNaLista) => atualizarObra(obraId, dados),
    onSuccess: (obra, { site_url }) => {
      aoMudar(obra);
      if (site_url === undefined) return;
      cliente.invalidateQueries({ queryKey: chaves.sites });
      cliente.invalidateQueries({ queryKey: chaves.olhada }); // o app já foi olhar o link novo
    },
  });
}

/**
 * Baixa o arquivo pelo navegador. O servidor anota o que ela baixou quando começa a mandar (o PDF leva uns segundos), e
 * isso muda a lista de leitura: por isso ela é buscada de novo algumas vezes logo depois.
 */
export function useBaixar() {
  const cliente = useQueryClient();
  return useCallback(
    (url: string) => {
      baixarArquivo(url);
      for (const segundos of [2, 6, 15, 30]) {
        setTimeout(() => {
          cliente.invalidateQueries({ queryKey: chaves.obras });
          cliente.invalidateQueries({ queryKey: ["obra"] });
          cliente.invalidateQueries({ queryKey: ["diario"] });
        }, segundos * 1000);
      }
    },
    [cliente],
  );
}

// ---------- Os sites de onde ela pega os capítulos ----------

export function useSites() {
  return useQuery({ queryKey: chaves.sites, queryFn: listarSites });
}

/** Depois de mudar a lista de sites: os links e os nomes deles aparecem nas obras. */
function useAoMudarSites() {
  const cliente = useQueryClient();
  return () => {
    for (const queryKey of [chaves.sites, chaves.obras, ["obra"], chaves.olhada]) cliente.invalidateQueries({ queryKey });
  };
}

/** Acrescenta um site ou, com `id`, muda o que já está na lista. */
export function useSalvarSite() {
  const aoMudar = useAoMudarSites();
  return useMutation({
    mutationFn: ({ id, ...dados }: { id?: number; url: string; nome: string }) =>
      id === undefined ? acrescentarSite(dados) : mudarSite(id, dados),
    onSuccess: aoMudar,
  });
}

export function useTirarSite() {
  const cliente = useQueryClient();
  const aoMudar = useAoMudarSites();
  return useMutation({
    mutationFn: tirarSite,
    onSuccess: (_resultado, id) => {
      cliente.setQueryData<Site[]>(chaves.sites, (sites) => sites?.filter((site) => site.id !== id)); // some na hora
      aoMudar();
    },
  });
}

/** O app está olhando os sites agora? (Ao abrir, depois de um link novo e de tempos em tempos.) */
export function useOlhada() {
  return useQuery({
    queryKey: chaves.olhada,
    queryFn: verOlhada,
    staleTime: 1_000,
    refetchInterval: (consulta) => (consulta.state.data?.olhando ? 1_500 : 60_000),
  });
}

/** "Olhar agora". */
export function useOlharOsSites() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: olharOsSites,
    onSuccess: (olhada) => cliente.setQueryData(chaves.olhada, olhada),
  });
}

/** Ao abrir o app, olha os sites; quando chega a resposta de um, as telas se atualizam (chame uma vez só, no App). */
export function useSincronizarSites() {
  const cliente = useQueryClient();
  const { mutate: olhar } = useOlharOsSites();
  useEffect(() => olhar(), [olhar]);
  useQuandoMudar(useOlhada().data?.mudancas, () => {
    for (const queryKey of [chaves.sites, chaves.obras, ["obra"]]) cliente.invalidateQueries({ queryKey });
  });
}

// ---------- Catálogo de obras ----------

/** Procura enquanto o nome tem 2 letras ou mais (espere ela parar de escrever antes de mudar o nome). */
export function useProcurarNoCatalogo(nome: string) {
  const limpo = nome.trim();
  return useQuery({
    queryKey: ["catalogo", "procurar", limpo.toLowerCase()],
    queryFn: () => procurarNoCatalogo(limpo),
    enabled: limpo.length >= 2,
    staleTime: 10 * 60_000,
    retry: false, // 503: a mensagem já diz o que fazer, e a tela tem "Tentar de novo"
  });
}

/** O nome para já vir escrito na busca do catálogo. */
export function useNomeParaProcurar(obraId: number, ativo = true) {
  return useQuery({
    queryKey: ["catalogo", "nome", obraId],
    queryFn: () => nomeParaProcurar(obraId),
    enabled: ativo,
    staleTime: 0,
  });
}

/** Liga a obra à do catálogo (`serieId`) ou, com null, desliga ("não era esta"). */
export function useEscolherNoCatalogo() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: ({ obraId, serieId }: { obraId: number; serieId: number | null }) =>
      serieId === null ? desligarDoCatalogo(obraId) : ligarAoCatalogo(obraId, serieId),
    onSuccess: (obra) => {
      mostrarObra(cliente, obra);
      cliente.removeQueries({ queryKey: ["catalogo", "parecidas", obra.id] });
      cliente.invalidateQueries({ queryKey: chaves.glossarios }); // a capa pode ter mudado
    },
  });
}

/** "Parecidas com esta". */
export function useParecidas(obraId: number, ativo = true) {
  return useQuery({
    queryKey: ["catalogo", "parecidas", obraId],
    queryFn: () => buscarParecidas(obraId),
    enabled: ativo,
    staleTime: 60 * 60_000,
    retry: false,
  });
}

// ---------- Diário de leitura ----------

/** O diário de um mês ("2026-12"). */
export function useDiario(mes: string) {
  return useQuery({ queryKey: chaves.diario(mes), queryFn: () => buscarDiario(mes) });
}

/** Carimba uma nota ou a passa para outro dia. */
export function useMudarNota() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...dados }: { id: number } & EdicaoNota) => mudarNota(id, dados),
    onSettled: () => cliente.invalidateQueries({ queryKey: ["diario"] }),
  });
}

export function useApagarNota() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: apagarNota,
    onSettled: () => cliente.invalidateQueries({ queryKey: ["diario"] }),
  });
}

// ---------- O que o app faz sozinho ----------

export function useOpcoes() {
  return useQuery({ queryKey: chaves.opcoes, queryFn: buscarOpcoes });
}

export function useMudarOpcoes() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: (dados: Partial<Opcoes>) => mudarOpcoes(dados),
    onSuccess: (opcoes) => {
      cliente.setQueryData(chaves.opcoes, opcoes);
      cliente.removeQueries({ queryKey: ["catalogo"] }); // as buscas que falharam porque ele estava desligado
      cliente.invalidateQueries({ queryKey: chaves.pastaAutomatica });
      cliente.invalidateQueries({ queryKey: chaves.noIpad });
    },
  });
}

/** Abre a pasta da obra numa janela do Windows. */
export function useAbrirPasta() {
  return useMutation({ mutationFn: (obraId: number) => abrirPastaDaObra(obraId) });
}

/** O que chegou pela pasta automática e o que não entrou. */
export function usePastaAutomatica() {
  return useQuery({
    queryKey: chaves.pastaAutomatica,
    queryFn: buscarPastaAutomatica,
    staleTime: 2_000,
    refetchInterval: 6_000,
    refetchOnWindowFocus: true,
  });
}

/** Mantém as telas em dia quando um capítulo chega pela pasta automática (chame uma vez só, no App). */
export function useSincronizarPasta() {
  const cliente = useQueryClient();
  useQuandoMudar(usePastaAutomatica().data?.entraram, () => {
    // Nos capítulos, os vizinhos mudam de "anterior/próximo".
    for (const queryKey of [chaves.obras, ["obra"], chaves.fila, ["capitulo"]]) cliente.invalidateQueries({ queryKey });
  });
}

/** Os capítulos que vão sozinhos para o iPad. */
export function useNoIpad() {
  return useQuery({
    queryKey: chaves.noIpad,
    queryFn: buscarNoIpad,
    staleTime: 2_000,
    refetchInterval: (consulta) => (consulta.state.data?.mandando ? 3_000 : 20_000),
    refetchOnWindowFocus: true,
  });
}

/** Os prontos vão sozinhos para o iPad? Ela pode desligar, e nem todo computador tem o iCloud Drive. */
export function useVaoParaOIpad(): boolean {
  const ligado = useOpcoes().data?.no_ipad === true;
  return Boolean(useNoIpad().data?.pasta) && ligado;
}

/** Muda o formato ou o espaço dos que vão para o iPad. */
export function useMudarNoIpad() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: mudarNoIpad,
    onSuccess: (estado) => cliente.setQueryData<NoIpad>(chaves.noIpad, estado),
  });
}

/** Abre a pasta do iPad numa janela do Windows. */
export function useAbrirPastaDoIpad() {
  return useMutation({ mutationFn: abrirPastaDoIpad });
}

/** O formato em que ela costuma baixar (o navegador lembra). */
export const useFormato = () => useGuardado<FormatoExportacao>("tradutor.formato", ["pdf", "cbz"]);

/**
 * Mantém as telas em dia quando um capítulo vai para o iPad ou sai dele (chame uma vez só, no App). Da primeira vez, diz ao
 * servidor em que formato ela costuma baixar: antes disso, nada vai.
 */
export function useSincronizarIpad() {
  const cliente = useQueryClient();
  const estado = useNoIpad().data;
  const [formato] = useFormato();
  const { mutate: mudar } = useMudarNoIpad();
  const faltaFormato = estado?.formato === null;
  useEffect(() => {
    if (faltaFormato) mudar({ formato });
  }, [faltaFormato, formato, mudar]);
  useQuandoMudar(estado?.mudancas, () => {
    for (const queryKey of [chaves.obras, ["obra"]]) cliente.invalidateQueries({ queryKey });
  });
}

// ---------- Capítulos que já existem em português ----------
// O site só é procurado quando ela pede: nada aqui busca lá de novo por conta própria.

export function useEmPortugues() {
  return useQuery({
    queryKey: chaves.emPortugues,
    queryFn: verEmPortugues,
    staleTime: 1_000,
    refetchInterval: (consulta) =>
      consulta.state.data?.pedidos.some((pedido) => pedido.estado !== "erro") ? 2_000 : 30_000,
  });
}

/** Mantém as telas em dia quando um capítulo em português chega (chame uma vez só, no App). */
export function useSincronizarEmPortugues() {
  const cliente = useQueryClient();
  const ultimo = useEmPortugues().data?.chegaram[0];
  useQuandoMudar(ultimo && Date.parse(ultimo.quando), () => {
    for (const queryKey of [chaves.obras, ["obra"], chaves.fila, ["capitulo"]]) cliente.invalidateQueries({ queryKey });
    cliente.invalidateQueries({ queryKey: ["obra-em-portugues"], refetchType: "none" });
  });
}

/** As obras com esse nome que existem em português. */
export function useProcurarEmPortugues(nome: string) {
  return useQuery({
    queryKey: ["procurar-em-portugues", nome.toLowerCase()],
    queryFn: () => procurarEmPortugues(nome),
    staleTime: 10 * 60_000,
    retry: false,
  });
}

/** A que ela escolheu e os capítulos que há lá. A lista de leitura conta com eles: por isso muda junto. */
export function useObraEmPortugues(obraId: number) {
  const cliente = useQueryClient();
  return useQuery({
    queryKey: chaves.obraEmPortugues(obraId),
    queryFn: async () => {
      const la = await buscarObraEmPortugues(obraId);
      for (const queryKey of [chaves.obras, chaves.obra(obraId)]) cliente.invalidateQueries({ queryKey });
      return la;
    },
    staleTime: 5 * 60_000,
    retry: false,
  });
}

export function useEscolherEmPortugues(obraId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => escolherEmPortugues(obraId, id),
    onSuccess: (obra) => {
      cliente.setQueryData(chaves.obraEmPortugues(obraId), obra);
      for (const queryKey of [chaves.obras, chaves.obra(obraId)]) cliente.invalidateQueries({ queryKey });
    },
  });
}

/** Pede capítulos ou, com null, desiste dos que ainda não chegaram. */
export function useTrazerEmPortugues(obraId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: (numeros: number[] | null) =>
      numeros ? trazerEmPortugues(obraId, numeros) : pararEmPortugues(obraId),
    onSuccess: (estado) => {
      cliente.setQueryData<EmPortugues>(chaves.emPortugues, estado);
      cliente.invalidateQueries({ queryKey: chaves.obraEmPortugues(obraId), refetchType: "none" });
      cliente.invalidateQueries({ queryKey: chaves.fila }); // um que ia ser traduzido pode ter saído dela
    },
  });
}

// ---------- Glossário da obra ----------

export function useGlossario(obraId: number) {
  return useQuery({ queryKey: chaves.glossario(obraId), queryFn: () => listarGlossario(obraId) });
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

// ---------- Cópias de segurança e o que foi apagado ----------

/**
 * Algo voltou para a biblioteca (de uma cópia ou dos apagados). As páginas que voltam ganham números novos, então nada
 * do que as telas guardaram vale mais: o que está à vista é buscado de novo, e o resto, esquecido.
 */
export function buscarTudoDeNovo(cliente: QueryClient) {
  cliente.removeQueries({ type: "inactive" });
  cliente.invalidateQueries();
}

export function useCopias() {
  return useQuery({ queryKey: chaves.copias, queryFn: buscarCopias });
}

/** "Entendi" no aviso de que a biblioteca foi recuperada: ele não aparece mais. */
export function useMarcarAvisoLido() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: marcarAvisoLido,
    onSuccess: () =>
      cliente.setQueryData<Copias>(chaves.copias, (dados) => (dados ? { ...dados, recuperada: null } : dados)),
  });
}

export function useApagados() {
  return useQuery({ queryKey: chaves.apagados, queryFn: listarApagados });
}

/** Tira da lista na hora, sem esperar ela recarregar. */
const tirarDosApagados = (cliente: QueryClient, id: string) =>
  cliente.setQueryData<Apagado[]>(chaves.apagados, (lista) => lista?.filter((item) => item.id !== id));

export function useDevolver() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: devolverApagado,
    onSuccess: (_resultado, id) => {
      tirarDosApagados(cliente, id);
      buscarTudoDeNovo(cliente);
    },
  });
}

export function useApagarDeVez() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: apagarDeVez,
    onSuccess: (_resultado, id) => {
      tirarDosApagados(cliente, id);
      cliente.invalidateQueries({ queryKey: chaves.apagados });
    },
  });
}

// ---------- Fila de processamento ----------

/**
 * A fila de processamento. Com capítulos na fila, consulta a cada 3 s (para o andamento e o número
 * no cabeçalho); vazia, só a cada 15 s (caso algo entre por outra aba).
 */
export function useFila() {
  return useQuery({
    queryKey: chaves.fila,
    queryFn: buscarFila,
    staleTime: 2_000,
    refetchInterval: (consulta) => ((consulta.state.data?.itens.length ?? 0) > 0 ? 3_000 : 15_000),
  });
}

/** Põe capítulos na fila (422 = falta o idioma da obra). */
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
    // O tradutor e o modelo de limpeza podem ter sido baixados agora.
    cliente.invalidateQueries({ queryKey: chaves.tradutor });
    cliente.invalidateQueries({ queryKey: chaves.modeloLimpeza });
  }, [cliente, fila.data, marcaRecente, recente]);
}

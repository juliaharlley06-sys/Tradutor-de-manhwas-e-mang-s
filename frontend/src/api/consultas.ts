// Ganchos do TanStack Query: buscam e guardam em memória os dados da API.
import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import {
  adicionarBloco,
  apagarBloco,
  apagarCapitulo,
  apagarObra,
  apagarTermo,
  buscarCapitulo,
  buscarConfiguracaoIA,
  buscarModeloLimpeza,
  buscarObra,
  corrigirBloco,
  corrigirTermo,
  criarObra,
  criarTermo,
  definirIdiomaObra,
  escolherMotor,
  listarGlossario,
  listarGlossarios,
  listarObras,
  removerChaveIA,
  renomearObra,
  salvarChaveIA,
  testarConexaoIA,
} from "./cliente";
import type {
  AreaNova,
  Bloco,
  CapituloDetalhe,
  ConfiguracaoIA,
  CorrecaoBloco,
  CorrecaoTermo,
  Idioma,
  ObraDetalhe,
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
};

/** O modelo de limpeza já foi baixado? */
export function useModeloLimpeza() {
  return useQuery({ queryKey: chaves.modeloLimpeza, queryFn: buscarModeloLimpeza });
}

export function useObras() {
  return useQuery({ queryKey: chaves.obras, queryFn: listarObras });
}

export function useObra(id: number, ativo = true) {
  return useQuery({ queryKey: chaves.obra(id), queryFn: () => buscarObra(id), enabled: ativo });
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

// ---------- Textos (blocos) da revisão ----------

/** Troca os blocos de uma página no capítulo guardado em memória. */
function mudarBlocos(
  cliente: QueryClient,
  capituloId: number,
  paginaId: number,
  mudar: (blocos: Bloco[]) => Bloco[],
) {
  cliente.setQueryData<CapituloDetalhe>(chaves.capitulo(capituloId), (capitulo) =>
    capitulo
      ? {
          ...capitulo,
          paginas: capitulo.paginas.map((p) => (p.id === paginaId ? { ...p, blocos: mudar(p.blocos) } : p)),
        }
      : capitulo,
  );
}

/**
 * A página tinha a tradução nos balões: passa a mostrar na hora que a imagem precisa ser atualizada.
 * Devolve true se a página estava em dia (e agora ficou desatualizada).
 */
function marcarInsercaoDesatualizada(cliente: QueryClient, capituloId: number, paginaId: number): boolean {
  const capitulo = cliente.getQueryData<CapituloDetalhe>(chaves.capitulo(capituloId));
  if (!capitulo?.paginas.some((p) => p.id === paginaId && p.insercao === "feita")) return false;
  cliente.setQueryData<CapituloDetalhe>(chaves.capitulo(capituloId), {
    ...capitulo,
    paginas: capitulo.paginas.map((p) => (p.id === paginaId ? { ...p, insercao: "desatualizada" } : p)),
  });
  return true;
}

/** Recarrega o capítulo (a ordem dos textos pode ter mudado) e a contagem de textos na obra. */
function recarregarDepoisDeMudar(cliente: QueryClient, capituloId: number) {
  cliente.invalidateQueries({ queryKey: chaves.capitulo(capituloId) });
  cliente.invalidateQueries({ queryKey: ["obra"] });
}

export function useCorrigirBloco(capituloId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: ({ bloco, correcao }: { bloco: Bloco; correcao: CorrecaoBloco }) => corrigirBloco(bloco.id, correcao),
    onSuccess: (novo, { bloco, correcao }) => {
      mudarBlocos(cliente, capituloId, novo.pagina_id, (blocos) => blocos.map((b) => (b.id === novo.id ? novo : b)));
      // A tradução mudou numa página que já tinha a tradução nos balões: a imagem ficou desatualizada
      // (mostra o aviso "Atualizar esta página" na hora, sem esperar recarregar).
      const imagemMudou =
        novo.traducao !== bloco.traducao && marcarInsercaoDesatualizada(cliente, capituloId, novo.pagina_id);
      // Mudou o texto, a área ou o apagar/manter: a limpeza da página pode ter ficado desatualizada.
      const soTraducao = Object.keys(correcao).every((campo) => campo === "traducao" || campo === "conferido");
      // Um texto passou a ter (ou deixou de ter) tradução ou aviso "Conferir": atualiza as contagens
      // ("X de Y traduzidos", "N para conferir").
      const mudouContagem =
        Boolean(bloco.traducao) !== Boolean(novo.traducao) ||
        (bloco.alertas?.length ?? 0) > 0 !== (novo.alertas?.length ?? 0) > 0;
      // (Imagem desatualizada também muda a contagem de páginas prontas.)
      if (!soTraducao || mudouContagem || imagemMudou) recarregarDepoisDeMudar(cliente, capituloId);
    },
  });
}

export function useApagarBloco(capituloId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: (bloco: Bloco) => apagarBloco(bloco.id),
    onSuccess: (_resultado, bloco) => {
      mudarBlocos(cliente, capituloId, bloco.pagina_id, (blocos) => blocos.filter((b) => b.id !== bloco.id));
      recarregarDepoisDeMudar(cliente, capituloId);
    },
  });
}

export function useAdicionarBloco(capituloId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: ({ paginaId, area }: { paginaId: number; area: AreaNova }) => adicionarBloco(paginaId, area),
    onSuccess: (novo) => {
      mudarBlocos(cliente, capituloId, novo.pagina_id, (blocos) => [...blocos, novo]);
      recarregarDepoisDeMudar(cliente, capituloId);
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

// Ganchos do TanStack Query: buscam e guardam em memória os dados da API.
import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import {
  adicionarBloco,
  apagarBloco,
  apagarCapitulo,
  apagarObra,
  buscarCapitulo,
  buscarObra,
  corrigirBloco,
  criarObra,
  definirIdiomaObra,
  listarObras,
  renomearObra,
} from "./cliente";
import type { AreaNova, Bloco, CapituloDetalhe, CorrecaoBloco, Idioma, ObraDetalhe } from "./tipos";

export const chaves = {
  obras: ["obras"] as const,
  obra: (id: number) => ["obra", id] as const,
  capitulo: (id: number) => ["capitulo", id] as const,
};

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
    onSuccess: () => cliente.invalidateQueries({ queryKey: chaves.obras }),
  });
}

export function useRenomearObra(id: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: (titulo: string) => renomearObra(id, titulo),
    onSuccess: () => {
      cliente.invalidateQueries({ queryKey: chaves.obras });
      cliente.invalidateQueries({ queryKey: chaves.obra(id) });
      // O título da obra também aparece no leitor
      cliente.invalidateQueries({ queryKey: ["capitulo"] });
    },
  });
}

export function useApagarObra() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: apagarObra,
    onSuccess: (_resultado, id) => {
      cliente.removeQueries({ queryKey: chaves.obra(id) });
      cliente.invalidateQueries({ queryKey: chaves.obras });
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

/** Recarrega o capítulo (a ordem dos textos pode ter mudado) e a contagem de textos na obra. */
function recarregarDepoisDeMudar(cliente: QueryClient, capituloId: number) {
  cliente.invalidateQueries({ queryKey: chaves.capitulo(capituloId) });
  cliente.invalidateQueries({ queryKey: ["obra"] });
}

export function useCorrigirBloco(capituloId: number) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: ({ bloco, correcao }: { bloco: Bloco; correcao: CorrecaoBloco }) => corrigirBloco(bloco.id, correcao),
    onSuccess: (novo) => mudarBlocos(cliente, capituloId, novo.pagina_id, (blocos) =>
      blocos.map((b) => (b.id === novo.id ? novo : b)),
    ),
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

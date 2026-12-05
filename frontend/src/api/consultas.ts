// Ganchos do TanStack Query: buscam e guardam em memória os dados da API.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  apagarCapitulo,
  apagarObra,
  buscarCapitulo,
  buscarObra,
  criarObra,
  listarObras,
  renomearObra,
} from "./cliente";

export const chaves = {
  obras: ["obras"] as const,
  obra: (id: number) => ["obra", id] as const,
  capitulo: (id: number) => ["capitulo", id] as const,
};

export function useObras() {
  return useQuery({ queryKey: chaves.obras, queryFn: listarObras });
}

export function useObra(id: number) {
  return useQuery({ queryKey: chaves.obra(id), queryFn: () => buscarObra(id) });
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

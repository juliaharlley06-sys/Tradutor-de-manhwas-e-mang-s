// Onde o app está aberto: no computador (o app completo) ou no site da internet (só para ler).
// Perguntado uma vez só (a resposta não muda enquanto a página está aberta).
import { useQuery } from "@tanstack/react-query";
import { buscarModo, definirModoNuvem } from "./cliente";

export const CHAVE_MODO = ["modo"] as const;

async function descobrirModo() {
  const modo = await buscarModo();
  definirModoNuvem(modo.nuvem);
  return modo;
}

/**
 * `nuvem: true` no site da internet (esconde tudo que muda algo ou depende do computador).
 * Se não der para perguntar, é o computador. `carregando` só no primeiro instante.
 */
export function useModo(): { nuvem: boolean; carregando: boolean } {
  const modo = useQuery({
    queryKey: CHAVE_MODO,
    queryFn: descobrirModo,
    staleTime: Infinity,
    gcTime: Infinity,
    retry: false,
  });
  return { nuvem: modo.data?.nuvem ?? false, carregando: modo.isPending };
}

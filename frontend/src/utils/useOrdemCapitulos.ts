import { useGuardado } from "./useGuardado";

/** "crescente" = do 1º ao último (como a API manda); "decrescente" = do último ao 1º. */
export type OrdemCapitulos = "crescente" | "decrescente";

/**
 * Ordem da lista de capítulos no painel da obra. A escolha fica guardada no navegador
 * e vale para todas as obras.
 */
export function useOrdemCapitulos(): [OrdemCapitulos, () => void] {
  const [ordem, setOrdem] = useGuardado<OrdemCapitulos>("tradutor.ordemCapitulos", ["crescente", "decrescente"]);
  return [ordem, () => setOrdem(ordem === "crescente" ? "decrescente" : "crescente")];
}

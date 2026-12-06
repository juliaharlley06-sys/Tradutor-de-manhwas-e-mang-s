import { useState } from "react";

/** "crescente" = do 1º ao último (como a API manda); "decrescente" = do último ao 1º. */
export type OrdemCapitulos = "crescente" | "decrescente";

const CHAVE = "tradutor.ordemCapitulos";

function ordemGuardada(): OrdemCapitulos {
  try {
    return localStorage.getItem(CHAVE) === "decrescente" ? "decrescente" : "crescente";
  } catch {
    return "crescente"; // navegador sem acesso ao armazenamento: fica a ordem normal
  }
}

/**
 * Ordem da lista de capítulos no painel da obra. A escolha fica guardada no navegador
 * e vale para todas as obras.
 */
export function useOrdemCapitulos(): [OrdemCapitulos, () => void] {
  const [ordem, setOrdem] = useState<OrdemCapitulos>(ordemGuardada);
  const trocar = () => {
    const nova: OrdemCapitulos = ordem === "crescente" ? "decrescente" : "crescente";
    setOrdem(nova);
    try {
      localStorage.setItem(CHAVE, nova);
    } catch {
      // sem armazenamento: a troca vale só enquanto a tela estiver aberta
    }
  };
  return [ordem, trocar];
}

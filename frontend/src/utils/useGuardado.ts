import { useState } from "react";

/** Uma escolha dela que o navegador lembra (ex.: ver em lista ou em capas). Antes de ela escolher, vale a primeira opção. */
export function useGuardado<T extends string>(chave: string, opcoes: readonly [T, ...T[]]): [T, (novo: T) => void] {
  const [valor, setValor] = useState<T>(() => {
    try {
      const guardado = localStorage.getItem(chave) as T;
      return opcoes.includes(guardado) ? guardado : opcoes[0];
    } catch {
      return opcoes[0]; // navegador sem acesso ao armazenamento
    }
  });
  const mudar = (novo: T) => {
    setValor(novo);
    try {
      localStorage.setItem(chave, novo);
    } catch {
      // sem armazenamento: a escolha vale só enquanto a tela estiver aberta
    }
  };
  return [valor, mudar];
}

import { useEffect } from "react";

const NOME_DO_APP = "Tradutor de Manhwas e Mangás";

/** Muda o texto da aba do navegador enquanto a tela estiver aberta. */
export function useTituloDaAba(titulo?: string) {
  useEffect(() => {
    document.title = titulo ? `${titulo} · ${NOME_DO_APP}` : NOME_DO_APP;
  }, [titulo]);
}

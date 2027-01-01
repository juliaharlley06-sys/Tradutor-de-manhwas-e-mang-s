import { useEffect, useState } from "react";

/** O texto, só depois que ela para de escrever por um instante (para não procurar a cada letra). */
export function useParouDeEscrever(texto: string, ms = 600): string {
  const [parado, setParado] = useState(texto);
  useEffect(() => {
    const relogio = setTimeout(() => setParado(texto), ms);
    return () => clearTimeout(relogio);
  }, [texto, ms]);
  return parado;
}

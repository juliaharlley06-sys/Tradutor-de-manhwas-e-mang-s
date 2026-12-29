import { useEffect, useState } from "react";

/** Um aviso que some sozinho depois de uns segundos (ex.: "ordem nova salva ♡"). null = nada para avisar. */
export function useAvisoCurto<T = true>(segundos = 4): [T | null, (aviso: T) => void] {
  const [aviso, setAviso] = useState<T | null>(null);
  useEffect(() => {
    if (aviso === null) return;
    const relogio = setTimeout(() => setAviso(null), segundos * 1000);
    return () => clearTimeout(relogio);
  }, [aviso, segundos]);
  return [aviso, setAviso];
}

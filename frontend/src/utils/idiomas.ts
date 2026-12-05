import type { Idioma } from "../api/tipos";

/** Idiomas que o app sabe ler, com nomes em português simples. */
export const IDIOMAS: { valor: Idioma; rotulo: string }[] = [
  { valor: "ja", rotulo: "Japonês (mangá)" },
  { valor: "ko", rotulo: "Coreano (manhwa)" },
  { valor: "zh", rotulo: "Chinês (manhua)" },
  { valor: "en", rotulo: "Inglês" },
];

export function nomeDoIdioma(idioma: Idioma | null | undefined): string | null {
  return IDIOMAS.find((i) => i.valor === idioma)?.rotulo ?? null;
}

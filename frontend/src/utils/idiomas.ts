import type { Idioma } from "../api/tipos";

/** Idiomas que o app sabe ler, com nomes em português simples. */
export const IDIOMAS: { valor: Idioma; rotulo: string }[] = [
  { valor: "ja", rotulo: "Japonês" },
  { valor: "ko", rotulo: "Coreano" },
  { valor: "zh", rotulo: "Chinês" },
  { valor: "en", rotulo: "Inglês" },
];

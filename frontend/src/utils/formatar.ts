/** Número do capítulo sem ".0": 1 → "1", 1.5 → "1.5". */
export function formatarNumero(numero: number): string {
  return Number.isInteger(numero) ? String(numero) : String(Number(numero.toFixed(4)));
}

/** "1 capítulo", "3 capítulos", "nenhum capítulo". */
export function plural(quantidade: number, singular: string, pluralTexto: string): string {
  if (quantidade === 0) return `nenhum ${singular}`;
  return `${quantidade} ${quantidade === 1 ? singular : pluralTexto}`;
}

/** "Capítulo 12" ou "Capítulo 12 · O reencontro". */
export function nomeDoCapitulo(numero: number, titulo?: string | null): string {
  const base = `Capítulo ${formatarNumero(numero)}`;
  return titulo ? `${base} · ${titulo}` : base;
}

/** Tamanho de arquivo legível: "12,4 MB". */
export function formatarTamanho(bytes: number): string {
  const unidades = ["bytes", "KB", "MB", "GB"];
  let valor = bytes;
  let i = 0;
  while (valor >= 1024 && i < unidades.length - 1) {
    valor /= 1024;
    i += 1;
  }
  const casas = i === 0 || valor >= 100 ? 0 : 1;
  return `${valor.toLocaleString("pt-BR", { maximumFractionDigits: casas })} ${unidades[i]}`;
}

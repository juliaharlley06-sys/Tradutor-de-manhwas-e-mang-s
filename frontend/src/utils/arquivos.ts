// O que dá para importar: extensões aceitas e arquivos que devem ser ignorados.

export const EXTENSOES_IMAGEM = [".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif", ".bmp"];
/** Arquivos que já são um capítulo inteiro. */
export const EXTENSOES_CAPITULO = [".cbz", ".zip", ".pdf"];
export const EXTENSOES_ACEITAS = [...EXTENSOES_CAPITULO, ...EXTENSOES_IMAGEM];
/** A página do site que ela salvou junto com as imagens: não é uma página do capítulo, mas diz a ordem delas. */
export const EXTENSOES_PAGINA_SALVA = [".html", ".htm"];

/** ".png", ".cbz"… (sempre minúscula); "" quando não tem. */
export function extensao(nome: string): string {
  const i = nome.lastIndexOf(".");
  return i >= 0 ? nome.slice(i).toLowerCase() : "";
}

/** Arquivos e pastas escondidos (".DS_Store", "__MACOSX"…) e lixo do sistema ("Thumbs.db"). */
export function oculto(caminho: string): boolean {
  return caminho
    .split("/")
    .some((parte) => parte.startsWith(".") || parte === "__MACOSX" || parte.toLowerCase() === "thumbs.db");
}

// Ajudas para os termos do glossário (de onde vieram, se são novos, busca).
import type { Termo } from "../api/tipos";

/** Termos que entraram há menos que isto ganham o selo "novo". */
const JANELA_NOVO_MS = 24 * 60 * 60 * 1000;

/** Quando o termo entrou no glossário (em milissegundos), ou null se não se sabe (termos antigos). */
export function momentoDoTermo(termo: Termo): number | null {
  if (!termo.criado_em) return null;
  const momento = new Date(termo.criado_em).getTime();
  return Number.isNaN(momento) ? null : momento;
}

/** O termo entrou no glossário nas últimas 24 horas? */
export function termoNovo(termo: Termo, agora = Date.now()): boolean {
  const momento = momentoDoTermo(termo);
  return momento !== null && agora - momento < JANELA_NOVO_MS;
}

/** O app aprendeu sozinho (o tradutor gratuito, "auto") ou o Claude sugeriu ("ia")? */
export const aprendidoSozinho = (termo: Termo) => termo.origem === "auto" || termo.origem === "ia";

/** Os mais recentes primeiro (os sem data ficam no fim, em ordem alfabética). */
export function maisRecentes(termos: Termo[]): Termo[] {
  return [...termos].sort((a, b) => (momentoDoTermo(b) ?? -Infinity) - (momentoDoTermo(a) ?? -Infinity));
}

/**
 * A observação que vale mostrar: "Aprendido sozinho." já aparece no selo, então não se repete.
 */
export function observacaoVisivel(termo: Termo): string {
  const texto = termo.observacao.trim();
  if (termo.origem === "auto" && /^aprendido sozinho\.?$/i.test(texto)) return "";
  return texto;
}

/** Texto em minúsculas e sem acentos, para a busca achar "Ceifador" digitando "ceifador" ou "ceifadôr". */
export function normalizar(texto: string): string {
  return texto.normalize("NFD").replace(/[̀-ͯ]/g, "").toLocaleLowerCase("pt-BR").trim();
}

/** O termo combina com a busca (pelo original, pela tradução ou pela observação)? `procura` já normalizada. */
export function termoCombina(termo: Termo, procura: string): boolean {
  if (!procura) return true;
  return [termo.original, termo.traducao, termo.observacao].some((campo) => normalizar(campo).includes(procura));
}

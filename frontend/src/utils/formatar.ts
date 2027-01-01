/** Número do capítulo sem ".0": 1 → "1", 1.5 → "1.5". */
export function formatarNumero(numero: number): string {
  return Number.isInteger(numero) ? String(numero) : String(Number(numero.toFixed(4)));
}

/** O número que ela escreveu num campo: "12", "12,5". null = vazio; NaN = não é um número. */
export const numeroEscrito = (texto: string) => (texto.trim() === "" ? null : Number(texto.trim().replace(",", ".")));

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

// ---------- Datas ----------

/** Quantos dias do calendário vão de uma data à outra (0 = o mesmo dia). */
export function diasEntre(de: Date, ate: Date): number {
  return Math.round((new Date(ate).setHours(0, 0, 0, 0) - new Date(de).setHours(0, 0, 0, 0)) / 86_400_000);
}

/** "hoje, às 14h20", "ontem, às 9h", "27 de dezembro, à 1h05" (com o ano, se não for este). */
export function diaEHora(iso: string, agora = new Date()): string {
  const data = new Date(iso);
  const dias = diasEntre(data, agora);
  const hora = data.getHours();
  const minutos = data.getMinutes() ? String(data.getMinutes()).padStart(2, "0") : "";
  const dia =
    dias === 0
      ? "hoje"
      : dias === 1
        ? "ontem"
        : data.toLocaleDateString("pt-BR", {
            day: "numeric",
            month: "long",
            year: data.getFullYear() === agora.getFullYear() ? undefined : "numeric",
          });
  return `${dia}, ${hora < 2 ? "à" : "às"} ${hora}h${minutos}`;
}

/** O mesmo, no meio de uma frase: "foi hoje, às 14h20", "foi em 27 de dezembro, à 1h05". */
export function emDiaEHora(iso: string): string {
  return diaEHora(iso).replace(/^(?=\d)/, "em ");
}

// ---------- Tempo estimado ----------
// É uma estimativa: arredonda bem e fala "uns", "cerca de", nunca um número exato.

/** Minutos arredondados de um jeito natural: de 1 em 1 até 10, de 5 em 5 até 1 h, de 10 em 10 depois. */
function minutosArredondados(segundos: number): number {
  const minutos = segundos / 60;
  if (minutos < 10) return Math.max(1, Math.round(minutos));
  if (minutos < 60) return Math.round(minutos / 5) * 5;
  return Math.round(minutos / 10) * 10;
}

/** "menos de 1 min", "4 min", "1 h 20 min", "2 h" (sem o "uns"). 0 ou menos = "". */
export function duracaoCurta(segundos: number): string {
  if (!(segundos > 0)) return "";
  if (segundos < 60) return "menos de 1 min";
  const minutos = minutosArredondados(segundos);
  if (minutos < 60) return `${minutos} min`;
  const horas = Math.floor(minutos / 60);
  const resto = minutos % 60;
  return resto ? `${horas} h ${resto} min` : `${horas} h`;
}

/** "menos de 1 min", "uns 4 min", "uns 1 h 20 min", "cerca de 2 h". 0 ou menos = "". */
export function duracaoAmigavel(segundos: number): string {
  const curta = duracaoCurta(segundos);
  if (!curta || segundos < 60) return curta;
  return curta.endsWith(" h") || curta === "1 min" ? `cerca de ${curta}` : `uns ${curta}`;
}

/** "por volta das 15h20", "por volta da 1h", "por volta do meio-dia", "amanhã por volta das 9h". */
export function horaPrevista(segundos: number, agora = new Date()): string {
  const fim = new Date(agora.getTime() + Math.max(0, segundos) * 1000);
  // De 5 em 5 minutos (de 10 em 10 quando falta mais de 1 h): é uma estimativa.
  const passo = segundos > 3600 ? 10 : 5;
  fim.setMinutes(Math.round(fim.getMinutes() / passo) * passo, 0, 0);
  const h = fim.getHours();
  const m = fim.getMinutes();
  const minutos = m ? String(m).padStart(2, "0") : "";
  const hora =
    h === 12 && !m ? "do meio-dia" : h === 0 && !m ? "da meia-noite" : `${h === 1 ? "da" : "das"} ${h}h${minutos}`;
  const dias = diasEntre(agora, fim);
  const dia = dias === 0 ? "" : dias === 1 ? "amanhã " : `daqui a ${dias} dias, `;
  return `${dia}por volta ${hora}`;
}

/** "faltam uns 3 min", "falta menos de 1 min", "falta cerca de 1 h". 0 ou menos = "quase pronto". */
export function textoFalta(segundos: number): string {
  const duracao = duracaoAmigavel(segundos);
  if (!duracao) return "quase pronto";
  const singular = segundos < 60 || duracao === "cerca de 1 min" || duracao === "cerca de 1 h";
  return `${singular ? "falta" : "faltam"} ${duracao}`;
}

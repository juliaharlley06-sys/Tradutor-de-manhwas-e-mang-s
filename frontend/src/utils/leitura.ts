// As palavras da lista de leitura: onde ela está em cada obra, o que falta e o que dá para fazer agora.
// O que vem do catálogo é aproximado, e a frase sempre diz isso ("uns 27"). O que o app não sabe não aparece.
import type { CapitulosDaLista, Faixa, LeituraDaObra, ObraResumo, Situacao } from "../api/tipos";
import { formatarNumero } from "./formatar";

/** As partes da lista, na ordem em que aparecem. */
export const PARTES: { valor: Situacao; titulo: string; explicacao: string }[] = [
  { valor: "lendo", titulo: "Lendo", explicacao: "Ainda tem capítulo para ler." },
  { valor: "em_dia", titulo: "Em dia", explicacao: "Você leu tudo o que já saiu." },
  { valor: "quero_ler", titulo: "Quero ler", explicacao: "Para começar qualquer dia." },
  { valor: "terminei", titulo: "Terminei", explicacao: "Você leu até o fim." },
  { valor: "tempo", titulo: "Dei um tempo", explicacao: "Parada por enquanto." },
];

/** As que ela pode escolher (as outras duas, o app descobre sozinho). */
export const PARTES_DELA = ["quero_ler", "terminei", "tempo"] as const;

export const nomeDaParte = (situacao: Situacao) => PARTES.find((p) => p.valor === situacao)!.titulo;

const ESTADOS = {
  completa: "completa",
  em_andamento: "em andamento",
  em_pausa: "em pausa",
  cancelada: "cancelada",
} as const;

type EstadoDaObra = keyof typeof ESTADOS;

/** Se a obra já terminou de sair: o que o catálogo diz ou, sem ele, o que ela contou. null = ninguém sabe. */
export function estadoDaObra({ catalogo, completa }: LeituraDaObra): EstadoDaObra | null {
  if (catalogo) return catalogo.estado;
  return completa === null ? null : completa ? "completa" : "em_andamento";
}

/** "completa", "em andamento"… Se ainda falta sair em inglês, a completa é só no original. */
export function nomeDoEstado(l: LeituraDaObra): string | null {
  const estado = estadoDaObra(l);
  if (estado === null) return null;
  return estado === "completa" && l.total_no_original ? "completa no original" : ESTADOS[estado];
}

/** Quantos capítulos há no original e ainda não saíram em inglês. null = nada a dizer. */
export function noOriginal(l: LeituraDaObra): string | null {
  if (!l.total_no_original) return null;
  const total = uns(l.total_no_original);
  const emIngles = l.ultimo_lancado ? uns(l.ultimo_lancado) : null;
  if (!l.completa) return `No original já saíram ${total}${emIngles ? `; em inglês, ${emIngles}` : ""}.`;
  const sairam = emIngles ? ` Em inglês saíram ${emIngles}.` : "";
  return `No original ela já ${estadoDaObra(l) === "cancelada" ? "parou" : "terminou"}, com ${total} capítulos.${sairam}`;
}

/** "o 10", "o 26 e o 27", "do 25 ao 32" (o número não se separa do "o" no fim da linha). */
export function faixaPorExtenso({ de, ate }: Faixa): string {
  const [a, b] = [`\u00a0${formatarNumero(de)}`, `\u00a0${formatarNumero(ate)}`];
  if (de === ate) return `o${a}`;
  return ate - de === 1 ? `o${a} e o${b}` : `do${a} ao${b}`;
}

/** "do 5 ao 10" ou, se não são seguidos, "6 capítulos". */
export function quaisCapitulos({ de, ate, quantos }: CapitulosDaLista): string {
  if (quantos === 1 || Math.floor(ate) - Math.ceil(de) + 1 === quantos) return faixaPorExtenso({ de, ate });
  return `${quantos} capítulos`;
}

/** "a", "a e b", "a, b e c". */
export const juntar = (partes: string[]) =>
  partes.length < 2 ? partes.join("") : `${partes.slice(0, -1).join(", ")} e ${partes[partes.length - 1]}`;

/** Os que faltam no meio: "falta o 26", "faltam o 26 e o 27", "falta do 25 ao 32", "faltam o 5 e do 10 ao 12". */
export function buracos(faltando: Faixa[]): string | null {
  if (faltando.length === 0) return null;
  const verbo = faltando.length === 1 && faltando[0].ate - faltando[0].de !== 1 ? "falta" : "faltam";
  const ditos = faltando.slice(0, 3).map(faixaPorExtenso);
  return `${verbo} ${juntar(faltando.length > 3 ? [...ditos, "outros"] : ditos)}`;
}

/** "uns 27", "mais ou menos 1": o número do catálogo nunca é exato. */
export const uns = (quantos: number) =>
  Math.floor(quantos) === 1 ? "mais ou menos 1" : `uns ${formatarNumero(Math.floor(quantos))}`;

/** O app acha que ela leu até ali, mas ela ainda não disse: antes de qualquer outra coisa, vale confirmar. */
export const ePalpite = (l: LeituraDaObra) => l.lido_ate !== null && !l.lido_ate_confirmado && !l.com_ela;

// Os três pontos de "Li até..." são três mesmo: nesta letra, o sinal "…" fica no meio da linha e parece o "⋯" do menu.
/** Quanto ela já leu. null = não começou (e ainda não trouxe nada para começar). */
export function ateOndeLeu(l: LeituraDaObra): string | null {
  if (l.lido_ate === null) return l.ultimo_no_app === null ? null : "Ainda não começou";
  const numero = formatarNumero(l.lido_ate);
  if (!l.lido_ate_confirmado) return `Deve ter lido até o ${numero}`;
  if (l.situacao === "terminei" && l.faltam_ler === 0) return `Leu até o fim, no ${numero}`;
  if (l.situacao === "em_dia" && l.ultimo_lancado !== null) return `Leu até o ${numero}, o último que saiu`;
  return `Leu até o ${numero}`;
}

/** O que já está aqui ou com ela e o que falta, em pedaços curtos. `naFila`: capítulos desta obra esperando a vez. */
export function oQueTem(l: LeituraDaObra, naFila = 0): string[] {
  const pedacos: string[] = [];
  if (l.com_ela) pedacos.push(`${quaisCapitulos(l.com_ela)} com você`);
  if (l.para_baixar) {
    const prontos = `${l.para_baixar.quantos} ${l.para_baixar.quantos === 1 ? "pronto" : "prontos"}`;
    pedacos.push(ePalpite(l) ? `${prontos} aqui` : `${prontos} para baixar`); // com palpite, ela pode já ter lido
  }
  const preparando = Math.min(naFila, l.em_preparo);
  if (preparando > 0) pedacos.push(`${preparando} na fila`);
  if (l.em_preparo > preparando) pedacos.push(`${l.em_preparo - preparando} ainda sem tradução`);
  const faltando = buracos(l.faltando);
  if (faltando) pedacos.push(faltando);
  if (l.faltam_no_site) {
    const quantos = uns(l.faltam_no_site);
    if (l.lido_ate === null && l.ultimo_no_app === null) pedacos.push(`${quantos} capítulos no site`);
    else pedacos.push(`${l.faltam_no_site === 1 ? "falta" : "faltam"} ${quantos} no site`);
  }
  return pedacos;
}

/** De 0 a 1: o que ela leu e o que já está aqui ou com ela (o resto ainda está no site). null = nada para mostrar. */
export function fracoesDaBarra(l: LeituraDaObra): { lido: number; aqui: number } | null {
  const total = Math.max(l.ultimo_lancado ?? 0, l.ultimo_no_app ?? 0, l.lido_ate ?? 0);
  const lidos = Math.max(0, l.lido_ate ?? 0);
  const aqui = (l.com_ela?.quantos ?? 0) + (l.para_baixar?.quantos ?? 0) + l.em_preparo;
  if (total <= 0 || lidos + aqui === 0) return null;
  const lido = Math.min(1, lidos / total);
  return { lido, aqui: Math.min(1 - lido, aqui / total) };
}

/**
 * O número que já vem escrito no "Li até…": o último que está com ela ou, sem ele, até onde o app acha que ela leu. Se ele
 * não acha nada, o último que está no app.
 */
export const lidoMaisProvavel = (l: LeituraDaObra) => l.com_ela?.ate ?? l.lido_ate ?? l.ultimo_no_app ?? 1;

/** O que o botão do site diz: o que ela vai procurar lá. */
export function oQueBuscar(l: LeituraDaObra): string {
  if (l.faltando.length === 1) return `Buscar ${faixaPorExtenso(l.faltando[0])}`;
  if (l.faltando.length > 1) return "Buscar os que faltam";
  if (l.lido_ate === null && l.ultimo_no_app === null) return "Buscar os capítulos";
  if (!l.faltam_no_site && l.ultimo_lancado !== null) return "Ver no site";
  return `Buscar do ${Math.floor(Math.max(l.ultimo_no_app ?? 0, l.lido_ate ?? 0)) + 1} em diante`;
}

/** A única ação que faz sentido agora para a obra (o resto fica no menu). null = nada a fazer. */
export type AcaoDaObra = "baixar" | "li" | "preparar" | "buscar" | "link" | "parecidas" | null;

export function acaoDaObra({ leitura: l }: ObraResumo): AcaoDaObra {
  if (l.situacao === "terminei") return l.catalogo ? "parecidas" : null;
  if (ePalpite(l)) return "li";
  if (l.para_baixar) return "baixar";
  if (l.com_ela) return "li";
  if (l.em_preparo > 0) return "preparar";
  return l.site_url ? "buscar" : "link";
}

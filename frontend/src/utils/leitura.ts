// As palavras da lista de leitura: onde ela está em cada obra, o que falta e o que dá para fazer agora.
// O que o app viu no site dela, ou na busca, é certo; o que vem do catálogo é aproximado, e a frase sempre diz isso
// ("uns 27"). O que o app não sabe não aparece.
import type {
  CapitulosDaLista,
  EstadoDaObra,
  Faixa,
  Idioma,
  LeituraDaObra,
  NovelDaObra,
  ObraResumo,
  OrdemDasPaginas,
  Situacao,
} from "../api/tipos";
import { formatarNumero, plural } from "./formatar";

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

const ESTADOS: Record<EstadoDaObra, string> = {
  completa: "completa",
  em_andamento: "em andamento",
  em_pausa: "em pausa",
  cancelada: "cancelada",
};

/** Se a obra já terminou de sair: o que o catálogo diz ou, sem ele, o que ela contou. null = ninguém sabe. */
export function estadoDaObra({ catalogo, completa }: LeituraDaObra): EstadoDaObra | null {
  if (catalogo) return catalogo.estado;
  return completa === null ? null : completa ? "completa" : "em_andamento";
}

/** "completa", "em andamento"… Se ainda há capítulos que ela não consegue pegar, a completa é só no original. */
export function nomeDoEstado(l: LeituraDaObra): string | null {
  const estado = estadoDaObra(l);
  if (estado === null) return null;
  return estado === "completa" && l.total_no_original ? "completa no original" : ESTADOS[estado];
}

/** Onde está o último que ela consegue pegar. */
const onde = ({ ultimo_de }: LeituraDaObra) =>
  ultimo_de === "portugues" ? "em português" : ultimo_de === "ingles" ? "em inglês" : "no site";

/** Quantos capítulos há no original e ainda não chegaram para ela. null = nada a dizer. */
export function noOriginal(l: LeituraDaObra): string | null {
  if (!l.total_no_original) return null;
  const total = uns(l.total_no_original);
  const la = l.ultimo_lancado ? oUltimo(l) : null;
  const ali = l.ultimo_de === "ela" || l.ultimo_de === "catalogo" ? "em inglês" : onde(l);
  if (!l.completa) return `No original já saíram ${total}${la ? `; ${ali}, ${la}` : ""}.`;
  const sairam = la ? ` ${maiuscula(ali)}, por enquanto, ${la}.` : "";
  return `No original ela já ${estadoDaObra(l) === "cancelada" ? "parou" : "terminou"}, com ${total} capítulos.${sairam}`;
}

export const maiuscula = (texto: string) => texto[0].toUpperCase() + texto.slice(1);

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

/** O mesmo, só pelos números. */
export const osCapitulos = (numeros: number[]) =>
  quaisCapitulos({ de: Math.min(...numeros), ate: Math.max(...numeros), quantos: numeros.length, ids: [] });

/** "nenhuma estrela", "1 estrela", "4 estrelas". */
export const nomeDaNota = (nota: number) => (nota === 0 ? "nenhuma estrela" : plural(nota, "estrela", "estrelas"));

const ESTADOS_DA_NOVEL: Record<EstadoDaObra, string> = {
  completa: "já terminou",
  em_andamento: "está em andamento",
  em_pausa: "está em pausa",
  cancelada: "foi cancelada",
};

/** Depois de "Inspirada em uma light novel": " que já terminou, com 14 volumes.", " que está em andamento, com 3 volumes até agora." */
export function sobreANovel({ estado, volumes, capitulos }: NovelDaObra): string {
  const tamanho = volumes
    ? plural(volumes, "volume", "volumes")
    : capitulos && `${capitulos.toLocaleString("pt-BR")} ${capitulos === 1 ? "capítulo" : "capítulos"}`;
  if (!estado && !tamanho) return ". O MangaUpdates não diz se ela já terminou.";
  const aindaSai = estado === "em_andamento" || estado === "em_pausa";
  const quanto = tamanho ? `${estado ? "," : ""} com ${tamanho}${aindaSai ? " até agora" : ""}` : "";
  const semVolumes = volumes ? "" : " O MangaUpdates não diz quantos volumes.";
  return `${estado ? ` que ${ESTADOS_DA_NOVEL[estado]}` : ""}${quanto}.${semVolumes}`;
}

const NO_IDIOMA: Record<Idioma, string> = { ja: "em japonês", ko: "em coreano", zh: "em chinês", en: "em inglês" };

/** "no original, em coreano" (sem o idioma, se ele não é um dos que o app conhece). */
export const noIdiomaDoOriginal = (idioma: Idioma | null) => `no original${idioma ? `, ${NO_IDIOMA[idioma]}` : ""}`;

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

/** Todos os prontos são de depois de um que falta no app. */
const faltaAntes = ({ faltando, para_baixar }: LeituraDaObra) =>
  faltando.length > 0 && para_baixar !== null && faltando[0].de < para_baixar.de;

/** "uns 27", "mais ou menos 1": o número do catálogo nunca é exato. */
export const uns = (quantos: number) =>
  Math.floor(quantos) === 1 ? "mais ou menos 1" : `uns ${formatarNumero(Math.floor(quantos))}`;

/** O último capítulo que ela consegue pegar: "38" ou, se quem disse foi o catálogo, "uns 38". */
export const oUltimo = ({ ultimo_lancado, ultimo_de }: LeituraDaObra) =>
  ultimo_de === "catalogo" ? uns(ultimo_lancado!) : formatarNumero(ultimo_lancado!);

/** Ela ainda não contou até onde leu. (Quando ela mesma baixa, já dá para saber; o que o app põe no iPad não diz nada.) */
export const semContar = (l: LeituraDaObra) => !l.lido_ate_confirmado && (!l.com_ela || l.no_ipad);

/** O app acha que ela leu até ali, mas ela ainda não disse: antes de qualquer outra coisa, vale confirmar. */
export const ePalpite = (l: LeituraDaObra) => l.lido_ate !== null && semContar(l);

// Os três pontos de "Li até..." são três mesmo: nesta letra, o sinal "…" fica no meio da linha e parece o "⋯" do menu.
/** Quanto ela já leu. null = não começou (e ainda não trouxe nada para começar). */
export function ateOndeLeu(l: LeituraDaObra): string | null {
  if (l.lido_ate === null) return l.ultimo_no_app === null ? null : "Ainda não começou";
  const numero = formatarNumero(l.lido_ate);
  if (!l.lido_ate_confirmado) return `Deve ter lido até o ${numero}`;
  if (l.situacao === "terminei" && l.faltam_ler === 0) return `Leu até o fim, no ${numero}`;
  if (l.situacao === "em_dia" && l.ultimo_lancado !== null) {
    if (l.ultimo_de === "portugues") return `Leu até o ${numero}, o último em português`;
    return `Leu até o ${numero}, ${l.trancados.length > 0 ? "o último grátis" : "o último que saiu"}`;
  }
  return `Leu até o ${numero}`;
}

/** O que já está aqui ou com ela e o que falta, em pedaços curtos. `naFila`: capítulos desta obra esperando a vez. */
export function oQueTem(l: LeituraDaObra, naFila = 0): string[] {
  const pedacos: string[] = [];
  if (l.com_ela) pedacos.push(`${quaisCapitulos(l.com_ela)} ${l.no_ipad ? "no seu iPad" : "com você"}`);
  if (l.a_caminho) pedacos.push(`${quaisCapitulos(l.a_caminho)} a caminho do iPad`);
  if (l.para_baixar) {
    const prontos = `${l.para_baixar.quantos} ${l.para_baixar.quantos === 1 ? "pronto" : "prontos"}`;
    // Com palpite, ela pode já ter lido.
    pedacos.push(ePalpite(l) || l.vao_sozinhos ? `${prontos} aqui` : `${prontos} para baixar`);
  }
  const preparando = Math.min(naFila, l.em_preparo);
  if (preparando > 0) pedacos.push(`${preparando} na fila`);
  if (l.em_preparo > preparando) pedacos.push(`${l.em_preparo - preparando} ainda sem tradução`);
  const faltando = buracos(l.faltando);
  if (faltando) pedacos.push(faltando);
  // Pela busca, uns podem vir em português, e os outros, só em inglês: o total é dos dois.
  const doisIdiomas = l.em_portugues > 0 && l.para_trazer > l.em_portugues;
  if (l.faltam_no_site) {
    const quantos = l.ultimo_de === "catalogo" ? uns(l.faltam_no_site) : formatarNumero(l.faltam_no_site);
    const umSo = l.faltam_no_site === 1;
    const ali = doisIdiomas && (l.ultimo_de === "portugues" || l.ultimo_de === "ingles") ? "" : ` ${onde(l)}`;
    if (l.lido_ate === null && l.ultimo_no_app === null) {
      pedacos.push(`${quantos} ${umSo ? "capítulo" : "capítulos"}${ali}`);
    } else pedacos.push(`${umSo ? "falta" : "faltam"} ${quantos}${ali}`);
  }
  if (l.em_portugues > 0 && (doisIdiomas || !l.faltam_no_site || l.ultimo_de !== "portugues")) {
    pedacos.push(`${l.em_portugues} já em português`);
  }
  return pedacos;
}

/** "O 39 já está lá, mas é pago." null = nenhum. */
export function pagos({ trancados }: LeituraDaObra): string | null {
  if (trancados.length === 0) return null;
  const quais = maiuscula(faixaPorExtenso({ de: trancados[0], ate: trancados[trancados.length - 1] }));
  return trancados.length === 1 ? `${quais} já está lá, mas é pago.` : `${quais} já estão lá, mas são pagos.`;
}

/** O que pode estar errado nas páginas de um capítulo, sem contar nada da história. */
export function duvidaDasPaginas({ motivo, quantas }: OrdemDasPaginas): string {
  const paginas = quantas === 1 ? "1 página" : `${quantas} páginas`;
  switch (motivo) {
    case "faltam":
      return `${quantas === 1 ? "parece que falta" : "parece que faltam"} ${paginas}`;
    case "soltas":
      return `${paginas} ${quantas === 1 ? "pode estar" : "podem estar"} fora do lugar`;
    case "nomes":
      return "as imagens vieram sem número no nome, e não sei se as páginas estão em ordem";
    default:
      return "as páginas parecem estar fora de ordem";
  }
}

/** De 0 a 1: o que ela leu e o que já está aqui ou com ela (o resto ainda está no site). null = nada para mostrar. */
export function fracoesDaBarra(l: LeituraDaObra): { lido: number; aqui: number } | null {
  const total = Math.max(l.ultimo_lancado ?? 0, l.ultimo_no_app ?? 0, l.lido_ate ?? 0);
  const lidos = Math.max(0, l.lido_ate ?? 0);
  const comEla = (l.com_ela?.quantos ?? 0) + (l.a_caminho?.quantos ?? 0);
  const aqui = comEla + (l.para_baixar?.quantos ?? 0) + l.em_preparo;
  if (total <= 0 || lidos + aqui === 0) return null;
  const lido = Math.min(1, lidos / total);
  return { lido, aqui: Math.min(1 - lido, aqui / total) };
}

/**
 * O número que já vem escrito no "Li até…": o último que ela baixou ou, sem ele, até onde o app acha que ela leu. Se ele não
 * acha nada, o último que está no app. (No iPad há sempre vários esperando por ela: aí, o próximo que ela ia ler.)
 */
export function lidoMaisProvavel(l: LeituraDaObra): number {
  if (l.com_ela && !ePalpite(l)) return l.no_ipad ? l.com_ela.de : l.com_ela.ate;
  return l.lido_ate ?? l.ultimo_no_app ?? 1;
}

/** O que o botão do site diz: o que ela vai procurar lá. */
export function oQueBuscar(l: LeituraDaObra): string {
  if (l.faltando.length === 1) return `Buscar ${faixaPorExtenso(l.faltando[0])}`;
  if (l.faltando.length > 1) return "Buscar os que faltam";
  if (l.lido_ate === null && l.ultimo_no_app === null) return "Buscar os capítulos";
  if (!l.faltam_no_site && l.ultimo_lancado !== null) return "Ver no site";
  const proximo = Math.floor(Math.max(l.ultimo_no_app ?? 0, l.lido_ate ?? 0)) + 1;
  if (l.ultimo_de !== "site") return `Buscar do ${proximo} em diante`;
  return `Buscar ${faixaPorExtenso({ de: Math.min(proximo, l.ultimo_lancado!), ate: l.ultimo_lancado! })}`;
}

/** A única ação que faz sentido agora para a obra (o resto fica no menu). null = nada a fazer. */
export type AcaoDaObra = "baixar" | "li" | "preparar" | "trazer" | "buscar" | "link" | "parecidas" | null;

export function acaoDaObra({ leitura: l, onde_buscar }: ObraResumo): AcaoDaObra {
  if (l.situacao === "terminei") return l.catalogo ? "parecidas" : null;
  if (ePalpite(l)) return "li";
  // Se o próximo que ela ia ler falta aqui, antes dos seguintes vale ir buscar.
  const buscarAntes = (l.site_url !== null || onde_buscar !== null) && faltaAntes(l);
  if (l.para_baixar && !l.vao_sozinhos && !buscarAntes) return "baixar";
  if (l.com_ela || l.a_caminho) return "li";
  if (l.em_preparo > 0) return "preparar";
  // O que o app traz sozinho, ela não precisa baixar.
  const pelaBusca = l.para_trazer > 0 || l.ultimo_de === "portugues" || l.ultimo_de === "ingles" || !l.site_url;
  if (onde_buscar && pelaBusca) return "trazer";
  return l.site_url ? "buscar" : "link";
}

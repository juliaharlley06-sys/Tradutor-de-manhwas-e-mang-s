// O que o Mochi tem para contar, do mais importante para o menos: a estreia da lista, a pergunta "já leu?", um arquivo da
// pasta que não entrou, capítulo novo no site, o que chegou pela pasta e a fila. Ele diz um por vez; depois da resposta, vem
// o próximo.
import { useState, type ReactNode } from "react";
import { useAbrirPasta, useAindaNaoLi, useFila, useNovidadeVista, useObras, usePastaAutomatica } from "../api/consultas";
import type { ChegouNaPasta, Fila, ObraResumo, PastaAutomatica } from "../api/tipos";
import { formatarNumero, horaPrevista, plural, textoFalta } from "../utils/formatar";
import { faixaPorExtenso, quaisCapitulos } from "../utils/leitura";
import { useAnotar } from "../utils/useAnotar";
import { avisarErro } from "./AvisoApagado";
import type { Janela } from "./JanelasDaObra";
import type { HumorMascote } from "./Mascote";

export interface BotaoDoRecado {
  rotulo: string;
  aoClicar?: () => void;
  /** Leva a uma tela do app. */
  para?: string;
  /** Abre um site em outra aba. */
  site?: string;
  principal?: boolean;
}

export interface Recado {
  /** Um recado diferente tem outra chave. */
  chave: string;
  humor: HumorMascote;
  texto: ReactNode;
  botoes?: BotaoDoRecado[];
}

const Forte = ({ children }: { children: ReactNode }) => <strong className="font-medium">{children}</strong>;
export const Carinha = () => <span className="whitespace-nowrap">( ˶ᵔ ᵕ ᵔ˶ )</span>;

/** Os que ela já leu e fechou com "Ok". Ficam na memória: some ao fechar a aba. */
const fechados = new Set<string>();

const soLetras = (texto: string) => texto.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");

/** O arquivo que não entrou. null = o problema é da pasta da obra (com imagens soltas), e não de um arquivo. */
export const arquivoDoProblema = ({ nome, obra_titulo }: PastaAutomatica["problemas"][number]) =>
  soLetras(obra_titulo).startsWith(soLetras(nome)) ? null : nome;

const chaveDaChegada = (c: ChegouNaPasta) => `chegou:${c.nome}:${c.quando}`;

/** As obras com capítulos no app e que ela ainda não disse até onde leu. */
export const faltaContar = (obras: ObraResumo[]) =>
  obras.filter((obra) => obra.total_capitulos > 0 && !obra.leitura.lido_ate_confirmado);

/**
 * Os recados de agora, na ordem. Vazio = nada para contar (o Mochi cumprimenta). `aoContar`: ela quer dizer até onde leu
 * cada obra, uma depois da outra.
 */
export function useRecados(
  aoAbrir: (janela: Janela, obraId: number) => void,
  aoContar: () => void,
): { recados: Recado[]; ocupado: boolean } {
  const obras = useObras().data ?? [];
  const pasta = usePastaAutomatica().data;
  const fila = useFila().data;
  const { liAte, ocupado } = useAnotar();
  const ainda = useAindaNaoLi();
  const vista = useNovidadeVista();
  const abrirPasta = useAbrirPasta();
  const [, atualizar] = useState(0);

  const fechar = (...chaves: string[]) => {
    chaves.forEach((chave) => fechados.add(chave));
    atualizar((n) => n + 1);
  };

  // Ela já lia antes de a lista existir, e o app não sabe nada disso: sem contar, ele ofereceria o que ela já leu.
  const estreia: Recado[] =
    faltaContar(obras).length > 0 && !obras.some((o) => o.leitura.lido_ate_confirmado || o.leitura.com_ela)
      ? [
          {
            chave: "estreia",
            humor: "feliz",
            texto: <>Agora eu cuido da sua lista de leitura ♡ Me conta até onde você leu cada obra?</>,
            botoes: [
              { rotulo: "Contar", principal: true, aoClicar: aoContar },
              { rotulo: "Agora não", aoClicar: () => fechar("estreia") },
            ],
          },
        ]
      : [];

  const perguntas = obras
    .filter((obra) => obra.leitura.perguntar && obra.leitura.com_ela)
    .map((obra): Recado => {
      const comEla = obra.leitura.com_ela!;
      const umSo = comEla.quantos === 1;
      return {
        chave: `leu:${obra.id}:${comEla.ate}`,
        humor: "feliz",
        texto: (
          <>
            Você baixou <Forte>{obra.titulo}</Forte>, {quaisCapitulos(comEla)}. Já leu?
          </>
        ),
        botoes: [
          {
            rotulo: umSo ? "Já li ♡" : "Li tudo ♡",
            principal: true,
            aoClicar: () => liAte(obra, comEla.ate).catch(avisarErro),
          },
          ...(umSo ? [] : [{ rotulo: "Li até...", aoClicar: () => aoAbrir("li", obra.id) }]),
          { rotulo: "Ainda não", aoClicar: () => ainda.mutate(obra.id, { onError: avisarErro }) },
        ],
      };
    });

  const problemas = (pasta?.problemas ?? []).map(
    (p): Recado => ({
      chave: `problema:${p.obra_id}:${p.nome}:${p.mensagem}`,
      humor: "preocupado",
      texto: arquivoDoProblema(p) ? (
        <>
          Na pasta de <Forte>{p.obra_titulo}</Forte>, não consegui trazer “{p.nome}”. {p.mensagem}
        </>
      ) : (
        <>
          Olhei a pasta de <Forte>{p.obra_titulo}</Forte>. {p.mensagem}
        </>
      ),
      botoes: [
        { rotulo: "Abrir a pasta", principal: true, aoClicar: () => abrirPasta.mutate(p.obra_id, { onError: avisarErro }) },
        { rotulo: "Entendi", aoClicar: () => fechar(`problema:${p.obra_id}:${p.nome}:${p.mensagem}`) },
      ],
    }),
  );

  const novidades = obras
    .filter((obra) => obra.leitura.novidade)
    .map((obra): Recado => {
      const { novidade, site_url } = obra.leitura;
      const jaVi = () => vista.mutate(obra.id, { onError: avisarErro });
      return {
        chave: `saiu:${obra.id}:${novidade!.ate}`,
        humor: "feliz",
        texto: (
          <>
            Saiu capítulo novo de <Forte>{obra.titulo}</Forte>: {faixaPorExtenso(novidade!)} ✦
          </>
        ),
        botoes: [
          site_url
            ? { rotulo: "Ir ao site", principal: true, site: site_url, aoClicar: jaVi }
            : { rotulo: "Colocar o link do site", aoClicar: () => aoAbrir("link", obra.id) },
          { rotulo: "Já vi", aoClicar: jaVi },
        ],
      };
    });

  const chegadas = doQueChegou(pasta?.recentes ?? [], fila, fechar);
  const recados = [...estreia, ...perguntas, ...problemas, ...novidades, ...chegadas];
  const daFila = recadoDaFila(fila, obras, aoAbrir);
  if (daFila) recados.push(daFila);

  return {
    recados: recados.filter((recado) => !fechados.has(recado.chave)),
    ocupado: ocupado || ainda.isPending || vista.isPending,
  };
}

/** Os capítulos que entraram pela pasta e ainda estão na fila, e os que já estavam no app. Uma obra por recado. */
function doQueChegou(recentes: ChegouNaPasta[], fila: Fila | undefined, fechar: (...chaves: string[]) => void): Recado[] {
  const naFila = new Set(fila?.itens.map((item) => item.capitulo_id));
  const grupos = new Map<string, ChegouNaPasta[]>();
  for (const chegada of recentes) {
    if (fechados.has(chaveDaChegada(chegada))) continue;
    if (chegada.estado === "problema" || (chegada.estado === "entrou" && !naFila.has(chegada.capitulo_id!))) continue;
    const grupo = `${chegada.obra_id}:${chegada.estado}`;
    grupos.set(grupo, [...(grupos.get(grupo) ?? []), chegada]);
  }
  return [...grupos].map(([grupo, chegadas]): Recado => {
    const { obra_titulo, estado } = chegadas[0];
    const numeros = chegadas.map((c) => c.numero);
    const quais = quaisCapitulos({
      de: Math.min(...numeros),
      ate: Math.max(...numeros),
      quantos: numeros.length,
      ids: [],
    });
    const ok = { rotulo: "Ok", aoClicar: () => fechar(...chegadas.map(chaveDaChegada)) };
    return {
      chave: `${grupo}:${chegadas.length}`,
      humor: "feliz",
      texto:
        estado === "entrou" ? (
          <>
            {numeros.length === 1 ? "Chegou" : "Chegaram"} pela pasta: <Forte>{obra_titulo}</Forte>, {quais}. Já{" "}
            {numeros.length === 1 ? "está" : "estão"} na fila ♡
          </>
        ) : (
          <>
            Você pôs na pasta de <Forte>{obra_titulo}</Forte> {quais}, mas {numeros.length === 1 ? "ele" : "eles"} já{" "}
            {numeros.length === 1 ? "estava" : "estavam"} aqui. Não mudei nada.
          </>
        ),
      botoes: estado === "entrou" ? [{ rotulo: "Ver a fila", para: "/fila" }, ok] : [ok],
    };
  });
}

/** O capítulo sendo preparado, os que esperam a vez ou o que acabou de ficar pronto (se ela ainda não o baixou). */
function recadoDaFila(
  fila: Fila | undefined,
  obras: ObraResumo[],
  aoAbrir: (janela: Janela, obraId: number) => void,
): Recado | null {
  if (!fila) return null;
  const processando = fila.itens.find((item) => item.estado === "processando");
  const esperando = fila.itens.filter((item) => item.estado === "esperando").length;
  const total = fila.segundos_total;
  const quando = total > 0 ? ` Tudo pronto ${horaPrevista(total)}.` : "";
  const verFila = [{ rotulo: "Ver a fila", para: "/fila" }];

  if (processando) {
    return {
      chave: "fila",
      humor: "pensando",
      texto: (
        <>
          Estou preparando o <Forte>capítulo {formatarNumero(processando.numero)}</Forte> de{" "}
          <Forte>{processando.obra_titulo}</Forte>
          {esperando > 0
            ? ` e tenho mais ${plural(esperando, "capítulo", "capítulos")} na fila.${quando}`
            : ` (${textoFalta(processando.segundos_estimados)}).`}
        </>
      ),
      botoes: verFila,
    };
  }
  if (esperando > 0) {
    return {
      chave: "fila",
      humor: "feliz",
      texto: (
        <>
          Tenho {plural(esperando, "capítulo", "capítulos")} esperando na fila.{quando}
        </>
      ),
      botoes: verFila,
    };
  }
  const recente = fila.recentes[0];
  const paraBaixar = obras.find((obra) => obra.id === recente?.obra_id)?.leitura.para_baixar;
  if (recente?.estado === "concluida" && paraBaixar?.ids.includes(recente.capitulo_id)) {
    return {
      chave: `pronto:${recente.capitulo_id}`,
      humor: "feliz",
      texto: (
        <>
          O <Forte>capítulo {formatarNumero(recente.numero)}</Forte> de <Forte>{recente.obra_titulo}</Forte> ficou pronto!{" "}
          <Carinha />
        </>
      ),
      botoes: [
        {
          rotulo: paraBaixar.quantos === 1 ? "Baixar" : `Baixar os ${paraBaixar.quantos} novos`,
          principal: true,
          aoClicar: () => aoAbrir("baixar", recente.obra_id),
        },
      ],
    };
  }
  return null;
}

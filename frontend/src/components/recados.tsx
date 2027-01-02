// O que o Mochi tem para contar, do mais importante para o menos: a estreia da lista, o iPad, a pergunta "já leu?", a
// nota da obra que ela terminou, um arquivo da pasta que não entrou, um capítulo da busca que não veio, páginas em dúvida,
// capítulo novo no site, o que chegou, o que está vindo e a fila. Ele diz um por vez; depois da resposta, vem o próximo.
import { useState, type ReactNode } from "react";
import {
  useAbrirPasta,
  useAindaNaoLi,
  useFila,
  useNoIpad,
  useNovidadeVista,
  useObras,
  useOpcoes,
  usePastaAutomatica,
  useTrazendo,
} from "../api/consultas";
import type { CapituloQueChegou, ChegouNaPasta, Fila, ObraResumo, PastaAutomatica, Trazendo } from "../api/tipos";
import { formatarNumero, horaPrevista, plural, textoFalta } from "../utils/formatar";
import { duvidaDasPaginas, faixaPorExtenso, osCapitulos, quaisCapitulos, semContar } from "../utils/leitura";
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
  /** A obra para ela dar as estrelas ali mesmo, entre o texto e os botões. */
  estrelas?: ObraResumo;
  botoes?: BotaoDoRecado[];
}

const Forte = ({ children }: { children: ReactNode }) => <strong className="font-medium">{children}</strong>;
export const Carinha = () => <span className="whitespace-nowrap">( ˶ᵔ ᵕ ᵔ˶ )</span>;

const DE_VEZ = "tradutor.recadosVistos";

/** Os que ela fechou e não voltam mais. */
function fechadosDeVez(): string[] {
  try {
    return JSON.parse(localStorage.getItem(DE_VEZ) ?? "[]") as string[];
  } catch {
    return []; // navegador sem acesso ao armazenamento
  }
}

/** Os que ela já leu e fechou com "Ok": esses só voltam, se ainda valerem, quando ela abrir o app de novo. */
const fechados = new Set<string>(fechadosDeVez());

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
  const ipad = useNoIpad().data;
  const trazendo = useTrazendo().data;
  const pastaLigada = useOpcoes().data?.pasta_automatica !== false;
  const { liAte, ocupado } = useAnotar();
  const ainda = useAindaNaoLi();
  const vista = useNovidadeVista();
  const abrirPasta = useAbrirPasta();
  const [, atualizar] = useState(0);

  const fechar = (...chaves: string[]) => {
    chaves.forEach((chave) => fechados.add(chave));
    atualizar((n) => n + 1);
  };
  const fecharDeVez = (chave: string) => {
    try {
      localStorage.setItem(DE_VEZ, JSON.stringify([...fechadosDeVez(), chave]));
    } catch {
      // sem armazenamento: o recado volta quando ela abrir o app de novo
    }
    fechar(chave);
  };

  // Ela já lia antes de a lista existir, e o app não sabe nada disso: sem contar, ele ofereceria o que ela já leu.
  const estreia: Recado[] =
    faltaContar(obras).length > 0 && obras.every((obra) => semContar(obra.leitura))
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

  const doIpad: Recado[] = ipad?.problema
    ? [
        {
          chave: `ipad:${ipad.problema}`,
          humor: "preocupado",
          texto: <>Os capítulos não estão indo para o iPad. {ipad.problema}</>,
          botoes: [{ rotulo: "Entendi", aoClicar: () => fechar(`ipad:${ipad.problema}`) }],
        },
      ]
    : ipad && ipad.capitulos > ipad.subindo // algum já chegou
      ? [
          {
            chave: "ipad",
            humor: "feliz",
            texto: (
              <>
                Agora os capítulos prontos vão sozinhos para o seu iPad&nbsp;♡ Lá, abra o app <Forte>Arquivos</Forte>, entre
                em <Forte>iCloud Drive</Forte> e procure a pasta <Forte>Mangá Lab</Forte>.
              </>
            ),
            botoes: [
              { rotulo: "Entendi", principal: true, aoClicar: () => fecharDeVez("ipad") },
              { rotulo: "Saber mais", para: "/configuracoes" },
            ],
          },
        ]
      : [];

  const perguntas = obras
    .filter((obra) => obra.leitura.perguntar && obra.leitura.com_ela)
    .map((obra): Recado => {
      const { com_ela, no_ipad } = obra.leitura;
      const comEla = com_ela!;
      const umSo = comEla.quantos === 1;
      // No iPad há sempre vários de uma vez: quase nunca ela leu todos.
      const liTudo = {
        rotulo: umSo ? "Já li ♡" : "Li tudo ♡",
        principal: umSo || !no_ipad,
        aoClicar: () => liAte(obra, comEla.ate).catch(avisarErro),
      };
      const liUmaParte = { rotulo: "Li até...", principal: no_ipad, aoClicar: () => aoAbrir("li", obra.id) };
      return {
        chave: `leu:${obra.id}:${comEla.ate}`,
        humor: "feliz",
        texto: no_ipad ? (
          <>
            <Forte>{obra.titulo}</Forte> está no seu iPad, {quaisCapitulos(comEla)}. {umSo ? "Já leu?" : "Já leu algum?"}
          </>
        ) : (
          <>
            Você baixou <Forte>{obra.titulo}</Forte>, {quaisCapitulos(comEla)}. Já leu?
          </>
        ),
        botoes: [
          ...(umSo ? [liTudo] : no_ipad ? [liUmaParte, liTudo] : [liTudo, liUmaParte]),
          { rotulo: "Ainda não", aoClicar: () => ainda.mutate(obra.id, { onError: avisarErro }) },
        ],
      };
    });

  const notas = obras
    .filter((obra) => obra.leitura.situacao === "terminei" && obra.nota === null)
    .map(
      (obra): Recado => ({
        chave: `nota:${obra.id}`,
        humor: "feliz",
        texto: (
          <>
            Você terminou <Forte>{obra.titulo}</Forte> ♡ Quantas estrelas ela merece?
          </>
        ),
        estrelas: obra,
        // Não insiste: as estrelas continuam na página da obra.
        botoes: [{ rotulo: "Agora não", aoClicar: () => fecharDeVez(`nota:${obra.id}`) }],
      }),
    );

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

  const duvidas = obras.flatMap((obra) =>
    obra.leitura.em_duvida.map((capitulo): Recado => {
      const { site_url } = obra.leitura;
      const chave = `duvida:${capitulo.id}`;
      return {
        chave,
        humor: "preocupado",
        texto: (
          <>
            No <Forte>capítulo {formatarNumero(capitulo.numero)}</Forte> de <Forte>{obra.titulo}</Forte>,{" "}
            {duvidaDasPaginas(capitulo.ordem)}. Se você baixar de novo e{" "}
            {pastaLigada ? "puser na pasta da obra" : "importar aqui"}, eu troco sozinho.
          </>
        ),
        botoes: [
          ...(site_url ? [{ rotulo: "Ir ao site", principal: true, site: site_url }] : []),
          ...(pastaLigada
            ? [{ rotulo: "Abrir a pasta", aoClicar: () => abrirPasta.mutate(obra.id, { onError: avisarErro }) }]
            : []),
          { rotulo: "Entendi", aoClicar: () => fecharDeVez(chave) },
        ],
      };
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
  const recados = [
    ...estreia,
    ...doIpad,
    ...perguntas,
    ...notas,
    ...problemas,
    ...naoVieram(trazendo, obras, fechar),
    ...duvidas,
    ...novidades,
    ...chegadas,
    ...chegaramEmPortugues(trazendo, fila, fechar),
    ...vindoDaBusca(trazendo, obras),
  ];
  const daFila = recadoDaFila(fila, trazendo, obras, aoAbrir, fechar);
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
    const quais = osCapitulos(numeros);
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

const verAObra = (obraId: number) => ({ rotulo: "Ver a obra", principal: true, para: `/obras/${obraId}` });

/** Os capítulos da busca que não deram certo. Uma obra por recado. */
function naoVieram(trazendo: Trazendo | undefined, obras: ObraResumo[], fechar: (chave: string) => void): Recado[] {
  return obras.flatMap((obra): Recado[] => {
    const erros = (trazendo?.pedidos ?? []).filter((p) => p.obra_id === obra.id && p.estado === "erro");
    if (erros.length === 0) return [];
    const numeros = erros.map((p) => p.numero);
    const chave = `nao-veio:${obra.id}:${numeros.join()}`;
    return [
      {
        chave,
        humor: "preocupado",
        texto: (
          <>
            Não consegui trazer {osCapitulos(numeros)} de <Forte>{obra.titulo}</Forte>. {erros[0].mensagem}
          </>
        ),
        botoes: [verAObra(obra.id), { rotulo: "Entendi", aoClicar: () => fechar(chave) }],
      },
    ];
  });
}

const chaveDoPortugues = (c: CapituloQueChegou) => `em-portugues:${c.obra_id}:${c.numero}:${c.quando}`;

/**
 * Os que chegaram em português e já estão prontos, quando não há mais nenhum vindo da mesma obra. (Os em inglês ainda vão ser
 * traduzidos: quem conta é a fila.)
 */
function chegaramEmPortugues(
  trazendo: Trazendo | undefined,
  fila: Fila | undefined,
  fechar: (...chaves: string[]) => void,
): Recado[] {
  if (!trazendo || !fila) return [];
  const aindaVindo = new Set(trazendo.pedidos.filter((p) => p.estado !== "erro").map((p) => p.obra_id));
  const naFila = new Set(fila.itens.map((item) => `${item.obra_id}:${item.numero}`));
  const grupos = new Map<number, CapituloQueChegou[]>();
  for (const chegou of trazendo.chegaram) {
    if (!chegou.em_portugues || aindaVindo.has(chegou.obra_id) || fechados.has(chaveDoPortugues(chegou))) continue;
    grupos.set(chegou.obra_id, [...(grupos.get(chegou.obra_id) ?? []), chegou]);
  }
  return [...grupos].flatMap(([obraId, chegaram]): Recado[] => {
    if (chegaram.some((c) => naFila.has(`${obraId}:${c.numero}`))) return [];
    const umSo = chegaram.length === 1;
    return [
      {
        chave: `em-portugues:${obraId}:${chegaram.length}`,
        humor: "feliz",
        texto: (
          <>
            {umSo ? "Chegou" : "Chegaram"} em português: <Forte>{chegaram[0].obra_titulo}</Forte>,{" "}
            {osCapitulos(chegaram.map((c) => c.numero))}. Já {umSo ? "está pronto" : "estão prontos"} ♡
          </>
        ),
        botoes: [verAObra(obraId), { rotulo: "Ok", aoClicar: () => fechar(...chegaram.map(chaveDoPortugues)) }],
      },
    ];
  });
}

/** O capítulo da busca que está vindo e quantos vêm depois dele. */
function vindoDaBusca(trazendo: Trazendo | undefined, obras: ObraResumo[]): Recado[] {
  const pedidos = trazendo?.pedidos.filter((p) => p.estado !== "erro") ?? [];
  const obra = obras.find(({ id }) => id === pedidos[0]?.obra_id);
  if (!obra) return [];
  const depois = pedidos.length - 1;
  return [
    {
      chave: "vindo-da-busca",
      humor: "pensando",
      texto: (
        <>
          Estou trazendo o <Forte>capítulo {formatarNumero(pedidos[0].numero)}</Forte> de <Forte>{obra.titulo}</Forte> em{" "}
          {pedidos[0].em_portugues ? "português" : "inglês"}
          {depois > 0 && `, e depois dele ${depois === 1 ? "vem mais 1" : `vêm mais ${depois}`}`}.
        </>
      ),
      botoes: [{ ...verAObra(obra.id), principal: false }],
    },
  ];
}

/** O capítulo sendo preparado, os que esperam a vez ou o que acabou de ficar pronto (e vai para o iPad, se vai). */
function recadoDaFila(
  fila: Fila | undefined,
  trazendo: Trazendo | undefined,
  obras: ObraResumo[],
  aoAbrir: (janela: Janela, obraId: number) => void,
  fechar: (chave: string) => void,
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
  const leitura = obras.find((obra) => obra.id === recente?.obra_id)?.leitura;
  if (recente?.estado !== "concluida" || !leitura) return null;
  const jaContei = ({ em_portugues, obra_id, numero }: CapituloQueChegou) =>
    em_portugues && obra_id === recente.obra_id && numero === recente.numero;
  if (trazendo?.chegaram.some(jaContei)) return null;
  const { para_baixar, a_caminho, com_ela, no_ipad, vao_sozinhos } = leitura;
  const indo = a_caminho?.ids.includes(recente.capitulo_id);
  const noIpad = indo || (no_ipad && com_ela!.ids.includes(recente.capitulo_id));
  if (!noIpad && !para_baixar?.ids.includes(recente.capitulo_id)) return null;
  const chave = `${noIpad ? "no-ipad" : "pronto"}:${recente.capitulo_id}`;
  return {
    chave,
    humor: "feliz",
    texto: (
      <>
        O <Forte>capítulo {formatarNumero(recente.numero)}</Forte> de <Forte>{recente.obra_titulo}</Forte> ficou pronto
        {noIpad && (indo ? " e está indo para o seu iPad" : " e já está no seu iPad")}! <Carinha />
      </>
    ),
    botoes: noIpad || vao_sozinhos
      ? [{ rotulo: "Ok", aoClicar: () => fechar(chave) }]
      : [
          {
            rotulo: para_baixar!.quantos === 1 ? "Baixar" : `Baixar os ${para_baixar!.quantos} novos`,
            principal: true,
            aoClicar: () => aoAbrir("baixar", recente.obra_id),
          },
        ],
  };
}

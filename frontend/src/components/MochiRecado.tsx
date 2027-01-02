// O Mochi na tela principal: fica ao lado das obras (no celular, acima delas, menor) com um balão de fala. Ele conta uma
// coisa de cada vez (components/recados.tsx); sem nada para contar, dá um "bom dia". Clicar nele mostra outra dica.
import { useRef, useState, type ReactElement, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { mensagemDeErro } from "../api/cliente";
import { useEmPortugues, useMarcarAvisoLido, useOpcoes } from "../api/consultas";
import { ignorarCliqueDuplo } from "../utils/cliqueDuplo";
import { diaEHora } from "../utils/formatar";
import { Botao, classesBotao } from "./Botao";
import { AvisoErro } from "./Dialogo";
import { DarEstrelas } from "./Estrelas";
import { IconeSair } from "./Icones";
import type { Janela } from "./JanelasDaObra";
import { Estrelinha, Mascote } from "./Mascote";
import { Carinha, useRecados, type BotaoDoRecado, type Recado } from "./recados";

const Forte = ({ children }: { children: ReactNode }) => <strong className="font-medium">{children}</strong>;

const DICA_DA_PASTA = (
  <>
    Cada obra tem uma pasta sua: o capítulo que você salvar nela entra aqui sozinho. Para achar, clique no{" "}
    <Forte>⋯</Forte> da obra e em <Forte>Abrir a pasta</Forte>.
  </>
);

const DICA_DO_IPAD = (
  <>Me conta até onde você leu: o que já foi lido sai do iPad, e os próximos entram no lugar.</>
);

const DICA_DO_PORTUGUES = (
  <>
    Nem sempre precisa traduzir: na página da obra, clique em <Forte>Buscar em português</Forte> e veja os capítulos que já
    existem ♡
  </>
);

const DICAS: ReactNode[] = [
  DICA_DO_PORTUGUES,
  DICA_DA_PASTA,
  <>Os sites de onde você pega os capítulos ficam em <Forte>Sites</Forte>, lá em cima. Dá para acrescentar outros ♡</>,
  DICA_DO_IPAD,
  <>O que você lê vai sozinho para o <Forte>Diário</Forte>, lá em cima. Dá até para carimbar o dia ♡</>,
  <>Na página da obra, o botão <Forte>Processar</Forte> faz tudo sozinho: lê, traduz, limpa e escreve nos balões.</>,
  <>Quer uma capa mais bonita? Na página da obra, clique em <Forte>Trocar capa</Forte> ♡</>,
  <>Para trazer vários capítulos de uma vez, use <Forte>Importar capítulo</Forte> e escolha <Forte>Vários capítulos</Forte>.</>,
  <>Pode fechar o app no meio: a fila continua de onde parou quando você abrir de novo.</>,
  <>Apagou algo sem querer? Fica guardado por 30 dias: dá para devolver em <Forte>Configurações</Forte>.</>,
  <>Estou torcendo pela sua leitura de hoje <Carinha /></>,
];

function saudacao(agora: Date): Recado {
  const hora = agora.getHours();
  if (hora < 5) {
    return { chave: "oi", humor: "dormindo", texto: <>Já é tarde... Uma última leitura e depois descanse, tá? ♡</> };
  }
  const oi = hora < 12 ? "Bom dia" : hora < 18 ? "Boa tarde" : "Boa noite";
  return { chave: "oi", humor: "feliz", texto: <>{oi}! Que bom ver você. Já escolheu o que vai ler hoje? ♡</> };
}

/** O adesivo com o nome, embaixo dele. */
const NomeDoMochi = () => (
  <span
    aria-hidden="true"
    className="pointer-events-none absolute -bottom-1 left-1/2 -translate-x-1/2 -rotate-3 rounded-lg border-2 border-white bg-pessego px-2 font-fofa text-sm leading-tight font-bold text-espresso shadow-suave lg:text-base"
  >
    Mochi
  </span>
);

/**
 * A biblioteca estava danificada quando o app abriu, e ele voltou sozinho para uma cópia de segurança (feita em `copia`).
 * O Mochi sai do cantinho dele para contar, até ela clicar em "Entendi".
 */
export function MochiRecuperou({ copia }: { copia: string }) {
  const lido = useMarcarAvisoLido();
  return (
    <section aria-labelledby="titulo-recuperada" className="flex max-w-3xl items-start gap-3 max-sm:flex-col sm:items-center sm:gap-6">
      <div className="relative shrink-0 max-sm:self-center">
        <Mascote tamanho={112} />
        <NomeDoMochi />
      </div>
      <div className="relative min-w-0 flex-1 rounded-[1.25rem] border border-borda bg-white px-5 pt-4 pb-5 shadow-suave sm:px-6">
        {/* A ponta do balão aponta para o Mochi (em cima no celular, à esquerda no computador) */}
        <span
          aria-hidden="true"
          className="absolute -top-[7px] left-1/2 size-3 -translate-x-1/2 rotate-45 border-t border-l border-borda bg-white sm:hidden"
        />
        <span
          aria-hidden="true"
          className="absolute top-1/2 -left-[7px] hidden size-3 -translate-y-1/2 rotate-45 border-b border-l border-borda bg-white sm:block"
        />
        <h2 id="titulo-recuperada" className="font-titulo text-[1.7rem] leading-tight font-semibold text-espresso italic">
          Sua biblioteca está a salvo{" "}
          <span aria-hidden="true" className="font-sans text-lg font-normal text-rosa-escuro not-italic">
            ♡
          </span>
        </h2>
        <p className="mt-2 leading-relaxed text-cacau">
          Quando o app abriu, ela estava danificada (acontece quando o computador desliga de repente). Voltei sozinho para
          a cópia de <strong className="font-medium text-espresso">{diaEHora(copia)}</strong>, e vou refazer o que estava
          sendo processado.
        </p>
        <p className="mt-2 leading-relaxed text-espresso">
          Se você colocou algum capítulo depois desse horário, precisa colocar de novo.
        </p>
        <Botao
          variante="primario"
          className="mt-4"
          disabled={lido.isPending}
          onClick={() => lido.mutate(undefined, { onSuccess: ignorarCliqueDuplo })}
        >
          Entendi
        </Botao>
        {lido.isError && <AvisoErro>{mensagemDeErro(lido.error)}</AvisoErro>}
      </div>
    </section>
  );
}

export function MochiRecado({
  aoAbrir,
  aoContar,
}: {
  aoAbrir: (janela: Janela, obraId: number) => void;
  /** "Me conta até onde você leu cada obra?" */
  aoContar: () => void;
}) {
  const { recados, ocupado } = useRecados(aoAbrir, aoContar);
  const opcoes = useOpcoes().data;
  const buscaEmPortugues = useEmPortugues().data?.instalado === true;
  const naoServem = [
    !buscaEmPortugues && DICA_DO_PORTUGUES,
    opcoes?.pasta_automatica === false && DICA_DA_PASTA,
    opcoes?.no_ipad === false && DICA_DO_IPAD,
  ];
  const dicas = DICAS.filter((dica) => !naoServem.includes(dica as ReactElement));
  // null = o recado do momento; um número = a dica escolhida ao clicar no Mochi.
  const [dica, setDica] = useState<number | null>(null);
  const [pulo, setPulo] = useState(0);
  const balao = useRef<HTMLDivElement>(null);

  const recado: Recado =
    dica !== null
      ? {
          chave: `dica:${dica}`,
          humor: "feliz",
          texto: <>Dica: {dicas[dica % dicas.length]}</>,
          // A dica não esconde o que ele tinha para contar.
          botoes: recados.length > 0 ? [{ rotulo: "Voltar ao recado", aoClicar: () => setDica(null) }] : undefined,
        }
      : (recados[0] ?? saudacao(new Date()));

  function outraDica() {
    setDica((atual) => (atual === null ? 0 : (atual + 1) % dicas.length));
    setPulo((n) => n + 1);
  }

  /** Respondeu: o próximo recado entra no lugar deste, e o foco do teclado fica no balão. */
  function respondeu() {
    ignorarCliqueDuplo();
    balao.current?.focus({ preventScroll: true });
  }

  function responder(botao: BotaoDoRecado) {
    botao.aoClicar?.();
    respondeu();
  }

  return (
    <div className="flex items-center gap-3 lg:flex-col-reverse lg:gap-2">
      <div className="relative shrink-0">
        <button
          type="button"
          onClick={outraDica}
          aria-label="Mochi, o mascote: mostrar uma dica"
          title="Clique para uma dica"
          className="block rounded-full transition-transform duration-200 hover:-rotate-3 active:scale-95"
        >
          {/* A chave nova refaz o pulinho a cada clique */}
          <Mascote
            key={pulo}
            humor={recado.humor}
            tamanho={128}
            pulando={recado.humor !== "dormindo"}
            className="hidden lg:block"
          />
          <Mascote key={`p${pulo}`} humor={recado.humor} tamanho={72} pulando={recado.humor !== "dormindo"} className="lg:hidden" />
        </button>
        {recado.humor !== "dormindo" && (
          <Estrelinha tamanho={16} className="pointer-events-none absolute -top-0.5 -right-1.5 lg:top-1 lg:right-0" />
        )}
        <NomeDoMochi />
      </div>

      {/* Balão de fala: a ponta aponta para o Mochi (à esquerda no celular, embaixo no computador) */}
      <div
        ref={balao}
        tabIndex={-1}
        className="relative min-w-0 flex-1 rounded-[1.25rem] border border-borda bg-white px-4 py-3 shadow-suave focus-visible:outline-none lg:w-full lg:flex-none"
      >
        <span
          aria-hidden="true"
          className="absolute top-1/2 -left-[7px] size-3 -translate-y-1/2 rotate-45 border-b border-l border-borda bg-white lg:hidden"
        />
        <span
          aria-hidden="true"
          className="absolute -bottom-[7px] left-1/2 hidden size-3 -translate-x-1/2 rotate-45 border-r border-b border-borda bg-white lg:block"
        />
        <p aria-live="polite" className="text-[0.88rem] leading-relaxed break-words text-espresso">
          {recado.texto}
        </p>
        {recado.estrelas && (
          <div key={`estrelas:${recado.chave}`} className="mt-2 animate-aparecer">
            <DarEstrelas obra={recado.estrelas} tamanho={24} aoClicar={respondeu} />
          </div>
        )}
        {recado.botoes && (
          <div key={recado.chave} className="mt-2.5 mb-0.5 flex animate-aparecer flex-wrap gap-1.5">
            {recado.botoes.map((botao) => (
              <BotaoDoBalao key={botao.rotulo} botao={botao} ocupado={ocupado} aoResponder={() => responder(botao)} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function BotaoDoBalao({
  botao,
  ocupado,
  aoResponder,
}: {
  botao: BotaoDoRecado;
  ocupado: boolean;
  aoResponder: () => void;
}) {
  const classes = `${classesBotao(botao.principal ? "primario" : "secundario", "sm")} px-3`;
  if (botao.para) {
    return (
      <Link to={botao.para} className={classes}>
        {botao.rotulo}
      </Link>
    );
  }
  if (botao.site) {
    return (
      <a href={botao.site} target="_blank" rel="noreferrer" onClick={aoResponder} className={classes}>
        {botao.rotulo}
        <IconeSair tamanho={15} />
        <span className="sr-only">(abre em outra aba)</span>
      </a>
    );
  }
  return (
    <button type="button" onClick={aoResponder} disabled={ocupado} className={classes}>
      {botao.rotulo}
    </button>
  );
}

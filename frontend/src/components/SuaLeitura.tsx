// "Sua leitura", no alto da página da obra: em que parte da lista ela está, até onde ela leu, o que falta e onde pegar.
import { useId, useState, type ReactNode } from "react";
import { mensagemDeErro } from "../api/cliente";
import { useAbrirPasta, useOpcoes, usePastaAutomatica } from "../api/consultas";
import type { ObraResumo } from "../api/tipos";
import {
  acaoDaObra,
  ePalpite,
  estadoDaObra,
  fracoesDaBarra,
  juntar,
  nomeDaParte,
  noOriginal,
  PARTES,
  quaisCapitulos,
} from "../utils/leitura";
import { AcaoDaObra } from "./AcaoDaObra";
import { BarraLeitura, LegendaBarra } from "./BarraLeitura";
import { Botao } from "./Botao";
import { CreditoCatalogo } from "./BuscaCatalogo";
import { IconeBaixar, IconeLink, IconeLivro, IconePasta, IconeSair, IconeSetaBaixo } from "./Icones";
import { JanelasDaObra, type Janela } from "./JanelasDaObra";
import { FraseDaLeitura } from "./LinhaObra";
import { Menu } from "./Menu";
import { usePartes } from "./MenuDaObra";
import { arquivoDoProblema } from "./recados";
import { SeloEstado, SeloNovidade } from "./SeloEstado";

/** Botão com cara de link, no meio das frases. */
const classesLink =
  "rounded-sm font-medium text-rosa-escuro underline decoration-peonia-forte underline-offset-3 transition-colors hover:text-rosa-escuro-forte";

interface PropsSuaLeitura {
  obra: ObraResumo;
  /** Capítulos desta obra na fila. */
  naFila: number;
}

export function SuaLeitura({ obra, naFila }: PropsSuaLeitura) {
  const { leitura } = obra;
  const [janela, setJanela] = useState<Janela | null>(null);
  const id = useId();
  const acao = acaoDaObra(obra);
  const original = noOriginal(leitura);
  const barra = fracoesDaBarra(leitura);
  // O "Li até..." já está à mão: no botão principal ou ao lado do "Ainda não começou".
  const jaTemLiAte = acao === "li" || (leitura.lido_ate === null && leitura.ultimo_no_app !== null);

  return (
    <section aria-labelledby={id} className="mt-7 rounded-cartao border border-borda bg-white shadow-suave">
      <header className="relative flex flex-wrap items-center gap-x-3.5 gap-y-2 rounded-t-[calc(var(--radius-cartao)-1px)] bg-rosa-bebe px-5 pt-3 pb-4 sm:px-6">
        <h2 id={id} className="font-titulo text-[1.6rem] leading-tight font-semibold text-espresso italic">
          Sua leitura
        </h2>
        <Parte obra={obra} />
        <span className="ml-auto flex flex-wrap items-center gap-2">
          <SeloNovidade leitura={leitura} />
          <SeloEstado leitura={leitura} />
        </span>
        <div className="renda absolute inset-x-0 -bottom-px rotate-180" aria-hidden="true" />
      </header>

      <div className="grid gap-x-10 gap-y-6 px-5 pt-5 pb-5 sm:px-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div>
          <FraseDaLeitura obra={obra} naFila={naFila} aoDizer={() => setJanela("li")} className="text-[0.95rem]" />
          <BarraLeitura leitura={leitura} className="mt-2.5 h-2.5" />
          {barra && barra.lido < 1 && <LegendaBarra className="mt-2" />}
          {original && <p className="mt-3 text-sm leading-relaxed text-cacau">{original}</p>}
          <div className="mt-4 flex flex-wrap items-center gap-2 empty:hidden">
            <AcaoDaObra obra={obra} aoAbrir={setJanela} naFila={naFila} naPagina />
            {leitura.para_baixar && ePalpite(leitura) && (
              <Botao variante="secundario" tamanho="sm" onClick={() => setJanela("baixar")}>
                <IconeBaixar tamanho={17} />
                Baixar {quaisCapitulos(leitura.para_baixar)}
              </Botao>
            )}
            {!jaTemLiAte && (
              <Botao variante="secundario" tamanho="sm" onClick={() => setJanela("li")}>
                <IconeLivro tamanho={17} />
                Li até...
              </Botao>
            )}
          </div>
        </div>
        <OndePegar obra={obra} semLink={acao === "link"} aoAbrir={setJanela} />
      </div>

      <ProblemasDaPasta obraId={obra.id} />
      <QualObraE obra={obra} aoAbrir={() => setJanela("qual")} />

      {janela && <JanelasDaObra obra={obra} janela={janela} aoFechar={() => setJanela(null)} />}
    </section>
  );
}

/** "Lendo ▾": a parte da lista em que a obra está, e como mudar. */
function Parte({ obra }: { obra: ObraResumo }) {
  const { situacao, situacao_escolhida } = obra.leitura;
  const partes = usePartes(obra);
  const nome = nomeDaParte(situacao);
  return (
    <div className="flex items-center gap-2.5">
      <Menu
        rotulo={`${nome}. Mudar de parte`}
        title="Mudar de parte"
        conteudo={
          <span className="inline-flex items-center gap-1.5 text-sm font-medium text-espresso">
            {nome}
            <IconeSetaBaixo tamanho={16} className="text-rosa-escuro" />
          </span>
        }
        classeBotao="border border-peonia bg-white pr-2.5 pl-3.5"
        lado="esquerda"
        itens={[{ tipo: "titulo", rotulo: "Mudar de parte" }, ...partes]}
      />
      <span className="text-[0.8rem] leading-snug text-cacau">
        {situacao_escolhida ? "Você que escolheu." : PARTES.find((p) => p.valor === situacao)!.explicacao}
      </span>
    </div>
  );
}

/** O site, quem publica em inglês e a pasta em que os capítulos entram sozinhos. */
function OndePegar({
  obra,
  semLink,
  aoAbrir,
}: {
  obra: ObraResumo;
  /** O botão principal já pede o link do site. */
  semLink: boolean;
  aoAbrir: (janela: Janela) => void;
}) {
  const { site_url, site_nome, catalogo, situacao } = obra.leitura;
  const pastaLigada = useOpcoes().data?.pasta_automatica === true;
  const abrirPasta = useAbrirPasta();
  const oficiais = catalogo?.oficiais ?? [];
  if (semLink && oficiais.length === 0 && !pastaLigada) return null;

  return (
    <ul className="grid content-start gap-3.5 lg:border-l lg:border-borda lg:pl-8">
      {site_url ? (
        <Item icone={<IconeSair tamanho={17} />}>
          Onde pegar:{" "}
          <a href={site_url} target="_blank" rel="noreferrer" className={`${classesLink} break-words`}>
            {site_nome ?? "um site"}
            <span className="sr-only"> (abre em outra aba)</span>
          </a>
          .{" "}
          <button type="button" onClick={() => aoAbrir("link")} className={classesLink}>
            Trocar
          </button>
        </Item>
      ) : (
        !semLink &&
        situacao !== "terminei" && (
          <Item icone={<IconeLink tamanho={17} />}>
            <button type="button" onClick={() => aoAbrir("link")} className={classesLink}>
              Colocar o link do site
            </button>
            <br />
            Com ele, a lista abre o site direto na página da obra.
          </Item>
        )
      )}
      {oficiais.length > 0 && (
        <Item icone={<IconeLivro tamanho={17} />}>
          Quem publica oficialmente em inglês: <strong className="font-medium text-espresso">{juntar(oficiais)}</strong>.
        </Item>
      )}
      {pastaLigada && (
        <Item icone={<IconePasta tamanho={17} />}>
          <button
            type="button"
            onClick={() => abrirPasta.mutate(obra.id)}
            disabled={abrirPasta.isPending}
            className={classesLink}
          >
            Abrir a pasta
          </button>
          <br />O capítulo que você salvar nela entra aqui sozinho.
          {abrirPasta.isError && (
            <span role="alert" className="mt-1 block text-rosa-escuro">
              {mensagemDeErro(abrirPasta.error)}
            </span>
          )}
        </Item>
      )}
    </ul>
  );
}

const Item = ({ icone, children }: { icone: ReactNode; children: ReactNode }) => (
  <li className="flex items-start gap-3">
    <span className="mt-0.5 shrink-0 text-rosa-escuro">{icone}</span>
    <div className="min-w-0 text-sm leading-relaxed text-cacau">{children}</div>
  </li>
);

/** O que está na pasta desta obra e não entrou, com o motivo. Some sozinho quando o arquivo sai de lá. */
function ProblemasDaPasta({ obraId }: { obraId: number }) {
  const problemas = (usePastaAutomatica().data?.problemas ?? []).filter((p) => p.obra_id === obraId);
  if (problemas.length === 0) return null;
  return (
    <div role="status" className="mx-5 mb-5 rounded-2xl bg-baunilha px-4 py-3 text-sm leading-relaxed text-espresso sm:mx-6">
      <p className="font-medium">
        {problemas.length === 1 ? "Uma coisa na pasta não entrou:" : "Algumas coisas na pasta não entraram:"}
      </p>
      <ul className="mt-1 grid max-h-40 gap-1 overflow-y-auto">
        {problemas.map((problema) => {
          const arquivo = arquivoDoProblema(problema);
          return (
            <li key={problema.nome} className="break-words text-cacau">
              {arquivo && <span className="text-espresso">“{arquivo}”. </span>}
              {problema.mensagem}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** De onde vêm os dados ou, se o app ainda não sabe qual é a obra, o convite para dizer. */
function QualObraE({ obra, aoAbrir }: { obra: ObraResumo; aoAbrir: () => void }) {
  const { catalogo } = obra.leitura;
  const elaContou = !catalogo && (estadoDaObra(obra.leitura) !== null || obra.leitura.ultimo_lancado !== null);
  return (
    <p className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-borda px-5 py-3 text-xs leading-relaxed text-cacau sm:px-6">
      {catalogo ? (
        <>
          <CreditoCatalogo url={catalogo.url} />
          <span>
            Para mim, ela é <strong className="font-medium text-espresso">{catalogo.titulo}</strong>.{" "}
            <button type="button" onClick={aoAbrir} className={classesLink}>
              Não é esta?
            </button>
          </span>
        </>
      ) : (
        <>
          <button type="button" onClick={aoAbrir} className={classesLink}>
            {elaContou ? "Mudar o que você me contou" : "Qual é esta obra?"}
          </button>
          {!elaContou && <span>Assim eu sei se ela já terminou e quantos capítulos tem.</span>}
        </>
      )}
    </p>
  );
}

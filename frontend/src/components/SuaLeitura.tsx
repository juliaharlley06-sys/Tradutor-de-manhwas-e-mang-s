// "Sua leitura", no alto da página da obra: em que parte da lista ela está, até onde ela leu, o que falta e onde pegar.
import { useId, useState, type ReactNode } from "react";
import { mensagemDeErro } from "../api/cliente";
import {
  useAbrirPasta,
  useNoIpad,
  useOlhada,
  useOpcoes,
  useOrdenarPaginas,
  usePastaAutomatica,
  useVaoParaOIpad,
} from "../api/consultas";
import type { LeituraDaObra, ObraResumo } from "../api/tipos";
import { diaEHora, formatarNumero } from "../utils/formatar";
import {
  acaoDaObra,
  buracos,
  duvidaDasPaginas,
  estadoDaObra,
  faixaPorExtenso,
  fracoesDaBarra,
  juntar,
  maiuscula,
  nomeDaParte,
  noIdiomaDoOriginal,
  noOriginal,
  oUltimo,
  pagos,
  PARTES,
  quaisCapitulos,
  sobreANovel,
} from "../utils/leitura";
import { useAnotar } from "../utils/useAnotar";
import { AcaoDaObra } from "./AcaoDaObra";
import { avisarErro } from "./AvisoApagado";
import { BarraLeitura, LegendaBarra } from "./BarraLeitura";
import { Botao } from "./Botao";
import { CreditoCatalogo } from "./BuscaCatalogo";
import { DarEstrelas } from "./Estrelas";
import {
  IconeBaixar,
  IconeIpad,
  IconeLink,
  IconeLivro,
  IconeNovel,
  IconePasta,
  IconeProcurar,
  IconeSair,
  IconeSetaBaixo,
} from "./Icones";
import { JanelasDaObra, type Janela } from "./JanelasDaObra";
import { FraseDaLeitura } from "./LinhaObra";
import { Menu } from "./Menu";
import { usePartes } from "./MenuDaObra";
import { arquivoDoProblema } from "./recados";
import { SeloEstado, SeloNovidade } from "./SeloEstado";

/** Botão com cara de link, no meio das frases. */
const classesLink =
  "rounded-sm font-medium text-rosa-escuro underline decoration-peonia-forte underline-offset-3 transition-colors " +
  "hover:text-rosa-escuro-forte disabled:cursor-wait disabled:opacity-60";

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
          <SuaNota obra={obra} />
          <div className="mt-4 flex flex-wrap items-center gap-2 empty:hidden">
            <AcaoDaObra obra={obra} aoAbrir={setJanela} naFila={naFila} naPagina />
            {leitura.para_baixar && !leitura.vao_sozinhos && acao !== "baixar" && (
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

      <EmDuvida obra={obra} />
      <ProblemasDaPasta obraId={obra.id} />
      <QualObraE obra={obra} aoAbrir={() => setJanela("qual")} />

      {janela && <JanelasDaObra obra={obra} janela={janela} aoFechar={() => setJanela(null)} />}
    </section>
  );
}

/** As estrelas: quando ela já leu tudo o que saiu (ou já deu a nota). */
function SuaNota({ obra }: { obra: ObraResumo }) {
  const { darNota, ocupado } = useAnotar();
  const { situacao } = obra.leitura;
  if (obra.nota === null && situacao !== "terminei" && situacao !== "em_dia") return null;
  return (
    <div className="mt-3.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-cacau">
      <span>{obra.nota === null ? "Que nota você dá?" : "Sua nota:"}</span>
      <DarEstrelas obra={obra} />
      {obra.nota !== null && (
        <button type="button" disabled={ocupado} onClick={() => darNota(obra, null).catch(avisarErro)} className={classesLink}>
          Tirar
        </button>
      )}
    </div>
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

/**
 * O site (e o que o app viu nele), de onde o app traz os capítulos, quem publica no original, a light novel de onde a obra
 * veio, a pasta automática e o iPad.
 */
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
  const busca = obra.onde_buscar;
  const pastaLigada = useOpcoes().data?.pasta_automatica === true;
  const abrirPasta = useAbrirPasta();
  const originais = catalogo?.originais ?? [];
  const novel = catalogo?.novel;
  const doIpad = useDoIpad(obra.leitura, () => aoAbrir("li"));
  if (semLink && !busca && originais.length === 0 && !novel && !pastaLigada && !doIpad) return null;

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
          <OQueVi leitura={obra.leitura} aoContar={() => aoAbrir("ultimo")} />
        </Item>
      ) : (
        !semLink &&
        situacao !== "terminei" && (
          <Item icone={<IconeLink tamanho={17} />}>
            <button type="button" onClick={() => aoAbrir("link")} className={classesLink}>
              Colocar o link do site
            </button>
            <br />
            Com ele, eu vejo quando sai capítulo novo.
          </Item>
        )
      )}
      {busca && (
        <Item icone={<IconeProcurar tamanho={17} />}>
          De onde eu trago: <strong className="font-medium text-espresso">{busca.fonte}</strong>.
          <p className="mt-0.5">
            Olhei {diaEHora(busca.olhado_em)}: {oQueHaNaBusca(busca)}. Só olho de novo quando você clica em{" "}
            <button type="button" onClick={() => aoAbrir("trazer")} className={classesLink}>
              Buscar capítulos
            </button>
            .
          </p>
        </Item>
      )}
      {originais.length > 0 && (
        <Item icone={<IconeLivro tamanho={17} />}>
          Quem publica oficialmente {noIdiomaDoOriginal(catalogo!.idioma)}:{" "}
          <strong className="font-medium text-espresso">{juntar(originais)}</strong>.
        </Item>
      )}
      {novel && (
        <Item icone={<IconeNovel tamanho={17} />}>
          {novel.veio ? (
            <>
              Inspirada em uma <strong className="font-medium text-espresso">light novel</strong>
              {sobreANovel(novel)}
            </>
          ) : (
            "Não foi inspirada em uma light novel, pelo que diz o MangaUpdates."
          )}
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
      {doIpad && <Item icone={<IconeIpad tamanho={17} />}>No iPad: {doIpad}</Item>}
    </ul>
  );
}

/** "tem até o 30 em português e até o 52 em inglês". */
function oQueHaNaBusca({ em_portugues, em_ingles }: NonNullable<ObraResumo["onde_buscar"]>): string {
  const tem = [
    ...(em_portugues === null ? [] : [`até o\u00a0${formatarNumero(em_portugues)} em português`]),
    ...(em_ingles === null ? [] : [`até o\u00a0${formatarNumero(em_ingles)} em inglês`]),
  ];
  return tem.length === 0 ? "não tinha nenhum capítulo" : `tem ${juntar(tem)}`;
}

/** Onde achar os capítulos no iPad e, se há prontos que não foram, o motivo. null = nada a dizer. */
function useDoIpad(leitura: LeituraDaObra, aoContar: () => void): ReactNode {
  const { situacao, a_caminho, para_baixar, faltando } = leitura;
  const noIpad = leitura.no_ipad || a_caminho !== null;
  const ligado = useVaoParaOIpad();
  const semEspaco = (useNoIpad().data?.sem_espaco ?? 0) > 0;
  const deviamIr = ligado && para_baixar !== null && situacao !== "tempo" && situacao !== "terminei";
  const falta = deviamIr && faltando.length > 0 && faltando[0].de < para_baixar.ate ? faltando[0] : null;
  const meConte = (
    <button type="button" onClick={aoContar} className={classesLink}>
      Me conte
    </button>
  );
  const onde = noIpad && (
    <>
      app <strong className="font-medium text-espresso">Arquivos</strong>, em iCloud Drive › Mangá Lab, na pasta com o nome da
      obra.
    </>
  );
  const porQue = falta ? (
    <>
      {noIpad ? maiuscula(buracos([falta])!) : buracos([falta])}, e os seguintes esperam, para você não pular nada. Já leu{" "}
      {faixaPorExtenso(falta)}? {meConte}.
    </>
  ) : (
    noIpad && deviamIr && semEspaco && <>Os próximos entram no lugar dos que você já leu. {meConte} até onde.</>
  );
  if (!onde && !porQue) return null;
  return (
    <>
      {onde} {porQue}
    </>
  );
}

/** O que o app viu na página do link ou, se ele não consegue ver, quem está contando os capítulos. */
function OQueVi({ leitura, aoContar }: { leitura: LeituraDaObra; aoContar: () => void }) {
  const ligado = useOpcoes().data?.no_site !== false;
  const olhando = useOlhada().data?.olhando === true;
  const { no_site, ultimo_de } = leitura;
  const tudoAqui = leitura.completa && leitura.faltam_no_site === 0 && leitura.total_no_original === null;
  if (tudoAqui && no_site?.estado !== "ok") return null; // não há mais o que procurar lá
  if (!no_site) {
    if (!ligado) return null;
    return <p className="mt-0.5">{olhando ? "Olhando quantos capítulos tem lá…" : "Ainda não olhei quantos capítulos tem lá."}</p>;
  }
  const { estado, olhado_em, visto_em, ultimo } = no_site;
  const ate = ultimo === null ? "" : `: tem até o\u00a0${formatarNumero(ultimo)}`;
  if (estado === "ok") {
    return (
      <p className="mt-0.5">
        Olhei {diaEHora(olhado_em)}
        {ate}. {pagos(leitura)}
      </p>
    );
  }
  return (
    <p className="mt-0.5">
      {estado === "sumiu"
        ? "Esta página não existe mais lá: vale trocar o link. "
        : estado === "nao_deixa"
          ? "O site não deixa programas olharem os capítulos. "
          : "Abri a página, mas não achei a lista de capítulos. "}
      {visto_em ? (
        `A última vez que consegui ver foi ${diaEHora(visto_em)}${ate}.`
      ) : (
        <>
          {ultimo_de === "ela" && `Você me contou que tem até o\u00a0${oUltimo(leitura)}. `}
          {ultimo_de === "catalogo" && `Pelo MangaUpdates, são ${oUltimo(leitura)}. `}
          <button type="button" onClick={aoContar} className={classesLink}>
            {ultimo_de === "ela" ? "Mudar" : ultimo_de === "catalogo" ? "Contar o certo" : "Contar até onde tem"}
          </button>
        </>
      )}
    </p>
  );
}

const Item = ({ icone, children }: { icone: ReactNode; children: ReactNode }) => (
  <li className="flex items-start gap-3">
    <span className="mt-0.5 shrink-0 text-rosa-escuro">{icone}</span>
    <div className="min-w-0 text-sm leading-relaxed text-cacau">{children}</div>
  </li>
);

/** Os capítulos em que o app não tem certeza das páginas, e o que fazer (sem contar nada da história). */
function EmDuvida({ obra }: { obra: ObraResumo }) {
  const opcoes = useOpcoes().data;
  const ipad = useVaoParaOIpad();
  const { em_duvida } = obra.leitura;
  if (em_duvida.length === 0) return null;
  const umSo = em_duvida.length === 1;
  const esperam = ipad && em_duvida.some(({ ordem }) => ordem.motivo !== "faltam");
  return (
    <div className="mx-5 mb-5 rounded-2xl bg-baunilha px-4 py-3 text-sm leading-relaxed text-espresso sm:mx-6">
      <ul className="grid max-h-40 gap-1 overflow-y-auto">
        {em_duvida.map((capitulo) => (
          <li key={capitulo.id}>
            <strong className="font-medium">Capítulo {formatarNumero(capitulo.numero)}:</strong>{" "}
            {duvidaDasPaginas(capitulo.ordem)}.{" "}
            <DeixarAssim capituloId={capitulo.id} obraId={obra.id} numero={capitulo.numero} />
          </li>
        ))}
      </ul>
      <p className="mt-1 text-cacau">
        Se você baixar {!umSo && "um deles "}de novo e{" "}
        {opcoes?.pasta_automatica === false ? "importar aqui" : "puser na pasta da obra"}, eu troco sozinho.
        {esperam && ` Até lá, ${umSo ? "ele" : "eles"} e os próximos não vão para o iPad.`}
      </p>
    </div>
  );
}

/** Ela prefere ficar com as páginas como estão: o app não pergunta mais. */
function DeixarAssim({ capituloId, obraId, numero }: { capituloId: number; obraId: number; numero: number }) {
  const ordenar = useOrdenarPaginas(capituloId, obraId);
  return (
    <button
      type="button"
      onClick={() => ordenar.mutate(undefined, { onError: avisarErro })}
      disabled={ordenar.isPending}
      aria-label={`Deixar o capítulo ${formatarNumero(numero)} assim mesmo`}
      className={classesLink}
    >
      Deixar assim
    </button>
  );
}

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
  const elaContou = !catalogo && (estadoDaObra(obra.leitura) !== null || obra.leitura.ultimo_de === "ela");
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

import { Fragment, useId, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { mensagemDeErro } from "../api/cliente";
import {
  useAbrirPastaDoIpad,
  useMudarNoIpad,
  useMudarOpcoes,
  useNoIpad,
  useOpcoes,
  usePastaAutomatica,
} from "../api/consultas";
import type { NoIpad, Opcoes } from "../api/tipos";
import { avisarErro } from "../components/AvisoApagado";
import { Botao } from "../components/Botao";
import { CopiaDeSeguranca } from "../components/CopiaDeSeguranca";
import { AvisoErro } from "../components/Dialogo";
import { IconeEscudo, IconeIpad, IconePasta, IconeProcurar, IconeSites, IconeVoltar } from "../components/Icones";
import { Interruptor } from "../components/Interruptor";
import { Layout, TituloSecao } from "../components/Layout";
import { Segmentos } from "../components/Segmentos";
import { formatarNumero, formatarTamanho, plural } from "../utils/formatar";
import { useTituloDaAba } from "../utils/useTituloDaAba";

export function Configuracoes() {
  const opcoes = useOpcoes();
  useTituloDaAba("Configurações");

  return (
    <Layout>
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 rounded-full py-1 pr-3 text-sm text-cacau transition-colors hover:text-rosa-escuro"
      >
        <IconeVoltar tamanho={16} />
        Biblioteca
      </Link>

      <div className="mt-4">
        <TituloSecao como="h1">Configurações</TituloSecao>
        <p className="mt-2 text-cacau">Ajustes do app, guardados só neste computador.</p>
      </div>

      {opcoes.isError ? (
        <div className="mt-6 max-w-3xl">
          <AvisoErro>{mensagemDeErro(opcoes.error)}</AvisoErro>
          <Botao tamanho="sm" onClick={() => opcoes.refetch()} className="mt-3">
            Tentar de novo
          </Botao>
        </div>
      ) : (
        <>
          <PastaAutomatica opcoes={opcoes.data} />
          <CapitulosNoIpad opcoes={opcoes.data} />
          <CapitulosNovos opcoes={opcoes.data} />
          <ProcurarNaInternet opcoes={opcoes.data} />
        </>
      )}

      <Cartao
        icone={<IconeEscudo tamanho={22} />}
        titulo="Cópia de segurança"
        descricao="Todos os dias o app guarda sozinho uma cópia das suas obras, traduções, glossários, lista de leitura e diário."
      >
        <CopiaDeSeguranca />
      </Cartao>
    </Layout>
  );
}

function PastaAutomatica({ opcoes }: { opcoes?: Opcoes }) {
  const pasta = usePastaAutomatica().data;
  return (
    <CartaoQueLiga
      icone={<IconePasta tamanho={22} />}
      titulo="Pasta automática"
      descricao="O capítulo que você salva nela entra no app e vai para a tradução sozinho."
      opcoes={opcoes}
      qual="pasta_automatica"
      desligada="O que você salvar na pasta espera lá até você ligar de novo."
    >
      <ol className="grid gap-4">
        <Passo numero={1} titulo="Abra a pasta da obra">
          Cada obra da sua lista tem uma, com o nome dela. Na página da obra, é o botão “Abrir a pasta”.
        </Passo>
        <Passo numero={2} titulo="Salve nela o capítulo que você baixou do site">
          Pode ser CBZ, ZIP, PDF ou uma pasta com as imagens. Se você salva a página inteira pelo navegador, ponha o
          arquivo e a pasta dele juntos: assim eu confiro a ordem das páginas.
        </Passo>
        <Passo numero={3} titulo="Pronto, o resto é comigo">
          Em alguns segundos ele entra e vai para a fila. Se o app estiver fechado, entra quando você abrir.
        </Passo>
      </ol>

      {pasta && (
        <p className="mt-5 rounded-2xl border border-borda bg-creme px-4 py-3 text-sm leading-relaxed text-cacau">
          As pastas ficam em{" "}
          <span className="font-medium break-words text-espresso">
            {/* Um caminho longo quebra a linha entre uma pasta e outra. */}
            {pasta.pasta.split("\\").map((parte, i) => (
              <Fragment key={i}>
                {i > 0 && (
                  <>
                    \<wbr />
                  </>
                )}
                {parte}
              </Fragment>
            ))}
          </span>
          {pasta.entraram > 0 && (
            <>
              <br />
              Desde que você abriu o app, {plural(pasta.entraram, "capítulo entrou", "capítulos entraram")} por
              aqui&nbsp;♡
            </>
          )}
        </p>
      )}
      <Lembrete>
        O arquivo que já entrou fica guardado em “Já no app”, dentro da pasta da obra. Pode apagar quando quiser: no app,
        nada muda.
      </Lembrete>
    </CartaoQueLiga>
  );
}

const ESPACOS = [
  { valor: 500_000_000, rotulo: "500 MB" },
  { valor: 1_000_000_000, rotulo: "1 GB" },
  { valor: 2_000_000_000, rotulo: "2 GB" },
  { valor: 5_000_000_000, rotulo: "5 GB" },
];

function CapitulosNoIpad({ opcoes }: { opcoes?: Opcoes }) {
  const noIpad = useNoIpad().data;
  return (
    <CartaoQueLiga
      icone={<IconeIpad tamanho={22} />}
      titulo="Capítulos no iPad"
      descricao="Os capítulos prontos vão sozinhos para o seu iPad, pelo iCloud."
      opcoes={opcoes}
      qual="no_ipad"
      desligada="Nada novo vai para o iPad. O que já está lá fica como está."
    >
      {noIpad?.pasta === null ? (
        <p className="leading-relaxed text-espresso">
          Não achei o iCloud neste computador. Instale o <strong className="font-medium">iCloud para Windows</strong>, que
          é de graça na Microsoft Store, entre com a mesma conta do iPad e ligue o iCloud Drive. O resto é comigo.
        </p>
      ) : (
        <>
          <ol className="grid gap-4">
            <Passo numero={1} titulo="No iPad, abra o app Arquivos">
              Ele já vem no iPad: é o da pastinha azul.
            </Passo>
            <Passo numero={2} titulo="Entre em iCloud Drive e procure “Tradutor de Manhwas”">
              Cada obra tem uma pasta, com os próximos capítulos que você ainda não leu.
            </Passo>
            <Passo numero={3} titulo="Me conte até onde você leu">
              Os lidos saem de lá e os próximos entram no lugar. Aqui no app, eles continuam guardados.
            </Passo>
          </ol>
          {noIpad && <OQueEstaLa noIpad={noIpad} ligado={opcoes?.no_ipad !== false} />}
          <Lembrete>
            Depois que um capítulo fica pronto, deixe o computador ligado uns minutos: é o tempo de o iCloud mandar.
          </Lembrete>
        </>
      )}
    </CartaoQueLiga>
  );
}

/** Quantos capítulos estão no iPad, quanto eles ocupam, em que formato vão e quanto espaço podem usar. */
function OQueEstaLa({ noIpad, ligado }: { noIpad: NoIpad; ligado: boolean }) {
  const mudar = useMudarNoIpad();
  const abrir = useAbrirPastaDoIpad();
  const { capitulos, subindo, na_vez, ocupado, mandando, sem_espaco, problema } = noIpad;
  // Troca na hora; se não der para guardar, volta ao que era.
  const { formato, espaco } = mudar.isPending ? { ...noIpad, ...mudar.variables } : noIpad;
  const escolher = (dados: Parameters<typeof mudar.mutate>[0]) => mudar.mutate(dados, { onError: avisarErro });
  return (
    <>
      <div className="mt-5 flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-2xl border border-borda bg-creme px-4 py-3 text-sm leading-relaxed text-cacau">
        <div role="status" className="min-w-56 flex-1">
          <p>
            {capitulos === 0 ? (
              "Ainda não há nenhum capítulo lá."
            ) : (
              <>
                {capitulos === 1 ? "Está lá " : "Estão lá "}
                <span className="font-medium text-espresso">{plural(capitulos, "capítulo", "capítulos")}</span>, que{" "}
                {capitulos === 1 ? "ocupa" : "ocupam"} {formatarTamanho(ocupado)} do seu iCloud.
              </>
            )}
          </p>
          {ligado && mandando && (
            <p>
              Preparando agora o capítulo {formatarNumero(mandando.numero)} de {mandando.obra_titulo}…
            </p>
          )}
          {subindo > 0 && !problema && (
            <p>
              O iCloud ainda {subindo === capitulos ? "não mandou nenhum" : `está mandando ${subindo} deles`}
              {na_vez > 0 && `, e mais ${na_vez} ${na_vez === 1 ? "vai" : "vão"} em seguida, na ordem`}: deixe o computador
              ligado.
            </p>
          )}
          {ligado && sem_espaco > 0 && (
            <p>
              {sem_espaco === 1 ? "Mais 1 espera" : `Mais ${sem_espaco} esperam`} você ler os que estão lá, ou ter mais
              espaço.
            </p>
          )}
          {ligado && problema && <p className="text-rosa-escuro">{problema}</p>}
        </div>
        <Botao tamanho="sm" disabled={abrir.isPending} onClick={() => abrir.mutate(undefined, { onError: avisarErro })}>
          <IconePasta tamanho={17} />
          Abrir a pasta
        </Botao>
      </div>
      <dl className="mt-5 grid gap-x-8 gap-y-4 sm:grid-cols-[auto_1fr]">
        <div>
          <dt className="mb-1.5 text-sm font-medium text-espresso">Formato</dt>
          <dd>
            <Segmentos
              rotulo="Formato dos capítulos no iPad"
              opcoes={[
                { valor: "pdf", rotulo: "PDF" },
                { valor: "cbz", rotulo: "CBZ" },
              ]}
              valor={formato}
              aoTrocar={(novo) => escolher({ formato: novo })}
            />
            <p className="mt-1.5 max-w-60 text-[0.8rem] leading-relaxed text-cacau">
              O PDF abre direto no iPad. O CBZ só abre em apps de leitura de mangá, como o Panels.
            </p>
          </dd>
        </div>
        <div>
          <dt className="mb-1.5 text-sm font-medium text-espresso">Quanto espaço eles podem usar</dt>
          <dd>
            <Segmentos
              rotulo="Espaço dos capítulos no iCloud"
              opcoes={ESPACOS}
              valor={espaco}
              aoTrocar={(novo) => escolher({ espaco: novo })}
            />
            <p className="mt-1.5 text-[0.8rem] leading-relaxed text-cacau">
              O iCloud de graça tem 5 GB para tudo. Em 1 GB cabem uns 60 capítulos.
            </p>
          </dd>
        </div>
      </dl>
    </>
  );
}

function CapitulosNovos({ opcoes }: { opcoes?: Opcoes }) {
  return (
    <CartaoQueLiga
      icone={<IconeSites tamanho={22} />}
      titulo="Capítulos novos nos sites"
      descricao="Sempre que você abre o app, eu vejo no site de cada obra até que capítulo já saiu."
      opcoes={opcoes}
      qual="no_site"
      desligada="Não olho mais os sites. Continua valendo o que eu já vi neles."
    >
      <p className="leading-relaxed text-espresso">
        Abro só a página do link que você colocou na obra, e leio a lista de capítulos. Os sites ficam em{" "}
        <Link to="/sites" className="font-medium text-rosa-escuro underline underline-offset-2">
          Meus sites
        </Link>
        .
      </p>
      <Lembrete>
        Alguns sites não deixam programas olharem, e eu não insisto. Nesses, uso o número do MangaUpdates, que é
        aproximado, ou o que você me contar.
      </Lembrete>
    </CartaoQueLiga>
  );
}

function ProcurarNaInternet({ opcoes }: { opcoes?: Opcoes }) {
  return (
    <CartaoQueLiga
      icone={<IconeProcurar tamanho={22} />}
      titulo="Procurar obras na internet"
      descricao="Assim eu sei se a obra já terminou, acho a capa dela e mostro as parecidas."
      opcoes={opcoes}
      qual="catalogo"
      desligada="Continuo cuidando da sua lista, mas não fico sabendo se a obra terminou."
    >
      <p className="leading-relaxed text-espresso">
        Do seu computador sai só o <strong className="font-medium">nome da obra</strong>. As páginas, as traduções e o seu
        diário ficam aqui.
      </p>
      <Lembrete>
        Quem me conta é o{" "}
        <a
          href="https://www.mangaupdates.com"
          target="_blank"
          rel="noreferrer"
          className="font-medium text-rosa-escuro underline underline-offset-2"
        >
          MangaUpdates
          <span className="sr-only"> (abre em outra aba)</span>
        </a>
        , um site gratuito feito por quem lê. O número de capítulos dele é aproximado: só uso quando não consigo ver no
        seu site.
      </Lembrete>
    </CartaoQueLiga>
  );
}

/** Uma coisa que o app faz sozinho, e que ela pode desligar. */
function CartaoQueLiga({
  opcoes,
  qual,
  desligada,
  children,
  ...cartao
}: Omit<PropsCartao, "interruptor"> & {
  /** Sem elas, ainda está carregando. */
  opcoes?: Opcoes;
  qual: keyof Opcoes;
  /** O que muda quando está desligada. */
  desligada: string;
}) {
  const mudar = useMudarOpcoes();
  // Troca na hora; se não der para guardar, volta ao que era.
  const ligado = mudar.isPending ? mudar.variables[qual] : opcoes?.[qual];
  return (
    <Cartao
      {...cartao}
      interruptor={
        ligado === undefined
          ? undefined
          : (id) => (
              <Interruptor nomeadoPor={id} ligado={ligado} aoTrocar={(novo) => mudar.mutate({ [qual]: novo })} />
            )
      }
    >
      {mudar.isError && (
        <div className="-mt-4 mb-5">
          <AvisoErro>{mensagemDeErro(mudar.error)}</AvisoErro>
        </div>
      )}
      <div role="status">
        {ligado === false && (
          <p className="mb-5 rounded-2xl bg-baunilha px-4 py-3 text-sm leading-relaxed text-espresso">{desligada}</p>
        )}
      </div>
      {children}
    </Cartao>
  );
}

const Passo = ({ numero, titulo, children }: { numero: number; titulo: string; children: ReactNode }) => (
  <li className="flex gap-3.5">
    <span
      aria-hidden="true"
      className="flex size-8 shrink-0 items-center justify-center rounded-full bg-peonia/70 font-titulo text-xl leading-none font-semibold text-espresso lining-nums italic"
    >
      {numero}
    </span>
    <div className="pt-1">
      <p className="leading-snug font-medium text-espresso">{titulo}</p>
      <p className="mt-0.5 text-sm leading-relaxed text-cacau">{children}</p>
    </div>
  </li>
);

const Lembrete = ({ children }: { children: ReactNode }) => (
  <p className="mt-3 text-[0.8rem] leading-relaxed text-cacau">
    <span aria-hidden="true" className="text-rosa-escuro">
      ⋆{" "}
    </span>
    {children}
  </p>
);

interface PropsCartao {
  icone: ReactNode;
  titulo: string;
  descricao: string;
  /** O liga e desliga, no canto da faixa. Recebe o id do título. */
  interruptor?: (idDoTitulo: string) => ReactNode;
  children: ReactNode;
}

/** Um assunto das Configurações: faixa rosa com o título e, embaixo, os ajustes. */
function Cartao({ icone, titulo, descricao, interruptor, children }: PropsCartao) {
  const id = useId();
  return (
    <section
      aria-labelledby={id}
      className="relative mt-8 max-w-3xl overflow-hidden rounded-cartao border border-borda bg-white shadow-suave"
    >
      <header className="relative bg-rosa-bebe px-6 pt-5 pb-4 sm:px-8">
        <div className="flex flex-wrap items-center justify-between gap-x-4">
          <h2 id={id} className="flex items-center gap-2.5 font-titulo text-[1.7rem] leading-tight font-semibold italic">
            <span className="shrink-0 text-rosa-escuro">{icone}</span>
            {titulo}
          </h2>
          {interruptor?.(id)}
        </div>
        <p className="mt-1 text-sm text-cacau">{descricao}</p>
        {/* Barrinha de renda na base da faixa rosa, igual aos diálogos */}
        <div className="renda absolute inset-x-0 -bottom-px rotate-180" aria-hidden="true" />
      </header>
      <div className="px-6 pt-6 pb-7 sm:px-8">{children}</div>
    </section>
  );
}

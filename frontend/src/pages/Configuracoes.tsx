import { Fragment, useId, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { mensagemDeErro } from "../api/cliente";
import { useMudarOpcoes, useOpcoes, usePastaAutomatica } from "../api/consultas";
import type { Opcoes } from "../api/tipos";
import { Botao } from "../components/Botao";
import { CopiaDeSeguranca } from "../components/CopiaDeSeguranca";
import { AvisoErro } from "../components/Dialogo";
import { IconeEscudo, IconePasta, IconeProcurar, IconeVoltar } from "../components/Icones";
import { Interruptor } from "../components/Interruptor";
import { Layout, TituloSecao } from "../components/Layout";
import { plural } from "../utils/formatar";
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
          Pode ser CBZ, ZIP, PDF ou uma pasta com as imagens.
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

function ProcurarNaInternet({ opcoes }: { opcoes?: Opcoes }) {
  return (
    <CartaoQueLiga
      icone={<IconeProcurar tamanho={22} />}
      titulo="Procurar obras na internet"
      descricao="Assim eu sei se a obra terminou, quantos capítulos ela tem e quais são parecidas."
      opcoes={opcoes}
      qual="catalogo"
      desligada="Continuo cuidando da sua lista, mas não fico sabendo quando sai capítulo novo nem se a obra terminou."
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
        , um site gratuito feito por quem lê. Os números são aproximados.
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

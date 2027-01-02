// Fila de processamento: os capítulos são processados um de cada vez, na ordem em que entraram (os que já estão em
// português, antes). Mostra o que está sendo feito agora (com a linha dos passos), quem está esperando a vez
// (com "Tirar da fila") e o que terminou há pouco.
import { useState } from "react";
import { Link } from "react-router-dom";
import { mensagemDeErro } from "../api/cliente";
import { useFila, useTarefa, useTirarDaFila } from "../api/consultas";
import type { ItemDaFila, ResultadoDaFila } from "../api/tipos";
import { classesBotao, Botao } from "../components/Botao";
import { AvisoErro } from "../components/Dialogo";
import { Carregando, EstadoComMascote, EstadoErro } from "../components/Estados";
import { IconeFechar, IconeProximo, IconeRelogio, IconeVisto } from "../components/Icones";
import { Layout, TituloSecao } from "../components/Layout";
import { Mascote } from "../components/Mascote";
import { ProgressoProcessamento } from "../components/ProcessarCapitulo";
import { duracaoAmigavel, horaPrevista, nomeDoCapitulo } from "../utils/formatar";
import { useTituloDaAba } from "../utils/useTituloDaAba";

export function Fila() {
  const fila = useFila();
  useTituloDaAba("Fila");

  const itens = fila.data?.itens ?? [];
  const recentes = fila.data?.recentes ?? [];
  const processando = itens.find((item) => item.estado === "processando") ?? null;
  const esperando = itens.filter((item) => item.estado === "esperando");

  return (
    <Layout poa>
      <div className="max-w-2xl">
        <TituloSecao como="h1">Fila</TituloSecao>
        <p className="mt-2 text-cacau">
          Os capítulos são processados um de cada vez, na ordem em que entraram. Os que já estão em português passam na
          frente, porque são rápidos. Se fechar o app, a fila continua quando você abrir de novo ♡
        </p>
        {itens.length > 0 && <PrevisaoDaFila segundos={fila.data?.segundos_total ?? 0} quantos={itens.length} />}
      </div>

      <div className="mt-8 max-w-3xl">
        {fila.isPending && <Carregando texto="Abrindo a fila…" />}

        {fila.isError && <EstadoErro erro={fila.error} aoTentarDeNovo={() => fila.refetch()} />}

        {fila.isSuccess && itens.length === 0 && recentes.length === 0 && (
          <div className="pt-2">
            <EstadoComMascote
              humor="dormindo"
              titulo="A fila está vazia"
              etiqueta="tudo em dia"
              acao={
                <Link to="/" className={classesBotao("primario")}>
                  Ir para a biblioteca
                </Link>
              }
            >
              <p>
                Para pôr vários capítulos aqui de uma vez, abra uma obra, clique em{" "}
                <strong className="font-medium text-espresso">Importar capítulo</strong> e escolha{" "}
                <strong className="font-medium text-espresso">Vários capítulos</strong>.
              </p>
            </EstadoComMascote>
          </div>
        )}

        {fila.isSuccess && (itens.length > 0 || recentes.length > 0) && (
          <div className="space-y-10">
            {processando ? (
              <FazendoAgora item={processando} />
            ) : (
              <div className="flex items-center gap-4 rounded-cartao border border-borda bg-white/90 px-5 py-4 shadow-suave">
                <Mascote humor="dormindo" tamanho={56} />
                <p className="text-cacau">
                  <span className="font-medium text-espresso">Nada na fila agora.</span> Quando você importar vários
                  capítulos, eles aparecem aqui.
                </p>
              </div>
            )}

            {esperando.length > 0 && <Esperando itens={esperando} />}

            {recentes.length > 0 && <Recentes recentes={recentes} />}
          </div>
        )}
      </div>
    </Layout>
  );
}

// ---------- Previsão de quando tudo fica pronto ----------

/** "Tudo pronto em uns 35 min, por volta das 15h20", num adesivo creme. */
function PrevisaoDaFila({ segundos, quantos }: { segundos: number; quantos: number }) {
  return (
    <p
      className="mt-4 inline-flex max-w-full items-start gap-2.5 rounded-2xl border-2 border-white bg-baunilha px-4 py-2.5 text-espresso shadow-suave"
      title="Estimativa medida neste computador: fica mais certa a cada capítulo processado"
    >
      <IconeRelogio tamanho={20} className="mt-0.5 shrink-0 text-rosa-escuro" />
      <span className="leading-snug">
        {segundos > 0 ? (
          <>
            {quantos === 1 ? "Pronto" : "Tudo pronto"} em{" "}
            <strong className="font-semibold">{duracaoAmigavel(segundos)}</strong>,{" "}
            <span className="whitespace-nowrap">{horaPrevista(segundos)}</span>
          </>
        ) : (
          "Quase tudo pronto ♡"
        )}
        <span className="block text-[0.78rem] text-cacau">
          É uma estimativa: ela fica mais certa a cada capítulo.
        </span>
      </span>
    </p>
  );
}

// ---------- Fazendo agora ----------

function FazendoAgora({ item }: { item: ItemDaFila }) {
  const tarefa = useTarefa(item.tarefa_id);
  return (
    <section aria-labelledby="titulo-agora">
      <h2 id="titulo-agora" className="sr-only">
        Fazendo agora
      </h2>
      <div className="overflow-hidden rounded-cartao border border-borda bg-white shadow-suave">
        {/* Faixa rosa com renda na base: o cartão em destaque da página (ref.: image-4) */}
        <div className="relative bg-rosa-bebe">
          <div className="flex items-center gap-4 px-5 pt-4 pb-4 sm:px-6">
            <Mascote humor="pensando" tamanho={60} pulando className="shrink-0" />
            <div className="min-w-0 flex-1">
              <p className="font-fofa text-lg leading-none font-bold text-rosa-escuro">fazendo agora</p>
              <p className="mt-1 truncate text-sm text-cacau" title={item.obra_titulo}>
                {item.obra_titulo}
              </p>
              <p className="font-titulo text-[1.6rem] leading-tight font-semibold break-words text-espresso italic">
                {nomeDoCapitulo(item.numero, item.titulo)}
              </p>
            </div>
            <Link
              to={`/capitulos/${item.capitulo_id}`}
              className={`${classesBotao("secundario", "sm")} max-sm:hidden`}
            >
              Abrir capítulo
            </Link>
          </div>
          <div aria-hidden="true" className="renda absolute inset-x-0 -bottom-px rotate-180" />
        </div>
        <div className="px-5 pt-5 pb-5 sm:px-6">
          <ProgressoProcessamento tarefa={tarefa.data ?? null} segundos={item.segundos_estimados} />
          <Link
            to={`/capitulos/${item.capitulo_id}`}
            className={`${classesBotao("secundario", "sm")} mt-4 w-full sm:hidden`}
          >
            Abrir capítulo
          </Link>
        </div>
      </div>
    </section>
  );
}

// ---------- Esperando a vez ----------

function Esperando({ itens }: { itens: ItemDaFila[] }) {
  const tirar = useTirarDaFila();
  const [erro, setErro] = useState<string | null>(null);

  return (
    <section aria-labelledby="titulo-esperando">
      <div id="titulo-esperando" className="flex items-baseline gap-3">
        <TituloSecao>Esperando a vez</TituloSecao>
        <span className="text-sm text-cacau">{itens.length}</span>
      </div>
      {erro && <AvisoErro>{erro}</AvisoErro>}
      <ol className="mt-5 grid gap-2.5">
        {itens.map((item, i) => {
          const nome = nomeDoCapitulo(item.numero, item.titulo);
          const tirando = tirar.isPending && tirar.variables === item.capitulo_id;
          return (
            <li
              key={item.capitulo_id}
              className="flex items-center gap-3 rounded-cartao border border-borda bg-white px-3 py-2.5 shadow-suave sm:px-4"
            >
              <span
                aria-hidden="true"
                className="inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-rosa-bebe text-sm font-semibold text-espresso tabular-nums"
              >
                {i + 1}
              </span>
              <Link
                to={`/capitulos/${item.capitulo_id}`}
                className="min-w-0 flex-1 rounded-lg py-0.5 transition-colors hover:text-rosa-escuro"
              >
                <span className="sr-only">{i + 1}º da fila: </span>
                <span className="block truncate text-sm text-cacau">{item.obra_titulo}</span>
                <span className="block truncate font-medium text-espresso">{nome}</span>
                {item.segundos_estimados > 0 && (
                  <span className="mt-0.5 flex items-center gap-1 text-xs text-cacau sm:hidden">
                    <IconeRelogio tamanho={13} className="text-rosa-escuro/80" />
                    {duracaoAmigavel(item.segundos_estimados)}
                  </span>
                )}
              </Link>
              {item.segundos_estimados > 0 && (
                <span
                  className="hidden shrink-0 items-center gap-1 text-xs whitespace-nowrap text-cacau sm:inline-flex"
                  title="Quanto este capítulo deve levar quando chegar a vez dele"
                >
                  <IconeRelogio tamanho={14} className="text-rosa-escuro/80" />
                  {duracaoAmigavel(item.segundos_estimados)}
                </span>
              )}
              <Botao
                variante="fantasma"
                tamanho="sm"
                disabled={tirando}
                aria-label={`Tirar da fila: ${item.obra_titulo}, ${nome}`}
                onClick={() => {
                  setErro(null);
                  tirar.mutate(item.capitulo_id, { onError: (e) => setErro(mensagemDeErro(e)) });
                }}
              >
                <IconeFechar tamanho={15} />
                {tirando ? "Tirando…" : "Tirar da fila"}
              </Botao>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

// ---------- Terminados agora há pouco ----------

function Recentes({ recentes }: { recentes: ResultadoDaFila[] }) {
  return (
    <section aria-labelledby="titulo-recentes">
      <div id="titulo-recentes">
        <TituloSecao>Terminados agora há pouco</TituloSecao>
      </div>
      <ul className="mt-5 grid gap-2.5">
        {recentes.map((r, i) => {
          const deuCerto = r.estado === "concluida";
          const nome = nomeDoCapitulo(r.numero, r.titulo);
          return (
            <li key={`${r.capitulo_id}-${r.tarefa_id ?? i}`}>
              <Link
                to={deuCerto ? `/capitulos/${r.capitulo_id}?versao=traduzida` : `/capitulos/${r.capitulo_id}`}
                className="group flex items-start gap-3 rounded-cartao border border-borda bg-white px-3 py-3 shadow-suave transition-colors hover:border-peonia sm:px-4"
              >
                <span
                  className={
                    "mt-0.5 inline-flex size-8 shrink-0 items-center justify-center rounded-full text-sm font-bold " +
                    (deuCerto ? "bg-menta text-espresso" : "bg-pessego text-rosa-escuro")
                  }
                >
                  {deuCerto ? <IconeVisto tamanho={16} /> : <span aria-hidden="true">!</span>}
                  <span className="sr-only">{deuCerto ? "Pronto: " : "Parou com erro: "}</span>
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm text-cacau">{r.obra_titulo}</span>
                  <span className="block truncate font-medium text-espresso">{nome}</span>
                  {r.mensagem && (
                    <span
                      className={
                        "mt-0.5 block text-[0.85rem] leading-snug " + (deuCerto ? "text-cacau" : "font-medium text-rosa-escuro")
                      }
                    >
                      {r.mensagem}
                    </span>
                  )}
                  {!deuCerto && (
                    <span className="mt-1 block text-[0.75rem] text-cacau">
                      Na página da obra, “Tentar de novo” continua de onde parou.
                    </span>
                  )}
                </span>
                <span
                  aria-hidden="true"
                  className="mt-1 hidden shrink-0 items-center gap-1 text-sm font-medium text-rosa-escuro group-hover:text-rosa-escuro-forte sm:inline-flex"
                >
                  {deuCerto ? "Ver o capítulo" : "Abrir"}
                  <IconeProximo tamanho={15} className="transition-transform duration-200 group-hover:translate-x-0.5" />
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

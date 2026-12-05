import { useId, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useGlossarios } from "../api/consultas";
import type { GlossarioDaObra, Termo } from "../api/tipos";
import { classesBotao } from "../components/Botao";
import { classesEntrada } from "../components/Campo";
import { Capa } from "../components/Capa";
import { EstadoComMascote, EstadoErro } from "../components/Estados";
import { IconeProximo } from "../components/Icones";
import { Layout, TituloSecao } from "../components/Layout";
import { SeloNovo, SeloOrigem } from "../components/SelosTermo";
import { plural } from "../utils/formatar";
import { maisRecentes, normalizar, termoCombina, termoNovo } from "../utils/termos";
import { useTituloDaAba } from "../utils/useTituloDaAba";

/** Quantos termos recentes aparecem em cada cartão. */
const TERMOS_NO_CARTAO = 6;

const linkDoGlossario = (obraId: number, busca?: string) =>
  `/obras/${obraId}/glossario${busca ? `?busca=${encodeURIComponent(busca)}` : ""}`;

/**
 * Glossários: a "biblioteca de termos". Um cartão por obra com os termos mais recentes,
 * e uma busca que procura em todas as obras ao mesmo tempo.
 */
export function Glossarios() {
  const glossarios = useGlossarios();
  const [busca, setBusca] = useState("");
  const idBusca = useId();
  // "Agora" fixo enquanto a tela está aberta (o selo "novo" não some no meio da leitura).
  const [agora] = useState(() => Date.now());
  useTituloDaAba("Glossários");

  const lista = glossarios.data ?? [];
  const totalTermos = lista.reduce((soma, g) => soma + g.termos.length, 0);
  const totalSozinho = lista.reduce((soma, g) => soma + g.aprendidos_sozinho, 0);
  const comTermos = lista.filter((g) => g.termos.length > 0).length;
  const procura = normalizar(busca);

  return (
    <Layout poa>
      <div className="max-w-2xl">
        <TituloSecao como="h1">Glossários</TituloSecao>
        <p className="mt-2 text-cacau">
          Os nomes e termos de cada obra, todos num lugar só. Eles se preenchem sozinhos a cada capítulo traduzido ♡
        </p>
      </div>

      <div className="mt-8">
        {glossarios.isPending && (
          <>
            <p role="status" className="sr-only">
              Abrindo os glossários…
            </p>
            <Grade>
              {Array.from({ length: 4 }, (_, i) => (
                <li key={i}>
                  <CartaoEsqueleto />
                </li>
              ))}
            </Grade>
          </>
        )}

        {glossarios.isError && <EstadoErro erro={glossarios.error} aoTentarDeNovo={() => glossarios.refetch()} />}

        {glossarios.isSuccess && lista.length === 0 && (
          <div className="pt-2">
            <EstadoComMascote
              titulo="Nenhum glossário ainda"
              etiqueta="caderninho novo"
              acao={
                <Link to="/" className={classesBotao("primario")}>
                  Ir para a biblioteca
                </Link>
              }
            >
              <p>
                Cada obra tem o seu glossário, e os termos aparecem aqui sozinhos quando você traduz um capítulo. Comece
                criando uma obra na biblioteca ♡
              </p>
            </EstadoComMascote>
          </div>
        )}

        {glossarios.isSuccess && lista.length > 0 && totalTermos === 0 && (
          <div className="pt-2">
            <EstadoComMascote titulo="Os glossários estão esperando" etiqueta="caderninho novo">
              <p>
                Os termos aparecem aqui sozinhos quando você traduz um capítulo: nomes de personagens, lugares e palavras
                que se repetem. Você não precisa fazer nada ♡
              </p>
            </EstadoComMascote>
          </div>
        )}

        {totalTermos > 0 && (
          <>
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-sm text-cacau">
                {plural(totalTermos, "termo", "termos")} em {plural(comTermos, "obra", "obras")}
                {totalSozinho > 0 && (
                  <>
                    {" "}
                    <span aria-hidden="true" className="text-peonia-forte">
                      ·
                    </span>{" "}
                    {totalSozinho === 1 ? "1 aprendido sozinho" : `${totalSozinho} aprendidos sozinho`}
                  </>
                )}
              </p>
              <div className="w-full sm:w-80">
                <label htmlFor={idBusca} className="sr-only">
                  Procurar um termo em todas as obras
                </label>
                <input
                  id={idBusca}
                  type="search"
                  value={busca}
                  onChange={(e) => setBusca(e.target.value)}
                  placeholder="Procurar um termo em todas as obras…"
                  className={`${classesEntrada} h-11 w-full px-4 text-[0.95rem]`}
                />
              </div>
            </div>

            <div className="mt-6">
              {procura ? (
                <ResultadosDaBusca lista={lista} procura={procura} busca={busca.trim()} agora={agora} />
              ) : (
                <Grade>
                  {lista.map((glossario) => (
                    <li key={glossario.obra.id} className="flex">
                      <CartaoGlossario glossario={glossario} agora={agora} />
                    </li>
                  ))}
                </Grade>
              )}
            </div>
          </>
        )}
      </div>
    </Layout>
  );
}

function Grade({ children }: { children: ReactNode }) {
  return <ul className="grid gap-4 sm:gap-5 lg:grid-cols-2">{children}</ul>;
}

/** "Carlo" quando fica igual; "Grim Reaper → Ceifador" quando muda. */
function TextoDoTermo({ termo }: { termo: Termo }) {
  const igual = termo.original.trim().toLocaleLowerCase() === termo.traducao.trim().toLocaleLowerCase();
  if (igual) return <span className="break-words">{termo.original}</span>;
  return (
    <>
      <span className="break-words">{termo.original}</span>
      <span aria-hidden="true" className="text-rosa-escuro">
        {" "}
        →{" "}
      </span>
      <span className="sr-only"> em português: </span>
      <span className="break-words">{termo.traducao}</span>
    </>
  );
}

// ---------- Cartão de uma obra ----------

function CartaoGlossario({ glossario, agora }: { glossario: GlossarioDaObra; agora: number }) {
  const { obra, termos, aprendidos_sozinho } = glossario;
  const idTitulo = useId();
  const recentes = maisRecentes(termos).slice(0, TERMOS_NO_CARTAO);
  const resto = termos.length - recentes.length;
  const novos = termos.filter((t) => termoNovo(t, agora)).length;

  return (
    <article
      aria-labelledby={idTitulo}
      className={
        "group relative flex w-full gap-4 rounded-cartao border border-borda bg-white p-4 shadow-suave " +
        "transition-[transform,box-shadow,border-color] duration-200 hover:-translate-y-0.5 hover:border-peonia hover:shadow-elevada " +
        "has-[a:focus-visible]:outline-[2.5px] has-[a:focus-visible]:outline-offset-2 has-[a:focus-visible]:outline-rosa-escuro " +
        "has-[a:focus-visible]:outline-solid sm:p-5"
      }
    >
      <div className="aspect-[3/4] w-18 shrink-0 self-start overflow-hidden rounded-miniatura bg-rosa-bebe sm:w-22">
        <Capa url={obra.capa_url} alt="" className="size-full" tamanhoIcone={20} />
      </div>

      <div className="flex min-w-0 flex-1 flex-col">
        <h2 id={idTitulo} className="leading-snug font-medium text-espresso">
          {/* O link cobre o cartão inteiro (o clique em qualquer lugar abre o glossário). */}
          <Link
            to={linkDoGlossario(obra.id)}
            className="line-clamp-2 rounded-sm after:absolute after:inset-0 after:rounded-cartao focus-visible:outline-none"
          >
            {obra.titulo}
          </Link>
        </h2>
        <p
          className={`mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-cacau ${termos.length === 0 ? "sr-only" : ""}`}
        >
          <span>{plural(termos.length, "termo", "termos")}</span>
          {aprendidos_sozinho > 0 && (
            <>
              <span aria-hidden="true" className="text-peonia-forte">
                ·
              </span>
              <span>{aprendidos_sozinho === 1 ? "1 aprendido sozinho" : `${aprendidos_sozinho} aprendidos sozinho`}</span>
            </>
          )}
          {novos > 0 && <SeloNovo quantidade={novos} />}
        </p>

        {termos.length === 0 ? (
          <p className="mt-3 text-sm leading-relaxed text-cacau">
            Ainda sem termos. Eles aparecem aqui sozinhos quando você traduz um capítulo.
          </p>
        ) : (
          <>
            <p className="sr-only">Termos mais recentes:</p>
            <ul className="mt-3 flex flex-wrap gap-1.5">
              {recentes.map((termo) => (
                <li
                  key={termo.id}
                  className={
                    "max-w-full rounded-full px-2.5 py-0.5 text-[0.8rem] leading-relaxed text-espresso " +
                    (termoNovo(termo, agora) ? "bg-estrela/70" : "bg-rosa-bebe")
                  }
                >
                  <TextoDoTermo termo={termo} />
                </li>
              ))}
              {resto > 0 && (
                <li className="rounded-full px-1.5 py-0.5 text-[0.8rem] leading-relaxed text-cacau">
                  e mais {resto}
                </li>
              )}
            </ul>
          </>
        )}

        <span
          aria-hidden="true"
          className="mt-auto inline-flex items-center gap-1 self-end pt-3 text-sm font-medium text-rosa-escuro group-hover:text-rosa-escuro-forte"
        >
          Abrir glossário
          <IconeProximo tamanho={15} className="transition-transform duration-200 group-hover:translate-x-0.5" />
        </span>
      </div>
    </article>
  );
}

function CartaoEsqueleto() {
  return (
    <div aria-hidden="true" className="flex gap-4 rounded-cartao border border-borda bg-white/80 p-4 sm:p-5">
      <div className="aspect-[3/4] w-18 shrink-0 rounded-miniatura bg-rosa-bebe motion-safe:animate-brilho sm:w-22" />
      <div className="flex-1 space-y-2.5 pt-1">
        <div className="h-4 w-3/5 rounded-full bg-rosa-bebe motion-safe:animate-brilho" />
        <div className="h-3 w-2/5 rounded-full bg-rosa-bebe/80 motion-safe:animate-brilho" />
        <div className="flex gap-1.5 pt-2">
          <div className="h-5 w-20 rounded-full bg-rosa-bebe/80 motion-safe:animate-brilho" />
          <div className="h-5 w-24 rounded-full bg-rosa-bebe/80 motion-safe:animate-brilho" />
        </div>
      </div>
    </div>
  );
}

// ---------- Busca em todas as obras ----------

function ResultadosDaBusca({
  lista,
  procura,
  busca,
  agora,
}: {
  lista: GlossarioDaObra[];
  /** Já normalizada. */
  procura: string;
  /** Como ela digitou (para mostrar e levar ao glossário da obra). */
  busca: string;
  agora: number;
}) {
  const grupos = lista
    .map((g) => ({ obra: g.obra, achados: g.termos.filter((t) => termoCombina(t, procura)) }))
    .filter((g) => g.achados.length > 0);
  const total = grupos.reduce((soma, g) => soma + g.achados.length, 0);

  return (
    <>
      <p role="status" className="text-sm text-cacau">
        {total === 0
          ? `Nenhum termo encontrado para “${busca}”.`
          : `${total === 1 ? "1 termo encontrado" : `${total} termos encontrados`} em ${plural(grupos.length, "obra", "obras")}`}
      </p>

      {total === 0 ? (
        <p className="mt-4 rounded-cartao border border-dashed border-peonia bg-white/80 px-5 py-6 text-center text-cacau">
          Tente procurar só um pedaço do nome, ou como ele ficou em português.
        </p>
      ) : (
        <div className="mt-4 grid gap-5">
          {grupos.map(({ obra, achados }) => (
            <section
              key={obra.id}
              aria-label={obra.titulo}
              className="rounded-cartao border border-borda bg-white px-4 py-4 shadow-suave sm:px-5"
            >
              <div className="flex items-center gap-3">
                <div className="aspect-[3/4] w-9 shrink-0 overflow-hidden rounded-lg bg-rosa-bebe">
                  <Capa url={obra.capa_url} alt="" className="size-full" tamanhoIcone={12} />
                </div>
                <h2 className="min-w-0 flex-1 truncate font-medium text-espresso">{obra.titulo}</h2>
                <Link
                  to={linkDoGlossario(obra.id, busca)}
                  className="inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-1 text-sm font-medium text-rosa-escuro hover:bg-rosa-bebe hover:text-rosa-escuro-forte"
                >
                  Abrir glossário
                  <IconeProximo tamanho={15} />
                </Link>
              </div>
              <ul className="mt-3 grid gap-1.5">
                {achados.map((termo) => (
                  <li key={termo.id}>
                    <Link
                      to={linkDoGlossario(obra.id, termo.original)}
                      className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-xl px-3 py-2 text-espresso transition-colors hover:bg-rosa-bebe"
                    >
                      <span>
                        <TextoDoTermo termo={termo} />
                      </span>
                      <SeloOrigem origem={termo.origem} />
                      {termoNovo(termo, agora) && <SeloNovo />}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </>
  );
}

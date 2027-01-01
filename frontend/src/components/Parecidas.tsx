// "Parecidas com esta": quando ela termina uma obra, até três capas com o nome. Um clique guarda em "Quero ler". Nada do que
// conta a história (resumo, gênero): ela não quer spoiler.
import { useEffect, useRef } from "react";
import { Link, useLocation } from "react-router-dom";
import { mensagemDeErro } from "../api/cliente";
import { useCriarObra, useObras, useParecidas } from "../api/consultas";
import type { ObraDoCatalogo, ObraResumo } from "../api/tipos";
import { semAnimacao } from "../utils/semAnimacao";
import { avisarMudanca } from "./AvisoApagado";
import { Botao } from "./Botao";
import { CreditoCatalogo, tipoEAno } from "./BuscaCatalogo";
import { Capa } from "./Capa";
import { AvisoErro } from "./Dialogo";
import { IconeCoracao } from "./Icones";
import { TituloSecao } from "./Layout";

const GRADE = "mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3";
const CARTAO = "flex w-full items-center gap-4 rounded-cartao border border-borda bg-white p-2.5 pr-4 text-left shadow-suave";

export function Parecidas({ obra }: { obra: ObraResumo }) {
  const parecidas = useParecidas(obra.id);
  const criar = useCriarObra();
  const obras = useObras().data ?? [];
  const secao = useRef<HTMLElement>(null);
  const { hash } = useLocation();

  // "Ver parecidas", na lista. Espera o App, que põe cada tela nova no topo.
  useEffect(() => {
    if (hash !== "#parecidas") return;
    const espera = setTimeout(() => {
      secao.current?.scrollIntoView({ block: "center", behavior: semAnimacao() ? "auto" : "smooth" });
      secao.current?.focus({ preventScroll: true });
    });
    return () => clearTimeout(espera);
  }, [hash]);

  const guardar = ({ titulo, serie_id }: ObraDoCatalogo) =>
    criar.mutate(
      { titulo, serie_id },
      {
        onSuccess: (nova) =>
          avisarMudanca({ texto: `${nova.titulo} está guardada em “Quero ler” ♡`, obraId: nova.id }),
      },
    );

  return (
    <section
      id="parecidas"
      ref={secao}
      tabIndex={-1}
      aria-labelledby="titulo-parecidas"
      className="mt-10 rounded-cartao focus-visible:outline-none"
    >
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <TituloSecao id="titulo-parecidas">Parecidas com esta</TituloSecao>
        {parecidas.data && parecidas.data.length > 0 && (
          <p className="text-sm text-cacau">Gostou? Um clique guarda em “Quero ler”.</p>
        )}
      </div>

      {parecidas.isPending && (
        <>
          <p role="status" className="sr-only">
            Procurando parecidas…
          </p>
          <div aria-hidden="true" className={GRADE}>
            {Array.from({ length: 3 }, (_, i) => (
              <div key={i} className={CARTAO}>
                <div className="aspect-[3/4] h-24 shrink-0 rounded-miniatura bg-rosa-bebe motion-safe:animate-brilho" />
                <div className="flex-1 space-y-2.5">
                  <div className="h-3.5 w-4/5 rounded-full bg-rosa-bebe motion-safe:animate-brilho" />
                  <div className="h-3 w-2/5 rounded-full bg-rosa-bebe/80 motion-safe:animate-brilho" />
                </div>
              </div>
            ))}
          </div>
        </>
      )}

      {parecidas.isError && (
        <div className="mt-4 flex max-w-2xl flex-wrap items-center gap-x-4 gap-y-2 rounded-2xl bg-baunilha px-4 py-3">
          <p role="status" className="min-w-56 flex-1 text-sm leading-relaxed text-espresso">
            {mensagemDeErro(parecidas.error)}
          </p>
          <Botao tamanho="sm" onClick={() => parecidas.refetch()} disabled={parecidas.isFetching}>
            {parecidas.isFetching ? "Procurando…" : "Tentar de novo"}
          </Botao>
        </div>
      )}

      {parecidas.data?.length === 0 && (
        <p className="mt-4 text-sm text-cacau">Ainda não conheço nenhuma parecida com esta.</p>
      )}

      {parecidas.data && parecidas.data.length > 0 && (
        <ul className={GRADE}>
          {parecidas.data.map((parecida) => {
            const naLista = obras.find((o) => o.leitura.catalogo?.url === parecida.url);
            const guardando = criar.isPending && criar.variables.serie_id === parecida.serie_id;
            const miolo = (
              <>
                <span className="block aspect-[3/4] h-24 shrink-0 overflow-hidden rounded-miniatura border border-borda bg-rosa-bebe">
                  <Capa url={parecida.capa_url} alt="" className="size-full" tamanhoIcone={18} enquadramento="centro" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="line-clamp-2 leading-snug font-medium text-espresso">{parecida.titulo}</span>
                  <span className="mt-0.5 block text-xs text-cacau">{tipoEAno(parecida)}</span>
                  <span className="mt-2 inline-flex items-center gap-1.5 text-sm font-medium text-rosa-escuro">
                    <IconeCoracao tamanho={16} fill={naLista ? "var(--color-bochecha)" : "none"} />
                    {naLista ? "Na sua lista" : guardando ? "Guardando…" : "Quero ler"}
                  </span>
                </span>
              </>
            );
            const aceso = "transition-[border-color,box-shadow,transform] duration-200 hover:-translate-y-0.5 hover:border-peonia-forte hover:shadow-elevada";
            return (
              <li key={parecida.serie_id} className="flex">
                {naLista ? (
                  <Link to={`/obras/${naLista.id}`} className={`${CARTAO} ${aceso}`}>
                    {miolo}
                  </Link>
                ) : (
                  <button
                    type="button"
                    onClick={() => guardar(parecida)}
                    disabled={criar.isPending}
                    className={`${CARTAO} ${aceso} disabled:cursor-wait disabled:opacity-70`}
                  >
                    {miolo}
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}

      {criar.isError && (
        <div className="max-w-2xl">
          <AvisoErro>{mensagemDeErro(criar.error)}</AvisoErro>
        </div>
      )}
      {parecidas.data && parecidas.data.length > 0 && (
        <p className="mt-3 text-xs text-cacau">
          <CreditoCatalogo url={obra.leitura.catalogo!.url} />
        </p>
      )}
    </section>
  );
}

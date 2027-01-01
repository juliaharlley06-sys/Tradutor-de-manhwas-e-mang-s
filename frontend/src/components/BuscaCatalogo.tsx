// A busca de obras na internet (no MangaUpdates): enquanto ela escreve o nome, aparecem até 6 capas, e ela clica na certa.
import { useRef, type ReactNode } from "react";
import { mensagemDeErro } from "../api/cliente";
import { useObras, useProcurarNoCatalogo } from "../api/consultas";
import type { ObraDoCatalogo } from "../api/tipos";
import { useParouDeEscrever } from "../utils/useParouDeEscrever";
import { Botao } from "./Botao";
import { Capa } from "./Capa";
import { IconeSair } from "./Icones";

const PRATELEIRA = "grid grid-cols-3 gap-x-3 gap-y-4 sm:grid-cols-6";

/** "Manhwa · 2022" */
export const tipoEAno = (obra: ObraDoCatalogo) => [obra.tipo, obra.ano].filter(Boolean).join(" · ");

interface PropsBusca {
  nome: string;
  aoEscolher: (obra: ObraDoCatalogo) => void;
  /** Já escolheu, e o app está anotando. */
  ocupado?: boolean;
  /** O que dizer quando não acha nenhuma. */
  naoAchou: ReactNode;
  /** O que mais dizer quando a busca está fora do ar. */
  foraDoAr?: string;
}

export function BuscaCatalogo(props: PropsBusca) {
  const caixa = useRef<HTMLDivElement>(null);
  return (
    // O foco fica aqui enquanto procura de novo (o botão some).
    <div ref={caixa} tabIndex={-1} className="focus-visible:outline-none">
      <Resultado {...props} aoProcurarDeNovo={() => caixa.current?.focus()} />
    </div>
  );
}

function Resultado({
  nome,
  aoEscolher,
  ocupado = false,
  naoAchou,
  foraDoAr = "",
  aoProcurarDeNovo,
}: PropsBusca & { aoProcurarDeNovo: () => void }) {
  const limpo = nome.trim();
  const procurado = useParouDeEscrever(limpo);
  const busca = useProcurarNoCatalogo(procurado);
  // As que já estão na lista dela vêm avisadas.
  const naLista = new Set(useObras().data?.map((o) => o.leitura.catalogo?.url));

  if (limpo.length < 2) {
    return <p className="text-sm text-cacau">As capas aparecem aqui enquanto você escreve.</p>;
  }

  const procurando = limpo !== procurado || busca.isFetching;
  if (procurando) {
    return (
      <>
        <p role="status" className="sr-only">
          Procurando {limpo}…
        </p>
        <ul aria-hidden="true" className={PRATELEIRA}>
          {Array.from({ length: 6 }, (_, i) => (
            <li key={i}>
              <div className="aspect-[3/4] rounded-miniatura bg-rosa-bebe motion-safe:animate-brilho" />
              <div className="mt-2 h-3 w-4/5 rounded-full bg-rosa-bebe motion-safe:animate-brilho" />
              <div className="mt-1.5 mb-5 h-2.5 w-3/5 rounded-full bg-rosa-bebe/80 motion-safe:animate-brilho" />
            </li>
          ))}
        </ul>
      </>
    );
  }

  if (busca.isError) {
    return (
      <div role="status" className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-2xl bg-baunilha px-4 py-3">
        <p className="min-w-56 flex-1 text-sm leading-relaxed text-espresso">
          {mensagemDeErro(busca.error)} {foraDoAr}
        </p>
        <Botao
          tamanho="sm"
          onClick={() => {
            aoProcurarDeNovo();
            busca.refetch();
          }}
        >
          Procurar de novo
        </Botao>
      </div>
    );
  }

  const achadas = busca.data ?? [];
  if (achadas.length === 0) {
    return (
      <div role="status" className="rounded-2xl bg-baunilha px-4 py-3 text-sm leading-relaxed text-espresso">
        {naoAchou}
      </div>
    );
  }

  return (
    <>
      <p role="status" className="sr-only">
        {achadas.length === 1 ? "Achei 1 obra." : `Achei ${achadas.length} obras.`}
      </p>
      <ul className={PRATELEIRA}>
        {achadas.map((obra) => (
          <li key={obra.serie_id}>
            <button
              type="button"
              onClick={() => aoEscolher(obra)}
              disabled={ocupado}
              title={obra.titulo}
              className="group block w-full rounded-miniatura text-left disabled:cursor-wait disabled:opacity-60"
            >
              <span className="relative block aspect-[3/4] overflow-hidden rounded-miniatura border border-borda bg-rosa-bebe shadow-suave transition-[transform,box-shadow,border-color] duration-200 group-enabled:group-hover:-translate-y-1 group-enabled:group-hover:border-rosa-escuro group-enabled:group-hover:shadow-elevada">
                <Capa url={obra.capa_url} alt="" className="size-full" enquadramento="centro" tamanhoIcone={22} />
                {obra.adulta && (
                  <span className="absolute top-1.5 right-1.5 rounded-full bg-white/90 px-1.5 py-px text-[0.68rem] font-medium text-espresso">
                    18+
                  </span>
                )}
              </span>
              <span className="mt-2 line-clamp-3 text-[0.82rem] leading-snug font-medium text-espresso group-enabled:group-hover:text-rosa-escuro-forte">
                {obra.titulo}
              </span>
              <span className="mt-0.5 block text-xs text-cacau">{tipoEAno(obra)}</span>
              {naLista.has(obra.url) && <span className="mt-0.5 block text-xs text-rosa-escuro">já na sua lista</span>}
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

/** De quem são os dados (o MangaUpdates pede) e o que sai do computador. */
export function CreditoBusca() {
  return (
    <p className="text-xs leading-relaxed text-cacau">
      <CreditoCatalogo url="https://www.mangaupdates.com/" />
      <span aria-hidden="true"> · </span>
      Só o nome da obra sai do computador.
    </p>
  );
}

/** "Dados do MangaUpdates", com o link da obra lá: tem que estar onde aparece algo que veio dele. */
export function CreditoCatalogo({ url, className = "" }: { url: string; className?: string }) {
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      className={`inline-flex items-center gap-1 rounded-sm underline decoration-peonia-forte underline-offset-2 transition-colors hover:text-rosa-escuro ${className}`}
    >
      Dados do MangaUpdates
      <IconeSair tamanho={12} className="shrink-0" />
      <span className="sr-only">(abre em outra aba)</span>
    </a>
  );
}

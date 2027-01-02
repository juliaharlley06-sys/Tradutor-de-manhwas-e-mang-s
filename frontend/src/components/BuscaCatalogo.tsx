// A busca de obras na internet (no MangaUpdates): enquanto ela escreve o nome, aparecem até 6 capas, e ela clica na certa.
import { useRef, type ReactNode } from "react";
import { mensagemDeErro } from "../api/cliente";
import { useObras, useProcurarNoCatalogo } from "../api/consultas";
import type { ObraDoCatalogo } from "../api/tipos";
import { useParouDeEscrever } from "../utils/useParouDeEscrever";
import { Botao } from "./Botao";
import { IconeSair } from "./Icones";
import { CapaNaPrateleira, Prateleira, PrateleiraEsqueleto } from "./Prateleira";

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
        <PrateleiraEsqueleto />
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
      <Prateleira>
        {achadas.map((obra) => (
          <CapaNaPrateleira
            key={obra.serie_id}
            titulo={obra.titulo}
            capaUrl={obra.capa_url}
            selo={obra.adulta ? "18+" : undefined}
            ocupado={ocupado}
            aoEscolher={() => aoEscolher(obra)}
          >
            <span className="mt-0.5 block text-xs text-cacau">{tipoEAno(obra)}</span>
            {naLista.has(obra.url) && <span className="mt-0.5 block text-xs text-rosa-escuro">já na sua lista</span>}
          </CapaNaPrateleira>
        ))}
      </Prateleira>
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

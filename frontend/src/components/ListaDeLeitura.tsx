// A biblioteca separada nas partes da leitura (Lendo, Em dia, Quero ler…), em lista ou em capas. O app põe cada obra na
// parte certa sozinho; só aparecem as partes que têm obra.
import { Fragment, useId, type ReactNode } from "react";
import { useFila } from "../api/consultas";
import type { ObraResumo } from "../api/tipos";
import { plural } from "../utils/formatar";
import { PARTES } from "../utils/leitura";
import { LegendaBarra } from "./BarraLeitura";
import { CreditoCatalogo } from "./BuscaCatalogo";
import { CartaoObra, CartaoObraEsqueleto } from "./CartaoObra";
import type { Janela } from "./JanelasDaObra";
import { TituloSecao } from "./Layout";
import { LinhaObra, LinhaObraEsqueleto } from "./LinhaObra";

export type Jeito = "lista" | "capas";

interface PropsLista {
  obras: ObraResumo[];
  jeito: Jeito;
  aoAbrir: (janela: Janela, obraId: number) => void;
  /** A obra que ela acabou de guardar. */
  novaId: number | null;
}

export function ListaDeLeitura({ obras, jeito, aoAbrir, novaId }: PropsLista) {
  const fila = useFila().data?.itens ?? [];
  const partes = PARTES.map((parte) => ({
    ...parte,
    obras: obras.filter((obra) => obra.leitura.situacao === parte.valor),
  })).filter((parte) => parte.obras.length > 0);

  return (
    <>
      <div className="grid gap-9">
        {partes.map((parte, i) => (
          <Parte key={parte.valor} titulo={parte.titulo} quantas={parte.obras.length} aoLado={i === 0 && <LegendaBarra />}>
            {jeito === "lista" ? (
              <ul className="grid grid-cols-1 gap-2.5">
                {parte.obras.map((obra) => (
                  <LinhaObra
                    key={obra.id}
                    obra={obra}
                    aoAbrir={(janela) => aoAbrir(janela, obra.id)}
                    naFila={fila.filter((item) => item.obra_id === obra.id).length}
                    nova={obra.id === novaId}
                  />
                ))}
              </ul>
            ) : (
              <Estante>
                {parte.obras.map((obra) => (
                  <li key={obra.id} className="flex">
                    <CartaoObra obra={obra} />
                  </li>
                ))}
              </Estante>
            )}
          </Parte>
        ))}
      </div>
      <DeOndeVem obras={obras} />
    </>
  );
}

/** Quem conta quantos capítulos já saíram e se a obra terminou, com o link de cada um (eles pedem). */
function DeOndeVem({ obras }: { obras: ObraResumo[] }) {
  const sites = new Map(
    obras
      .filter(({ leitura }) => leitura.no_site && leitura.no_site.ultimo !== null)
      .map(({ leitura }) => [leitura.site_nome!, new URL(leitura.site_url!).origin]),
  );
  const doCatalogo = obras.some((obra) => obra.leitura.catalogo);
  if (sites.size === 0 && !doCatalogo) return null;
  return (
    <p className="mt-6 text-xs leading-relaxed text-cacau">
      Quem me conta quantos capítulos já saíram e se a obra terminou:{" "}
      {[...sites].map(([nome, url]) => (
        <Fragment key={nome}>
          <a
            href={url}
            target="_blank"
            rel="noreferrer"
            className="rounded-sm underline decoration-peonia-forte underline-offset-2 transition-colors hover:text-rosa-escuro"
          >
            {nome}
            <span className="sr-only"> (abre em outra aba)</span>
          </a>
          <span aria-hidden="true"> · </span>
        </Fragment>
      ))}
      {doCatalogo && <CreditoCatalogo url="https://www.mangaupdates.com/" />}
    </p>
  );
}

function Parte({
  titulo,
  quantas,
  aoLado,
  children,
}: {
  titulo: string;
  quantas: number;
  aoLado: ReactNode;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <section aria-labelledby={id}>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-x-4 gap-y-1.5">
        <div className="flex items-baseline gap-2.5">
          <TituloSecao pequeno id={id}>
            {titulo}
          </TituloSecao>
          <span className="text-sm text-cacau">{plural(quantas, "obra", "obras")}</span>
        </div>
        {aoLado}
      </div>
      {children}
    </section>
  );
}

const Estante = ({ children }: { children: ReactNode }) => (
  <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 sm:gap-6 xl:grid-cols-4">{children}</ul>
);

/** Enquanto a biblioteca carrega, no jeito que ela escolheu. */
export function ListaEsqueleto({ jeito }: { jeito: Jeito }) {
  if (jeito === "capas") {
    return (
      <Estante>
        {Array.from({ length: 4 }, (_, i) => (
          <li key={i}>
            <CartaoObraEsqueleto />
          </li>
        ))}
      </Estante>
    );
  }
  return (
    <div className="grid gap-2.5">
      {Array.from({ length: 4 }, (_, i) => (
        <LinhaObraEsqueleto key={i} />
      ))}
    </div>
  );
}

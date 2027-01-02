// Uma lista de capítulos com caixinhas, e os atalhos que marcam vários de uma vez.
import { useEffect, useId, useRef, type ReactNode } from "react";

export interface ItemParaMarcar {
  chave: number;
  conteudo: ReactNode;
  /** À direita. */
  selo?: ReactNode;
  travado?: boolean;
}

export interface AtalhoParaMarcar {
  rotulo: string;
  chaves: number[];
  /** Por que ele está desligado, quando não há nenhum. */
  semNenhum?: string;
}

interface PropsLista {
  itens: ItemParaMarcar[];
  marcados: Set<number>;
  aoMarcar: (marcados: Set<number>) => void;
  /** O "Nenhum" já vem junto. */
  atalhos: AtalhoParaMarcar[];
  /** Entre os atalhos e a lista. */
  children?: ReactNode;
}

export function ListaParaMarcar({ itens, marcados, aoMarcar, atalhos, children }: PropsLista) {
  const idTitulo = useId();
  // Numa obra comprida, os marcados podem estar lá embaixo: a lista já abre neles.
  const lista = useRef<HTMLUListElement>(null);
  useEffect(() => {
    const primeiro = lista.current?.querySelector<HTMLElement>("li:has(:checked)");
    if (lista.current && primeiro) lista.current.scrollTop = primeiro.offsetTop - 4;
  }, []);
  const quantos = itens.filter((item) => marcados.has(item.chave)).length;
  const alternar = (chave: number, marcar: boolean) => {
    const novos = new Set(marcados);
    if (marcar) novos.add(chave);
    else novos.delete(chave);
    aoMarcar(novos);
  };

  return (
    <div className="mt-5 min-w-0" role="group" aria-labelledby={idTitulo}>
      <div className="mb-2 flex flex-wrap items-end justify-between gap-x-3 gap-y-1">
        <p id={idTitulo} className="text-sm font-medium text-espresso">
          Capítulos{" "}
          <span className="font-normal text-cacau tabular-nums">
            ({quantos} de {itens.length})
          </span>
        </p>
        <div className="flex flex-wrap items-center gap-0.5" role="group" aria-label="Marcar capítulos">
          {[...atalhos, { rotulo: "Nenhum", chaves: [] }].map(({ rotulo, chaves, semNenhum }: AtalhoParaMarcar) => (
            <button
              key={rotulo}
              type="button"
              className="rounded-full px-2.5 py-1 text-xs font-medium text-rosa-escuro transition-colors hover:bg-rosa-bebe disabled:cursor-not-allowed disabled:text-cacau/50 disabled:hover:bg-transparent"
              disabled={semNenhum !== undefined && chaves.length === 0}
              title={chaves.length === 0 ? semNenhum : undefined}
              onClick={() => aoMarcar(new Set(chaves))}
            >
              {rotulo}
            </button>
          ))}
        </div>
      </div>

      {children}

      <ul
        ref={lista}
        className="relative max-h-64 divide-y divide-borda overflow-y-auto rounded-2xl border border-borda bg-white"
      >
        {itens.map(({ chave, conteudo, selo, travado = false }) => (
          <li key={chave}>
            <label
              className={
                "flex items-center gap-3 px-3.5 py-2.5 transition-colors " +
                (travado ? "cursor-not-allowed opacity-70" : "cursor-pointer hover:bg-rosa-bebe/40")
              }
            >
              <input
                type="checkbox"
                checked={marcados.has(chave)}
                disabled={travado}
                onChange={(e) => alternar(chave, e.target.checked)}
                className="size-[1.15rem] shrink-0 cursor-[inherit] accent-rosa-escuro"
              />
              <span className="min-w-0 flex-1 truncate text-sm text-espresso">{conteudo}</span>
              {selo}
            </label>
          </li>
        ))}
      </ul>
    </div>
  );
}

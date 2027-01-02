// As capas que uma busca achou, lado a lado: ela clica na obra certa.
import type { ReactNode } from "react";
import { Capa } from "./Capa";

const GRADE = "grid grid-cols-3 gap-x-3 gap-y-4 sm:grid-cols-6";

export const Prateleira = ({ children }: { children: ReactNode }) => <ul className={GRADE}>{children}</ul>;

/** Enquanto procura. */
export function PrateleiraEsqueleto() {
  return (
    <ul aria-hidden="true" className={GRADE}>
      {Array.from({ length: 6 }, (_, i) => (
        <li key={i}>
          <div className="aspect-[3/4] rounded-miniatura bg-rosa-bebe motion-safe:animate-brilho" />
          <div className="mt-2 h-3 w-4/5 rounded-full bg-rosa-bebe motion-safe:animate-brilho" />
          <div className="mt-1.5 mb-5 h-2.5 w-3/5 rounded-full bg-rosa-bebe/80 motion-safe:animate-brilho" />
        </li>
      ))}
    </ul>
  );
}

interface PropsCapaNaPrateleira {
  titulo: string;
  capaUrl: string | null;
  /** No canto da capa. */
  selo?: string;
  /** Embaixo do título. */
  children?: ReactNode;
  ocupado: boolean;
  aoEscolher: () => void;
}

export function CapaNaPrateleira({ titulo, capaUrl, selo, children, ocupado, aoEscolher }: PropsCapaNaPrateleira) {
  return (
    <li>
      <button
        type="button"
        onClick={aoEscolher}
        disabled={ocupado}
        title={titulo}
        className="group block w-full rounded-miniatura text-left disabled:cursor-wait disabled:opacity-60"
      >
        <span className="relative block aspect-[3/4] overflow-hidden rounded-miniatura border border-borda bg-rosa-bebe shadow-suave transition-[transform,box-shadow,border-color] duration-200 group-enabled:group-hover:-translate-y-1 group-enabled:group-hover:border-rosa-escuro group-enabled:group-hover:shadow-elevada">
          <Capa url={capaUrl} alt="" className="size-full" enquadramento="centro" tamanhoIcone={22} />
          {selo && (
            <span className="absolute top-1.5 right-1.5 rounded-full bg-white/90 px-1.5 py-px text-[0.68rem] font-medium text-espresso">
              {selo}
            </span>
          )}
        </span>
        <span className="mt-2 line-clamp-3 text-[0.82rem] leading-snug font-medium text-espresso group-enabled:group-hover:text-rosa-escuro-forte">
          {titulo}
        </span>
        {children}
      </button>
    </li>
  );
}

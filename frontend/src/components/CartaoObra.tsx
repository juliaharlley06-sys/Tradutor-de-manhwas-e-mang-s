import { Link } from "react-router-dom";
import type { ObraResumo } from "../api/tipos";
import { plural } from "../utils/formatar";
import { Capa } from "./Capa";

/** Cartão de uma obra na estante: capa, título e quantos capítulos tem. */
export function CartaoObra({ obra }: { obra: ObraResumo }) {
  return (
    <Link
      to={`/obras/${obra.id}`}
      className="group flex w-full flex-col overflow-hidden rounded-cartao border border-borda bg-white shadow-suave transition-[transform,box-shadow,border-color] duration-200 hover:-translate-y-1 hover:border-peonia hover:shadow-elevada"
    >
      <div className="aspect-[3/4] overflow-hidden bg-rosa-bebe">
        <Capa
          url={obra.capa_url}
          alt={`Capa de ${obra.titulo}`}
          enquadramento={obra.capa_personalizada ? "centro" : "topo"}
          className="size-full transition-transform duration-300 group-hover:scale-[1.03]"
        />
      </div>
      <div className="flex flex-1 flex-col gap-1 px-4 pt-3 pb-4">
        <h3 className="line-clamp-2 leading-snug font-medium text-espresso">{obra.titulo}</h3>
        <p className="text-sm text-cacau">{plural(obra.total_capitulos, "capítulo", "capítulos")}</p>
      </div>
    </Link>
  );
}

/** Esqueleto do cartão, enquanto a estante carrega. */
export function CartaoObraEsqueleto() {
  return (
    <div aria-hidden="true" className="overflow-hidden rounded-cartao border border-borda bg-white/80">
      <div className="aspect-[3/4] bg-rosa-bebe motion-safe:animate-brilho" />
      <div className="space-y-2 px-4 pt-3 pb-4">
        <div className="h-4 w-4/5 rounded-full bg-rosa-bebe motion-safe:animate-brilho" />
        <div className="h-3 w-2/5 rounded-full bg-rosa-bebe/80 motion-safe:animate-brilho" />
      </div>
    </div>
  );
}

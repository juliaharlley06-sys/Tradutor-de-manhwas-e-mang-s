import { Link } from "react-router-dom";
import type { ObraResumo } from "../api/tipos";
import { plural } from "../utils/formatar";
import { ateOndeLeu, ePalpite } from "../utils/leitura";
import { BarraLeitura } from "./BarraLeitura";
import { Capa } from "./Capa";

/** Cartão de uma obra na estante: capa, título, até onde ela leu e a barrinha do quanto falta. */
export function CartaoObra({ obra }: { obra: ObraResumo }) {
  const { leitura } = obra;
  const novos = ePalpite(leitura) ? 0 : (leitura.para_baixar?.quantos ?? 0);
  return (
    <Link
      to={`/obras/${obra.id}`}
      className={
        "group flex w-full flex-col overflow-hidden rounded-cartao border bg-white transition-[transform,box-shadow,border-color] duration-200 hover:-translate-y-1 hover:border-peonia hover:shadow-elevada " +
        (obra.total_capitulos === 0 ? "border-dashed border-peonia-forte" : "border-borda shadow-suave")
      }
    >
      <div className="relative aspect-[3/4] overflow-hidden bg-rosa-bebe">
        <Capa
          url={obra.capa_url}
          alt={`Capa de ${obra.titulo}`}
          enquadramento={obra.capa_personalizada ? "centro" : "topo"}
          className="size-full transition-transform duration-300 group-hover:scale-[1.03]"
        />
        {novos > 0 && (
          <span className="absolute top-2.5 right-2.5 rotate-2 rounded-xl border-2 border-white bg-peonia px-2 py-0.5 text-xs font-medium text-espresso shadow-suave">
            {plural(novos, "novo", "novos")}
          </span>
        )}
      </div>
      <div className="flex flex-1 flex-col gap-1 px-4 pt-3 pb-4">
        <h3 className="line-clamp-2 leading-snug font-medium text-espresso">{obra.titulo}</h3>
        <p className="text-sm text-cacau">
          {ateOndeLeu(leitura)?.split(",")[0] ??
            (obra.total_capitulos === 0 ? "Ainda sem capítulos" : plural(obra.total_capitulos, "capítulo", "capítulos"))}
        </p>
        <BarraLeitura leitura={leitura} className="mt-auto h-1.5" />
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

import type { LeituraDaObra } from "../api/tipos";
import { fracoesDaBarra } from "../utils/leitura";

const TONS = { lido: "bg-rosa-escuro/80", aqui: "bg-peonia-forte", site: "bg-white" };

/**
 * A barra de três tons: o que ela leu, o que já está aqui ou com ela e o que ainda está no site. É só para o olho: a frase
 * ao lado diz o mesmo em palavras. Sem nada lido nem trazido, não aparece.
 */
export function BarraLeitura({ leitura, className = "h-2" }: { leitura: LeituraDaObra; className?: string }) {
  const fracoes = fracoesDaBarra(leitura);
  if (!fracoes) return null;
  return (
    <div aria-hidden="true" className={`flex overflow-hidden rounded-full border border-peonia bg-white ${className}`}>
      <div className={`${TONS.lido} transition-[width] duration-300`} style={{ width: `${fracoes.lido * 100}%` }} />
      <div className={`${TONS.aqui} transition-[width] duration-300`} style={{ width: `${fracoes.aqui * 100}%` }} />
    </div>
  );
}

/** O que cada tom da barra quer dizer. */
export function LegendaBarra({ className = "" }: { className?: string }) {
  return (
    <ul aria-hidden="true" className={`flex flex-wrap items-center gap-x-3.5 gap-y-1 text-xs text-cacau ${className}`}>
      {(
        [
          ["lido", "você leu"],
          ["aqui", "aqui ou com você"],
          ["site", "ainda no site"],
        ] as const
      ).map(([tom, nome]) => (
        <li key={tom} className="inline-flex items-center gap-1.5">
          <span className={`size-2.5 rounded-full border border-peonia ${TONS[tom]}`} />
          {nome}
        </li>
      ))}
    </ul>
  );
}

import type { NotaDoDiario } from "../api/tipos";
import { DIAS_DA_SEMANA, diaPorExtenso, semanasDoMes } from "../utils/datas";
import { oQueTeve } from "../utils/diario";
import { Capa } from "./Capa";
import { Carimbo } from "./Carimbos";
import { IconeBaixar } from "./Icones";

interface PropsCalendario {
  /** "2026-12" */
  mes: string;
  /** "2026-12-31" */
  hoje: string;
  notas: NotaDoDiario[];
  carregando: boolean;
  aoAbrir: (dia: string) => void;
}

const QUADRADO = "relative flex h-full min-h-[4.25rem] w-full items-end justify-end rounded-xl border p-1 sm:min-h-21 sm:p-1.5";

/** O mês, de domingo a sábado, com as capas em cada dia. Clicar num dia com capa abre o que teve nele. */
export function CalendarioDoMes({ mes, hoje, notas, carregando, aoAbrir }: PropsCalendario) {
  const soBaixou = notas.some((nota) => nota.lidos.length === 0);
  return (
    <div className="px-2 pt-3 pb-3 sm:px-4 sm:pb-4" aria-busy={carregando}>
      <table className="w-full table-fixed border-separate border-spacing-1">
        <thead>
          <tr>
            {DIAS_DA_SEMANA.map((dia) => (
              <th key={dia} scope="col" className="pb-1 text-xs font-medium text-cacau">
                <span aria-hidden="true">{dia.slice(0, 3)}</span>
                <span className="sr-only">{dia}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {semanasDoMes(mes).map((semana, i) => (
            <tr key={i}>
              {semana.map((dia, j) => (
                <td key={j} className="h-px p-0 align-top">
                  {dia && (
                    <Dia
                      dia={dia}
                      hoje={hoje}
                      notas={notas.filter((nota) => nota.dia === dia)}
                      aoAbrir={() => aoAbrir(dia)}
                    />
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {soBaixou && (
        <p className="mt-2 flex items-center gap-1.5 px-1 text-xs text-cacau">
          <IconeBaixar tamanho={14} className="shrink-0 text-rosa-escuro" />
          Capa clarinha: nesse dia você só baixou.
        </p>
      )}
    </div>
  );
}

function Dia({ dia, hoje, notas, aoAbrir }: { dia: string; hoje: string; notas: NotaDoDiario[]; aoAbrir: () => void }) {
  const eHoje = dia === hoje;
  // Cabem duas capas (uma, no celular); as outras viram um número.
  const [primeira, segunda] = notas;
  const numero = (
    <span
      className={
        "absolute z-10 text-xs leading-none tabular-nums " +
        (eHoje
          ? "top-1 left-1 flex size-5.5 items-center justify-center rounded-full bg-rosa-escuro font-bold text-white"
          : "top-1.5 left-1 text-cacau sm:left-2")
      }
    >
      {Number(dia.slice(8))}
      {eHoje && <span className="sr-only"> (hoje)</span>}
    </span>
  );

  if (notas.length === 0) {
    return (
      <div
        aria-current={eHoje ? "date" : undefined}
        className={`${QUADRADO} ${eHoje ? "border-peonia-forte" : "border-transparent bg-creme"}`}
      >
        {numero}
      </div>
    );
  }

  const falado = notas
    .map((nota) => `${nota.obra_titulo}: ${oQueTeve(nota)}${nota.terminou ? " Chegou ao fim." : ""}`)
    .join(" ");

  return (
    <button
      type="button"
      onClick={aoAbrir}
      aria-current={eHoje ? "date" : undefined}
      aria-label={`${diaPorExtenso(dia)}. ${falado}`}
      className={
        `${QUADRADO} gap-1 bg-white transition-[border-color,box-shadow,transform] duration-200 hover:-translate-y-0.5 hover:border-peonia-forte hover:shadow-elevada ` +
        (eHoje ? "border-peonia-forte" : "border-borda")
      }
    >
      {numero}
      <CapaDoDia nota={primeira} className={segunda ? "sm:w-[calc(50%-0.125rem)] sm:max-w-11" : "sm:w-[3.3rem]"} />
      {segunda && <CapaDoDia nota={segunda} className="max-w-11 max-sm:hidden sm:w-[calc(50%-0.125rem)]" />}
      {segunda && (
        <span className="absolute top-1.5 right-1 text-xs leading-none font-bold text-rosa-escuro sm:right-2">
          <span className="sm:hidden">+{notas.length - 1}</span>
          {notas.length > 2 && <span className="max-sm:hidden">+{notas.length - 2}</span>}
        </span>
      )}
    </button>
  );
}

function CapaDoDia({ nota, className }: { nota: NotaDoDiario; className: string }) {
  const soBaixou = nota.lidos.length === 0;
  return (
    <span className={`relative block aspect-[3/4] w-[1.9rem] ${className}`}>
      <span
        className={`block size-full overflow-hidden rounded-lg border border-borda bg-rosa-bebe ${soBaixou ? "opacity-45 saturate-50" : ""}`}
      >
        <Capa url={nota.capa_url} alt="" className="size-full" tamanhoIcone={12} />
      </span>
      {soBaixou && (
        <span className="absolute -right-1 -bottom-1 flex size-5 items-center justify-center rounded-full border border-borda bg-white text-rosa-escuro">
          <IconeBaixar tamanho={12} strokeWidth={2.4} />
        </span>
      )}
      {nota.terminou && (
        <span className="absolute -top-1.5 -left-1.5 -rotate-6 rounded-md border border-white bg-peonia px-1 font-fofa text-[0.78rem] leading-tight font-bold text-espresso shadow-suave max-sm:hidden">
          fim
        </span>
      )}
      {nota.carimbos.length > 0 && (
        <span className="absolute -right-1.5 -bottom-1.5 flex -space-x-1.5">
          {nota.carimbos.slice(0, 2).map((carimbo) => (
            <Carimbo key={carimbo} qual={carimbo} tamanho={24} className="max-sm:size-5" />
          ))}
        </span>
      )}
    </span>
  );
}

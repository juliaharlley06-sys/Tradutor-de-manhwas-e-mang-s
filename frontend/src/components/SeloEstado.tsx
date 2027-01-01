import type { LeituraDaObra } from "../api/tipos";
import { estadoDaObra, faixaPorExtenso, nomeDoEstado } from "../utils/leitura";

export const classesSelo =
  "inline-flex shrink-0 rounded-full px-2 py-0.5 text-xs leading-normal font-medium whitespace-nowrap text-espresso";

const CORES = {
  completa: "bg-menta",
  em_andamento: "bg-azul-bebe",
  em_pausa: "bg-baunilha",
  cancelada: "bg-pessego",
};

/** "completa", "em andamento"… Se o app não sabe, não aparece. */
export function SeloEstado({ leitura }: { leitura: LeituraDaObra }) {
  const estado = estadoDaObra(leitura);
  if (!estado) return null;
  return <span className={`${classesSelo} ${CORES[estado]}`}>{nomeDoEstado(leitura)}</span>;
}

/** "✦ saiu o 9 e o 10": ela ainda não viu que saíram. */
export function SeloNovidade({ leitura }: { leitura: LeituraDaObra }) {
  if (!leitura.novidade) return null;
  return (
    <span className={`${classesSelo} bg-estrela`}>
      <span aria-hidden="true">✦&nbsp;</span>saiu {faixaPorExtenso(leitura.novidade)}
    </span>
  );
}

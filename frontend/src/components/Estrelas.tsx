// A nota dela para a obra, de 0 a 5 estrelas: para dar (na página da obra e no recado do Mochi) e para ver (na biblioteca).
import { useState } from "react";
import type { ObraResumo } from "../api/tipos";
import { nomeDaNota } from "../utils/leitura";
import { useAnotar } from "../utils/useAnotar";
import { avisarErro } from "./AvisoApagado";
import { Estrelinha } from "./Mascote";

const CINCO = [1, 2, 3, 4, 5];

/** As cinco estrelas, para clicar, e um "0" na frente (nenhuma também é uma nota). */
export function DarEstrelas({
  obra,
  tamanho = 26,
  aoClicar,
}: {
  obra: ObraResumo;
  tamanho?: number;
  aoClicar?: () => void;
}) {
  const { darNota, ocupado } = useAnotar();
  /** Em qual o mouse está: as de antes dela se enchem. */
  const [sobre, setSobre] = useState<number | null>(null);
  const cheias = sobre ?? obra.nota ?? 0;
  const botao = (nota: number) => ({
    type: "button" as const,
    "aria-label": nomeDaNota(nota),
    "aria-pressed": obra.nota === nota,
    title: nomeDaNota(nota),
    disabled: ocupado,
    onClick: () => {
      aoClicar?.();
      darNota(obra, nota).catch(avisarErro);
    },
    onMouseEnter: () => setSobre(nota),
  });
  return (
    <div
      role="group"
      aria-label={`Sua nota para ${obra.titulo}`}
      onMouseLeave={() => setSobre(null)}
      className="inline-flex items-center text-rosa-escuro/80"
    >
      <button
        {...botao(0)}
        className={
          "mr-1 grid size-7 place-items-center rounded-full border text-sm font-medium tabular-nums transition-colors hover:border-rosa-escuro hover:text-rosa-escuro " +
          (obra.nota === 0 ? "border-espresso bg-estrela text-espresso" : "border-borda bg-white text-cacau")
        }
      >
        0
      </button>
      {CINCO.map((nota) => (
        <button
          key={nota}
          {...botao(nota)}
          className="rounded-full p-0.5 transition-transform duration-150 hover:scale-110 active:scale-95"
        >
          <Estrelinha tamanho={tamanho} vazia={nota > cheias} />
        </button>
      ))}
    </div>
  );
}

/** As estrelas que ela já deu, pequenas. Sem nota, não aparece nada. */
export function NotaDaObra({ nota, className = "" }: { nota: number | null; className?: string }) {
  if (nota === null) return null;
  return (
    <span title={nomeDaNota(nota)} className={`inline-flex shrink-0 items-center text-peonia-forte ${className}`}>
      <span className="sr-only">Sua nota: {nomeDaNota(nota)}</span>
      {CINCO.map((n) => (
        <Estrelinha key={n} tamanho={15} vazia={n > nota} />
      ))}
    </span>
  );
}

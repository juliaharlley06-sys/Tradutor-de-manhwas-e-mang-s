import type { ReactNode } from "react";

interface PropsSegmentos<T> {
  /** O que se escolhe aqui, para leitores de tela. */
  rotulo: string;
  opcoes: readonly { valor: T; rotulo: string; icone?: ReactNode }[];
  /** null = nenhuma ainda. */
  valor: T | null;
  aoTrocar: (valor: T) => void;
  className?: string;
}

/** De duas a quatro opções grudadinhas, com a escolhida em rosa (o mesmo desenho do TrocaVersao, do leitor). */
export function Segmentos<T extends string | number>({ rotulo, opcoes, valor, aoTrocar, className = "" }: PropsSegmentos<T>) {
  return (
    <div
      role="group"
      aria-label={rotulo}
      className={`inline-flex shrink-0 rounded-full border border-borda bg-white p-1 ${className}`}
    >
      {opcoes.map((opcao) => (
        <button
          key={opcao.valor}
          type="button"
          aria-pressed={valor === opcao.valor}
          onClick={() => aoTrocar(opcao.valor)}
          className={
            "inline-flex h-9 items-center gap-1.5 rounded-full px-3.5 text-sm transition-colors " +
            (valor === opcao.valor
              ? "bg-peonia font-medium text-espresso"
              : "text-cacau hover:bg-rosa-bebe hover:text-espresso")
          }
        >
          {opcao.icone}
          {opcao.rotulo}
        </button>
      ))}
    </div>
  );
}

interface PropsInterruptor {
  /** O id do texto que diz o que se liga aqui. */
  nomeadoPor: string;
  ligado: boolean;
  aoTrocar: (ligado: boolean) => void;
}

/** Liga e desliga, com a palavra ao lado: a cor nunca é o único sinal. */
export function Interruptor({ nomeadoPor, ligado, aoTrocar }: PropsInterruptor) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={ligado}
      aria-labelledby={nomeadoPor}
      onClick={() => aoTrocar(!ligado)}
      className="group inline-flex h-11 shrink-0 items-center gap-2.5 rounded-full pr-1 pl-3 text-sm font-medium text-espresso max-sm:-ml-3"
    >
      {ligado ? "Ligada" : "Desligada"}
      <span
        className={
          "flex h-7.5 w-13 items-center rounded-full border px-[3px] transition-colors duration-200 " +
          (ligado
            ? "border-rosa-escuro bg-rosa-escuro group-hover:bg-rosa-escuro-forte"
            : "border-cacau/70 bg-white group-hover:bg-creme")
        }
      >
        <span
          className={
            "flex size-5.5 items-center justify-center rounded-full text-[0.8rem] leading-none transition-[translate,background-color] duration-200 " +
            (ligado ? "translate-x-[1.35rem] bg-white text-rosa-escuro" : "bg-cacau/70 text-transparent")
          }
        >
          ♥
        </span>
      </span>
    </button>
  );
}

// Mascote original do app: o "Mochi", um bolinho macio de laço rosa
// que adora ler. Traço marrom espresso e bochechas coradas (ref.: image-7, image-8, image-10).

export type HumorMascote = "feliz" | "dormindo" | "pensando" | "preocupado";

interface PropsMascote {
  humor?: HumorMascote;
  tamanho?: number;
  /** Dá um pulinho suave de vez em quando. */
  pulando?: boolean;
  /** Texto para leitores de tela; sem ele o desenho é só decorativo. */
  rotulo?: string;
  className?: string;
}

// Cores do tema (em hex: atributos de SVG não leem variáveis CSS em todo navegador)
const TRACO = "#3e2723"; // espresso
const CORPO = "#fdf7dd"; // baunilha
const LACO = "#f5ccda"; // peônia
const BOCHECHA = "#f4a6bd";
const ESTRELA = "#f6e7a1";

export function Mascote({ humor = "feliz", tamanho = 120, pulando = false, rotulo, className = "" }: PropsMascote) {
  return (
    <svg
      width={tamanho}
      height={tamanho}
      viewBox="0 0 120 120"
      role={rotulo ? "img" : undefined}
      aria-label={rotulo}
      aria-hidden={rotulo ? undefined : true}
      className={`${pulando ? "motion-safe:animate-pulinho" : ""} ${className}`}
    >
      <g stroke={TRACO} strokeWidth={3} strokeLinecap="round" strokeLinejoin="round">
        {/* Corpinho */}
        <path
          d="M60 24c27 0 42 20 42 46 0 23-17 36-42 36S18 93 18 70c0-26 15-46 42-46Z"
          fill={CORPO}
        />
        {/* Laço */}
        <path d="M60 25c-6-9-17-11-18-3-1 7 9 8 18 3Z" fill={LACO} strokeWidth={2.5} />
        <path d="M60 25c6-9 17-11 18-3 1 7-9 8-18 3Z" fill={LACO} strokeWidth={2.5} />
        <circle cx={60} cy={25} r={3.6} fill={LACO} strokeWidth={2.5} />
      </g>

      {/* Bochechas coradas */}
      <ellipse cx={37} cy={73} rx={6.5} ry={3.8} fill={BOCHECHA} opacity={0.75} />
      <ellipse cx={83} cy={73} rx={6.5} ry={3.8} fill={BOCHECHA} opacity={0.75} />

      <Rostinho humor={humor} />

      {/* Livrinho aberto nas mãos */}
      <g stroke={TRACO} strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round">
        <path d="M60 89c-7-4-15-5-23-3v15c8-2 16-1 23 3Z" fill="#fff" />
        <path d="M60 89c7-4 15-5 23-3v15c-8-2-16-1-23 3Z" fill="#fff" />
        <path d="M44 92c4-.8 8-.5 11 .8M65 92.8c3-1.3 7-1.6 11-.8" strokeWidth={1.6} opacity={0.5} />
        <circle cx={36} cy={95} r={5} fill={CORPO} />
        <circle cx={84} cy={95} r={5} fill={CORPO} />
      </g>
    </svg>
  );
}

function Rostinho({ humor }: { humor: HumorMascote }) {
  const props = { stroke: TRACO, strokeWidth: 2.6, strokeLinecap: "round" as const, fill: "none" };
  switch (humor) {
    case "dormindo":
      return (
        <g {...props}>
          <path d="M41 63q5 4 10 0M69 63q5 4 10 0" />
          <path d="M57 73q3 2 6 0" />
          <text x={88} y={44} style={{ fontFamily: "var(--font-fofa)" }} fontSize={14} fill={TRACO} stroke="none">
            z
          </text>
          <text x={96} y={34} style={{ fontFamily: "var(--font-fofa)" }} fontSize={10} fill={TRACO} stroke="none">
            z
          </text>
        </g>
      );
    case "pensando":
      return (
        <g {...props}>
          <ellipse cx={47} cy={61} rx={3} ry={3.8} fill={TRACO} stroke="none" />
          <ellipse cx={73} cy={61} rx={3} ry={3.8} fill={TRACO} stroke="none" />
          <circle cx={60} cy={74} r={2.4} />
        </g>
      );
    case "preocupado":
      return (
        <g {...props}>
          <path d="M41 55l8-3M79 55l-8-3" strokeWidth={2.2} />
          <ellipse cx={46} cy={63} rx={3} ry={3.8} fill={TRACO} stroke="none" />
          <ellipse cx={74} cy={63} rx={3} ry={3.8} fill={TRACO} stroke="none" />
          <path d="M55 76q5-4 10 0" />
        </g>
      );
    default:
      return (
        <g {...props}>
          <ellipse cx={46} cy={62} rx={3.2} ry={4} fill={TRACO} stroke="none" />
          <ellipse cx={74} cy={62} rx={3.2} ry={4} fill={TRACO} stroke="none" />
          <circle cx={47.2} cy={60.6} r={1} fill="#fff" stroke="none" />
          <circle cx={75.2} cy={60.6} r={1} fill="#fff" stroke="none" />
          <path d="M55 71q5 5 10 0" />
        </g>
      );
  }
}

/** Estrelinha amarela, de enfeite ou nas notas (ref.: image-8). `vazia`: só o contorno, na cor do texto. */
export function Estrelinha({
  tamanho = 18,
  vazia = false,
  className = "",
}: {
  tamanho?: number;
  vazia?: boolean;
  className?: string;
}) {
  return (
    <svg width={tamanho} height={tamanho} viewBox="0 0 24 24" aria-hidden="true" className={className}>
      <path
        d="M12 2.8l2.6 5.6 6 .7-4.5 4.1 1.2 6-5.3-3-5.3 3 1.2-6L3.4 9.1l6-.7Z"
        fill={vazia ? "white" : ESTRELA}
        stroke={vazia ? "currentColor" : TRACO}
        strokeWidth={1.6}
        strokeLinejoin="round"
      />
    </svg>
  );
}

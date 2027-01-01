// Os cinco carimbos do diário, no traço do Mochi e com a beirada branca de um adesivo.
import type { ReactNode } from "react";
import type { Carimbo as QualCarimbo } from "../api/tipos";

/** Na ordem em que aparecem. */
export const CARIMBOS: { valor: QualCarimbo; nome: string }[] = [
  { valor: "amei", nome: "amei" },
  { valor: "chorei", nome: "chorei" },
  { valor: "ri", nome: "ri" },
  { valor: "quero_mais", nome: "quero mais" },
  { valor: "que_raiva", nome: "que raiva" },
];

// As cores do Mascote (em hex, como lá).
const TRACO = "#3e2723";
const LACO = "#f5ccda";
const BOCHECHA = "#f4a6bd";
const ROSA_ESCURO = "#a84d6c";

const CORACAO =
  "M24 42.5C13.5 35.5 5 27.8 5 18.2 5 11.6 9.9 7 15.6 7c3.6 0 6.7 1.9 8.4 5 1.7-3.1 4.8-5 8.4-5C38.1 7 43 11.6 43 18.2c0 9.6-8.5 17.3-19 24.3Z";
const GOTA = "M24 5c4.6 7.2 15 15.6 15 24.9C39 37.8 32.4 43 24 43S9 37.8 9 29.9C9 20.6 19.4 12.2 24 5Z";
const BOLINHO = "M24 10c11.6 0 18.3 8.1 18.3 17.9 0 9.7-7.3 14.6-18.3 14.6S5.7 37.6 5.7 27.9C5.7 18.1 12.4 10 24 10Z";
const LACINHO =
  "M24 10.6c-2.7-4.3-8.2-5-8.5-1.5-.3 3.3 4.3 3.7 8.5 1.5ZM24 10.6c2.7-4.3 8.2-5 8.5-1.5.3 3.3-4.3 3.7-8.5 1.5Z";
const ESTRELA =
  "M21.1 8.8Q24 4.5 26.9 8.8L30 13.5Q31.3 15.5 33.6 16.1L39 17.6Q44 19 40.7 23.1L37.3 27.5Q35.8 29.3 35.9 31.7L36.1 37.3Q36.3 42.5 31.5 40.7L26.2 38.7Q24 37.9 21.8 38.7L16.5 40.7Q11.7 42.5 11.9 37.3L12.1 31.7Q12.2 29.3 10.7 27.5L7.3 23.1Q4 19 9 17.6L14.4 16.1Q16.7 15.5 18 13.5Z";
const BRAVO = "M23 12.5c11 0 17.6 7.3 17.6 16.1 0 9-7 13.9-17.6 13.9S5.4 37.6 5.4 28.6C5.4 19.8 12 12.5 23 12.5Z";
const VEIA =
  "M36 4.5v1.9c0 1.5-.9 2.4-2.4 2.4h-1.9M40 4.5v1.9c0 1.5.9 2.4 2.4 2.4h1.9M31.7 12.8h1.9c1.5 0 2.4.9 2.4 2.4v1.9M44.3 12.8h-1.9c-1.5 0-2.4.9-2.4 2.4v1.9";

const Bochechas = ({ y, x1, x2, cor = BOCHECHA }: { y: number; x1: number; x2: number; cor?: string }) => (
  <g fill={cor} stroke="none">
    <ellipse cx={x1} cy={y} rx={2.9} ry={1.8} />
    <ellipse cx={x2} cy={y} rx={2.9} ry={1.8} />
  </g>
);

/** Dois olhos com brilho. */
const Olhos = ({ y, x1, x2, rx, ry }: { y: number; x1: number; x2: number; rx: number; ry: number }) => (
  <g stroke="none">
    {[x1, x2].map((x) => (
      <g key={x}>
        <ellipse cx={x} cy={y} rx={rx} ry={ry} fill={TRACO} />
        <circle cx={x + 0.8} cy={y - 1.1} r={0.95} fill="#fff" />
      </g>
    ))}
  </g>
);

/** `contorno`: o que ganha a beirada branca. */
const DESENHOS: Record<QualCarimbo, { contorno: string; desenho: ReactNode }> = {
  amei: {
    contorno: CORACAO,
    desenho: (
      <>
        <path d={CORACAO} fill="#f8b9cb" />
        <path d="M10.6 16.4c.5-2.3 2-3.9 4.2-4.3" stroke="#fff" strokeWidth={2.3} />
        <Bochechas y={25.4} x1={13} x2={35} cor="#ee8dab" />
        <path d="M14.6 21.6q2.5-3.2 5 0M28.4 21.6q2.5-3.2 5 0M21.2 25.4q2.8 3 5.6 0" />
      </>
    ),
  },
  chorei: {
    contorno: GOTA,
    desenho: (
      <>
        <path d={GOTA} fill="#c5dff4" />
        <path d="M14 26.3c.7-2.6 2.2-5.2 4-7.6" stroke="#fff" strokeWidth={2.3} />
        <Bochechas y={33.2} x1={15} x2={33} />
        <Olhos y={28.8} x1={18.4} x2={29.6} rx={2.3} ry={2.9} />
        <path d="M14.9 24.6l3.3-1.5M33.1 24.6l-3.3-1.5" strokeWidth={1.7} />
        <path d="M20.9 35.2q1.55-1.9 3.1 0t3.1 0" />
        <path d="M32.9 31.8c1.3 1.8 1.9 2.7 1.9 3.6a1.9 1.9 0 0 1-3.8 0c0-.9.6-1.8 1.9-3.6Z" fill="#fff" strokeWidth={1.2} />
      </>
    ),
  },
  ri: {
    contorno: `${BOLINHO}${LACINHO}`,
    desenho: (
      <>
        <path d={BOLINHO} fill="#fdf3cc" />
        <g fill={LACO} strokeWidth={1.7}>
          <path d={LACINHO} />
          <circle cx={24} cy={10.5} r={1.9} />
        </g>
        <Bochechas y={30.2} x1={11.8} x2={36.2} />
        <path d="M13.6 21.6l4.9 2.6-4.9 2.6M34.4 21.6l-4.9 2.6 4.9 2.6" />
        <path d="M17.8 29.3h12.4c0 5-2.6 8-6.2 8s-6.2-3-6.2-8Z" fill={ROSA_ESCURO} />
        <path d="M20.6 35.4c1.2-1.5 5.6-1.5 6.8 0-.9 1.2-2 1.9-3.4 1.9s-2.5-.7-3.4-1.9Z" fill={BOCHECHA} stroke="none" />
      </>
    ),
  },
  quero_mais: {
    contorno: ESTRELA,
    desenho: (
      <>
        <path d={ESTRELA} fill="#f9e38f" />
        <Bochechas y={29.6} x1={13.6} x2={34.4} />
        <Olhos y={24.8} x1={18.6} x2={29.4} rx={2.9} ry={3.5} />
        <path d="M21.4 29.6h5.2c0 2.3-1 3.6-2.6 3.6s-2.6-1.3-2.6-3.6Z" fill={ROSA_ESCURO} strokeWidth={1.7} />
      </>
    ),
  },
  que_raiva: {
    contorno: `${BRAVO}${VEIA}`,
    desenho: (
      <>
        <path d={BRAVO} fill="#f8c4b4" />
        <path d={VEIA} stroke={ROSA_ESCURO} strokeWidth={2.5} />
        <Bochechas y={32.4} x1={10.8} x2={35.2} cor="#ee8f8f" />
        <path d="M12.6 21.6l6.2 2.9M33.4 21.6l-6.2 2.9" />
        <ellipse cx={17.4} cy={27.6} rx={2} ry={2.5} fill={TRACO} stroke="none" />
        <ellipse cx={28.6} cy={27.6} rx={2} ry={2.5} fill={TRACO} stroke="none" />
        <path d="M19 35.6q2-2.9 4 0t4 0" />
      </>
    ),
  },
};

/** O desenho de um carimbo. É decorativo: quem usa diz o nome dele. */
export function Carimbo({ qual, tamanho = 44, className = "" }: { qual: QualCarimbo; tamanho?: number; className?: string }) {
  const { contorno, desenho } = DESENHOS[qual];
  return (
    <svg
      width={tamanho}
      height={tamanho}
      viewBox="0 0 48 48"
      fill="none"
      stroke={TRACO}
      strokeWidth={1.95}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      className={`overflow-visible drop-shadow-[0_1px_1.5px_rgb(62_39_35/0.22)] ${className}`}
    >
      <path d={contorno} fill="#fff" stroke="#fff" strokeWidth={6.6} />
      {desenho}
    </svg>
  );
}

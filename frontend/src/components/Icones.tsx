// Ícones de traço simples e arredondado, na cor do texto (currentColor).
import type { ReactNode, SVGProps } from "react";

type PropsIcone = SVGProps<SVGSVGElement> & { tamanho?: number };

function Icone({ tamanho = 20, children, ...resto }: PropsIcone & { children: ReactNode }) {
  return (
    <svg
      width={tamanho}
      height={tamanho}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.9}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      {...resto}
    >
      {children}
    </svg>
  );
}

export const IconeMais = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M12 5v14M5 12h14" />
  </Icone>
);

export const IconeLapis = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16v4Z" />
    <path d="m13.5 6.5 4 4" />
  </Icone>
);

export const IconeLixeira = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M4 7h16M10 11v6M14 11v6" />
    <path d="M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12" />
    <path d="M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2" />
  </Icone>
);

export const IconeVoltar = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M19 12H5M11 6l-6 6 6 6" />
  </Icone>
);

export const IconeAnterior = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="m15 6-6 6 6 6" />
  </Icone>
);

export const IconeProximo = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="m9 6 6 6-6 6" />
  </Icone>
);

export const IconeFechar = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M6 6l12 12M18 6 6 18" />
  </Icone>
);

export const IconeEnviar = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M12 15V4M7.5 8.5 12 4l4.5 4.5" />
    <path d="M5 14v4a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-4" />
  </Icone>
);

export const IconeArquivo = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z" />
    <path d="M14 3v5h5" />
  </Icone>
);

export const IconePasta = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z" />
  </Icone>
);

export const IconeLivro = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M12 6.5C10 5 7 4.5 4 5v13c3-.5 6 0 8 1.5 2-1.5 5-2 8-1.5V5c-3-.5-6 0-8 1.5Z" />
    <path d="M12 6.5v13" />
  </Icone>
);

export const IconeCoracao = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10Z" />
  </Icone>
);

/** Balão de fala com linhas de texto: "Ler texto" e "Revisar textos". */
export const IconeBalao = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-7l-4.5 3.5V17H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z" />
    <path d="M7.5 9h9M7.5 12.5h6" />
  </Icone>
);

/** Seta em círculo: "Ler de novo". */
export const IconeRecomecar = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M4 12a8 8 0 1 0 2.4-5.7" />
    <path d="M4 4v4.5h4.5" />
  </Icone>
);

export const IconeSetaBaixo = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="m6 9 6 6 6-6" />
  </Icone>
);

/** Letra "A" e um ideograma: idioma. */
export const IconeIdioma = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M3 19 7.5 7l4.5 12M4.8 15h5.4" />
    <path d="M14 5h7M17.5 3v2M15.5 5c.5 3 2.5 5.5 5.5 7M19.5 5c-.5 3-2.5 5.5-5.5 7" />
  </Icone>
);

/** Retângulo tracejado com "+": marcar uma área nova na página. */
export const IconeArea = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3" />
    <path d="M12 9v6M9 12h6" />
  </Icone>
);

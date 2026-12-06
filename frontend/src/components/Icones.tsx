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

/** Balão de fala com linhas de texto: "Ler texto". */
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

/** Uma seta para cima e outra para baixo: trocar a ordem da lista. */
export const IconeOrdem = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M8 19V5M4.5 8.5 8 5l3.5 3.5" />
    <path d="M16 5v14M12.5 15.5 16 19l3.5-3.5" />
  </Icone>
);

/** Balão de fala com uma estrelinha: "Traduzir" com a IA. */
export const IconeTraduzir = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M4 7h9a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H9l-3.5 3v-3H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2Z" />
    <path d="M5.5 11h6M5.5 14h3.5" />
    <path d="M19 2.5c.35 1.7 1 2.35 2.5 2.75-1.5.4-2.15 1.05-2.5 2.75-.35-1.7-1-2.35-2.5-2.75 1.5-.4 2.15-1.05 2.5-2.75Z" />
  </Icone>
);

/** Caderninho com marcador: glossário da obra. */
export const IconeGlossario = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M6 3h12a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z" />
    <path d="M8 3v18M11.5 8h4M11.5 11.5h4" />
  </Icone>
);

/** Engrenagem: Configurações. */
export const IconeEngrenagem = (p: PropsIcone) => (
  <Icone {...p}>
    <circle cx="12" cy="12" r="3" />
    <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z" />
  </Icone>
);

/** Olho aberto: mostrar a chave. */
export const IconeOlho = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z" />
    <circle cx="12" cy="12" r="3" />
  </Icone>
);

/** Olho riscado: esconder a chave. */
export const IconeOlhoFechado = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M10.6 5.6A9.6 9.6 0 0 1 12 5.5c6 0 9.5 6.5 9.5 6.5a17 17 0 0 1-2.7 3.4M6.6 6.6C4 8.3 2.5 12 2.5 12S6 18.5 12 18.5a9 9 0 0 0 4.9-1.4" />
    <path d="M9.9 9.9a3 3 0 0 0 4.2 4.2M3 3l18 18" />
  </Icone>
);

/** Visto: aprovar. */
export const IconeVisto = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="m5 12.5 4.5 4.5L19 7.5" />
  </Icone>
);

/** Seta para baixo numa bandeja: baixar. */
export const IconeBaixar = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M12 4v11M7.5 10.5 12 15l4.5-4.5" />
    <path d="M5 14v4a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-4" />
  </Icone>
);

/** Borracha: "Limpar" (apagar o texto original da página). */
export const IconeBorracha = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M14.4 4.1a1.6 1.6 0 0 1 2.2 0l3.3 3.3a1.6 1.6 0 0 1 0 2.2L11 18.5H7L4.1 15.6a1.6 1.6 0 0 1 0-2.2L14.4 4.1Z" />
    <path d="m9 9.5 5.5 5.5M11 18.5h9" />
  </Icone>
);

/** Balão de fala com a letra "A": "Colocar a tradução" (escrever o texto traduzido nos balões). */
export const IconeEscrever = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-7l-4.5 3.5V17H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z" />
    <path d="m9 13.5 3-6.5 3 6.5M10.1 11.2h3.8" />
  </Icone>
);

/** "Processar": um caminho de etapas (pontinhos ligados) com uma estrelinha no fim. */
export const IconeProcessar = (p: PropsIcone) => (
  <Icone {...p}>
    <circle cx="4.5" cy="12" r="2" />
    <path d="M6.5 12h2.5" />
    <circle cx="11" cy="12" r="2" />
    <path d="M13 12h2" />
    <path d="m18.6 8.2 1 2.1 2.3.3-1.7 1.6.4 2.3-2-1.1-2 1.1.4-2.3-1.7-1.6 2.3-.3z" />
  </Icone>
);

/** Três pontinhos: "mais ações". */
export const IconeMaisAcoes = (p: PropsIcone) => (
  <Icone {...p}>
    <circle cx="5.5" cy="12" r="1.1" fill="currentColor" />
    <circle cx="12" cy="12" r="1.1" fill="currentColor" />
    <circle cx="18.5" cy="12" r="1.1" fill="currentColor" />
  </Icone>
);

/** Lista com um "play" no primeiro item: a fila de processamento (um capítulo depois do outro). */
export const IconeFila = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M10.5 6.5H20M10.5 12H20M10.5 17.5H20" />
    <path d="M4 4.5v4l3.2-2-3.2-2Z" />
    <circle cx="5.2" cy="12" r="1" fill="currentColor" />
    <circle cx="5.2" cy="17.5" r="1" fill="currentColor" />
  </Icone>
);

/** Relógio: o tempo estimado. */
export const IconeRelogio = (p: PropsIcone) => (
  <Icone {...p}>
    <circle cx="12" cy="12" r="8.5" />
    <path d="M12 7.5V12l3 2" />
  </Icone>
);

/** Moldura com montanha e sol: uma imagem (trocar a capa). */
export const IconeImagem = (p: PropsIcone) => (
  <Icone {...p}>
    <rect x="3.5" y="4.5" width="17" height="15" rx="3" />
    <circle cx="9" cy="10" r="1.6" />
    <path d="m4.5 17.5 4.8-4.6a1.6 1.6 0 0 1 2.2 0l1.6 1.5 2.2-2.1a1.6 1.6 0 0 1 2.2 0l2.9 2.8" />
  </Icone>
);

/** Nuvem com um coraçãozinho: o site na internet (ler em qualquer lugar). */
export const IconeNuvem = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M7 18.5h10.2a4.3 4.3 0 0 0 .6-8.56A5.8 5.8 0 0 0 6.6 9.1 4.7 4.7 0 0 0 7 18.5Z" />
    <path d="M12 15.6s-2.2-1.3-2.2-2.7a1.15 1.15 0 0 1 2.2-.5 1.15 1.15 0 0 1 2.2.5c0 1.4-2.2 2.7-2.2 2.7Z" />
  </Icone>
);

/** Duas folhinhas sobrepostas: copiar. */
export const IconeCopiar = (p: PropsIcone) => (
  <Icone {...p}>
    <rect x="8.5" y="8.5" width="11" height="11" rx="2.5" />
    <path d="M15.5 8.5V6.5a2 2 0 0 0-2-2h-7a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h2" />
  </Icone>
);

/** Quadrado com uma seta saindo: abrir em outra aba. */
export const IconeAbrir = (p: PropsIcone) => (
  <Icone {...p}>
    <path d="M13.5 4.5h6v6M19.5 4.5 11 13" />
    <path d="M18 14v3.5a2 2 0 0 1-2 2H6.5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2H10" />
  </Icone>
);

/** Cadeado: o site trancado (só ela entra). */
export const IconeCadeado = (p: PropsIcone) => (
  <Icone {...p}>
    <rect x="5" y="10.5" width="14" height="10" rx="2.5" />
    <path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5" />
    <path d="M12 14.5v2" />
  </Icone>
);

/** Celular: abrir no iPad ou no celular. */
export const IconeCelular = (p: PropsIcone) => (
  <Icone {...p}>
    <rect x="6.5" y="3" width="11" height="18" rx="2.5" />
    <path d="M10.5 17.5h3" />
  </Icone>
);

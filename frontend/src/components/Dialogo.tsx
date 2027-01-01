import { useEffect, useId, useRef, type ReactNode } from "react";
import { ignorarCliqueDuplo } from "../utils/cliqueDuplo";
import { IconeFechar } from "./Icones";

const LARGURAS = {
  estreito: "max-w-md",
  largo: "max-w-xl",
  medio: "max-w-3xl",
  pagina: "max-w-4xl",
  grande: "max-w-7xl",
};

interface PropsDialogo {
  aberto: boolean;
  aoFechar: () => void;
  titulo: string;
  descricao?: ReactNode;
  children: ReactNode;
  /** Impede fechar (Esc, clique fora, X) — ex.: durante um envio. */
  bloquearFechamento?: boolean;
  /**
   * "pagina" e "grande" ocupam a altura toda da tela, e o conteúdo cuida da própria rolagem
   * (ex.: uma grade que rola, com os botões sempre à vista embaixo).
   */
  largura?: keyof typeof LARGURAS;
}

/**
 * Diálogo bonito usando o <dialog> nativo do navegador:
 * fecha com Esc, prende o foco dentro dele e escurece o fundo.
 * O conteúdo só existe enquanto está aberto (assim ele sempre começa "limpo").
 */
export function Dialogo({
  aberto,
  aoFechar,
  titulo,
  descricao,
  children,
  bloquearFechamento = false,
  largura = "estreito",
}: PropsDialogo) {
  const ref = useRef<HTMLDialogElement>(null);
  const idTitulo = useId();
  const idDescricao = useId();
  const comecouFora = useRef(false);
  const alturaToda = largura === "pagina" || largura === "grande";

  useEffect(() => {
    const dialogo = ref.current;
    if (!dialogo) return;
    if (!aberto) {
      if (dialogo.open) dialogo.close();
      return;
    }

    // Guarda quem abriu o diálogo, para devolver o foco ao fechar (ou se ele sumir da tela).
    const anterior = document.activeElement;
    if (!dialogo.open) {
      dialogo.showModal();
      // O conteúdo nasce junto com a abertura, então o foco inicial é escolhido aqui:
      // o elemento marcado com data-autofocus ou, sem ele, o primeiro item do conteúdo.
      const alvo =
        dialogo.querySelector<HTMLElement>("[data-autofocus]") ??
        dialogo.querySelector<HTMLElement>(
          "[data-conteudo] :is(input, textarea, select, button, [href], [tabindex]):not([disabled]):not([tabindex='-1'])",
        );
      alvo?.focus();
    }
    return () => {
      if (dialogo.open) dialogo.close();
      ignorarCliqueDuplo();
      if (anterior instanceof HTMLElement && anterior.isConnected) anterior.focus();
    };
  }, [aberto]);

  const tentarFechar = () => {
    if (!bloquearFechamento) aoFechar();
  };

  return (
    <dialog
      ref={ref}
      aria-labelledby={idTitulo}
      aria-describedby={descricao ? idDescricao : undefined}
      onCancel={(evento) => {
        // O React também avisa aqui do Esc de um diálogo aberto por cima deste: não é com este.
        if (evento.target !== ref.current) return;
        // Esc: quem decide se fecha é o React (mantém o estado em sincronia)
        evento.preventDefault();
        tentarFechar();
      }}
      onClose={(evento) => {
        // No segundo Esc seguido, o navegador fecha por conta própria: reabre, e quem decide continua sendo o React.
        if (evento.target !== ref.current || !aberto || ref.current.open) return;
        ref.current.showModal();
        tentarFechar();
      }}
      onPointerDown={(evento) => {
        comecouFora.current = evento.target === ref.current;
      }}
      onClick={(evento) => {
        // Clique no fundo escurecido (fora da caixa). Não vale o que começou dentro e só terminou fora, nem o
        // segundo de um clique duplo (o primeiro abriu a janela).
        if (evento.target === ref.current && comecouFora.current && evento.detail < 2) tentarFechar();
      }}
      className={
        "m-auto max-h-[calc(100dvh-2rem)] w-[calc(100vw-2rem)] overflow-hidden rounded-cartao border border-borda " +
        "bg-creme p-0 text-left text-espresso shadow-dialogo open:animate-aparecer " +
        LARGURAS[largura] +
        (alturaToda ? " h-dvh" : "")
      }
    >
      {aberto && (
        <div className={"flex flex-col " + (alturaToda ? "h-full" : "max-h-[calc(100dvh-2rem)]")}>
          {/* Nas janelas altas, o título e a descrição ficam na mesma linha: sobra mais altura para o conteúdo. */}
          <header
            className={
              "relative bg-rosa-bebe px-6 " +
              (alturaToda ? "flex flex-wrap items-baseline gap-x-4 pt-4 pr-16 pb-3.5" : "pt-5 pb-4")
            }
          >
            <h2
              id={idTitulo}
              className={
                "font-titulo text-[1.7rem] leading-tight font-semibold italic " + (alturaToda ? "lining-nums" : "pr-10")
              }
            >
              {titulo}
            </h2>
            {descricao && (
              <p id={idDescricao} className="mt-1 text-sm text-cacau">
                {descricao}
              </p>
            )}
            <button
              type="button"
              onClick={tentarFechar}
              disabled={bloquearFechamento}
              aria-label="Fechar"
              className={
                "absolute right-4 inline-flex size-9 items-center justify-center rounded-full text-cacau transition-colors " +
                "hover:bg-white/70 hover:text-espresso disabled:opacity-40 disabled:hover:bg-transparent " +
                (alturaToda ? "top-3.5" : "top-4")
              }
            >
              <IconeFechar tamanho={18} />
            </button>
            {/* Barrinha de renda na base da faixa rosa */}
            <div className="renda absolute inset-x-0 -bottom-px rotate-180" aria-hidden="true" />
          </header>
          <div
            data-conteudo
            className={alturaToda ? "flex min-h-0 flex-1 flex-col" : "overflow-y-auto px-6 pt-5 pb-6"}
          >
            {children}
          </div>
        </div>
      )}
    </dialog>
  );
}

/** Rodapé com os botões do diálogo, alinhados à direita. */
export function RodapeDialogo({ children }: { children: ReactNode }) {
  return <div className="mt-6 flex flex-wrap-reverse justify-end gap-2.5">{children}</div>;
}

/** Caixinha de erro dentro de diálogos e formulários. */
export function AvisoErro({ children }: { children: ReactNode }) {
  return (
    <div
      role="alert"
      className="mt-4 flex gap-2.5 rounded-2xl border border-rosa-escuro/30 bg-pessego/60 px-4 py-3 text-sm text-espresso"
    >
      <span aria-hidden="true" className="font-bold text-rosa-escuro">
        !
      </span>
      <p>{children}</p>
    </div>
  );
}

import { useEffect, useId, useRef, type ReactNode } from "react";
import { IconeFechar } from "./Icones";

interface PropsDialogo {
  aberto: boolean;
  aoFechar: () => void;
  titulo: string;
  descricao?: ReactNode;
  children: ReactNode;
  /** Impede fechar (Esc, clique fora, X) — ex.: durante um envio. */
  bloquearFechamento?: boolean;
  largura?: "estreito" | "largo";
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
        // Esc: quem decide se fecha é o React (mantém o estado em sincronia)
        evento.preventDefault();
        tentarFechar();
      }}
      onClick={(evento) => {
        // Clique no fundo escurecido (fora da caixa)
        if (evento.target === ref.current) tentarFechar();
      }}
      className={
        "m-auto max-h-[calc(100dvh-2rem)] w-[calc(100vw-2rem)] overflow-hidden rounded-cartao border border-borda " +
        "bg-creme p-0 text-espresso shadow-dialogo open:animate-aparecer " +
        (largura === "largo" ? "max-w-xl" : "max-w-md")
      }
    >
      {aberto && (
        <div className="flex max-h-[calc(100dvh-2rem)] flex-col">
          <header className="relative bg-rosa-bebe px-6 pt-5 pb-4">
            <h2 id={idTitulo} className="pr-10 font-titulo text-[1.7rem] leading-tight font-semibold italic">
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
              className="absolute top-4 right-4 inline-flex size-9 items-center justify-center rounded-full text-cacau transition-colors hover:bg-white/70 hover:text-espresso disabled:opacity-40 disabled:hover:bg-transparent"
            >
              <IconeFechar tamanho={18} />
            </button>
            {/* Barrinha de renda na base da faixa rosa */}
            <div className="renda absolute inset-x-0 -bottom-px rotate-180" aria-hidden="true" />
          </header>
          <div data-conteudo className="overflow-y-auto px-6 pt-5 pb-6">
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

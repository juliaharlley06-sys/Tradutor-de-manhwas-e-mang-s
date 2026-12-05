import type { InputHTMLAttributes, ReactNode, Ref, TextareaHTMLAttributes } from "react";

export const classesEntrada =
  "w-full rounded-2xl border border-borda bg-white px-4 py-2.5 text-espresso placeholder:text-cacau/60 " +
  "transition-colors hover:border-peonia focus:border-rosa-escuro focus:outline-none focus-visible:outline-none " +
  "focus:ring-3 focus:ring-peonia/70 disabled:cursor-not-allowed disabled:opacity-60 " +
  "aria-[invalid=true]:border-rosa-escuro";

interface PropsRotulo {
  id: string;
  rotulo: string;
  opcional?: boolean;
  ajuda?: ReactNode;
  erro?: string;
  children: ReactNode;
}

/** Rótulo + campo + ajuda/erro, com tudo ligado para leitores de tela. */
function Envoltorio({ id, rotulo, opcional, ajuda, erro, children }: PropsRotulo) {
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-espresso">
        {rotulo}
        {opcional && <span className="ml-1.5 font-normal text-cacau">(opcional)</span>}
      </label>
      {children}
      {erro ? (
        <p id={`${id}-erro`} className="mt-1.5 text-sm text-rosa-escuro">
          {erro}
        </p>
      ) : (
        ajuda && (
          <p id={`${id}-ajuda`} className="mt-1.5 text-[0.8rem] leading-relaxed text-cacau">
            {ajuda}
          </p>
        )
      )}
    </div>
  );
}

type PropsCampo = Omit<PropsRotulo, "children"> &
  InputHTMLAttributes<HTMLInputElement> & { ref?: Ref<HTMLInputElement> };

export function CampoTexto({ id, rotulo, opcional, ajuda, erro, className = "", ...resto }: PropsCampo) {
  return (
    <Envoltorio id={id} rotulo={rotulo} opcional={opcional} ajuda={ajuda} erro={erro}>
      <input
        id={id}
        aria-invalid={erro ? true : undefined}
        aria-describedby={erro ? `${id}-erro` : ajuda ? `${id}-ajuda` : undefined}
        className={`${classesEntrada} h-11 ${className}`}
        {...resto}
      />
    </Envoltorio>
  );
}

type PropsAreaTexto = Omit<PropsRotulo, "children"> & TextareaHTMLAttributes<HTMLTextAreaElement>;

export function AreaTexto({ id, rotulo, opcional, ajuda, erro, className = "", ...resto }: PropsAreaTexto) {
  return (
    <Envoltorio id={id} rotulo={rotulo} opcional={opcional} ajuda={ajuda} erro={erro}>
      <textarea
        id={id}
        aria-invalid={erro ? true : undefined}
        aria-describedby={erro ? `${id}-erro` : ajuda ? `${id}-ajuda` : undefined}
        className={`${classesEntrada} min-h-28 resize-y leading-relaxed ${className}`}
        {...resto}
      />
    </Envoltorio>
  );
}

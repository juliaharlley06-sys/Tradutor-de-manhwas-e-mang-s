/** Etiqueta discreta (estilo adesivo) das páginas repetidas em vários capítulos: o app não traduz. */
export function SeloPropaganda({ className = "" }: { className?: string }) {
  return (
    <span
      title="Esta página aparece igual em vários capítulos (propaganda ou créditos do grupo), então o app pula ela."
      className={
        "inline-flex items-center gap-1 rounded-full border border-white bg-baunilha px-2.5 py-0.5 text-xs font-medium text-espresso shadow-suave " +
        className
      }
    >
      <span aria-hidden="true" className="text-rosa-escuro">
        ⋆
      </span>
      Propaganda repetida — não é traduzida
    </span>
  );
}

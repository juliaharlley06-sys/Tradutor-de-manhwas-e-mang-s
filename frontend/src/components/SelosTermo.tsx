// Selinhos discretos dos termos do glossário: de onde veio e se entrou agora há pouco.
import type { OrigemTermo } from "../api/tipos";

const ORIGENS: Partial<Record<OrigemTermo, { rotulo: string; dica: string; classes: string }>> = {
  auto: {
    rotulo: "aprendido sozinho",
    dica: "O app aprendeu este termo sozinho ao traduzir.",
    classes: "bg-menta",
  },
  ia: {
    rotulo: "sugerido pelo Claude",
    dica: "O Claude sugeriu este termo ao traduzir.",
    classes: "bg-lavanda",
  },
  // "usuaria": sem selo (é o normal; o app nunca troca o que ela escreveu).
};

/** Selo de onde veio o termo. Não mostra nada para os termos escritos à mão. */
export function SeloOrigem({ origem }: { origem: OrigemTermo }) {
  const info = ORIGENS[origem];
  if (!info) return null;
  return (
    <span
      title={info.dica}
      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[0.7rem] leading-tight font-medium text-espresso ${info.classes}`}
    >
      <span aria-hidden="true">✦</span>
      {info.rotulo}
    </span>
  );
}

/** Adesivo "novo" (entrou nas últimas 24 horas); com `quantidade`, vira "3 novos". */
export function SeloNovo({ quantidade }: { quantidade?: number }) {
  const varios = quantidade !== undefined && quantidade > 1;
  return (
    <span
      title={varios ? "Entraram no glossário nas últimas 24 horas." : "Entrou no glossário nas últimas 24 horas."}
      className="inline-flex -rotate-2 items-center gap-0.5 rounded-full border-2 border-white bg-estrela px-2 py-0.5 text-[0.7rem] leading-tight font-semibold whitespace-nowrap text-espresso shadow-suave"
    >
      <span aria-hidden="true">★</span>
      {varios ? `${quantidade} novos` : "novo"}
    </span>
  );
}

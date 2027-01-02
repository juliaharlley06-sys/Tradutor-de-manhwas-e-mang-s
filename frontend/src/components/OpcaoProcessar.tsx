// O que fazer com o que ela importa: só tirar os anúncios, se as páginas já estão em português, ou "Já processar depois de
// importar" (ou "processar em fila"), com a pergunta do idioma quando a obra ainda não tem um e uma linha com o que será
// baixado na primeira vez.
import { useId } from "react";
import { useModeloLimpeza, useTradutor } from "../api/consultas";
import type { Idioma } from "../api/tipos";
import { EscolhaIdioma } from "./Idioma";

const CAIXA = "rounded-2xl border border-borda bg-creme/70 px-4 py-3";

interface PropsCaixinha {
  marcado: boolean;
  aoMarcar: (marcado: boolean) => void;
  rotulo: string;
  dica: string;
}

function Caixinha({ marcado, aoMarcar, rotulo, dica }: PropsCaixinha) {
  const idDica = useId();
  return (
    <label className="flex cursor-pointer items-start gap-3">
      <input
        type="checkbox"
        checked={marcado}
        onChange={(e) => aoMarcar(e.target.checked)}
        aria-describedby={idDica}
        className="mt-0.5 size-[1.15rem] shrink-0 cursor-pointer accent-rosa-escuro"
      />
      <span>
        <span className="block font-medium text-espresso">{rotulo}</span>
        <span id={idDica} className="mt-0.5 block text-[0.8rem] leading-relaxed text-cacau">
          {dica}
        </span>
      </span>
    </label>
  );
}

/** "Já está em português". */
export const JaEmPortugues = (props: Omit<PropsCaixinha, "rotulo">) => (
  <div className={CAIXA}>
    <Caixinha rotulo="Já está em português" {...props} />
  </div>
);

export function OpcaoProcessar({
  emPortugues,
  aoMarcarEmPortugues,
  marcado,
  aoMarcar,
  pedirIdioma,
  idioma,
  aoEscolherIdioma,
  erroIdioma,
  rotulo = "Já processar depois de importar",
  dica = "Em seguida, eu leio o texto, traduzo, limpo as páginas e coloco a tradução. Você só acompanha.",
}: {
  /** Não há o que traduzir: o capítulo vai sozinho para a fila, só para perder os anúncios. */
  emPortugues: boolean;
  aoMarcarEmPortugues: (marcado: boolean) => void;
  marcado: boolean;
  aoMarcar: (marcado: boolean) => void;
  pedirIdioma: boolean;
  idioma: Idioma | null;
  aoEscolherIdioma: (idioma: Idioma) => void;
  erroIdioma: string | null;
  rotulo?: string;
  dica?: string;
}) {
  return (
    <div className={`mt-5 ${CAIXA}`}>
      <Caixinha
        marcado={emPortugues}
        aoMarcar={aoMarcarEmPortugues}
        rotulo="Já está em português"
        dica="Não precisa traduzir: eu só tiro os anúncios do grupo de tradução."
      />
      {!emPortugues && (
        <div className="mt-3 border-t border-borda pt-3">
          <Caixinha marcado={marcado} aoMarcar={aoMarcar} rotulo={rotulo} dica={dica} />
          {marcado && pedirIdioma && (
            <div className="mt-3 sm:pl-7.5">
              <p aria-hidden="true" className="mb-2 text-sm font-medium text-espresso">
                Em que idioma estão as páginas?
              </p>
              <EscolhaIdioma valor={idioma} aoEscolher={aoEscolherIdioma} rotulo="Em que idioma estão as páginas?" />
              {erroIdioma && (
                <p role="alert" className="mt-1.5 text-[0.8rem] font-medium text-rosa-escuro">
                  {erroIdioma}
                </p>
              )}
            </div>
          )}
          {marcado && <DownloadsDaPrimeiraVez />}
        </div>
      )}
    </div>
  );
}

function DownloadsDaPrimeiraVez() {
  const tradutor = useTradutor();
  const limpeza = useModeloLimpeza();
  const faltam = [tradutor.data, limpeza.data].flatMap((d) => (d && !d.baixado ? [d.tamanho] : []));
  if (faltam.length === 0) return null;
  return (
    <p className="mt-2.5 text-[0.75rem] leading-relaxed text-cacau sm:pl-7.5">
      <span aria-hidden="true" className="text-rosa-escuro">
        ⋆{" "}
      </span>
      Na primeira vez, baixo {faltam.join(" + ")} (uma vez só).
    </p>
  );
}

// Caixinha "Já processar depois de importar" (ou "processar em fila"), com a pergunta do idioma
// quando a obra ainda não tem um e uma linha dizendo quem vai traduzir.
import { useId } from "react";
import { useConfiguracaoIA, useModeloLimpeza } from "../api/consultas";
import type { Idioma } from "../api/tipos";
import { nomeDoMotor } from "./EscolhaMotor";
import { EscolhaIdioma } from "./Idioma";

export function OpcaoProcessar({
  marcado,
  aoMarcar,
  pedirIdioma,
  idioma,
  aoEscolherIdioma,
  erroIdioma,
  rotulo = "Já processar depois de importar",
  dica = "Em seguida, eu leio o texto, traduzo, limpo as páginas e coloco a tradução. Você só acompanha.",
  textoSemChave = "Falta colar a chave do Claude: no fim, eu mostro o que fazer.",
}: {
  marcado: boolean;
  aoMarcar: (marcado: boolean) => void;
  pedirIdioma: boolean;
  idioma: Idioma | null;
  aoEscolherIdioma: (idioma: Idioma) => void;
  erroIdioma: string | null;
  rotulo?: string;
  dica?: string;
  /** Recado quando o tradutor padrão é o Claude e falta a chave. */
  textoSemChave?: string;
}) {
  const idDica = useId();
  return (
    <div className="mt-5 rounded-2xl border border-borda bg-creme/70 px-4 py-3">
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
      {marcado && pedirIdioma && (
        <div className="mt-3 sm:pl-7.5">
          <p aria-hidden="true" className="mb-2 text-sm font-medium text-espresso">
            Em que idioma esta obra foi escrita?
          </p>
          <EscolhaIdioma valor={idioma} aoEscolher={aoEscolherIdioma} rotulo="Em que idioma esta obra foi escrita?" />
          {erroIdioma && (
            <p role="alert" className="mt-1.5 text-[0.8rem] font-medium text-rosa-escuro">
              {erroIdioma}
            </p>
          )}
        </div>
      )}
      {marcado && <ResumoProcessar textoSemChave={textoSemChave} />}
    </div>
  );
}

/** Uma linha: quem vai traduzir (o padrão) e o que será baixado na primeira vez. */
function ResumoProcessar({ textoSemChave }: { textoSemChave: string }) {
  const configuracao = useConfiguracaoIA();
  const modelo = useModeloLimpeza();
  const config = configuracao.data;
  if (!config) return null;
  const downloads = [
    config.motor === "local" && !config.local_baixado ? config.tamanho_local : null,
    modelo.data && !modelo.data.baixado ? modelo.data.tamanho : null,
  ].filter((t): t is string => t != null);
  const semChave = config.motor === "claude" && !config.configurada;
  return (
    <p className="mt-2.5 text-[0.75rem] leading-relaxed text-cacau sm:pl-7.5">
      <span aria-hidden="true" className="text-rosa-escuro">
        ⋆{" "}
      </span>
      Tradução com o {nomeDoMotor(config.motor)}
      {config.motor === "local" ? " (grátis)" : ""}.
      {semChave && ` ${textoSemChave}`}
      {downloads.length > 0 && ` Na primeira vez, baixo ${downloads.join(" + ")} (uma vez só).`}
    </p>
  );
}

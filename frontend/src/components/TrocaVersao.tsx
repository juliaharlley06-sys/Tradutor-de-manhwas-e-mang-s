// Troca entre as versões da página: a original, a limpa (sem o texto original)
// e a traduzida (com a tradução nos balões). Botões grudadinhos; o escolhido fica rosa.

export type Versao = "original" | "limpa" | "traduzida";

/** Todas as versões, da menos para a mais pronta. */
export const VERSOES: readonly Versao[] = ["original", "limpa", "traduzida"];

const TEXTOS: Record<Versao, string> = {
  original: "Original",
  limpa: "Limpa",
  traduzida: "Traduzida",
};

export function TrocaVersao({
  valor,
  aoTrocar,
  rotulo = "Ver a página",
  mostrar = ["original", "limpa"],
  desabilitadas = [],
  dicas = {},
}: {
  valor: Versao;
  aoTrocar: (versao: Versao) => void;
  rotulo?: string;
  /** Quais versões aparecem (na ordem de VERSOES). */
  mostrar?: readonly Versao[];
  /** Versões que aparecem, mas ainda não existem (ex.: página ainda não limpa). */
  desabilitadas?: readonly Versao[];
  /** Texto do title de cada botão (ex.: por que está desabilitado). */
  dicas?: Partial<Record<Versao, string>>;
}) {
  return (
    <div role="group" aria-label={rotulo} className="inline-flex shrink-0 rounded-full border border-borda bg-white p-0.5">
      {VERSOES.filter((v) => mostrar.includes(v)).map((opcao) => {
        const ativo = valor === opcao;
        return (
          <button
            key={opcao}
            type="button"
            aria-pressed={ativo}
            disabled={desabilitadas.includes(opcao)}
            title={dicas[opcao]}
            onClick={() => aoTrocar(opcao)}
            className={
              "h-8 rounded-full px-3 text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-45 " +
              (ativo
                ? "bg-peonia font-medium text-espresso"
                : "text-cacau hover:bg-rosa-bebe hover:text-espresso disabled:hover:bg-transparent")
            }
          >
            {TEXTOS[opcao]}
          </button>
        );
      })}
    </div>
  );
}

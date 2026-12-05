// Troca entre a página original e a página limpa (sem o texto original).
// Dois botões grudadinhos; o escolhido fica rosa.

export type Versao = "original" | "limpa";

export function TrocaVersao({
  valor,
  aoTrocar,
  rotulo = "Ver a página",
  desabilitarLimpa = false,
  dicaLimpa,
}: {
  valor: Versao;
  aoTrocar: (versao: Versao) => void;
  rotulo?: string;
  /** Página ainda sem versão limpa. */
  desabilitarLimpa?: boolean;
  /** Texto do title no botão "Limpa" (ex.: por que está desabilitado). */
  dicaLimpa?: string;
}) {
  const opcoes: { valor: Versao; texto: string }[] = [
    { valor: "original", texto: "Original" },
    { valor: "limpa", texto: "Limpa" },
  ];
  return (
    <div role="group" aria-label={rotulo} className="inline-flex shrink-0 rounded-full border border-borda bg-white p-0.5">
      {opcoes.map((opcao) => {
        const ativo = valor === opcao.valor;
        const desabilitado = opcao.valor === "limpa" && desabilitarLimpa;
        return (
          <button
            key={opcao.valor}
            type="button"
            aria-pressed={ativo}
            disabled={desabilitado}
            title={opcao.valor === "limpa" ? dicaLimpa : undefined}
            onClick={() => aoTrocar(opcao.valor)}
            className={
              "h-8 rounded-full px-3 text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-45 " +
              (ativo
                ? "bg-peonia font-medium text-espresso"
                : "text-cacau hover:bg-rosa-bebe hover:text-espresso disabled:hover:bg-transparent")
            }
          >
            {opcao.texto}
          </button>
        );
      })}
    </div>
  );
}

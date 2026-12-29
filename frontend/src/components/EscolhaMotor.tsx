// Escolha do tradutor: o Claude (pago, melhor qualidade) ou o tradutor gratuito do computador.
// Usa botões de rádio do navegador (setas do teclado e leitores de tela funcionam sozinhos),
// com cara de cartõezinhos.
import type { ConfiguracaoIA, Motor } from "../api/tipos";

interface Opcao {
  valor: Motor;
  titulo: string;
  subtitulo: string;
  /** Resumo de uma linha, para a versão compacta (diálogo). */
  resumo: string;
  pontos: string[];
}

export const OPCOES_MOTOR: Opcao[] = [
  {
    valor: "claude",
    titulo: "Claude",
    subtitulo: "Inteligência artificial da Anthropic",
    resumo: "Melhor qualidade · pago (centavos por capítulo)",
    pontos: [
      "Melhor qualidade: entende o contexto da história",
      "Pago: centavos por capítulo",
      "Precisa da chave de acesso e de internet",
    ],
  },
  {
    valor: "local",
    titulo: "Tradutor do computador",
    subtitulo: "Grátis, roda aqui mesmo",
    resumo: "Grátis · lê a cena inteira e se confere sozinho",
    pontos: [
      "Grátis, quantas vezes quiser",
      "Funciona sem internet",
      "Lê as falas em volta para entender a cena e aprende os nomes da obra",
    ],
  },
];

export const nomeDoMotor = (motor: Motor) => (motor === "claude" ? "Claude" : "tradutor do computador");

/** Situação de cada tradutor: pronto ou o que falta. */
function situacao(motor: Motor, configuracao: ConfiguracaoIA): { texto: string; pronto: boolean } {
  if (motor === "claude") {
    return configuracao.configurada
      ? { texto: "Chave pronta", pronto: true }
      : { texto: "Falta colar a chave", pronto: false };
  }
  return configuracao.local_baixado
    ? { texto: "Pronto para usar", pronto: true }
    : { texto: `Vai baixar ${configuracao.tamanho_local} na primeira vez`, pronto: false };
}

export function EscolhaMotor({
  nome,
  valor,
  aoEscolher,
  configuracao,
  compacto = false,
  desabilitado = false,
  rotulo,
}: {
  /** name dos rádios (único na tela). */
  nome: string;
  valor: Motor;
  aoEscolher: (motor: Motor) => void;
  configuracao: ConfiguracaoIA;
  compacto?: boolean;
  desabilitado?: boolean;
  /** Texto da legenda (para leitores de tela e, no modo normal, visível). */
  rotulo: string;
}) {
  return (
    <fieldset disabled={desabilitado} className="min-w-0">
      <legend className={compacto ? "mb-2 text-sm font-medium text-espresso" : "sr-only"}>{rotulo}</legend>
      <div className={`grid gap-2.5 ${compacto ? "" : "sm:grid-cols-2 sm:gap-3"}`}>
        {OPCOES_MOTOR.map((opcao) => {
          const escolhido = valor === opcao.valor;
          const estado = situacao(opcao.valor, configuracao);
          const padrao = configuracao.motor === opcao.valor;
          return (
            <label
              key={opcao.valor}
              className={
                "relative flex cursor-pointer gap-3 rounded-2xl border bg-white transition-[border-color,background-color,box-shadow] " +
                "has-[:focus-visible]:outline-[2.5px] has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-rosa-escuro " +
                "has-[:disabled]:cursor-not-allowed has-[:disabled]:opacity-60 " +
                (compacto ? "px-3.5 py-2.5 " : "px-4 py-4 ") +
                (escolhido ? "border-rosa-escuro bg-rosa-bebe/50 shadow-suave" : "border-borda hover:border-peonia hover:bg-rosa-bebe/25")
              }
            >
              <input
                type="radio"
                name={nome}
                value={opcao.valor}
                checked={escolhido}
                onChange={() => aoEscolher(opcao.valor)}
                className="sr-only"
              />
              {/* Bolinha do rádio, desenhada */}
              <span
                aria-hidden="true"
                className={
                  "mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border-2 bg-white " +
                  (escolhido ? "border-rosa-escuro" : "border-peonia-forte")
                }
              >
                {escolhido && <span className="size-2.5 rounded-full bg-rosa-escuro" />}
              </span>

              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="font-medium text-espresso">{opcao.titulo}</span>
                  {padrao && (
                    <span className="rounded-full border-2 border-white bg-peonia px-2 py-px text-[0.68rem] font-medium text-espresso shadow-suave">
                      padrão
                    </span>
                  )}
                </span>
                {compacto ? (
                  <span className="mt-0.5 block text-[0.8rem] text-cacau">{opcao.resumo}</span>
                ) : (
                  <>
                    <span className="block text-[0.8rem] text-cacau">{opcao.subtitulo}</span>
                    <span className="mt-2.5 grid gap-1 text-sm text-espresso">
                      {opcao.pontos.map((ponto) => (
                        <span key={ponto} className="flex gap-1.5">
                          <span aria-hidden="true" className="text-rosa-escuro">
                            ♡
                          </span>
                          {ponto}
                        </span>
                      ))}
                    </span>
                  </>
                )}
                <span
                  className={
                    "mt-2 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[0.72rem] font-medium text-espresso " +
                    (estado.pronto ? "bg-menta" : "bg-baunilha")
                  }
                >
                  <span aria-hidden="true">{estado.pronto ? "✓" : "⋆"}</span>
                  {estado.texto}
                </span>
              </span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

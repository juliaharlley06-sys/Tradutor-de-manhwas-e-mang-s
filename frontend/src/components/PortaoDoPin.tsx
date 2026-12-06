// "Portão" do app: no computador, deixa passar direto. Em outro aparelho (o iPad), pede o PIN
// antes de mostrar qualquer tela. Se o PIN for trocado ou tirado no computador, qualquer chamada
// da API responde 401 com codigo "pin" e o app volta para cá sozinho (ouvirPerdaDeAcesso).
import { useEffect, useId, useState, type FormEvent, type ReactNode } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { entrarComPin, ErroApi, mensagemDeErro, ouvirPerdaDeAcesso } from "../api/cliente";
import { chaves, useAcesso } from "../api/consultas";
import type { Acesso } from "../api/tipos";
import { Botao } from "./Botao";
import { classesEntrada } from "./Campo";
import { Carregando } from "./Estados";
import { IconeOlho, IconeOlhoFechado } from "./Icones";
import { Estrelinha, Mascote, type HumorMascote } from "./Mascote";

export function PortaoDoPin({ children }: { children: ReactNode }) {
  const cliente = useQueryClient();
  const acesso = useAcesso();

  // O acesso caiu no meio do uso (ex.: o PIN foi trocado no computador): volta para a tela do PIN.
  useEffect(
    () =>
      ouvirPerdaDeAcesso(() => {
        cliente.setQueryData<Acesso>(chaves.acesso, (antigo) => (antigo ? { ...antigo, liberado: false } : antigo));
        void cliente.invalidateQueries({ queryKey: chaves.acesso });
      }),
    [cliente],
  );

  if (acesso.isPending) {
    return (
      <div className="flex min-h-dvh items-center justify-center bg-creme">
        <Carregando texto="Abrindo o Tradutor…" />
      </div>
    );
  }
  // Sem resposta (o app desligado): segue para as telas, que já explicam o problema e têm "Tentar de novo".
  if (acesso.isError || acesso.data.liberado) return <>{children}</>;

  return (
    <TelaDoPin
      pinDefinido={acesso.data.pin_definido}
      conferindo={acesso.isFetching}
      aoConferirDeNovo={() => acesso.refetch()}
      aoEntrar={() => {
        cliente.setQueryData<Acesso>(chaves.acesso, (antigo) => (antigo ? { ...antigo, liberado: true } : antigo));
        // O que ficou guardado de antes (com erro de PIN) é buscado de novo.
        void cliente.invalidateQueries({ predicate: (consulta) => consulta.queryKey[0] !== chaves.acesso[0] });
      }}
    />
  );
}

/** Segundos de espera na mensagem do 429 ("Espere 27 segundos…"). */
function segundosDeEspera(mensagem: string): number {
  const achado = /(\d+)\s*segundo/.exec(mensagem);
  return achado ? Number(achado[1]) : 30;
}

function TelaDoPin({
  pinDefinido,
  conferindo,
  aoConferirDeNovo,
  aoEntrar,
}: {
  pinDefinido: boolean;
  conferindo: boolean;
  aoConferirDeNovo: () => void;
  aoEntrar: () => void;
}) {
  const [pin, setPin] = useState("");
  const [visivel, setVisivel] = useState(false);
  const [problema, setProblema] = useState<string | null>(null);
  const [esperaAte, setEsperaAte] = useState<number | null>(null);
  const [agora, setAgora] = useState(() => Date.now());
  const id = useId();
  const idMensagem = `${id}-mensagem`;

  const entrar = useMutation({ mutationFn: entrarComPin });

  // Contagem regressiva depois de muitas tentativas erradas.
  useEffect(() => {
    if (esperaAte == null) return;
    const relogio = setInterval(() => {
      const instante = Date.now();
      setAgora(instante);
      if (instante >= esperaAte) {
        setEsperaAte(null);
        setProblema("Pode tentar de novo ♡");
      }
    }, 500);
    return () => clearInterval(relogio);
  }, [esperaAte]);

  const faltam = esperaAte != null ? Math.max(1, Math.ceil((esperaAte - agora) / 1000)) : 0;
  const esperando = esperaAte != null;

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    if (entrar.isPending || esperando) return;
    if (pin.length < 4) {
      setProblema(pin ? "O PIN tem de 4 a 8 números." : "Digite o PIN para entrar.");
      return;
    }
    setProblema(null);
    entrar.mutate(pin, {
      onSuccess: aoEntrar,
      onError: (erro) => {
        setPin("");
        if (erro instanceof ErroApi && erro.status === 401) {
          setProblema("Esse PIN não confere. Tente de novo.");
        } else if (erro instanceof ErroApi && erro.status === 429) {
          const segundos = segundosDeEspera(erro.message);
          setAgora(Date.now());
          setEsperaAte(Date.now() + segundos * 1000);
          setProblema("Foram muitas tentativas erradas. Vamos dar uma pausinha.");
        } else if (erro instanceof ErroApi && erro.status === 403) {
          // O PIN foi tirado no computador enquanto esta tela estava aberta.
          aoConferirDeNovo();
        } else {
          setProblema(mensagemDeErro(erro));
        }
      },
    });
  }

  const humor: HumorMascote = esperando
    ? "dormindo"
    : entrar.isPending
      ? "pensando"
      : problema && !problema.startsWith("Pode")
        ? "preocupado"
        : "feliz";

  return (
    <div className="fundo-poa flex min-h-dvh items-center justify-center px-5 py-10 [padding-top:max(2.5rem,env(safe-area-inset-top))]">
      <main className="w-full max-w-sm animate-aparecer overflow-hidden rounded-[1.75rem] border border-borda bg-creme shadow-elevada">
        {/* Faixa rosa com o nome do app e a renda embaixo (ref.: image-4) */}
        <header className="relative bg-rosa-bebe px-6 pt-5 pb-5 text-center">
          <p className="font-titulo text-[2rem] leading-none font-semibold text-espresso italic">
            Tradutor <span aria-hidden="true" className="font-sans text-lg text-rosa-escuro not-italic">♡</span>
          </p>
          <p className="mt-1 text-[0.8rem] text-cacau">de Manhwas e Mangás</p>
          <div className="renda absolute inset-x-0 -bottom-px rotate-180" aria-hidden="true" />
        </header>

        <div className="flex flex-col items-center px-7 pt-6 pb-8 text-center">
          <div className="relative">
            <Mascote humor={humor} tamanho={104} pulando={humor === "feliz"} />
            {humor === "feliz" && <Estrelinha className="absolute -top-1 -right-3" />}
          </div>

          {pinDefinido ? (
            <form onSubmit={enviar} noValidate className="mt-3 w-full">
              <h1 className="font-titulo text-[1.75rem] leading-tight font-semibold text-espresso italic">
                Oi! Qual é o PIN?
              </h1>
              <p className="mt-1 text-[0.9rem] text-cacau">Digite o PIN que você criou no computador.</p>

              <label htmlFor={id} className="sr-only">
                PIN
              </label>
              <div className="relative mt-5">
                <input
                  id={id}
                  type="text"
                  inputMode="numeric"
                  pattern="[0-9]*"
                  autoComplete="one-time-code"
                  enterKeyHint="go"
                  autoFocus
                  maxLength={8}
                  value={pin}
                  disabled={entrar.isPending || esperando}
                  onChange={(e) => {
                    setPin(e.target.value.replace(/\D/g, "").slice(0, 8));
                    if (problema && !esperando) setProblema(null);
                  }}
                  placeholder="• • • •"
                  aria-invalid={problema && !problema.startsWith("Pode") ? true : undefined}
                  aria-describedby={idMensagem}
                  className={
                    `${classesEntrada} h-15 px-14 text-center text-[1.6rem] tracking-[0.4em] tabular-nums ` +
                    "placeholder:tracking-[0.2em] " +
                    (visivel ? "" : "[-webkit-text-security:disc]")
                  }
                />
                <button
                  type="button"
                  onClick={() => setVisivel((v) => !v)}
                  aria-label={visivel ? "Esconder o PIN" : "Mostrar o PIN"}
                  aria-pressed={visivel}
                  className="absolute top-1/2 right-2 inline-flex size-11 -translate-y-1/2 items-center justify-center rounded-full text-cacau transition-colors hover:bg-rosa-bebe hover:text-rosa-escuro"
                >
                  {visivel ? <IconeOlhoFechado tamanho={20} /> : <IconeOlho tamanho={20} />}
                </button>
              </div>

              <p
                id={idMensagem}
                role={problema ? "alert" : undefined}
                className={
                  "mt-2.5 min-h-5 text-sm " +
                  (problema && !problema.startsWith("Pode") ? "font-medium text-rosa-escuro" : "text-cacau")
                }
              >
                {problema ?? "São de 4 a 8 números."}
              </p>

              <Botao
                variante="primario"
                type="submit"
                disabled={entrar.isPending || esperando}
                className="mt-4 h-13 w-full text-[1.05rem]"
              >
                {esperando ? `Espere ${faltam} s` : entrar.isPending ? "Conferindo…" : "Entrar"}
              </Botao>

              <p className="mt-5 text-[0.78rem] leading-relaxed text-cacau">
                <span aria-hidden="true" className="text-rosa-escuro">
                  ⋆{" "}
                </span>
                Esqueceu? No computador, abra o Tradutor em <strong className="font-medium text-espresso">Configurações → Acesso pelo iPad</strong> e
                crie um PIN novo.
              </p>
            </form>
          ) : (
            <div className="mt-3 w-full">
              <span className="inline-block -rotate-2 rounded-xl border-2 border-white bg-pessego px-3 py-0.5 font-fofa text-lg font-bold text-espresso shadow-suave">
                quase la!
              </span>
              <h1 className="mt-3 font-titulo text-[1.75rem] leading-tight font-semibold text-espresso italic">
                Falta criar um PIN
              </h1>
              <p className="mt-2 text-[0.92rem] leading-relaxed text-cacau">
                No computador, abra o Tradutor e vá em{" "}
                <strong className="font-medium text-espresso">Configurações → Acesso pelo iPad</strong>. Crie um PIN
                lá e depois toque no botão abaixo.
              </p>
              <Botao
                variante="primario"
                onClick={aoConferirDeNovo}
                disabled={conferindo}
                className="mt-6 h-13 w-full text-[1.05rem]"
              >
                {conferindo ? "Conferindo…" : "Já criei, tentar de novo"}
              </Botao>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

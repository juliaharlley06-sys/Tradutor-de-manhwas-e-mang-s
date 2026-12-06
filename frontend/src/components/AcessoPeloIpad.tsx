// Configurações → "Acesso pelo iPad": criar/trocar/tirar o PIN e os endereços para abrir no iPad.
// Tudo isso só funciona no computador; em outro aparelho aparece só um recado.
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { mensagemDeErro } from "../api/cliente";
import { useAcesso, useDefinirPin, useTirarPin } from "../api/consultas";
import type { Acesso, EnderecoAcesso } from "../api/tipos";
import { Botao, BotaoIcone } from "./Botao";
import { classesEntrada } from "./Campo";
import { AvisoErro } from "./Dialogo";
import { DialogoConfirmar } from "./DialogoConfirmar";
import { Carregando, EstadoErro } from "./Estados";
import { IconeCadeado, IconeCopiar, IconeLixeira, IconeOlho, IconeOlhoFechado, IconeTablet, IconeVisto } from "./Icones";

export function AcessoPeloIpad() {
  const acesso = useAcesso();

  return (
    <section
      id="acesso-ipad"
      aria-labelledby="titulo-acesso"
      className="relative mt-8 max-w-3xl overflow-hidden rounded-cartao border border-borda bg-white shadow-suave"
    >
      <header className="relative bg-rosa-bebe px-6 pt-5 pb-4 sm:px-8">
        <h2 id="titulo-acesso" className="flex items-center gap-2.5 font-titulo text-[1.7rem] leading-tight font-semibold italic">
          <IconeTablet tamanho={22} className="shrink-0 text-rosa-escuro" />
          Acesso pelo iPad
        </h2>
        <p className="mt-1 text-sm text-cacau">
          Use o Tradutor no iPad, no Wi-Fi de casa ou de qualquer lugar, protegido por um PIN.
        </p>
        <div className="renda absolute inset-x-0 -bottom-px rotate-180" aria-hidden="true" />
      </header>

      <div className="px-6 pt-6 pb-7 sm:px-8">
        {acesso.isPending && <Carregando texto="Conferindo o acesso…" />}
        {acesso.isError && <EstadoErro erro={acesso.error} aoTentarDeNovo={() => acesso.refetch()} />}
        {acesso.data &&
          (acesso.data.do_computador ? (
            <PainelDoComputador acesso={acesso.data} />
          ) : (
            <p className="flex gap-3 rounded-2xl border border-menta bg-menta/60 px-4 py-3.5 text-sm leading-relaxed text-espresso">
              <span aria-hidden="true" className="font-bold">
                ✓
              </span>
              <span>
                Este aparelho já está liberado ♡ O PIN só pode ser criado, trocado ou tirado no computador, nesta mesma
                tela de Configurações.
              </span>
            </p>
          ))}
      </div>
    </section>
  );
}

function PainelDoComputador({ acesso }: { acesso: Acesso }) {
  const definir = useDefinirPin();
  const tirar = useTirarPin();
  const [confirmarTirar, setConfirmarTirar] = useState(false);
  const [aviso, setAviso] = useState<string | null>(null);

  return (
    <>
      {acesso.pin_definido ? (
        <div className="flex gap-3 rounded-2xl border border-menta bg-menta/60 px-4 py-3.5">
          <span aria-hidden="true" className="font-bold text-espresso">
            ✓
          </span>
          <div>
            <p className="font-medium text-espresso">PIN criado</p>
            <p className="mt-0.5 text-sm text-cacau">
              O iPad pede o PIN uma vez e depois fica liberado. Neste computador ele nunca é pedido.
            </p>
          </div>
        </div>
      ) : (
        <div className="flex gap-3 rounded-2xl border border-estrela bg-baunilha/80 px-4 py-3.5">
          <span aria-hidden="true" className="text-rosa-escuro">
            ⋆
          </span>
          <div>
            <p className="font-medium text-espresso">Ainda sem PIN</p>
            <p className="mt-0.5 text-sm text-cacau">
              Por enquanto, nenhum outro aparelho consegue entrar. Crie um PIN para usar no iPad.
            </p>
          </div>
        </div>
      )}

      {aviso && (
        <p role="status" className="mt-4 animate-aparecer rounded-2xl bg-menta/70 px-4 py-2.5 text-sm text-espresso">
          <span aria-hidden="true">✦ </span>
          {aviso}
        </p>
      )}

      <FormularioPin
        trocando={acesso.pin_definido}
        ocupado={definir.isPending}
        erro={definir.error}
        aoSalvar={(pin, limpar) => {
          setAviso(null);
          definir.mutate(pin, {
            onSuccess: () => {
              limpar();
              setAviso(
                acesso.pin_definido
                  ? "PIN trocado ♡ Na próxima vez, o iPad vai pedir o PIN novo."
                  : "PIN criado ♡ Agora é só abrir o endereço abaixo no iPad.",
              );
            },
          });
        }}
      />

      {acesso.pin_definido && (
        <div className="mt-4">
          <Botao
            variante="fantasma"
            tamanho="sm"
            onClick={() => {
              tirar.reset();
              setConfirmarTirar(true);
            }}
          >
            <IconeLixeira tamanho={16} />
            Tirar o PIN
          </Botao>
        </div>
      )}

      <div className="mt-7 border-t border-borda pt-6">
        <h3 className="font-titulo text-[1.45rem] leading-tight font-semibold text-espresso italic">
          Endereço para abrir no iPad
        </h3>
        <Enderecos enderecos={acesso.enderecos ?? []} />
      </div>

      <ComoUsar />

      <DialogoConfirmar
        aberto={confirmarTirar}
        aoFechar={() => setConfirmarTirar(false)}
        titulo="Tirar o PIN?"
        textoConfirmar="Tirar o PIN"
        ocupado={tirar.isPending}
        erro={tirar.error}
        aoConfirmar={() =>
          tirar.mutate(undefined, {
            onSuccess: () => {
              setConfirmarTirar(false);
              setAviso("PIN tirado. Outros aparelhos não entram mais até você criar um PIN de novo.");
            },
          })
        }
      >
        <p>O iPad (e qualquer outro aparelho) deixa de entrar no Tradutor. Dá para criar um PIN de novo quando quiser.</p>
      </DialogoConfirmar>
    </>
  );
}

/** PIN novo + repetir, só números (4 a 8). */
function FormularioPin({
  trocando,
  ocupado,
  erro,
  aoSalvar,
}: {
  trocando: boolean;
  ocupado: boolean;
  erro: unknown;
  aoSalvar: (pin: string, limpar: () => void) => void;
}) {
  const [pin, setPin] = useState("");
  const [repetido, setRepetido] = useState("");
  const [visivel, setVisivel] = useState(false);
  const [problema, setProblema] = useState<string | null>(null);
  const id = useId();
  const idRepetir = `${id}-repetir`;
  const idMensagem = `${id}-mensagem`;

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    if (pin.length < 4) return setProblema(pin ? "O PIN precisa ter pelo menos 4 números." : "Digite o PIN novo.");
    if (!repetido) return setProblema("Repita o PIN no segundo campo, para conferir.");
    if (pin !== repetido) return setProblema("Os dois PINs não são iguais. Confira e tente de novo.");
    setProblema(null);
    aoSalvar(pin, () => {
      setPin("");
      setRepetido("");
      setVisivel(false);
    });
  }

  const mensagemErro = problema ?? (erro != null ? mensagemDeErro(erro) : null);
  const classesPin =
    `${classesEntrada} h-11 text-lg tracking-[0.3em] tabular-nums ` + (visivel ? "" : "[-webkit-text-security:disc]");
  const propsPin = {
    type: "text",
    inputMode: "numeric" as const,
    pattern: "[0-9]*",
    autoComplete: "off",
    maxLength: 8,
    disabled: ocupado,
    "aria-invalid": mensagemErro ? true : undefined,
    "aria-describedby": idMensagem,
    className: classesPin,
  };
  const soNumeros = (valor: string) => valor.replace(/\D/g, "").slice(0, 8);

  return (
    <form onSubmit={enviar} noValidate className="mt-6">
      <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
        <div>
          <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-espresso">
            {trocando ? "PIN novo" : "Criar um PIN"}
          </label>
          <input
            id={id}
            {...propsPin}
            value={pin}
            onChange={(e) => {
              setPin(soNumeros(e.target.value));
              if (problema) setProblema(null);
            }}
          />
        </div>
        <div>
          <label htmlFor={idRepetir} className="mb-1.5 block text-sm font-medium text-espresso">
            Repetir o PIN
          </label>
          <div className="relative">
            <input
              id={idRepetir}
              {...propsPin}
              className={`${classesPin} pr-12`}
              value={repetido}
              onChange={(e) => {
                setRepetido(soNumeros(e.target.value));
                if (problema) setProblema(null);
              }}
            />
            <BotaoIcone
              aria-label={visivel ? "Esconder os números" : "Mostrar os números"}
              title={visivel ? "Esconder" : "Mostrar"}
              aria-pressed={visivel}
              onClick={() => setVisivel((v) => !v)}
              className="absolute top-0.5 right-1"
            >
              {visivel ? <IconeOlhoFechado tamanho={18} /> : <IconeOlho tamanho={18} />}
            </BotaoIcone>
          </div>
        </div>
        <Botao variante="primario" type="submit" disabled={ocupado}>
          <IconeCadeado tamanho={18} />
          {ocupado ? "Salvando…" : trocando ? "Trocar PIN" : "Criar PIN"}
        </Botao>
      </div>
      {mensagemErro ? (
        <p id={idMensagem} role="alert" className="mt-1.5 text-sm text-rosa-escuro">
          {mensagemErro}
        </p>
      ) : (
        <p id={idMensagem} className="mt-1.5 text-[0.8rem] leading-relaxed text-cacau">
          De 4 a 8 números.{" "}
          {trocando ? "Ao trocar, o iPad vai pedir o PIN novo." : "Você vai digitar esse PIN no iPad, uma vez só."}
        </p>
      )}
    </form>
  );
}

const NOMES_ENDERECO: Record<EnderecoAcesso["tipo"], string> = {
  casa: "No Wi-Fi de casa",
  tailscale: "De qualquer lugar (Tailscale)",
};

function Enderecos({ enderecos }: { enderecos: EnderecoAcesso[] }) {
  const casa = enderecos.filter((e) => e.tipo === "casa");
  const tailscale = enderecos.filter((e) => e.tipo === "tailscale");

  return (
    <div className="mt-3 space-y-2.5">
      {casa.length === 0 && tailscale.length === 0 && (
        <AvisoErro>
          Não achei o endereço deste computador na rede. Confira se ele está conectado ao Wi-Fi e abra esta tela de
          novo.
        </AvisoErro>
      )}
      {[...casa, ...tailscale].map((endereco) => (
        <LinhaEndereco key={endereco.url} endereco={endereco} />
      ))}
      {tailscale.length === 0 && (
        <p className="rounded-2xl bg-baunilha px-4 py-2.5 text-[0.8rem] leading-relaxed text-cacau">
          <span aria-hidden="true">⋆ </span>
          Para usar fora de casa, instale o <strong className="font-medium text-espresso">Tailscale</strong> no computador
          e no iPad e entre com a mesma conta: o endereço “De qualquer lugar” aparece aqui.
        </p>
      )}
    </div>
  );
}

function LinhaEndereco({ endereco }: { endereco: EnderecoAcesso }) {
  const [copiado, setCopiado] = useState(false);
  const relogio = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => {
    if (relogio.current) clearTimeout(relogio.current);
  }, []);

  async function copiar() {
    const ok = await copiarTexto(endereco.url);
    if (!ok) return;
    setCopiado(true);
    if (relogio.current) clearTimeout(relogio.current);
    relogio.current = setTimeout(() => setCopiado(false), 2200);
  }

  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-2xl border border-borda bg-creme px-4 py-3">
      <div className="min-w-0 flex-1">
        <p className="text-[0.8rem] text-cacau">{NOMES_ENDERECO[endereco.tipo]}</p>
        <p className="font-mono text-[0.95rem] break-all text-espresso select-all">{endereco.url}</p>
      </div>
      <Botao variante="secundario" tamanho="sm" onClick={copiar} aria-label={`Copiar o endereço ${endereco.url}`}>
        {copiado ? <IconeVisto tamanho={16} className="text-rosa-escuro" /> : <IconeCopiar tamanho={16} />}
        <span aria-live="polite">{copiado ? "Copiado ♡" : "Copiar"}</span>
      </Botao>
    </div>
  );
}

/** Copia para a área de transferência (com plano B para navegadores que não deixam). */
async function copiarTexto(texto: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(texto);
    return true;
  } catch {
    const campo = document.createElement("textarea");
    campo.value = texto;
    campo.setAttribute("readonly", "");
    campo.style.position = "fixed";
    campo.style.opacity = "0";
    document.body.appendChild(campo);
    campo.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    campo.remove();
    return ok;
  }
}

function ComoUsar() {
  return (
    <div className="mt-7 rounded-cartao border border-borda bg-creme px-5 py-4">
      <h3 className="font-medium text-espresso">
        <span aria-hidden="true" className="mr-1.5 text-rosa-escuro">
          ♡
        </span>
        Como usar no iPad
      </h3>
      <ol className="mt-2.5 grid gap-2 text-sm leading-relaxed text-cacau">
        <Passo numero={1}>
          O computador precisa estar <strong className="font-medium text-espresso">ligado, com o Tradutor aberto</strong>.
        </Passo>
        <Passo numero={2}>No iPad, abra o endereço acima no Safari e digite o PIN.</Passo>
        <Passo numero={3}>
          Toque em <strong className="font-medium text-espresso">Compartilhar</strong> (o quadradinho com a seta) e em{" "}
          <strong className="font-medium text-espresso">Adicionar à Tela de Início</strong>. O Tradutor vira um ícone,
          como um app. Se o ícone pedir o PIN de novo na primeira vez, é só digitar.
        </Passo>
      </ol>
    </div>
  );
}

function Passo({ numero, children }: { numero: number; children: ReactNode }) {
  return (
    <li className="flex gap-2.5">
      <span
        aria-hidden="true"
        className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-peonia text-[0.7rem] font-bold text-espresso"
      >
        {numero}
      </span>
      <span>{children}</span>
    </li>
  );
}

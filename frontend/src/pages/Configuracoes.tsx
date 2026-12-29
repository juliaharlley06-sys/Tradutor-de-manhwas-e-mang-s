import { useId, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { mensagemDeErro } from "../api/cliente";
import {
  useConfiguracaoIA,
  useEscolherMotor,
  useRemoverChaveIA,
  useSalvarChaveIA,
  useTestarConexaoIA,
} from "../api/consultas";
import type { ConfiguracaoIA } from "../api/tipos";
import { Botao, BotaoIcone } from "../components/Botao";
import { classesEntrada } from "../components/Campo";
import { CopiaDeSeguranca } from "../components/CopiaDeSeguranca";
import { AvisoErro } from "../components/Dialogo";
import { DialogoConfirmar } from "../components/DialogoConfirmar";
import { EscolhaMotor } from "../components/EscolhaMotor";
import { Carregando, EstadoErro } from "../components/Estados";
import {
  IconeEscudo,
  IconeLixeira,
  IconeOlho,
  IconeOlhoFechado,
  IconeTraduzir,
  IconeVisto,
  IconeVoltar,
} from "../components/Icones";
import { Layout, TituloSecao } from "../components/Layout";
import { useTituloDaAba } from "../utils/useTituloDaAba";

const LINK_CHAVES = "https://platform.claude.com/settings/keys";

export function Configuracoes() {
  useTituloDaAba("Configurações");
  const configuracao = useConfiguracaoIA();

  return (
    <Layout>
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 rounded-full py-1 pr-3 text-sm text-cacau transition-colors hover:text-rosa-escuro"
      >
        <IconeVoltar tamanho={16} />
        Biblioteca
      </Link>

      <div className="mt-4">
        <TituloSecao como="h1">Configurações</TituloSecao>
        <p className="mt-2 text-cacau">Ajustes do app, guardados só neste computador.</p>
      </div>

      <Cartao
        icone={<IconeEscudo tamanho={22} />}
        titulo="Cópia de segurança"
        descricao="Todos os dias o app guarda sozinho uma cópia das suas obras, traduções e glossários."
      >
        <CopiaDeSeguranca />
      </Cartao>

      <Cartao
        icone={<IconeTraduzir tamanho={22} />}
        titulo="Tradução"
        descricao="Escolha quem traduz os capítulos. Dá para trocar quando quiser, e também só numa tradução."
      >
        {configuracao.isPending && <Carregando texto="Conferindo o acesso ao Claude…" />}
        {configuracao.isError && (
          <EstadoErro erro={configuracao.error} aoTentarDeNovo={() => configuracao.refetch()} />
        )}
        {configuracao.data && (
          <>
            <EscolhaPadrao configuracao={configuracao.data} />
            <div className="mt-8 border-t border-borda pt-7">
              <h3 className="font-titulo text-[1.45rem] leading-tight font-semibold text-espresso italic">
                Chave de acesso do Claude
              </h3>
              <p className="mt-1 text-sm text-cacau">
                {configuracao.data.motor === "claude"
                  ? "O Claude precisa de uma chave sua, da Anthropic."
                  : "Só precisa se você quiser usar o Claude. O tradutor do computador funciona sem chave."}
              </p>
              <div className="mt-4">
                <PainelChave configuracao={configuracao.data} />
              </div>
            </div>
          </>
        )}
      </Cartao>
    </Layout>
  );
}

/** Um assunto das Configurações: faixa rosa com o título e, embaixo, os ajustes. */
function Cartao({
  icone,
  titulo,
  descricao,
  children,
}: {
  icone: ReactNode;
  titulo: string;
  descricao: string;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <section
      aria-labelledby={id}
      className="relative mt-8 max-w-3xl overflow-hidden rounded-cartao border border-borda bg-white shadow-suave"
    >
      <header className="relative bg-rosa-bebe px-6 pt-5 pb-4 sm:px-8">
        <h2 id={id} className="flex items-center gap-2.5 font-titulo text-[1.7rem] leading-tight font-semibold italic">
          <span className="shrink-0 text-rosa-escuro">{icone}</span>
          {titulo}
        </h2>
        <p className="mt-1 text-sm text-cacau">{descricao}</p>
        {/* Barrinha de renda na base da faixa rosa, igual aos diálogos */}
        <div className="renda absolute inset-x-0 -bottom-px rotate-180" aria-hidden="true" />
      </header>
      <div className="px-6 pt-6 pb-7 sm:px-8">{children}</div>
    </section>
  );
}

/** Os dois cartões: Claude ou tradutor do computador. Salva na hora em que escolhe. */
function EscolhaPadrao({ configuracao }: { configuracao: ConfiguracaoIA }) {
  const escolher = useEscolherMotor();
  const [salvo, setSalvo] = useState(false);
  // Enquanto salva, já mostra a opção nova marcada.
  const valor = escolher.isPending && escolher.variables ? escolher.variables : configuracao.motor;

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h3 id="titulo-motor" className="font-titulo text-[1.45rem] leading-tight font-semibold text-espresso italic">
          Quem traduz
        </h3>
        <span aria-live="polite" className="text-xs text-rosa-escuro">
          {escolher.isPending ? <span className="text-cacau">Salvando…</span> : salvo ? "salvo ♡" : ""}
        </span>
      </div>
      <EscolhaMotor
        nome="motor-padrao"
        rotulo="Tradutor padrão"
        valor={valor}
        configuracao={configuracao}
        desabilitado={escolher.isPending}
        aoEscolher={(motor) => {
          if (motor === configuracao.motor) return;
          setSalvo(false);
          escolher.mutate(motor, {
            onSuccess: () => {
              setSalvo(true);
              setTimeout(() => setSalvo(false), 2200);
            },
          });
        }}
      />
      {escolher.isError && <AvisoErro>{mensagemDeErro(escolher.error)}</AvisoErro>}
      <p className="mt-3 text-[0.8rem] leading-relaxed text-cacau">
        <span aria-hidden="true" className="text-rosa-escuro">
          ⋆{" "}
        </span>
        O escolhido aqui é o <strong className="font-medium text-espresso">padrão</strong>. Na hora de traduzir dá
        para usar o outro, só daquela vez.
      </p>
    </div>
  );
}

function PainelChave({ configuracao }: { configuracao: ConfiguracaoIA }) {
  const salvar = useSalvarChaveIA();
  const remover = useRemoverChaveIA();
  const testar = useTestarConexaoIA();
  const [confirmarRemover, setConfirmarRemover] = useState(false);
  const [aviso, setAviso] = useState<string | null>(null);

  return (
    <>
      <Situacao configuracao={configuracao} />

      {aviso && (
        <p role="status" className="mt-4 animate-aparecer rounded-2xl bg-menta/70 px-4 py-2.5 text-sm text-espresso">
          <span aria-hidden="true">✦ </span>
          {aviso}
        </p>
      )}

      <FormularioChave
        temChaveNoApp={configuracao.origem === "app"}
        ocupado={salvar.isPending}
        erro={salvar.error}
        aoSalvar={(chave, limpar) => {
          setAviso(null);
          testar.reset();
          salvar.mutate(chave, {
            onSuccess: () => {
              limpar();
              setAviso("Chave salva ♡ Se quiser, use “Testar conexão” para conferir.");
            },
          });
        }}
      />

      {/* Testar e remover */}
      <div className="mt-6 flex flex-wrap items-center gap-2.5 border-t border-borda pt-5">
        <Botao
          variante="secundario"
          disabled={!configuracao.configurada || testar.isPending}
          onClick={() => {
            setAviso(null);
            testar.mutate();
          }}
        >
          <IconeVisto tamanho={18} />
          {testar.isPending ? "Testando…" : "Testar conexão"}
        </Botao>
        {configuracao.origem === "app" && (
          <Botao
            variante="fantasma"
            onClick={() => {
              remover.reset();
              setConfirmarRemover(true);
            }}
          >
            <IconeLixeira tamanho={17} />
            Remover chave
          </Botao>
        )}
        {!configuracao.configurada && (
          <p className="text-[0.8rem] text-cacau">Salve uma chave para poder testar.</p>
        )}
      </div>

      <div aria-live="polite">
        {testar.data &&
          (testar.data.ok ? (
            <p className="mt-4 flex gap-2.5 rounded-2xl border border-menta bg-menta/60 px-4 py-3 text-sm text-espresso">
              <span aria-hidden="true">✓</span>
              {testar.data.mensagem}
            </p>
          ) : (
            <AvisoErro>{testar.data.mensagem}</AvisoErro>
          ))}
        {testar.isError && <AvisoErro>{mensagemDeErro(testar.error)}</AvisoErro>}
      </div>

      <Ajuda />

      <p className="mt-5 text-[0.8rem] text-cacau">
        Modelo do Claude: <code className="rounded-md bg-rosa-bebe px-1.5 py-0.5 text-espresso">{configuracao.modelo}</code>
      </p>

      <DialogoConfirmar
        aberto={confirmarRemover}
        aoFechar={() => setConfirmarRemover(false)}
        titulo="Remover a chave?"
        textoConfirmar="Remover chave"
        textoOcupado="Removendo…"
        ocupado={remover.isPending}
        erro={remover.error}
        aoConfirmar={() =>
          remover.mutate(undefined, {
            onSuccess: (nova) => {
              setConfirmarRemover(false);
              testar.reset();
              setAviso(
                nova.configurada
                  ? "Chave removida. O app vai usar a credencial deste computador."
                  : "Chave removida. O tradutor do computador continua funcionando; para usar o Claude, cole uma chave aqui.",
              );
            },
          })
        }
      >
        <p>
          A chave que termina em{" "}
          <strong className="font-medium text-espresso">…{configuracao.final_da_chave}</strong> vai ser apagada deste
          computador. Ela continua existindo no site da Anthropic, e você pode colar de novo quando quiser.
        </p>
      </DialogoConfirmar>
    </>
  );
}

/** Caixinha com a situação atual: pronta (e de onde vem a chave) ou faltando a chave. */
function Situacao({ configuracao }: { configuracao: ConfiguracaoIA }) {
  if (!configuracao.configurada) {
    return (
      <div className="flex gap-3 rounded-2xl border border-estrela bg-baunilha/80 px-4 py-3.5">
        <span aria-hidden="true" className="text-rosa-escuro">
          ⋆
        </span>
        <div>
          <p className="font-medium text-espresso">Nenhuma chave por enquanto</p>
          <p className="mt-0.5 text-sm text-cacau">
            Sem ela o Claude não traduz, mas o tradutor do computador funciona normalmente. Para usar o Claude, cole a
            sua chave logo abaixo.
          </p>
        </div>
      </div>
    );
  }
  return (
    <div className="flex gap-3 rounded-2xl border border-menta bg-menta/60 px-4 py-3.5">
      <span aria-hidden="true" className="font-bold text-espresso">
        ✓
      </span>
      <div>
        <p className="font-medium text-espresso">O Claude está pronto para traduzir</p>
        <p className="mt-0.5 text-sm text-cacau">
          {configuracao.origem === "app" ? (
            <>
              Chave salva no app, terminando em{" "}
              <strong className="font-medium text-espresso tabular-nums">…{configuracao.final_da_chave}</strong>.
            </>
          ) : (
            <>
              Usando a credencial deste computador. Se preferir, cole uma chave abaixo: ela passa a ser usada no
              lugar.
            </>
          )}
        </p>
      </div>
    </div>
  );
}

function FormularioChave({
  temChaveNoApp,
  ocupado,
  erro,
  aoSalvar,
}: {
  temChaveNoApp: boolean;
  ocupado: boolean;
  erro: unknown;
  aoSalvar: (chave: string, limpar: () => void) => void;
}) {
  const [chave, setChave] = useState("");
  const [visivel, setVisivel] = useState(false);
  const [problema, setProblema] = useState<string | null>(null);
  const id = useId();
  const idAjuda = `${id}-ajuda`;
  const idErro = `${id}-erro`;

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    const limpa = chave.trim();
    if (!limpa) return setProblema("Cole a chave no campo antes de salvar.");
    if (!limpa.startsWith("sk-ant-")) return setProblema("Isso não parece uma chave do Claude. A chave começa com sk-ant-.");
    if (limpa.length < 20) return setProblema("A chave parece incompleta. Confira se copiou ela inteira.");
    if (limpa.length > 300) return setProblema("A chave parece grande demais. Confira se colou só a chave.");
    setProblema(null);
    aoSalvar(limpa, () => {
      setChave("");
      setVisivel(false);
    });
  }

  const mensagemErro = problema ?? (erro != null ? mensagemDeErro(erro) : null);

  return (
    <form onSubmit={enviar} noValidate className="mt-6">
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-espresso">
        {temChaveNoApp ? "Trocar a chave" : "Colar a chave"}
      </label>
      <div className="flex flex-col gap-2.5 sm:flex-row">
        <div className="relative flex-1">
          <input
            id={id}
            type={visivel ? "text" : "password"}
            value={chave}
            onChange={(e) => {
              setChave(e.target.value);
              if (problema) setProblema(null);
            }}
            placeholder="sk-ant-…"
            autoComplete="off"
            autoCapitalize="off"
            spellCheck={false}
            maxLength={400}
            disabled={ocupado}
            aria-invalid={mensagemErro ? true : undefined}
            aria-describedby={mensagemErro ? idErro : idAjuda}
            className={`${classesEntrada} h-11 pr-12 font-mono text-sm`}
          />
          <BotaoIcone
            aria-label={visivel ? "Esconder a chave" : "Mostrar a chave"}
            title={visivel ? "Esconder" : "Mostrar"}
            aria-pressed={visivel}
            onClick={() => setVisivel((v) => !v)}
            className="absolute top-0.5 right-1"
          >
            {visivel ? <IconeOlhoFechado tamanho={18} /> : <IconeOlho tamanho={18} />}
          </BotaoIcone>
        </div>
        <Botao variante="primario" type="submit" disabled={ocupado}>
          {ocupado ? "Salvando…" : "Salvar chave"}
        </Botao>
      </div>
      {mensagemErro ? (
        <p id={idErro} role="alert" className="mt-1.5 text-sm text-rosa-escuro">
          {mensagemErro}
        </p>
      ) : (
        <p id={idAjuda} className="mt-1.5 text-[0.8rem] leading-relaxed text-cacau">
          Depois de salva, a chave fica escondida: o app mostra só o final dela.
        </p>
      )}
    </form>
  );
}

/** Explicação gentil de onde tirar a chave e de como funciona a cobrança. */
function Ajuda() {
  return (
    <div className="mt-7 rounded-cartao border border-borda bg-creme px-5 py-4">
      <h3 className="font-medium text-espresso">
        <span aria-hidden="true" className="mr-1.5 text-rosa-escuro">
          ♡
        </span>
        Como conseguir a chave do Claude
      </h3>
      <ol className="mt-2.5 grid gap-2 text-sm leading-relaxed text-cacau">
        <Passo numero={1}>
          Entre na sua conta da Anthropic e crie uma chave em{" "}
          <a
            href={LINK_CHAVES}
            target="_blank"
            rel="noopener noreferrer"
            className="font-medium text-rosa-escuro underline decoration-peonia-forte underline-offset-2 hover:decoration-rosa-escuro"
          >
            platform.claude.com/settings/keys
            <span className="sr-only"> (abre em uma nova aba)</span>
          </a>
          .
        </Passo>
        <Passo numero={2}>
          Copie a chave inteira (ela começa com <code className="rounded-md bg-rosa-bebe px-1 text-espresso">sk-ant-</code>)
          e cole no campo acima.
        </Passo>
        <Passo numero={3}>Pronto! Ela fica guardada só neste computador e não é mostrada de novo.</Passo>
      </ol>
      <p className="mt-3.5 rounded-2xl bg-baunilha px-4 py-2.5 text-[0.8rem] leading-relaxed text-cacau">
        <span aria-hidden="true">⋆ </span>
        O uso do Claude é cobrado pela Anthropic conforme a quantidade de texto traduzido (centavos por capítulo). O
        custo estimado aparece no fim de cada tradução.{" "}
        <strong className="font-medium text-espresso">Dica: defina um limite de gastos no site da Anthropic</strong>,
        assim não tem surpresa.
      </p>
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

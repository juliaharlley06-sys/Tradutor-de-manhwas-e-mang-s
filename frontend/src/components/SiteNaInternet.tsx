// Configurações → "Ler em qualquer lugar": o site na internet, na conta do Cloudflare dela.
// O app do computador envia sozinho os capítulos prontos; o site é só para ler (iPad, celular),
// mesmo com o computador desligado, e só ela entra (login com código no e-mail).
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { mensagemDeErro } from "../api/cliente";
import {
  chaves,
  useDesligarNuvem,
  useEnviarParaNuvem,
  useLigarNuvem,
  useSituacaoNuvem,
} from "../api/consultas";
import type { SituacaoNuvem } from "../api/tipos";
import { formatarTamanho, plural } from "../utils/formatar";
import { BarraProgresso } from "./BarraProgresso";
import { Botao, BotaoIcone, classesBotao } from "./Botao";
import { classesEntrada } from "./Campo";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { DialogoConfirmar } from "./DialogoConfirmar";
import { Carregando, EstadoErro } from "./Estados";
import {
  IconeAbrir,
  IconeCadeado,
  IconeCelular,
  IconeCopiar,
  IconeLixeira,
  IconeNuvem,
  IconeOlho,
  IconeOlhoFechado,
  IconeRecomecar,
  IconeSetaBaixo,
} from "./Icones";

const LINK_CADASTRO = "https://dash.cloudflare.com/sign-up";
/** O plano grátis do armazenamento do Cloudflare (R2). */
const ESPACO_GRATIS = 10 * 1024 ** 3;

const classesLink =
  "font-medium text-rosa-escuro underline decoration-peonia-forte underline-offset-2 hover:decoration-rosa-escuro";

/** Seção inteira, no mesmo cartão das outras seções das Configurações. */
export function SecaoSiteNaInternet() {
  const situacao = useSituacaoNuvem();

  return (
    <section
      aria-labelledby="titulo-site"
      className="relative mt-8 max-w-3xl overflow-hidden rounded-cartao border border-borda bg-white shadow-suave"
    >
      <header className="relative bg-rosa-bebe px-6 pt-5 pb-4 sm:px-8">
        <h2 id="titulo-site" className="flex items-center gap-2.5 font-titulo text-[1.7rem] leading-tight font-semibold italic">
          <IconeNuvem tamanho={23} className="shrink-0 text-rosa-escuro" />
          Ler em qualquer lugar
        </h2>
        <p className="mt-1 text-sm text-cacau">
          No iPad, no celular, onde você estiver, mesmo com o computador desligado.
        </p>
        <div className="renda absolute inset-x-0 -bottom-px rotate-180" aria-hidden="true" />
      </header>

      <div className="px-6 pt-6 pb-7 sm:px-8">
        {situacao.isPending && <Carregando texto="Conferindo o seu site…" />}
        {situacao.isError && <EstadoErro erro={situacao.error} aoTentarDeNovo={() => situacao.refetch()} />}
        {situacao.data && <Conteudo situacao={situacao.data} />}
      </div>
    </section>
  );
}

function Conteudo({ situacao }: { situacao: SituacaoNuvem }) {
  // Recado de sucesso (site criado, desligado, apagado), que fica entre um estado e outro.
  const [aviso, setAviso] = useState<string | null>(null);
  const [trocandoToken, setTrocandoToken] = useState(false);

  const recado = aviso && (
    <p role="status" className="mb-5 animate-aparecer rounded-2xl bg-menta/70 px-4 py-2.5 text-sm text-espresso">
      <span aria-hidden="true">✦ </span>
      {aviso}
    </p>
  );

  if (!situacao.ligada) {
    return (
      <>
        {recado}
        <Desligado aoCriar={() => setAviso("Site criado ♡ Agora só falta trancar o site (veja abaixo).")} />
      </>
    );
  }

  return (
    <>
      {recado}
      {!situacao.protecao_ligada && <FaltaTrancar />}
      <Ligado situacao={situacao} />

      {trocandoToken && (
        <div className="mt-7 animate-aparecer rounded-cartao border border-borda bg-creme px-5 py-5">
          <h3 className="font-medium text-espresso">Trocar o token</h3>
          <p className="mt-1 text-sm text-cacau">
            Cole o ID da conta e o token novo. O site continua o mesmo, com tudo o que já tem.
          </p>
          <FormularioSite
            textoBotao="Salvar o token novo"
            aoCancelar={() => setTrocandoToken(false)}
            aoCriar={() => {
              setTrocandoToken(false);
              setAviso("Token trocado ♡");
            }}
          />
        </div>
      )}

      <Rodape
        situacao={situacao}
        trocandoToken={trocandoToken}
        aoTrocarToken={() => {
          setAviso(null);
          setTrocandoToken(true);
        }}
        aoDesligar={setAviso}
      />
    </>
  );
}

// ---------- Desligado: explicação, passo a passo e formulário ----------

function Desligado({ aoCriar }: { aoCriar: () => void }) {
  return (
    <>
      <p className="leading-relaxed text-espresso">
        As obras prontas vão sozinhas para um <strong className="font-medium">site só seu</strong>. Ele abre no iPad,
        no celular, em qualquer lugar, mesmo com o computador desligado ♡
      </p>
      <ul className="mt-3.5 flex flex-wrap gap-2 text-[0.8rem] text-espresso">
        <Selinho cor="bg-menta">Grátis até 10 GB (uns 1.000 capítulos)</Selinho>
        <Selinho cor="bg-lavanda">Só você entra, com o seu e-mail</Selinho>
        <Selinho cor="bg-azul-bebe">Os capítulos vão sozinhos</Selinho>
      </ul>

      <PassoAPasso />

      <div className="mt-7 border-t border-borda pt-6">
        <h3 className="font-titulo text-[1.45rem] leading-tight font-semibold text-espresso italic">Criar o site</h3>
        <p className="mt-1 text-sm text-cacau">Depois do passo a passo, cole aqui os dois códigos que você copiou.</p>
        <FormularioSite textoBotao="Criar meu site" aoCriar={aoCriar} />
      </div>
    </>
  );
}

function Selinho({ cor, children }: { cor: string; children: ReactNode }) {
  return (
    <li className={`inline-flex items-center gap-1 rounded-full border-2 border-white px-3 py-1 shadow-suave ${cor}`}>
      <span aria-hidden="true" className="text-rosa-escuro">
        ♡
      </span>
      {children}
    </li>
  );
}

/** Nome de um botão ou menu do painel do Cloudflare (que é em inglês), para ela achar igualzinho. */
function NoPainel({ children }: { children: ReactNode }) {
  return (
    <strong className="rounded-md bg-rosa-bebe px-1.5 py-px font-medium whitespace-nowrap text-espresso">
      “{children}”
    </strong>
  );
}

function Seta() {
  return (
    <span aria-hidden="true" className="mx-0.5 text-rosa-escuro">
      →
    </span>
  );
}

function PassoNumerado({ numero, children }: { numero: number; children: ReactNode }) {
  return (
    <li className="flex gap-3">
      <span
        aria-hidden="true"
        className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full bg-peonia text-[0.75rem] font-bold text-espresso"
      >
        {numero}
      </span>
      <div className="min-w-0 flex-1">{children}</div>
    </li>
  );
}

/** "Como criar (uma vez só, ~15 min)": recolhido no começo, abre com um toque. */
function PassoAPasso() {
  return (
    <details className="group mt-6 rounded-cartao border border-borda bg-creme open:pb-5">
      <summary className="flex min-h-12 cursor-pointer list-none items-center gap-3 rounded-cartao px-5 py-3 transition-colors hover:bg-rosa-bebe/60 [&::-webkit-details-marker]:hidden">
        <span aria-hidden="true" className="text-rosa-escuro">
          ✦
        </span>
        <span className="flex-1">
          <span className="font-medium text-espresso">Como criar</span>{" "}
          <span className="text-sm text-cacau">(uma vez só, uns 15 min)</span>
        </span>
        <IconeSetaBaixo tamanho={18} className="shrink-0 text-cacau transition-transform duration-200 group-open:rotate-180" />
      </summary>

      <ol className="mt-2 grid gap-4 px-5 text-sm leading-relaxed text-cacau">
        <PassoNumerado numero={1}>
          <p>
            <strong className="font-medium text-espresso">Criar uma conta grátis no Cloudflare</strong>, com o seu
            e-mail:{" "}
            <a href={LINK_CADASTRO} target="_blank" rel="noopener noreferrer" className={classesLink}>
              dash.cloudflare.com/sign-up
              <span className="sr-only"> (abre em uma nova aba)</span>
            </a>
            .
          </p>
        </PassoNumerado>

        <PassoNumerado numero={2}>
          <p>
            <strong className="font-medium text-espresso">Ativar o armazenamento:</strong> no menu da esquerda,{" "}
            <NoPainel>R2 Object Storage</NoPainel> <Seta /> ativar o plano grátis.
          </p>
          <p className="mt-1 text-[0.8rem]">
            Pode pedir um cartão só para confirmar; não cobra nada até passar de 10 GB.
          </p>
        </PassoNumerado>

        <PassoNumerado numero={3}>
          <p>
            <strong className="font-medium text-espresso">Ativar a proteção:</strong> no menu,{" "}
            <NoPainel>Zero Trust</NoPainel> <Seta /> escolha um nome para a sua equipe (qualquer um) <Seta /> plano{" "}
            <NoPainel>Free</NoPainel> (US$ 0).
          </p>
        </PassoNumerado>

        <PassoNumerado numero={4}>
          <p>
            <strong className="font-medium text-espresso">Criar a chave para o app:</strong> clique no bonequinho no
            canto de cima <Seta /> <NoPainel>Profile</NoPainel> <Seta /> <NoPainel>API Tokens</NoPainel> <Seta />{" "}
            <NoPainel>Create Token</NoPainel> <Seta /> <NoPainel>Create Custom Token</NoPainel>.
          </p>
          <p className="mt-1.5">
            Dê o nome <NoPainel>Tradutor</NoPainel> e adicione estas permissões (todas em{" "}
            <NoPainel>Account</NoPainel>):
          </p>
          <ul className="mt-2 grid gap-1.5 rounded-2xl border border-borda bg-white px-4 py-3 text-[0.82rem]">
            <Permissao nome="Workers Scripts" nivel="Edit" />
            <Permissao nome="Workers R2 Storage" nivel="Edit" />
            <Permissao nome="Access: Apps and Policies" nivel="Read" />
            <Permissao nome="Access: Organizations, Identity Providers, and Groups" nivel="Read" />
          </ul>
          <p className="mt-1.5">Continue até o fim e copie o token (ele só aparece uma vez).</p>
        </PassoNumerado>

        <PassoNumerado numero={5}>
          <p>
            <strong className="font-medium text-espresso">Copiar o ID da conta:</strong> na página inicial da conta, no
            menu <NoPainel>⋯</NoPainel> ao lado do nome da conta (ou em <NoPainel>Workers & Pages</NoPainel>, à
            direita) <Seta /> <NoPainel>Copy account ID</NoPainel>.
          </p>
        </PassoNumerado>

        <PassoNumerado numero={6}>
          <p>
            <strong className="font-medium text-espresso">Colar os dois aqui embaixo</strong> e clicar em{" "}
            <strong className="font-medium text-espresso">Criar meu site</strong> ♡
          </p>
        </PassoNumerado>
      </ol>
    </details>
  );
}

function Permissao({ nome, nivel }: { nome: string; nivel: string }) {
  return (
    <li className="flex flex-wrap items-baseline gap-x-1.5">
      <span aria-hidden="true" className="text-rosa-escuro">
        ⋆
      </span>
      <span className="font-medium text-espresso">“{nome}”</span>
      <Seta />
      <span className="rounded-md bg-rosa-bebe px-1.5 font-medium text-espresso">{nivel}</span>
    </li>
  );
}

/** ID da conta + token. Serve para criar o site e para trocar o token depois. */
function FormularioSite({
  textoBotao,
  aoCriar,
  aoCancelar,
}: {
  textoBotao: string;
  aoCriar: () => void;
  /** Só ao trocar o token (aí o passo a passo não está na tela). */
  aoCancelar?: () => void;
}) {
  const ligar = useLigarNuvem();
  const [conta, setConta] = useState("");
  const [token, setToken] = useState("");
  const [visivel, setVisivel] = useState(false);
  const [problema, setProblema] = useState<{ campo: "conta" | "token"; texto: string } | null>(null);
  const id = useId();
  const idConta = `${id}-conta`;
  const idToken = `${id}-token`;
  const ocupado = ligar.isPending;

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    const contaLimpa = conta.trim();
    const tokenLimpo = token.trim();
    if (!contaLimpa) return setProblema({ campo: "conta", texto: "Cole o ID da conta." });
    if (!/^[0-9a-f]{32}$/i.test(contaLimpa)) {
      return setProblema({
        campo: "conta",
        texto: "Isso não parece o ID da conta. Ele tem 32 letras e números, sem espaços. Confira se copiou inteiro.",
      });
    }
    if (!tokenLimpo) return setProblema({ campo: "token", texto: "Cole o token que você criou." });
    if (/\s/.test(tokenLimpo)) {
      return setProblema({ campo: "token", texto: "O token não tem espaços. Confira se colou só ele." });
    }
    if (tokenLimpo.length < 20) {
      return setProblema({ campo: "token", texto: "O token parece incompleto. Confira se copiou ele inteiro." });
    }
    setProblema(null);
    ligar.mutate(
      { conta: contaLimpa, token: tokenLimpo },
      {
        onSuccess: () => {
          setConta("");
          setToken("");
          setVisivel(false);
          aoCriar();
        },
      },
    );
  }

  const erroConta = problema?.campo === "conta" ? problema.texto : null;
  const erroToken = problema?.campo === "token" ? problema.texto : null;

  return (
    <form onSubmit={enviar} noValidate className="mt-4 grid gap-4">
      <div>
        <label htmlFor={idConta} className="mb-1.5 block text-sm font-medium text-espresso">
          ID da conta
        </label>
        <input
          id={idConta}
          type="text"
          value={conta}
          onChange={(e) => {
            setConta(e.target.value);
            if (problema) setProblema(null);
          }}
          placeholder="32 letras e números"
          autoComplete="off"
          autoCapitalize="off"
          spellCheck={false}
          maxLength={100}
          disabled={ocupado}
          aria-invalid={erroConta ? true : undefined}
          aria-describedby={`${idConta}-ajuda`}
          className={`${classesEntrada} h-11 font-mono text-sm`}
        />
        <p id={`${idConta}-ajuda`} className={`mt-1.5 text-[0.8rem] ${erroConta ? "text-rosa-escuro" : "text-cacau"}`}>
          {erroConta ??
            (aoCancelar ? "No Cloudflare: menu “⋯” ao lado do nome da conta → “Copy account ID”." : "Está no passo 5.")}
        </p>
      </div>

      <div>
        <label htmlFor={idToken} className="mb-1.5 block text-sm font-medium text-espresso">
          Token
        </label>
        <div className="relative">
          <input
            id={idToken}
            type={visivel ? "text" : "password"}
            value={token}
            onChange={(e) => {
              setToken(e.target.value);
              if (problema) setProblema(null);
            }}
            placeholder="Cole o token aqui"
            autoComplete="off"
            autoCapitalize="off"
            spellCheck={false}
            maxLength={400}
            disabled={ocupado}
            aria-invalid={erroToken ? true : undefined}
            aria-describedby={`${idToken}-ajuda`}
            className={`${classesEntrada} h-11 pr-12 font-mono text-sm`}
          />
          <BotaoIcone
            aria-label={visivel ? "Esconder o token" : "Mostrar o token"}
            title={visivel ? "Esconder" : "Mostrar"}
            aria-pressed={visivel}
            onClick={() => setVisivel((v) => !v)}
            className="absolute top-0.5 right-1"
          >
            {visivel ? <IconeOlhoFechado tamanho={18} /> : <IconeOlho tamanho={18} />}
          </BotaoIcone>
        </div>
        <p id={`${idToken}-ajuda`} className={`mt-1.5 text-[0.8rem] ${erroToken ? "text-rosa-escuro" : "text-cacau"}`}>
          {erroToken ??
            (aoCancelar
              ? "O token novo, criado como no passo 4. Fica guardado só neste computador."
              : "Fica guardado só neste computador; depois o app mostra só o final dele.")}
        </p>
      </div>

      {ocupado && (
        <div role="status" className="grid gap-2 rounded-2xl bg-rosa-bebe/70 px-4 py-3 text-sm text-espresso">
          <p>Preparando o site… pode levar alguns segundos.</p>
          <BarraProgresso rotulo="Preparando o site" />
        </div>
      )}
      {ligar.isError && !ocupado && <AvisoErro>{mensagemDeErro(ligar.error)}</AvisoErro>}

      <div className="flex flex-wrap gap-2.5">
        <Botao variante="primario" type="submit" disabled={ocupado}>
          <IconeNuvem tamanho={18} />
          {ocupado ? "Preparando…" : textoBotao}
        </Botao>
        {aoCancelar && (
          <Botao variante="fantasma" onClick={aoCancelar} disabled={ocupado}>
            Cancelar
          </Botao>
        )}
      </div>
    </form>
  );
}

// ---------- Ligado ----------

/** O site existe, mas falta ligar o login (Cloudflare Access): até lá, ele não mostra nada a ninguém. */
function FaltaTrancar() {
  return (
    <div className="mb-6 rounded-cartao border border-estrela bg-baunilha/80 px-5 py-4">
      <p className="flex items-center gap-2 font-medium text-espresso">
        <IconeCadeado tamanho={19} className="shrink-0 text-rosa-escuro" />
        Falta trancar o site.
      </p>
      <p className="mt-0.5 text-sm text-cacau">Enquanto isso ele não mostra nada a ninguém.</p>
      <ol className="mt-3.5 grid gap-3 text-sm leading-relaxed text-cacau">
        <PassoNumerado numero={1}>
          <p>
            No Cloudflare: <NoPainel>Workers & Pages</NoPainel> <Seta /> <NoPainel>tradutor-manhwas</NoPainel> <Seta />{" "}
            <NoPainel>Settings</NoPainel> <Seta /> <NoPainel>Domains & Routes</NoPainel> <Seta /> na linha{" "}
            <NoPainel>workers.dev</NoPainel>, clique em <NoPainel>Enable Cloudflare Access</NoPainel> (e confirme).
          </p>
        </PassoNumerado>
        <PassoNumerado numero={2}>
          <p>Pronto! O app percebe sozinho em até 1 minuto.</p>
        </PassoNumerado>
      </ol>
      <p className="mt-3.5 rounded-2xl bg-white/70 px-4 py-2.5 text-[0.8rem] leading-relaxed text-cacau">
        <span aria-hidden="true" className="text-rosa-escuro">
          ⋆{" "}
        </span>
        <strong className="font-medium text-espresso">Dica (opcional):</strong> para não pedir o código toda hora, em{" "}
        <NoPainel>Zero Trust</NoPainel> <Seta /> <NoPainel>Access</NoPainel> <Seta /> <NoPainel>Applications</NoPainel>{" "}
        <Seta /> edite o app <Seta /> <NoPainel>Session Duration</NoPainel> <Seta /> <NoPainel>1 month</NoPainel>.
      </p>
    </div>
  );
}

function Ligado({ situacao }: { situacao: SituacaoNuvem }) {
  const protegido = situacao.protecao_ligada;
  return (
    <>
      {protegido && situacao.url && <Endereco url={situacao.url} />}

      {!situacao.interface_pronta && (
        <p className="mt-5 flex gap-2.5 rounded-2xl border border-estrela bg-baunilha/80 px-4 py-3 text-sm text-espresso">
          <span aria-hidden="true" className="text-rosa-escuro">
            ⋆
          </span>
          Feche e abra o Tradutor pelo atalho uma vez para o site ficar completo.
        </p>
      )}

      <div className={protegido ? "mt-6" : ""}>
        <SituacaoDoEnvio situacao={situacao} />
        <EspacoUsado situacao={situacao} />
      </div>

      {protegido && <ComoAbrir />}
    </>
  );
}

/** O endereço do site, com "Copiar" e "Abrir". */
function Endereco({ url }: { url: string }) {
  const [copiado, setCopiado] = useState(false);
  const relogio = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(relogio.current), []);

  async function copiar() {
    try {
      await navigator.clipboard.writeText(url);
    } catch {
      // Navegador sem acesso à área de transferência: copia pelo jeito antigo.
      const campo = document.createElement("textarea");
      campo.value = url;
      document.body.appendChild(campo);
      campo.select();
      document.execCommand("copy");
      campo.remove();
    }
    setCopiado(true);
    clearTimeout(relogio.current);
    relogio.current = setTimeout(() => setCopiado(false), 2200);
  }

  return (
    <div>
      <p className="text-sm font-medium text-espresso">Endereço do seu site</p>
      <div className="mt-1.5 flex flex-col gap-2.5 sm:flex-row sm:items-center">
        <p className="min-w-0 flex-1 rounded-2xl border border-borda bg-creme px-4 py-2.5 font-mono text-sm break-all text-espresso">
          {url}
        </p>
        <div className="flex shrink-0 gap-2">
          <Botao variante="secundario" onClick={copiar}>
            <IconeCopiar tamanho={17} />
            {copiado ? "Copiado ♡" : "Copiar"}
          </Botao>
          <a href={url} target="_blank" rel="noopener noreferrer" className={classesBotao("primario")}>
            <IconeAbrir tamanho={17} />
            Abrir
            <span className="sr-only"> (em uma nova aba)</span>
          </a>
        </div>
      </div>
      <span role="status" className="sr-only">
        {copiado ? "Endereço copiado" : ""}
      </span>
    </div>
  );
}

/** Tudo em dia / enviando / esperando / erro, em palavras simples. */
function SituacaoDoEnvio({ situacao }: { situacao: SituacaoNuvem }) {
  const enviar = useEnviarParaNuvem();
  const { estado, mensagem, feitos, total } = situacao;

  let conteudo: ReactNode;
  if (estado === "erro") {
    conteudo = (
      <div role="alert" className="rounded-2xl border border-rosa-escuro/30 bg-pessego/60 px-4 py-3.5">
        <p className="flex gap-2.5 text-sm text-espresso">
          <span aria-hidden="true" className="font-bold text-rosa-escuro">
            !
          </span>
          <span>
            <strong className="font-medium">Não consegui enviar.</strong> {mensagem}
          </span>
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-2.5">
          <Botao variante="secundario" tamanho="sm" onClick={() => enviar.mutate()} disabled={enviar.isPending}>
            <IconeRecomecar tamanho={16} />
            {enviar.isPending ? "Tentando…" : "Tentar agora"}
          </Botao>
          {enviar.isError && <span className="text-sm text-rosa-escuro">{mensagemDeErro(enviar.error)}</span>}
        </div>
      </div>
    );
  } else if (estado === "enviando") {
    conteudo = (
      <div className="rounded-2xl border border-borda bg-rosa-bebe/50 px-4 py-3.5">
        <p className="text-sm font-medium text-espresso">
          {total > 0 ? `Enviando… ${feitos} de ${plural(total, "capítulo", "capítulos")}` : "Enviando…"}
        </p>
        <div className="mt-2">
          <BarraProgresso fracao={total > 0 ? feitos / total : null} rotulo="Enviando os capítulos para o site" />
        </div>
        {mensagem && <p className="mt-1.5 text-[0.8rem] text-cacau">{mensagem}</p>}
      </div>
    );
  } else if (estado === "esperando") {
    conteudo = (
      <div className="rounded-2xl border border-lavanda bg-lavanda/50 px-4 py-3.5">
        <p className="text-sm font-medium text-espresso">
          <span aria-hidden="true" className="motion-safe:animate-brilho">
            ⋯{" "}
          </span>
          Esperando…
        </p>
        {mensagem && <p className="mt-0.5 text-[0.8rem] text-cacau">{mensagem}</p>}
      </div>
    );
  } else {
    conteudo = (
      <div className="flex gap-2.5 rounded-2xl border border-menta bg-menta/60 px-4 py-3.5">
        <span aria-hidden="true" className="font-bold text-espresso">
          ✓
        </span>
        <div>
          <p className="font-medium text-espresso">Tudo em dia ♡</p>
          {mensagem && <p className="mt-0.5 text-[0.8rem] text-cacau">{mensagem}</p>}
        </div>
      </div>
    );
  }

  return (
    <div>
      <div aria-live="polite">{conteudo}</div>
      {situacao.ultimo_envio && (
        <p className="mt-2 text-[0.8rem] text-cacau">Última vez: {quandoFoi(situacao.ultimo_envio)}</p>
      )}
    </div>
  );
}

/** "12 capítulos no site · 340 MB usados de 10 GB grátis", com uma barrinha. */
function EspacoUsado({ situacao }: { situacao: SituacaoNuvem }) {
  const fracao = Math.min(1, situacao.bytes_no_site / ESPACO_GRATIS);
  const texto = `${plural(situacao.capitulos_no_site, "capítulo", "capítulos")} no site · ${formatarTamanho(
    situacao.bytes_no_site,
  )} usados de 10 GB grátis`;
  return (
    <div className="mt-5">
      <p className="text-sm text-espresso">{texto.charAt(0).toUpperCase() + texto.slice(1)}</p>
      <div className="mt-1.5 max-w-sm">
        <BarraProgresso fracao={fracao} rotulo="Espaço usado do plano grátis" />
      </div>
      {fracao >= 0.9 && (
        <p className="mt-1.5 text-[0.8rem] text-rosa-escuro">
          Está quase cheio. Apagar obras que você já leu (no app do computador) libera espaço.
        </p>
      )}
    </div>
  );
}

/** Quadro "Como abrir no iPad ou no celular". */
function ComoAbrir() {
  return (
    <div className="mt-7 rounded-cartao border border-borda bg-creme px-5 py-4">
      <h3 className="flex items-center gap-2 font-medium text-espresso">
        <IconeCelular tamanho={19} className="shrink-0 text-rosa-escuro" />
        Como abrir no iPad ou no celular
      </h3>
      <ol className="mt-3 grid gap-2.5 text-sm leading-relaxed text-cacau">
        <PassoNumerado numero={1}>
          <p>Abra o endereço acima no Safari (ou no Chrome).</p>
        </PassoNumerado>
        <PassoNumerado numero={2}>
          <p>Entre com o seu e-mail e o código que chega nele.</p>
        </PassoNumerado>
        <PassoNumerado numero={3}>
          <p>
            Toque em <strong className="font-medium text-espresso">Compartilhar</strong> <Seta />{" "}
            <strong className="font-medium text-espresso">Adicionar à Tela de Início</strong>: vira um app com o Mochi ♡
          </p>
        </PassoNumerado>
      </ol>
    </div>
  );
}

/** Trocar o token, desligar e apagar tudo: discretos, no fim. */
function Rodape({
  situacao,
  trocandoToken,
  aoTrocarToken,
  aoDesligar,
}: {
  situacao: SituacaoNuvem;
  trocandoToken: boolean;
  aoTrocarToken: () => void;
  aoDesligar: (aviso: string) => void;
}) {
  const desligar = useDesligarNuvem();
  const cliente = useQueryClient();
  const [confirmar, setConfirmar] = useState<"desligar" | "apagar" | null>(null);

  return (
    <div className="mt-8 border-t border-borda pt-5">
      {situacao.token_final && (
        <p className="text-[0.8rem] text-cacau">
          Token salvo: termina em{" "}
          <strong className="font-medium text-espresso tabular-nums">••••{situacao.token_final}</strong>
        </p>
      )}
      <div className="mt-2 flex flex-wrap gap-1.5">
        {!trocandoToken && (
          <Botao variante="fantasma" tamanho="sm" onClick={aoTrocarToken}>
            Trocar o token
          </Botao>
        )}
        <Botao
          variante="fantasma"
          tamanho="sm"
          onClick={() => {
            desligar.reset();
            setConfirmar("desligar");
          }}
        >
          Desligar
        </Botao>
        <Botao
          variante="fantasma"
          tamanho="sm"
          onClick={() => {
            desligar.reset();
            setConfirmar("apagar");
          }}
        >
          <IconeLixeira tamanho={16} />
          Apagar tudo do site
        </Botao>
      </div>

      <DialogoConfirmar
        aberto={confirmar === "desligar"}
        aoFechar={() => setConfirmar(null)}
        titulo="Desligar o site?"
        textoConfirmar="Desligar"
        textoOcupado="Desligando…"
        ocupado={desligar.isPending}
        erro={desligar.error}
        aoConfirmar={() =>
          desligar.mutate(false, {
            onSuccess: () => {
              setConfirmar(null);
              aoDesligar("Desligado. O site continua com o que já tem; para voltar a enviar, é só colar o token de novo.");
            },
          })
        }
      >
        <p>O site para de receber capítulos novos, mas continua com os que já tem.</p>
      </DialogoConfirmar>

      <ApagarTudo
        aberto={confirmar === "apagar"}
        aoFechar={() => setConfirmar(null)}
        ocupado={desligar.isPending}
        erro={desligar.error}
        aoConfirmar={() =>
          desligar.mutate(true, {
            onSuccess: () => {
              setConfirmar(null);
              aoDesligar("Pronto. O site está sendo esvaziado aos poucos (pode levar alguns minutos). No computador nada mudou.");
              // A limpeza roda em segundo plano: confere de novo daqui a pouco.
              setTimeout(() => cliente.invalidateQueries({ queryKey: chaves.nuvem }), 4_000);
            },
          })
        }
      />
    </div>
  );
}

/** Confirmação forte: só libera o botão depois de marcar "Entendi". */
function ApagarTudo({
  aberto,
  aoFechar,
  aoConfirmar,
  ocupado,
  erro,
}: {
  aberto: boolean;
  aoFechar: () => void;
  aoConfirmar: () => void;
  ocupado: boolean;
  erro: unknown;
}) {
  const [entendi, setEntendi] = useState(false);
  const id = useId();
  useEffect(() => {
    if (aberto) setEntendi(false);
  }, [aberto]);

  return (
    <Dialogo aberto={aberto} aoFechar={aoFechar} titulo="Apagar tudo do site?" bloquearFechamento={ocupado}>
      <div className="grid gap-2.5 text-[0.95rem] leading-relaxed text-cacau">
        <p>
          <strong className="font-medium text-espresso">Todas as obras e capítulos saem do site da internet</strong>, e
          ele para de receber capítulos novos. Não dá para desfazer.
        </p>
        <p>No computador nada muda: tudo continua aqui no app.</p>
      </div>
      <label
        htmlFor={id}
        className="mt-4 flex cursor-pointer items-start gap-3 rounded-2xl border border-borda bg-white px-4 py-3 text-sm text-espresso"
      >
        <input
          id={id}
          type="checkbox"
          checked={entendi}
          onChange={(e) => setEntendi(e.target.checked)}
          disabled={ocupado}
          className="mt-0.5 size-5 shrink-0 accent-rosa-escuro"
        />
        Entendi: pode apagar tudo do site.
      </label>
      {erro != null && <AvisoErro>{mensagemDeErro(erro)}</AvisoErro>}
      <RodapeDialogo>
        <Botao variante="secundario" onClick={aoFechar} disabled={ocupado} data-autofocus>
          Cancelar
        </Botao>
        <Botao variante="perigo" onClick={aoConfirmar} disabled={ocupado || !entendi}>
          {ocupado ? "Apagando…" : "Apagar tudo do site"}
        </Botao>
      </RodapeDialogo>
    </Dialogo>
  );
}

/** "hoje às 14h05", "ontem às 9h", "3 de dezembro às 21h30". */
function quandoFoi(iso: string, agora = new Date()): string {
  const data = new Date(iso);
  if (Number.isNaN(data.getTime())) return "";
  const h = data.getHours();
  const m = data.getMinutes();
  const hora = `${h === 1 ? "à" : "às"} ${h}h${m ? String(m).padStart(2, "0") : ""}`;
  const dias = Math.round(
    (new Date(agora).setHours(0, 0, 0, 0) - new Date(data).setHours(0, 0, 0, 0)) / 86_400_000,
  );
  if (dias === 0) return `hoje ${hora}`;
  if (dias === 1) return `ontem ${hora}`;
  const dia = data.toLocaleDateString("pt-BR", {
    day: "numeric",
    month: "long",
    ...(data.getFullYear() !== agora.getFullYear() ? { year: "numeric" } : {}),
  });
  return `${dia} ${hora}`;
}

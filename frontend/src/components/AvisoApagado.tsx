// Os avisos curtos com "Desfazer": algo saiu da biblioteca (ou voltou para ela), ou a lista de leitura mudou. Moram no App,
// fora das telas: assim continuam à vista quando apagar uma obra leva para a Biblioteca.
import { useEffect, useState, useSyncExternalStore, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { mensagemDeErro } from "../api/cliente";
import { useDevolver } from "../api/consultas";
import { ignorarCliqueDuplo } from "../utils/cliqueDuplo";
import { formatarNumero } from "../utils/formatar";
import { Botao, BotaoIcone, classesBotao } from "./Botao";
import { IconeDesfazer, IconeFechar } from "./Icones";

interface Apagado {
  apagadoId: string;
  obraId: number;
  obraTitulo: string;
  /** O número do capítulo. Sem ele, foi a obra inteira. */
  capitulo?: number;
  /** Saíram só os capítulos: a obra continua na lista. */
  soCapitulos?: boolean;
  /** Já foi devolvido. */
  voltou?: boolean;
}

interface Mudanca {
  texto: string;
  /** Deixa como estava antes. Sem ele, o aviso só conta o que aconteceu. */
  desfazer?: () => Promise<unknown>;
  /** A obra que o botão "Abrir a obra" abre. */
  obraId?: number;
  /** Não deu certo: fica à vista até ela fechar. */
  erro?: boolean;
}

let avisoAtual: { vez: number; dados: Apagado | Mudanca } | null = null;
let vez = 0;
const ouvintes = new Set<() => void>();

function assinar(ouvinte: () => void) {
  ouvintes.add(ouvinte);
  return () => ouvintes.delete(ouvinte);
}

/** Mostra o aviso no lugar do que estiver na tela (null = tira). */
function mostrar(dados: Apagado | Mudanca | null) {
  avisoAtual = dados && { vez: ++vez, dados };
  ouvintes.forEach((ouvinte) => ouvinte());
}

export function avisarApagado(aviso: Apagado | null) {
  mostrar(aviso);
  ignorarCliqueDuplo();
}

/** A lista de leitura mudou: conta o que mudou, com "Desfazer". */
export function avisarMudanca(mudanca: Mudanca) {
  mostrar(mudanca);
}

/** Uma ação de um clique que não deu certo. */
export const avisarErro = (erro: unknown) => mostrar({ texto: mensagemDeErro(erro), erro: true });

export function AvisoApagado() {
  const aviso = useSyncExternalStore(assinar, () => avisoAtual);
  const { pathname } = useLocation();
  const apagado = aviso && "apagadoId" in aviso.dados ? aviso.dados : null;
  // No leitor, nada fica por cima da arte. Na página dos apagados, o "Devolver" já está na lista.
  const sobra = pathname.startsWith("/capitulos/") || (pathname === "/apagados" && apagado !== null && !apagado.voltou);
  useEffect(() => {
    if (sobra) mostrar(null);
  }, [sobra]);

  return (
    // Sempre na página, mesmo vazio: é assim que os leitores de tela leem o aviso quando ele chega.
    <div role="status" className="pointer-events-none fixed inset-x-0 bottom-0 z-40 flex justify-center p-4 sm:p-6">
      {aviso &&
        !sobra &&
        ("apagadoId" in aviso.dados ? (
          <CartaoApagado key={aviso.vez} aviso={aviso.dados} />
        ) : (
          <CartaoMudanca key={aviso.vez} mudanca={aviso.dados} />
        ))}
    </div>
  );
}

function CartaoApagado({ aviso }: { aviso: Apagado }) {
  const { apagadoId, obraId, obraTitulo, capitulo, soCapitulos, voltou } = aviso;
  const { pathname } = useLocation();
  const devolver = useDevolver();

  function desfazer() {
    if (!devolver.isPending) {
      devolver.mutate(apagadoId, { onSuccess: () => avisarApagado({ ...aviso, voltou: true }) });
    }
  }

  const titulo = <strong className="font-medium">{obraTitulo}</strong>;
  let oQue: ReactNode;
  if (soCapitulos) oQue = <>Os capítulos de {titulo} {voltou ? "voltaram ♡" : "saíram do app"}</>;
  else if (capitulo === undefined) oQue = <>A obra {titulo} {voltou ? "voltou ♡" : "foi apagada"}</>;
  else {
    oQue = (
      <>
        O <strong className="font-medium">capítulo {formatarNumero(capitulo)}</strong> {voltou ? "voltou ♡" : "foi apagado"}
      </>
    );
  }

  return (
    <Moldura
      segundos={voltou ? 6 : 10}
      espera={devolver.isPending || devolver.isError}
      desfazer={voltou ? undefined : desfazer}
      ocupado={devolver.isPending}
      textoDesfazer={devolver.isPending ? "Devolvendo…" : devolver.isError ? "Tentar de novo" : "Desfazer"}
      extra={
        voltou &&
        pathname !== `/obras/${obraId}` && <AbrirObra obraId={obraId} />
      }
    >
      <p>{oQue}</p>
      {devolver.isError ? (
        <p className="mt-0.5 text-sm text-rosa-escuro">{mensagemDeErro(devolver.error)}</p>
      ) : (
        !voltou && (
          <p className="mt-0.5 text-[0.8rem] text-cacau">
            Dá para devolver por 30 dias, em{" "}
            <Link to="/apagados" className="font-medium text-rosa-escuro underline underline-offset-2">
              Apagados
            </Link>
            .
          </p>
        )
      )}
    </Moldura>
  );
}

function CartaoMudanca({ mudanca }: { mudanca: Mudanca }) {
  const { pathname } = useLocation();
  const [estado, setEstado] = useState<"mudou" | "desfazendo" | "desfeito">("mudou");
  const [erro, setErro] = useState<unknown>(null);

  async function desfazer() {
    if (estado !== "mudou") return;
    setEstado("desfazendo");
    setErro(null);
    try {
      await mudanca.desfazer!();
      setEstado("desfeito");
    } catch (motivo) {
      setErro(motivo);
      setEstado("mudou");
    }
  }

  return (
    <Moldura
      segundos={estado === "desfeito" ? 4 : mudanca.erro ? 12 : 8}
      espera={estado === "desfazendo" || erro !== null}
      desfazer={mudanca.desfazer && estado !== "desfeito" ? desfazer : undefined}
      ocupado={estado === "desfazendo"}
      textoDesfazer={estado === "desfazendo" ? "Desfazendo…" : erro ? "Tentar de novo" : "Desfazer"}
      extra={
        mudanca.obraId !== undefined &&
        estado === "mudou" &&
        pathname !== `/obras/${mudanca.obraId}` && <AbrirObra obraId={mudanca.obraId} />
      }
    >
      <p className={mudanca.erro ? "text-rosa-escuro" : ""}>
        {estado === "desfeito" ? "Pronto, está como antes ♡" : mudanca.texto.replace(/ ♡$/, "\u00a0♡")}
      </p>
      {erro !== null && <p className="mt-0.5 text-sm text-rosa-escuro">{mensagemDeErro(erro)}</p>}
    </Moldura>
  );
}

const AbrirObra = ({ obraId }: { obraId: number }) => (
  <Link to={`/obras/${obraId}`} onClick={() => mostrar(null)} className={classesBotao("secundario", "sm")}>
    Abrir a obra
  </Link>
);

/** O cartão em volta do aviso. Some sozinho, mas espera com o mouse ou o foco nele. Ctrl+Z também desfaz. */
function Moldura({
  segundos,
  espera,
  desfazer,
  ocupado,
  textoDesfazer,
  extra,
  children,
}: {
  segundos: number;
  /** Não some agora: está desfazendo, ou deu erro. */
  espera: boolean;
  desfazer?: () => void;
  ocupado: boolean;
  textoDesfazer: string;
  extra?: ReactNode;
  children: ReactNode;
}) {
  const [comEla, setComEla] = useState(false);
  const parado = comEla || espera;
  useEffect(() => {
    if (parado) return;
    const relogio = setTimeout(() => mostrar(null), segundos * 1000);
    return () => clearTimeout(relogio);
  }, [parado, segundos]);

  // Num campo de texto ou com uma janela aberta, o Ctrl+Z é de lá.
  useEffect(() => {
    if (!desfazer) return;
    const aoTeclar = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() !== "z" || !(e.ctrlKey || e.metaKey) || e.shiftKey) return;
      if ((e.target as HTMLElement).matches("input, textarea") || document.querySelector("dialog[open]")) return;
      e.preventDefault();
      desfazer();
    };
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  });

  return (
    <div
      onPointerEnter={() => setComEla(true)}
      onPointerLeave={() => setComEla(false)}
      onFocus={() => setComEla(true)}
      onBlur={() => setComEla(false)}
      className="pointer-events-auto flex max-w-lg animate-aparecer flex-wrap items-center justify-end gap-x-2 gap-y-1.5 rounded-cartao border border-borda bg-white py-3 pr-2.5 pl-5 text-espresso shadow-elevada"
    >
      <div className="mr-2 min-w-56 flex-1 text-[0.95rem] leading-snug break-words">{children}</div>
      {desfazer && (
        <Botao
          variante="primario"
          tamanho="sm"
          onClick={desfazer}
          disabled={ocupado}
          title="Ctrl+Z"
          aria-keyshortcuts="Control+Z"
        >
          <IconeDesfazer tamanho={16} />
          {textoDesfazer}
        </Botao>
      )}
      {extra}
      <BotaoIcone aria-label="Fechar aviso" onClick={() => mostrar(null)} className="size-9">
        <IconeFechar tamanho={16} />
      </BotaoIcone>
    </div>
  );
}

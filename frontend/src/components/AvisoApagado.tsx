// O aviso curto de quando algo sai da biblioteca (com "Desfazer") ou volta para ela. Mora no App, fora das telas: assim
// continua à vista quando apagar uma obra leva para a Biblioteca.
import { useEffect, useState, useSyncExternalStore } from "react";
import { Link, useLocation } from "react-router-dom";
import { mensagemDeErro } from "../api/cliente";
import { useDevolver } from "../api/consultas";
import { ignorarCliqueDuplo } from "../utils/cliqueDuplo";
import { formatarNumero } from "../utils/formatar";
import { Botao, BotaoIcone, classesBotao } from "./Botao";
import { IconeDesfazer, IconeFechar } from "./Icones";

interface Aviso {
  apagadoId: string;
  obraId: number;
  obraTitulo: string;
  /** O número do capítulo. Sem ele, foi a obra inteira. */
  capitulo?: number;
  /** Já foi devolvido. */
  voltou?: boolean;
}

let avisoAtual: Aviso | null = null;
const ouvintes = new Set<() => void>();

function assinar(ouvinte: () => void) {
  ouvintes.add(ouvinte);
  return () => ouvintes.delete(ouvinte);
}

/** Mostra o aviso no lugar do que estiver na tela (null = tira). */
export function avisarApagado(aviso: Aviso | null) {
  avisoAtual = aviso;
  ouvintes.forEach((ouvinte) => ouvinte());
  ignorarCliqueDuplo();
}

export function AvisoApagado() {
  const aviso = useSyncExternalStore(assinar, () => avisoAtual);
  const { pathname } = useLocation();
  // No leitor, nada fica por cima da arte. Na página dos apagados, o "Devolver" já está na lista.
  const sobra = pathname.startsWith("/capitulos/") || (pathname === "/apagados" && !aviso?.voltou);
  useEffect(() => {
    if (sobra) avisarApagado(null);
  }, [sobra]);

  return (
    // Sempre na página, mesmo vazio: é assim que os leitores de tela leem o aviso quando ele chega.
    <div role="status" className="pointer-events-none fixed inset-x-0 bottom-0 z-40 flex justify-center p-4 sm:p-6">
      {aviso && !sobra && <Cartao key={aviso.apagadoId + aviso.voltou} aviso={aviso} />}
    </div>
  );
}

function Cartao({ aviso }: { aviso: Aviso }) {
  const { apagadoId, obraId, obraTitulo, capitulo, voltou } = aviso;
  const { pathname } = useLocation();
  const devolver = useDevolver();
  const [comEla, setComEla] = useState(false);

  // Some sozinho, mas espera com o mouse ou o foco nele, enquanto devolve e se deu erro.
  const espera = comEla || devolver.isPending || devolver.isError;
  useEffect(() => {
    if (espera) return;
    const relogio = setTimeout(() => avisarApagado(null), voltou ? 6_000 : 10_000);
    return () => clearTimeout(relogio);
  }, [espera, voltou]);

  function desfazer() {
    if (!devolver.isPending) {
      devolver.mutate(apagadoId, { onSuccess: () => avisarApagado({ ...aviso, voltou: true }) });
    }
  }

  // Ctrl+Z também desfaz (menos num campo de texto ou com uma janela aberta, que têm o seu).
  useEffect(() => {
    if (voltou) return;
    const aoTeclar = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() !== "z" || !(e.ctrlKey || e.metaKey) || e.shiftKey) return;
      if ((e.target as HTMLElement).matches("input, textarea") || document.querySelector("dialog[open]")) return;
      e.preventDefault();
      desfazer();
    };
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  });

  const oQue =
    capitulo === undefined ? (
      <>
        A obra <strong className="font-medium">{obraTitulo}</strong>
      </>
    ) : (
      <>
        O <strong className="font-medium">capítulo {formatarNumero(capitulo)}</strong>
      </>
    );

  return (
    <div
      onPointerEnter={() => setComEla(true)}
      onPointerLeave={() => setComEla(false)}
      onFocus={() => setComEla(true)}
      onBlur={() => setComEla(false)}
      className="pointer-events-auto flex max-w-lg animate-aparecer flex-wrap items-center justify-end gap-x-2 gap-y-1.5 rounded-cartao border border-borda bg-white py-3 pr-2.5 pl-5 text-espresso shadow-elevada"
    >
      <div className="mr-2 min-w-56 flex-1 text-[0.95rem] leading-snug break-words">
        <p>
          {oQue} {voltou ? "voltou ♡" : capitulo === undefined ? "foi apagada" : "foi apagado"}
        </p>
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
      </div>
      {!voltou && (
        <Botao
          variante="primario"
          tamanho="sm"
          onClick={desfazer}
          disabled={devolver.isPending}
          title="Ctrl+Z"
          aria-keyshortcuts="Control+Z"
        >
          <IconeDesfazer tamanho={16} />
          {devolver.isPending ? "Devolvendo…" : devolver.isError ? "Tentar de novo" : "Desfazer"}
        </Botao>
      )}
      {voltou && pathname !== `/obras/${obraId}` && (
        <Link
          to={`/obras/${obraId}`}
          onClick={() => avisarApagado(null)}
          className={classesBotao("secundario", "sm")}
        >
          Abrir a obra
        </Link>
      )}
      <BotaoIcone aria-label="Fechar aviso" onClick={() => avisarApagado(null)} className="size-9">
        <IconeFechar tamanho={16} />
      </BotaoIcone>
    </div>
  );
}

// Estados comuns das telas: vazio, erro e carregando.
import type { ReactNode } from "react";
import { ErroApi, mensagemDeErro } from "../api/cliente";
import { abertoEmOutroAparelho } from "../utils/aparelho";
import { Botao } from "./Botao";
import { Estrelinha, Mascote, type HumorMascote } from "./Mascote";

interface PropsEstado {
  humor?: HumorMascote;
  titulo: string;
  children?: ReactNode;
  acao?: ReactNode;
  tamanhoMascote?: number;
  /** Etiqueta fofa estilo adesivo (letra manuscrita Gaegu — use texto sem acentos, ela não tem esses sinais). */
  etiqueta?: string;
}

/** Cartão acolhedor com o mascote, para telas vazias e de erro. */
export function EstadoComMascote({ humor = "feliz", titulo, children, acao, tamanhoMascote = 128, etiqueta }: PropsEstado) {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center rounded-[1.75rem] border border-borda bg-creme/95 px-8 py-10 text-center shadow-suave">
      <div className="relative">
        <Mascote humor={humor} tamanho={tamanhoMascote} pulando={humor === "feliz"} />
        {humor === "feliz" && <Estrelinha className="absolute -top-1 -right-3" />}
      </div>
      {etiqueta && (
        <span className="mt-3 -rotate-2 rounded-xl border-2 border-white bg-pessego px-3 py-0.5 font-fofa text-lg font-bold text-espresso shadow-suave">
          {etiqueta}
        </span>
      )}
      <h2 className="mt-3 font-titulo text-[1.85rem] leading-tight font-semibold text-espresso italic">{titulo}</h2>
      {children && <div className="mt-2 text-[0.95rem] leading-relaxed text-cacau">{children}</div>}
      {acao && <div className="mt-6">{acao}</div>}
    </div>
  );
}

/** Erro ao buscar dados, com botão para tentar de novo. */
export function EstadoErro({ erro, aoTentarDeNovo }: { erro: unknown; aoTentarDeNovo?: () => void }) {
  const desligado = erro instanceof ErroApi && erro.desconectado;
  return (
    <EstadoComMascote
      humor="preocupado"
      titulo={
        desligado ? (abertoEmOutroAparelho ? "O computador não respondeu" : "O app está desligado") : "Algo não saiu como esperado"
      }
      acao={
        aoTentarDeNovo && (
          <Botao variante="secundario" onClick={aoTentarDeNovo}>
            Tentar de novo
          </Botao>
        )
      }
    >
      <p>
        {desligado && abertoEmOutroAparelho ? (
          <>Não consegui falar com o computador. Ele precisa estar ligado, com o Tradutor aberto.</>
        ) : desligado ? (
          <>
            Não consegui falar com o Tradutor. Feche esta aba e abra o app de novo pelo atalho{" "}
            <strong className="font-bold text-espresso">Abrir Tradutor</strong>.
          </>
        ) : (
          mensagemDeErro(erro)
        )}
      </p>
    </EstadoComMascote>
  );
}

/** Texto discreto de "carregando", lido pelos leitores de tela. */
export function Carregando({ texto = "Carregando…" }: { texto?: string }) {
  return (
    <p role="status" className="flex items-center justify-center gap-2 py-10 text-cacau">
      <span className="inline-flex gap-1" aria-hidden="true">
        <span className="size-1.5 rounded-full bg-rosa-escuro/70 motion-safe:animate-brilho" />
        <span className="size-1.5 rounded-full bg-rosa-escuro/70 [animation-delay:200ms] motion-safe:animate-brilho" />
        <span className="size-1.5 rounded-full bg-rosa-escuro/70 [animation-delay:400ms] motion-safe:animate-brilho" />
      </span>
      {texto}
    </p>
  );
}

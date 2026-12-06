import type { ReactNode } from "react";
import { mensagemDeErro } from "../api/cliente";
import { Botao } from "./Botao";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";

interface PropsConfirmar {
  aberto: boolean;
  aoFechar: () => void;
  aoConfirmar: () => void;
  titulo: string;
  children: ReactNode;
  textoConfirmar: string;
  ocupado?: boolean;
  /** Texto do botão enquanto trabalha (padrão: "Apagando…"). */
  textoOcupado?: string;
  erro?: unknown;
}

/** Pergunta antes de apagar algo. O botão de apagar fica em rosa escuro, bem diferente do resto. */
export function DialogoConfirmar({
  aberto,
  aoFechar,
  aoConfirmar,
  titulo,
  children,
  textoConfirmar,
  ocupado = false,
  textoOcupado = "Apagando…",
  erro,
}: PropsConfirmar) {
  return (
    <Dialogo aberto={aberto} aoFechar={aoFechar} titulo={titulo} bloquearFechamento={ocupado}>
      <div className="text-[0.95rem] leading-relaxed text-cacau">{children}</div>
      {erro != null && <AvisoErro>{mensagemDeErro(erro)}</AvisoErro>}
      <RodapeDialogo>
        <Botao variante="secundario" onClick={aoFechar} disabled={ocupado} data-autofocus>
          Cancelar
        </Botao>
        <Botao variante="perigo" onClick={aoConfirmar} disabled={ocupado}>
          {ocupado ? textoOcupado : textoConfirmar}
        </Botao>
      </RodapeDialogo>
    </Dialogo>
  );
}

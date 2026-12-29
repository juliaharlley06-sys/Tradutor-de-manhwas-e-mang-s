import type { ReactNode } from "react";
import { mensagemDeErro } from "../api/cliente";
import { Botao, type VarianteBotao } from "./Botao";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";

interface PropsConfirmar {
  aberto: boolean;
  aoFechar: () => void;
  aoConfirmar: () => void;
  titulo: string;
  children: ReactNode;
  textoConfirmar: string;
  /** O botão enquanto trabalha. */
  textoOcupado?: string;
  /** Sem ela, o rosa escuro de quem vai apagar. */
  variante?: VarianteBotao;
  ocupado?: boolean;
  erro?: unknown;
}

/** Pergunta antes de fazer algo sério. O botão de apagar fica em rosa escuro, bem diferente do resto. */
export function DialogoConfirmar({
  aberto,
  aoFechar,
  aoConfirmar,
  titulo,
  children,
  textoConfirmar,
  textoOcupado = "Apagando…",
  variante = "perigo",
  ocupado = false,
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
        <Botao variante={variante} onClick={aoConfirmar} disabled={ocupado}>
          {ocupado ? textoOcupado : textoConfirmar}
        </Botao>
      </RodapeDialogo>
    </Dialogo>
  );
}

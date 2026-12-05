import { useId, useState } from "react";
import { mensagemDeErro } from "../api/cliente";
import { Botao } from "./Botao";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { CampoTexto } from "./Campo";

interface PropsDialogoTitulo {
  aberto: boolean;
  aoFechar: () => void;
  aoSalvar: (titulo: string) => void;
  titulo: string;
  descricao?: string;
  textoBotao: string;
  valorInicial?: string;
  ocupado?: boolean;
  erro?: unknown;
}

/** Diálogo com um único campo: o nome da obra (para criar ou renomear). */
export function DialogoTitulo({ aberto, aoFechar, ...resto }: PropsDialogoTitulo) {
  return (
    <Dialogo
      aberto={aberto}
      aoFechar={aoFechar}
      titulo={resto.titulo}
      descricao={resto.descricao}
      bloquearFechamento={resto.ocupado}
    >
      <Formulario aoFechar={aoFechar} {...resto} />
    </Dialogo>
  );
}

function Formulario({
  aoFechar,
  aoSalvar,
  textoBotao,
  valorInicial = "",
  ocupado = false,
  erro,
}: Omit<PropsDialogoTitulo, "aberto" | "titulo" | "descricao">) {
  const [valor, setValor] = useState(valorInicial);
  const [tocado, setTocado] = useState(false);
  const id = useId();
  const limpo = valor.trim();
  const invalido = tocado && !limpo;

  return (
    <form
      onSubmit={(evento) => {
        evento.preventDefault();
        setTocado(true);
        if (limpo) aoSalvar(limpo);
      }}
      noValidate
    >
      <CampoTexto
        id={id}
        rotulo="Nome da obra"
        value={valor}
        onChange={(e) => setValor(e.target.value)}
        placeholder="Ex.: A Princesa das Estrelas"
        data-autofocus
        maxLength={200}
        autoComplete="off"
        erro={invalido ? "Escreva um nome para a obra." : undefined}
      />
      {erro != null && <AvisoErro>{mensagemDeErro(erro)}</AvisoErro>}
      <RodapeDialogo>
        <Botao variante="secundario" onClick={aoFechar} disabled={ocupado}>
          Cancelar
        </Botao>
        <Botao variante="primario" type="submit" disabled={ocupado}>
          {ocupado ? "Salvando…" : textoBotao}
        </Botao>
      </RodapeDialogo>
    </form>
  );
}

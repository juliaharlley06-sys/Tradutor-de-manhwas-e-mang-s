// Diálogo "Editar capítulo": corrige o número (ex.: importado como 13 quando era o 12,5), o título e se ele já veio em
// português.
// Segue o jeito do "Renomear obra" (DialogoTitulo).
import { useId, useState } from "react";
import { ErroApi, mensagemDeErro } from "../api/cliente";
import { useEditarCapitulo } from "../api/consultas";
import type { CapituloResumo, EdicaoCapitulo } from "../api/tipos";
import { formatarNumero } from "../utils/formatar";
import { Botao } from "./Botao";
import { CampoTexto } from "./Campo";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { JaEmPortugues } from "./OpcaoProcessar";

/** O mesmo limite do servidor. */
const MAIOR_NUMERO = 100000;

interface PropsEditarCapitulo {
  /** null = diálogo fechado. */
  capitulo: CapituloResumo | null;
  obraId: number;
  /** Números dos outros capítulos da obra (para avisar do repetido antes de enviar). */
  numerosExistentes: number[];
  aoFechar: () => void;
}

export function EditarCapitulo({ capitulo, obraId, numerosExistentes, aoFechar }: PropsEditarCapitulo) {
  const editar = useEditarCapitulo(obraId);
  // Cada abertura começa sem o erro da vez anterior.
  const fechar = () => {
    editar.reset();
    aoFechar();
  };
  return (
    <Dialogo
      aberto={capitulo !== null}
      aoFechar={fechar}
      titulo="Editar capítulo"
      descricao={capitulo ? `Capítulo ${formatarNumero(capitulo.numero)}` : undefined}
      bloquearFechamento={editar.isPending}
    >
      {capitulo && (
        <Formulario
          key={capitulo.id}
          capitulo={capitulo}
          numerosExistentes={numerosExistentes.filter((n) => n !== capitulo.numero)}
          editar={editar}
          aoFechar={fechar}
        />
      )}
    </Dialogo>
  );
}

function Formulario({
  capitulo,
  numerosExistentes,
  editar,
  aoFechar,
}: {
  capitulo: CapituloResumo;
  numerosExistentes: number[];
  editar: ReturnType<typeof useEditarCapitulo>;
  aoFechar: () => void;
}) {
  const [numero, setNumero] = useState(formatarNumero(capitulo.numero));
  const [titulo, setTitulo] = useState(capitulo.titulo ?? "");
  const [emPortugues, setEmPortugues] = useState(capitulo.em_portugues);
  // Dizer isso de um que o app já traduziu jogaria a tradução fora.
  const perguntarPortugues = capitulo.em_portugues || capitulo.paginas_prontas === 0;
  const [erroNumero, setErroNumero] = useState<string | null>(null);
  const idNumero = useId();
  const idTitulo = useId();

  // 409 (número repetido) aparece embaixo do campo; outros erros, na caixinha de erro.
  const repetidoNoServidor = editar.error instanceof ErroApi && editar.error.status === 409;
  const erroGeral = editar.error != null && !repetidoNoServidor ? mensagemDeErro(editar.error) : null;

  /** O número digitado (aceita vírgula ou ponto), ou null se não serve (já mostrando o motivo). */
  function validarNumero(): number | null {
    const texto = numero.trim().replace(",", ".");
    if (!texto) {
      setErroNumero("Escreva o número do capítulo.");
      return null;
    }
    const valor = Number(texto);
    if (!Number.isFinite(valor) || valor < 0 || valor > MAIOR_NUMERO) {
      setErroNumero("Use só números, como 12 ou 12,5.");
      return null;
    }
    if (numerosExistentes.includes(valor)) {
      setErroNumero(`Já existe o capítulo ${formatarNumero(valor)} nesta obra.`);
      return null;
    }
    setErroNumero(null);
    return valor;
  }

  function salvar() {
    const valor = validarNumero();
    if (valor === null) return;
    const tituloLimpo = titulo.trim();
    // Manda só o que mudou (nada mudou: só fecha).
    const dados: EdicaoCapitulo = {};
    if (valor !== capitulo.numero) dados.numero = valor;
    if (tituloLimpo !== (capitulo.titulo ?? "")) dados.titulo = tituloLimpo || null;
    if (emPortugues !== capitulo.em_portugues) dados.em_portugues = emPortugues;
    if (Object.keys(dados).length === 0) {
      aoFechar();
      return;
    }
    editar.mutate(
      { id: capitulo.id, dados },
      {
        onSuccess: aoFechar,
        onError: (erro) => {
          if (erro instanceof ErroApi && erro.status === 409) setErroNumero(erro.message);
        },
      },
    );
  }

  return (
    <form
      onSubmit={(evento) => {
        evento.preventDefault();
        salvar();
      }}
      noValidate
    >
      <div className="grid gap-4 sm:grid-cols-[8rem_1fr]">
        <CampoTexto
          id={idNumero}
          rotulo="Número"
          inputMode="decimal"
          autoComplete="off"
          value={numero}
          onChange={(e) => {
            setNumero(e.target.value);
            setErroNumero(null);
            editar.reset();
          }}
          placeholder="Ex.: 12"
          data-autofocus
          erro={erroNumero ?? undefined}
        />
        <CampoTexto
          id={idTitulo}
          rotulo="Título do capítulo"
          opcional
          autoComplete="off"
          maxLength={300}
          value={titulo}
          onChange={(e) => setTitulo(e.target.value)}
          placeholder="Ex.: O reencontro"
        />
      </div>
      <p className="mt-2 text-[0.8rem] leading-relaxed text-cacau">
        <span aria-hidden="true">⋆ </span>
        Dá para usar número quebrado, como 12,5. Com o título vazio, o capítulo fica sem título.
      </p>
      {perguntarPortugues && (
        <div className="mt-4">
          <JaEmPortugues
            marcado={emPortugues}
            aoMarcar={setEmPortugues}
            dica={
              capitulo.em_portugues
                ? "Se não está, desmarque, e eu traduzo."
                : "Marque se as páginas vieram traduzidas: eu só tiro os anúncios do grupo."
            }
          />
        </div>
      )}
      {erroGeral && <AvisoErro>{erroGeral}</AvisoErro>}
      <RodapeDialogo>
        <Botao variante="secundario" onClick={aoFechar} disabled={editar.isPending}>
          Cancelar
        </Botao>
        <Botao variante="primario" type="submit" disabled={editar.isPending}>
          {editar.isPending ? "Salvando…" : "Salvar"}
        </Botao>
      </RodapeDialogo>
    </form>
  );
}

// "O último capítulo": onde o app não consegue ver a lista de capítulos do site, ela conta até onde vai.
import { useId, useState } from "react";
import { mensagemDeErro } from "../api/cliente";
import { useMudarLista } from "../api/consultas";
import type { ObraResumo } from "../api/tipos";
import { formatarNumero, numeroEscrito } from "../utils/formatar";
import { avisarMudanca } from "./AvisoApagado";
import { Botao } from "./Botao";
import { CampoTexto } from "./Campo";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";

interface PropsUltimoNoSite {
  obra: ObraResumo;
  aberto: boolean;
  aoFechar: () => void;
}

export function UltimoNoSite({ obra, aberto, aoFechar }: PropsUltimoNoSite) {
  return (
    <Dialogo aberto={aberto} aoFechar={aoFechar} titulo="O último capítulo" descricao={obra.titulo}>
      <Formulario obra={obra} aoFechar={aoFechar} />
    </Dialogo>
  );
}

function Formulario({ obra, aoFechar }: { obra: ObraResumo; aoFechar: () => void }) {
  const { ultimo_de, ultimo_lancado, catalogo } = obra.leitura;
  const mudar = useMudarLista();
  const antes = ultimo_de === "ela" ? ultimo_lancado : null;
  const [texto, setTexto] = useState(antes === null ? "" : formatarNumero(antes));
  const id = useId();
  const numero = numeroEscrito(texto);
  const invalido = numero !== null && !(numero > 0);

  function salvar(ultimo: number | null) {
    mudar.mutate(
      { obraId: obra.id, ultimo_lancado: ultimo },
      {
        onSuccess: () => {
          aoFechar();
          avisarMudanca({
            texto: ultimo === null ? "Tudo bem, esqueci o número." : `Anotado: lá tem até o ${formatarNumero(ultimo)} ♡`,
            desfazer: () => mudar.mutateAsync({ obraId: obra.id, ultimo_lancado: antes }),
          });
        },
      },
    );
  }

  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        if (numero !== null && !invalido) salvar(numero);
      }}
    >
      <CampoTexto
        id={id}
        rotulo="Até que capítulo tem no site?"
        inputMode="decimal"
        autoComplete="off"
        value={texto}
        onChange={(e) => setTexto(e.target.value)}
        onFocus={(e) => e.target.select()}
        placeholder="Ex.: 45"
        data-autofocus
        ajuda={
          catalogo
            ? "Quando o MangaUpdates souber de um mais novo, passo a usar o dele."
            : "Quando sair outro, é só me contar de novo."
        }
        erro={invalido ? "Escreva só o número." : undefined}
      />
      {mudar.isError && <AvisoErro>{mensagemDeErro(mudar.error)}</AvisoErro>}
      <RodapeDialogo>
        {antes !== null && (
          <Botao variante="fantasma" className="mr-auto" onClick={() => salvar(null)} disabled={mudar.isPending}>
            Não sei mais
          </Botao>
        )}
        <Botao variante="secundario" onClick={aoFechar}>
          Cancelar
        </Botao>
        <Botao variante="primario" type="submit" disabled={mudar.isPending || numero === null || invalido}>
          {mudar.isPending ? "Anotando…" : "Anotar"}
        </Botao>
      </RodapeDialogo>
    </form>
  );
}

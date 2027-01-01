// "Apagar obra": ela inteira ou só os capítulos (a obra continua na lista de leitura). As duas têm volta por 30 dias.
import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { mensagemDeErro } from "../api/cliente";
import { useApagarObra } from "../api/consultas";
import type { ObraResumo } from "../api/tipos";
import { plural } from "../utils/formatar";
import { avisarApagado } from "./AvisoApagado";
import { Botao } from "./Botao";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { IconeLixeira, IconeLivro } from "./Icones";

interface PropsApagarObra {
  obra: ObraResumo;
  aberto: boolean;
  aoFechar: () => void;
}

export function ApagarObra({ obra, aberto, aoFechar }: PropsApagarObra) {
  const apagar = useApagarObra();
  const navegar = useNavigate();
  const comCapitulos = obra.total_capitulos > 0;
  const quantos = plural(obra.total_capitulos, "capítulo", "capítulos");

  function fechar() {
    apagar.reset();
    aoFechar();
  }

  function confirmar(soCapitulos: boolean) {
    apagar.mutate(
      { id: obra.id, manterNaLista: soCapitulos },
      {
        onSuccess: ({ apagado_id }) => {
          aoFechar();
          avisarApagado({ apagadoId: apagado_id, obraId: obra.id, obraTitulo: obra.titulo, soCapitulos });
          if (!soCapitulos) navegar("/");
        },
      },
    );
  }

  return (
    <Dialogo
      aberto={aberto}
      aoFechar={fechar}
      titulo={comCapitulos ? "O que você quer apagar?" : "Apagar esta obra?"}
      descricao={obra.titulo}
      bloquearFechamento={apagar.isPending}
    >
      {comCapitulos && (
        <div className="grid gap-2.5">
          <Opcao
            icone={<IconeLivro tamanho={20} />}
            titulo={obra.total_capitulos === 1 ? "Só o capítulo" : `Só os ${quantos}`}
            ocupado={apagar.isPending}
            aoEscolher={() => confirmar(true)}
          >
            A obra continua na sua lista, com até onde você leu.
          </Opcao>
          <Opcao
            icone={<IconeLixeira tamanho={20} />}
            titulo="A obra inteira"
            ocupado={apagar.isPending}
            aoEscolher={() => confirmar(false)}
          >
            Ela sai da lista também.
          </Opcao>
        </div>
      )}
      <p className={`text-sm leading-relaxed text-cacau ${comCapitulos ? "mt-4" : ""}`}>
        {comCapitulos
          ? "O que sair fica guardado por 30 dias, caso você mude de ideia. Depois disso, o espaço no computador fica livre. "
          : "Ela fica guardada por 30 dias, caso você mude de ideia. "}
        O que você já leu continua no diário.
      </p>
      {apagar.isError && <AvisoErro>{mensagemDeErro(apagar.error)}</AvisoErro>}
      <RodapeDialogo>
        <Botao variante="secundario" onClick={fechar} disabled={apagar.isPending} data-autofocus>
          {apagar.isPending && comCapitulos ? "Apagando…" : "Cancelar"}
        </Botao>
        {!comCapitulos && (
          <Botao variante="perigo" onClick={() => confirmar(false)} disabled={apagar.isPending}>
            {apagar.isPending ? "Apagando…" : "Apagar obra"}
          </Botao>
        )}
      </RodapeDialogo>
    </Dialogo>
  );
}

function Opcao({
  icone,
  titulo,
  ocupado,
  aoEscolher,
  children,
}: {
  icone: ReactNode;
  titulo: string;
  ocupado: boolean;
  aoEscolher: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={aoEscolher}
      disabled={ocupado}
      className="flex w-full items-start gap-3 rounded-2xl border border-borda bg-white px-4 py-3.5 text-left transition-colors hover:border-rosa-escuro hover:bg-rosa-bebe/40 disabled:cursor-wait disabled:opacity-60"
    >
      <span className="mt-0.5 shrink-0 text-rosa-escuro">{icone}</span>
      <span>
        <span className="block font-medium text-espresso">{titulo}</span>
        <span className="mt-0.5 block text-[0.85rem] leading-snug text-cacau">{children}</span>
      </span>
    </button>
  );
}

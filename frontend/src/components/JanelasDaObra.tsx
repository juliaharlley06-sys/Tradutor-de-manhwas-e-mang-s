import { useObra } from "../api/consultas";
import type { ObraResumo } from "../api/tipos";
import { ePalpite, quaisCapitulos } from "../utils/leitura";
import { BuscarEmPortugues } from "./BuscarEmPortugues";
import { ExportarCapitulos } from "./ExportarCapitulos";
import { LiAte } from "./LiAte";
import { LinkDoSite } from "./LinkDoSite";
import { QualObra } from "./QualObra";
import { UltimoNoSite } from "./UltimoNoSite";

/**
 * "li" = até onde ela leu; "baixar" = os novos; "link" = o do site; "ultimo" = até que capítulo tem lá; "qual" = qual é
 * esta obra; "portugues" = os capítulos que já existem em português.
 */
export type Janela = "li" | "baixar" | "link" | "ultimo" | "qual" | "portugues";

/** As janelas de uma obra da lista, que abrem da linha dela, da página da obra ou do recado do Mochi. */
export function JanelasDaObra({
  obra,
  janela,
  aoFechar,
}: {
  obra: ObraResumo;
  janela: Janela;
  aoFechar: () => void;
}) {
  return (
    <>
      <LiAte obra={obra} aberto={janela === "li"} aoFechar={aoFechar} />
      <BaixarNovos obra={obra} aberto={janela === "baixar"} aoFechar={aoFechar} />
      <LinkDoSite obra={obra} aberto={janela === "link"} aoFechar={aoFechar} />
      <UltimoNoSite obra={obra} aberto={janela === "ultimo"} aoFechar={aoFechar} />
      <QualObra obra={obra} aberto={janela === "qual"} aoFechar={aoFechar} />
      <BuscarEmPortugues obra={obra} aberto={janela === "portugues"} aoFechar={aoFechar} />
    </>
  );
}

/** A mesma janela do "Exportar", já com os novos marcados: é só clicar em Baixar. */
function BaixarNovos({ obra, aberto, aoFechar }: { obra: ObraResumo; aberto: boolean; aoFechar: () => void }) {
  const novos = obra.leitura.para_baixar;
  const palpite = ePalpite(obra.leitura); // não se sabe o que é novo para ela
  const capitulos = useObra(obra.id, aberto).data?.capitulos;
  // A lista de capítulos guardada na memória pode ser de antes de os novos ficarem prontos.
  const emDia = capitulos && novos?.ids.every((id) => capitulos.some((c) => c.id === id));
  return (
    <ExportarCapitulos
      aberto={aberto}
      aoFechar={aoFechar}
      obraId={obra.id}
      capitulos={emDia || (capitulos && !novos) ? capitulos : null}
      novos={palpite ? undefined : novos?.ids}
      titulo={palpite ? "Baixar capítulos" : novos?.quantos === 1 ? "Baixar o novo" : "Baixar os novos"}
      descricao={novos && !palpite ? `${obra.titulo}: ${quaisCapitulos(novos)}` : obra.titulo}
    />
  );
}

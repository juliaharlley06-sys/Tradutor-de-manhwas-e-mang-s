import { useLiAte, useMudarLista } from "../api/consultas";
import type { MudancaNaLista, ObraResumo } from "../api/tipos";
import { avisarMudanca } from "../components/AvisoApagado";
import { formatarNumero } from "./formatar";
import { nomeDaNota, nomeDaParte } from "./leitura";

type ParteEscolhida = MudancaNaLista["situacao"];

/** O que ela tinha escolhido antes (null = era o app que decidia). */
const parteDeAntes = ({ leitura }: ObraResumo) =>
  (leitura.situacao_escolhida ? leitura.situacao : null) as ParteEscolhida;

function oQueMudou(titulo: string, ate: number | null, depois: ObraResumo): string {
  if (ate === null) return `Anotado: você ainda não começou ${titulo}.`;
  const { situacao, faltam_ler } = depois.leitura;
  if (situacao === "terminei" && faltam_ler === 0) return `Você terminou ${titulo} ♡`;
  const anotado = `Anotado: você leu até o ${formatarNumero(ate)} de ${titulo}`;
  return situacao === "em_dia" ? `${anotado}. Está em dia ♡` : `${anotado} ♡`;
}

/**
 * Muda a lista de leitura e mostra o aviso com "Desfazer". Se não der certo, a promessa falha: numa janela, mostre o
 * `erro` nela; fora, `.catch(avisarErro)`.
 */
export function useAnotar() {
  const li = useLiAte();
  const mudar = useMudarLista();

  /** "Li até o capítulo…" (null = ainda não comecei). */
  async function liAte(obra: ObraResumo, ate: number | null) {
    const antes = obra.leitura.lido_ate;
    const depois = await li.mutateAsync({ obraId: obra.id, ate });
    avisarMudanca({
      texto: oQueMudou(obra.titulo, ate, depois),
      // Confirmar o palpite do app não muda o número: não há o que desfazer.
      desfazer:
        antes === ate
          ? undefined
          : async () => {
              await li.mutateAsync({ obraId: obra.id, ate: antes });
              // Ler tira a obra de "Quero ler" e de "Dei um tempo": volta para lá também.
              const parte = parteDeAntes(obra);
              if (parte) await mudar.mutateAsync({ obraId: obra.id, situacao: parte });
            },
    });
  }

  /** Passa a obra para outra parte da lista (null = o app decide). */
  async function mudarDeParte(obra: ObraResumo, situacao: ParteEscolhida) {
    const depois = await mudar.mutateAsync({ obraId: obra.id, situacao });
    const parte = nomeDaParte(depois.leitura.situacao);
    avisarMudanca({
      texto: situacao === null ? `Deixa comigo: ${obra.titulo} está em “${parte}”.` : `${obra.titulo} foi para “${parte}”.`,
      desfazer: () => mudar.mutateAsync({ obraId: obra.id, situacao: parteDeAntes(obra) }),
    });
  }

  /** De 0 a 5 estrelas (null = tira a nota). */
  async function darNota(obra: ObraResumo, nota: number | null) {
    if (nota === obra.nota) return;
    await mudar.mutateAsync({ obraId: obra.id, nota });
    avisarMudanca({
      texto: nota === null ? `Tirei a sua nota de ${obra.titulo}.` : `Anotado: ${nomeDaNota(nota)} para ${obra.titulo} ♡`,
      desfazer: () => mudar.mutateAsync({ obraId: obra.id, nota: obra.nota }),
    });
  }

  return { liAte, mudarDeParte, darNota, ocupado: li.isPending || mudar.isPending, erro: li.error ?? mudar.error };
}

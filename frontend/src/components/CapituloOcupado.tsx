// Recado gentil quando o servidor responde 409: o capítulo já está sendo lido, traduzido,
// limpo ou processado. Usado em todos os diálogos de ação do capítulo.
import { Botao } from "./Botao";
import { RodapeDialogo } from "./Dialogo";
import { Mascote } from "./Mascote";

export function CapituloOcupado({ aoFechar }: { aoFechar: () => void }) {
  return (
    <>
      <div className="flex flex-col items-center pt-2 text-center">
        <Mascote humor="pensando" tamanho={80} />
        <p role="status" className="mt-3 font-medium text-espresso">
          Já estou mexendo neste capítulo
        </p>
        <p className="mt-1.5 max-w-sm text-[0.95rem] leading-relaxed text-cacau">
          Ele está sendo lido, traduzido ou limpo agora. Espere terminar e tente de novo. A lista se atualiza
          sozinha ♡
        </p>
      </div>
      <RodapeDialogo>
        <Botao variante="primario" onClick={aoFechar} data-autofocus>
          Tudo bem
        </Botao>
      </RodapeDialogo>
    </>
  );
}

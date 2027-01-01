import type { Faixa, NotaDoDiario } from "../api/tipos";
import { faixaPorExtenso, juntar } from "./leitura";

/** [1, 2, 3, 7] → "do 1 ao 3 e o 7" */
function osCapitulos(numeros: number[]): string {
  const faixas: Faixa[] = [];
  for (const numero of [...numeros].sort((a, b) => a - b)) {
    const ultima = faixas[faixas.length - 1];
    if (ultima && numero - ultima.ate <= 1) ultima.ate = numero;
    else faixas.push({ de: numero, ate: numero });
  }
  return juntar(faixas.map(faixaPorExtenso));
}

/** "Leu do 3 ao 5. Baixou o 6." */
export const oQueTeve = ({ lidos, baixados }: NotaDoDiario) =>
  [lidos.length > 0 && `Leu ${osCapitulos(lidos)}.`, baixados.length > 0 && `Baixou ${osCapitulos(baixados)}.`]
    .filter(Boolean)
    .join(" ");

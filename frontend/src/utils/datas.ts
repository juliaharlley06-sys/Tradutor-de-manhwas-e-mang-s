// Dias do calendário ("2026-12-31") e meses ("2026-12"), sem hora: é assim que o diário os guarda.

const doisDigitos = (n: number) => String(n).padStart(2, "0");

export const paraDia = (data: Date) =>
  `${data.getFullYear()}-${doisDigitos(data.getMonth() + 1)}-${doisDigitos(data.getDate())}`;

const paraData = (dia: string) => {
  const [ano, mes, numero = 1] = dia.split("-").map(Number);
  return new Date(ano, mes - 1, numero);
};

export const mesDoDia = (dia: string) => dia.slice(0, 7);

/** O mês `quantos` meses depois (ou antes, com um número negativo). */
export function somarMeses(mes: string, quantos: number): string {
  const data = paraData(mes);
  data.setMonth(data.getMonth() + quantos);
  return mesDoDia(paraDia(data));
}

/** "dezembro" */
export const nomeDoMes = (mes: string) => paraData(mes).toLocaleDateString("pt-BR", { month: "long" });

/** "dezembro de 2026" */
export const mesEAno = (mes: string) => `${nomeDoMes(mes)} de ${mes.slice(0, 4)}`;

/** "3 de dezembro" */
export const diaDoMes = (dia: string) =>
  paraData(dia).toLocaleDateString("pt-BR", { day: "numeric", month: "long" });

/** "Quinta-feira, 3 de dezembro" */
export function diaPorExtenso(dia: string): string {
  const semana = paraData(dia).toLocaleDateString("pt-BR", { weekday: "long" });
  return `${semana[0].toUpperCase()}${semana.slice(1)}, ${diaDoMes(dia)}`;
}

export const DIAS_DA_SEMANA = ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"];

/** As semanas do mês, de domingo a sábado. null = o quadradinho é de outro mês. */
export function semanasDoMes(mes: string): (string | null)[][] {
  const primeiro = paraData(mes);
  const quantos = new Date(primeiro.getFullYear(), primeiro.getMonth() + 1, 0).getDate();
  const casas: (string | null)[] = [
    ...Array<null>(primeiro.getDay()).fill(null),
    ...Array.from({ length: quantos }, (_, i) => `${mes}-${doisDigitos(i + 1)}`),
  ];
  while (casas.length % 7) casas.push(null);
  return Array.from({ length: casas.length / 7 }, (_, i) => casas.slice(i * 7, i * 7 + 7));
}

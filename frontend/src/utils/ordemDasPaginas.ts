// Contas da tela "Organizar páginas": só listas de ids, sem nada de tela.

/**
 * Tira a página de onde está e põe no `lugar` (0 = começo; 6 = depois da 6ª; o total = fim), contado
 * na lista de agora. Se ela já está nesse lugar, devolve a mesma lista.
 */
export function mover(ordem: number[], id: number, lugar: number): number[] {
  const de = ordem.indexOf(id);
  if (de < 0 || lugar === de || lugar === de + 1) return ordem;
  const nova = ordem.filter((outra) => outra !== id);
  nova.splice(lugar > de ? lugar - 1 : lugar, 0, id);
  return nova;
}

/**
 * As páginas do capítulo mudaram enquanto ela organizava: a ordem dela, sem as que sumiram e com as que
 * apareceram logo depois da vizinha que têm no capítulo.
 */
export function adaptar(ordemDela: number[], agora: number[]): number[] {
  const nova = ordemDela.filter((id) => agora.includes(id));
  agora.forEach((id, i) => {
    if (!nova.includes(id)) nova.splice(i === 0 ? 0 : nova.indexOf(agora[i - 1]) + 1, 0, id);
  });
  return nova;
}

/**
 * A tela acabou de mudar debaixo do mouse: por um instante, o segundo clique de um clique duplo não vale. Senão ele cairia
 * no que apareceu ali (o capítulo atrás da janela que fechou, o "Devolver" da linha que subiu).
 */
export function ignorarCliqueDuplo() {
  const ignorar = (evento: MouseEvent) => {
    if (evento.detail < 2) return;
    evento.preventDefault();
    evento.stopPropagation();
  };
  window.addEventListener("click", ignorar, true);
  // No Windows, dois cliques contam como um clique duplo com até 0,9 s entre eles.
  setTimeout(() => window.removeEventListener("click", ignorar, true), 1000);
}

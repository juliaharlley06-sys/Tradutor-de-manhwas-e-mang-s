/** O computador está configurado para menos movimento? Então as rolagens vão direto, sem deslizar. */
export const semAnimacao = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

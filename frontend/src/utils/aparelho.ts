// Em que aparelho o app está aberto: no próprio computador ou em outro (o iPad, pelo Wi-Fi ou pelo Tailscale).

/**
 * iPad, iPhone ou celular Android. Neles o navegador não deixa escolher uma PASTA (só arquivos).
 * O iPad novo se apresenta como "Mac", mas tem tela de toque: é assim que dá para reconhecê-lo.
 */
export const aparelhoDeToque: boolean = (() => {
  if (typeof navigator === "undefined") return false;
  const agente = navigator.userAgent;
  if (/iPad|iPhone|iPod|Android/i.test(agente)) return true;
  return /Macintosh/.test(agente) && navigator.maxTouchPoints > 1;
})();

/** Escolher uma pasta inteira (com as subpastas) só funciona no navegador do computador. */
export const podeEscolherPasta = !aparelhoDeToque;

/**
 * true quando o app foi aberto por um endereço da rede (ex.: http://192.168.0.67:5173 no iPad),
 * e não pelo próprio computador (localhost).
 */
export const abertoEmOutroAparelho: boolean =
  typeof location !== "undefined" && !["localhost", "127.0.0.1", "[::1]", "::1"].includes(location.hostname);

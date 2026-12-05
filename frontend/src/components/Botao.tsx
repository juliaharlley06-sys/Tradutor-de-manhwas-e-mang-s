import type { ButtonHTMLAttributes, Ref } from "react";

export type VarianteBotao = "primario" | "secundario" | "fantasma" | "perigo";
export type TamanhoBotao = "md" | "sm";

const base =
  "inline-flex items-center justify-center gap-2 rounded-full font-medium whitespace-nowrap " +
  "transition-[background-color,border-color,color,transform] duration-150 select-none " +
  "active:translate-y-px disabled:cursor-not-allowed disabled:opacity-55 disabled:active:translate-y-0";

const variantes: Record<VarianteBotao, string> = {
  // Rosa peônia com texto espresso (nunca branco sobre rosa claro)
  primario:
    "bg-peonia text-espresso border border-peonia-forte/60 hover:bg-peonia-forte disabled:hover:bg-peonia",
  secundario:
    "bg-white text-espresso border border-borda hover:bg-rosa-bebe hover:border-peonia disabled:hover:bg-white",
  fantasma: "text-cacau hover:bg-rosa-bebe hover:text-espresso disabled:hover:bg-transparent",
  perigo:
    "bg-rosa-escuro text-white border border-rosa-escuro hover:bg-rosa-escuro-forte disabled:hover:bg-rosa-escuro",
};

const tamanhos: Record<TamanhoBotao, string> = {
  md: "h-11 px-5 text-[0.95rem]",
  sm: "h-9 px-3.5 text-sm",
};

/** Classes de botão, também úteis para links com cara de botão. */
export function classesBotao(variante: VarianteBotao = "secundario", tamanho: TamanhoBotao = "md") {
  return `${base} ${variantes[variante]} ${tamanhos[tamanho]}`;
}

interface PropsBotao extends ButtonHTMLAttributes<HTMLButtonElement> {
  variante?: VarianteBotao;
  tamanho?: TamanhoBotao;
  ref?: Ref<HTMLButtonElement>;
}

export function Botao({ variante, tamanho, className = "", type = "button", ...resto }: PropsBotao) {
  return <button type={type} className={`${classesBotao(variante, tamanho)} ${className}`} {...resto} />;
}

/** Botão redondo só com ícone (sempre com aria-label). */
export function BotaoIcone({
  className = "",
  type = "button",
  ...resto
}: ButtonHTMLAttributes<HTMLButtonElement> & { "aria-label": string; ref?: Ref<HTMLButtonElement> }) {
  return (
    <button
      type={type}
      className={
        "inline-flex size-10 shrink-0 items-center justify-center rounded-full text-cacau transition-colors " +
        "hover:bg-rosa-bebe hover:text-rosa-escuro disabled:cursor-not-allowed disabled:opacity-40 " +
        "disabled:hover:bg-transparent disabled:hover:text-cacau " +
        className
      }
      {...resto}
    />
  );
}

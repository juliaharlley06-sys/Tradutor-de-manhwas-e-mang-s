// Menu pequeno que abre de um botão (ex.: "⋯" com as etapas avulsas de um capítulo).
// Abre abaixo do botão, fecha com Esc, clique fora ou Tab; setas ↑ ↓ andam pelos itens.
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { semAnimacao } from "../utils/semAnimacao";

export type ItemMenu =
  | {
      tipo?: "item";
      rotulo: string;
      icone?: ReactNode;
      aoEscolher: () => void;
      desabilitado?: boolean;
      /** Texto pequeno embaixo do rótulo (ex.: por que está desabilitado). */
      dica?: string;
      perigo?: boolean;
    }
  | { tipo: "titulo"; rotulo: string }
  | { tipo: "separador" };

interface PropsMenu {
  /** Nome do botão para leitores de tela, ex.: "Mais ações do capítulo 3". */
  rotulo: string;
  /** Conteúdo do botão (ícone e/ou texto). */
  conteudo: ReactNode;
  itens: ItemMenu[];
  classeBotao?: string;
  title?: string;
  /** De que lado do botão o menu se alinha (no celular, sempre à direita). */
  lado?: "direita" | "esquerda";
}

export function Menu({ rotulo, conteudo, itens, classeBotao = "", title, lado = "direita" }: PropsMenu) {
  const [aberto, setAberto] = useState(false);
  const botao = useRef<HTMLButtonElement>(null);
  const lista = useRef<HTMLDivElement>(null);
  const idMenu = useId();

  const habilitados = () =>
    Array.from(lista.current?.querySelectorAll<HTMLButtonElement>("[role='menuitem']:not([disabled])") ?? []);

  // Ao abrir, o foco vai para o primeiro item; clique fora fecha.
  useEffect(() => {
    if (!aberto) return;
    habilitados()[0]?.focus({ preventScroll: true });
    // Perto do fim da página, o menu passaria da borda da tela: ela rola até ele aparecer inteiro.
    lista.current?.scrollIntoView({ block: "nearest", behavior: semAnimacao() ? "auto" : "smooth" });
    const foraDali = (e: PointerEvent) => {
      const alvo = e.target as Node;
      if (!lista.current?.contains(alvo) && !botao.current?.contains(alvo)) setAberto(false);
    };
    document.addEventListener("pointerdown", foraDali);
    return () => document.removeEventListener("pointerdown", foraDali);
  }, [aberto]);

  function fechar(devolverFoco = true) {
    setAberto(false);
    if (devolverFoco) botao.current?.focus();
  }

  function aoTeclar(e: KeyboardEvent<HTMLDivElement>) {
    const itensAtivos = habilitados();
    const posicao = itensAtivos.indexOf(document.activeElement as HTMLButtonElement);
    const ir = (i: number) => itensAtivos[(i + itensAtivos.length) % itensAtivos.length]?.focus();
    if (e.key === "ArrowDown") ir(posicao + 1);
    else if (e.key === "ArrowUp") ir(posicao - 1);
    else if (e.key === "Home") ir(0);
    else if (e.key === "End") ir(itensAtivos.length - 1);
    else if (e.key === "Escape") fechar();
    else if (e.key === "Tab") return fechar(false);
    else return;
    e.preventDefault();
    e.stopPropagation();
  }

  return (
    <div className="relative">
      <button
        ref={botao}
        type="button"
        aria-label={rotulo}
        title={title}
        aria-haspopup="menu"
        aria-expanded={aberto}
        aria-controls={aberto ? idMenu : undefined}
        onClick={() => setAberto((a) => !a)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" && !aberto) {
            e.preventDefault();
            setAberto(true);
          }
        }}
        className={
          "inline-flex h-9 shrink-0 items-center justify-center gap-1 rounded-full text-cacau transition-colors " +
          "hover:bg-rosa-bebe hover:text-rosa-escuro aria-expanded:bg-rosa-bebe aria-expanded:text-rosa-escuro " +
          classeBotao
        }
      >
        {conteudo}
      </button>

      {aberto && (
        <div
          ref={lista}
          id={idMenu}
          role="menu"
          aria-label={rotulo}
          onKeyDown={aoTeclar}
          // Por cima até do aviso com "Desfazer", que fica no pé da tela.
          className={
            "absolute top-full right-0 z-50 mt-1.5 w-64 scroll-my-3 animate-aparecer rounded-2xl border border-borda bg-white p-1.5 shadow-elevada " +
            (lado === "esquerda" ? "sm:right-auto sm:left-0" : "")
          }
        >
          {itens.map((item, i) => {
            if (item.tipo === "separador") {
              return <div key={i} role="separator" className="mx-2 my-1.5 h-px bg-borda" />;
            }
            if (item.tipo === "titulo") {
              return (
                <p key={i} role="presentation" className="px-3 pt-1.5 pb-1 text-xs font-medium tracking-wide text-cacau">
                  {item.rotulo}
                </p>
              );
            }
            return (
              <button
                key={i}
                type="button"
                role="menuitem"
                disabled={item.desabilitado}
                onClick={() => {
                  fechar();
                  item.aoEscolher();
                }}
                className={
                  "flex w-full items-start gap-2.5 rounded-xl px-3 py-2 text-left text-sm transition-colors " +
                  "focus-visible:bg-rosa-bebe disabled:cursor-not-allowed disabled:opacity-50 " +
                  (item.perigo
                    ? "text-rosa-escuro hover:bg-pessego/70 enabled:hover:text-rosa-escuro-forte"
                    : "text-espresso enabled:hover:bg-rosa-bebe")
                }
              >
                {item.icone && <span className="mt-0.5 shrink-0 text-rosa-escuro">{item.icone}</span>}
                <span className="min-w-0">
                  <span className="block font-medium">{item.rotulo}</span>
                  {item.dica && <span className="mt-0.5 block text-xs text-cacau">{item.dica}</span>}
                </span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

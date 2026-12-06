import type { ReactNode } from "react";
import { NavLink, Link } from "react-router-dom";
import { useFila } from "../api/consultas";
import { useModo } from "../api/modo";
import { IconeEngrenagem, IconeFila, IconeGlossario, IconeNuvem } from "./Icones";

/** Visual dos links do menu do cabeçalho (só o ícone no celular; ícone e nome no computador). */
const classesLinkMenu = ({ isActive }: { isActive: boolean }) =>
  "inline-flex h-10 min-w-10 items-center justify-center gap-2 rounded-full px-2.5 text-sm text-cacau transition-colors " +
  "hover:bg-rosa-bebe hover:text-rosa-escuro sm:px-3.5 " +
  (isActive ? "bg-rosa-bebe text-espresso" : "");

/** Moldura das telas da biblioteca: cabeçalho discreto + conteúdo. */
export function Layout({ children, poa = false }: { children: ReactNode; poa?: boolean }) {
  const { nuvem } = useModo();
  return (
    <div className={`flex min-h-dvh flex-col ${poa ? "fundo-poa" : "bg-creme"}`}>
      <a
        href="#conteudo"
        className="sr-only rounded-full bg-white px-4 py-2 text-espresso shadow-suave focus:not-sr-only focus:absolute focus:top-3 focus:left-3 focus:z-50"
      >
        Pular para o conteúdo
      </a>
      <header className="border-b border-borda bg-creme/90 backdrop-blur-sm">
        <div className="mx-auto flex h-16 max-w-6xl items-center px-5 sm:px-8">
          <Link to="/" className="group inline-flex items-baseline gap-1.5 rounded-lg" aria-label="Tradutor de Manhwas e Mangás — ir para a biblioteca">
            <span className="font-titulo text-[1.6rem] leading-none font-semibold text-espresso italic sm:text-[1.8rem]">
              Tradutor de Manhwas e Mangás
            </span>
            <span
              aria-hidden="true"
              className="text-lg text-rosa-escuro transition-transform duration-300 group-hover:-translate-y-0.5"
            >
              ♡
            </span>
            <span aria-hidden="true" className="hidden text-sm text-rosa-escuro/70 sm:inline">
              ˚₊‧
            </span>
          </Link>
          {nuvem ? (
            <SeloOnline />
          ) : (
          <nav aria-label="Menu" className="ml-auto flex shrink-0 items-center gap-0.5 pl-3 sm:gap-1">
            <LinkFila />
            <NavLink to="/glossarios" title="Glossários" className={classesLinkMenu}>
              <IconeGlossario tamanho={19} />
              <span className="sr-only sm:not-sr-only">Glossários</span>
            </NavLink>
            <NavLink to="/configuracoes" title="Configurações" className={classesLinkMenu}>
              <IconeEngrenagem tamanho={19} />
              <span className="sr-only sm:not-sr-only">Configurações</span>
            </NavLink>
          </nav>
          )}
        </div>
      </header>
      <main id="conteudo" className="mx-auto w-full max-w-6xl flex-1 px-5 py-8 sm:px-8 sm:py-10">
        {children}
      </main>
    </div>
  );
}

/**
 * No site da internet, no lugar do menu: um adesivo discreto dizendo onde ela está
 * (etiqueta pastel com contorno branco, ref.: image-6). Gaegu não tem acentos: o texto não usa nenhum.
 */
function SeloOnline() {
  return (
    <p
      className="ml-auto inline-flex shrink-0 -rotate-2 items-center gap-1.5 rounded-xl border-2 border-white bg-rosa-bebe px-2.5 py-0.5 font-fofa text-base leading-tight font-bold text-espresso shadow-suave sm:text-lg"
      title="Você está no site da internet: aqui é só para ler. Para importar e processar, use o app no computador."
    >
      <IconeNuvem tamanho={17} className="shrink-0 text-rosa-escuro" />
      <span>
        <span className="hidden sm:inline">sua biblioteca </span>online ♡
      </span>
    </p>
  );
}

/** "Fila" no menu, com o número de capítulos na fila (o ícone brilha enquanto processa). */
function LinkFila() {
  const fila = useFila();
  const itens = fila.data?.itens ?? [];
  const total = itens.length;
  const processando = itens.some((item) => item.estado === "processando");
  return (
    <NavLink to="/fila" title="Fila de processamento" className={classesLinkMenu}>
      <IconeFila tamanho={19} className={processando ? "motion-safe:animate-brilho" : undefined} />
      <span className="sr-only sm:not-sr-only">Fila</span>
      {total > 0 && (
        <>
          <span
            aria-hidden="true"
            className="-ml-1 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-rosa-escuro px-1.5 text-[0.7rem] font-bold text-white tabular-nums sm:ml-0"
          >
            {total}
          </span>
          <span className="sr-only">({total === 1 ? "1 capítulo" : `${total} capítulos`})</span>
        </>
      )}
    </NavLink>
  );
}

/** Título de seção com a faixa rosa de marca-texto (ref.: image-4). */
export function TituloSecao({ children, como: Tag = "h2" }: { children: ReactNode; como?: "h1" | "h2" }) {
  return (
    <Tag className="font-titulo text-[1.9rem] leading-tight font-semibold text-espresso italic sm:text-[2.2rem]">
      <span className="marca-texto">{children}</span>
    </Tag>
  );
}

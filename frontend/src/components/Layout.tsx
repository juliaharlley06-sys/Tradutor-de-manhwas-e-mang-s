import type { ReactNode } from "react";
import { NavLink, Link } from "react-router-dom";
import { useFila } from "../api/consultas";
import { IconeDiario, IconeEngrenagem, IconeFila, IconeGlossario, IconeSites } from "./Icones";

/** Visual dos links do menu do cabeçalho (só o ícone em tela pequena; ícone e nome no computador). */
const classesLinkMenu = ({ isActive }: { isActive: boolean }) =>
  "inline-flex h-10 min-w-10 items-center justify-center gap-2 rounded-full px-2.5 text-sm text-cacau transition-colors " +
  "hover:bg-rosa-bebe hover:text-rosa-escuro lg:px-3.5 " +
  (isActive ? "bg-rosa-bebe text-espresso" : "");

/** Moldura das telas da biblioteca: cabeçalho discreto + conteúdo. */
export function Layout({ children, poa = false }: { children: ReactNode; poa?: boolean }) {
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
            <span className="font-titulo text-[1.3rem] leading-none font-semibold text-espresso italic sm:text-[1.8rem]">
              Tradutor de Manhwas e Mangás
            </span>
            <span
              aria-hidden="true"
              className="text-lg text-rosa-escuro transition-transform duration-300 group-hover:-translate-y-0.5 max-sm:hidden"
            >
              ♡
            </span>
            <span aria-hidden="true" className="hidden text-sm text-rosa-escuro/70 sm:inline lg:max-xl:hidden">
              ˚₊‧
            </span>
          </Link>
          <nav aria-label="Menu" className="ml-auto flex shrink-0 items-center gap-0.5 pl-3 sm:gap-1">
            <LinkFila />
            <NavLink to="/diario" title="Diário de leitura" className={classesLinkMenu}>
              <IconeDiario tamanho={19} />
              <span className="max-lg:sr-only">Diário</span>
            </NavLink>
            <NavLink to="/glossarios" title="Glossários" className={classesLinkMenu}>
              <IconeGlossario tamanho={19} />
              <span className="max-lg:sr-only">Glossários</span>
            </NavLink>
            <NavLink to="/sites" title="Meus sites" className={classesLinkMenu}>
              <IconeSites tamanho={19} />
              <span className="max-lg:sr-only">Sites</span>
            </NavLink>
            <NavLink to="/configuracoes" title="Configurações" className={classesLinkMenu}>
              <IconeEngrenagem tamanho={19} />
              <span className="max-lg:sr-only">Configurações</span>
            </NavLink>
          </nav>
        </div>
      </header>
      <main id="conteudo" className="mx-auto w-full max-w-6xl flex-1 px-5 py-8 sm:px-8 sm:py-10">
        {children}
      </main>
    </div>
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
      <span className="max-lg:sr-only">Fila</span>
      {total > 0 && (
        <>
          <span
            aria-hidden="true"
            className="-ml-1 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-rosa-escuro px-1.5 text-[0.7rem] font-bold text-white tabular-nums lg:ml-0"
          >
            {total}
          </span>
          <span className="sr-only">({total === 1 ? "1 capítulo" : `${total} capítulos`})</span>
        </>
      )}
    </NavLink>
  );
}

/** Título de seção com a faixa rosa de marca-texto (ref.: image-4). O pequeno é para as partes de uma lista. */
export function TituloSecao({
  children,
  como: Tag = "h2",
  pequeno = false,
  id,
}: {
  children: ReactNode;
  como?: "h1" | "h2";
  pequeno?: boolean;
  id?: string;
}) {
  const tamanho = pequeno ? "text-[1.6rem]" : "text-[1.9rem] sm:text-[2.2rem]";
  return (
    <Tag id={id} className={`font-titulo leading-tight font-semibold text-espresso italic ${tamanho}`}>
      <span className="marca-texto">{children}</span>
    </Tag>
  );
}

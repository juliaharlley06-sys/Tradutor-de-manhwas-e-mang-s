import { useId, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { CopiaDeSeguranca } from "../components/CopiaDeSeguranca";
import { IconeEscudo, IconeVoltar } from "../components/Icones";
import { Layout, TituloSecao } from "../components/Layout";
import { useTituloDaAba } from "../utils/useTituloDaAba";

export function Configuracoes() {
  useTituloDaAba("Configurações");

  return (
    <Layout>
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 rounded-full py-1 pr-3 text-sm text-cacau transition-colors hover:text-rosa-escuro"
      >
        <IconeVoltar tamanho={16} />
        Biblioteca
      </Link>

      <div className="mt-4">
        <TituloSecao como="h1">Configurações</TituloSecao>
        <p className="mt-2 text-cacau">Ajustes do app, guardados só neste computador.</p>
      </div>

      <Cartao
        icone={<IconeEscudo tamanho={22} />}
        titulo="Cópia de segurança"
        descricao="Todos os dias o app guarda sozinho uma cópia das suas obras, traduções e glossários."
      >
        <CopiaDeSeguranca />
      </Cartao>
    </Layout>
  );
}

/** Um assunto das Configurações: faixa rosa com o título e, embaixo, os ajustes. */
function Cartao({
  icone,
  titulo,
  descricao,
  children,
}: {
  icone: ReactNode;
  titulo: string;
  descricao: string;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <section
      aria-labelledby={id}
      className="relative mt-8 max-w-3xl overflow-hidden rounded-cartao border border-borda bg-white shadow-suave"
    >
      <header className="relative bg-rosa-bebe px-6 pt-5 pb-4 sm:px-8">
        <h2 id={id} className="flex items-center gap-2.5 font-titulo text-[1.7rem] leading-tight font-semibold italic">
          <span className="shrink-0 text-rosa-escuro">{icone}</span>
          {titulo}
        </h2>
        <p className="mt-1 text-sm text-cacau">{descricao}</p>
        {/* Barrinha de renda na base da faixa rosa, igual aos diálogos */}
        <div className="renda absolute inset-x-0 -bottom-px rotate-180" aria-hidden="true" />
      </header>
      <div className="px-6 pt-6 pb-7 sm:px-8">{children}</div>
    </section>
  );
}

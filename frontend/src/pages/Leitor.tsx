import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { ErroApi } from "../api/cliente";
import { useCapitulo } from "../api/consultas";
import type { CapituloDetalhe } from "../api/tipos";
import { classesBotao } from "../components/Botao";
import { Carregando, EstadoComMascote, EstadoErro } from "../components/Estados";
import { IconeAnterior, IconeBalao, IconeProximo, IconeVoltar } from "../components/Icones";
import { useTituloDaAba } from "../utils/useTituloDaAba";
import { formatarNumero } from "../utils/formatar";

/**
 * Leitor: páginas em rolagem vertical contínua, sobre fundo neutro e liso.
 * Nada de enfeites sobre ou entre as páginas — a arte é a estrela.
 */
export function Leitor() {
  const id = Number(useParams().id);
  const capitulo = useCapitulo(id);
  const dados = capitulo.data;

  useTituloDaAba(dados ? `${dados.obra_titulo} · Capítulo ${formatarNumero(dados.numero)}` : "Leitor");

  return (
    <div className="min-h-dvh bg-leitor text-espresso">
      <BarraSuperior capitulo={dados} />

      <main>
        {capitulo.isPending && <Carregando texto="Abrindo o capítulo…" />}

        {capitulo.isError && (
          <div className="px-5 pt-12">
            {capitulo.error instanceof ErroApi && [404, 422].includes(capitulo.error.status) ? (
              <EstadoComMascote
                humor="preocupado"
                titulo="Não encontrei este capítulo"
                acao={
                  <Link to="/" className={classesBotao("primario")}>
                    Voltar para a biblioteca
                  </Link>
                }
              >
                <p>Talvez ele tenha sido apagado.</p>
              </EstadoComMascote>
            ) : (
              <EstadoErro erro={capitulo.error} aoTentarDeNovo={() => capitulo.refetch()} />
            )}
          </div>
        )}

        {dados && <Paginas capitulo={dados} />}
      </main>
    </div>
  );
}

function BarraSuperior({ capitulo }: { capitulo?: CapituloDetalhe }) {
  const pagina = usePaginaAtual(capitulo);
  const total = capitulo?.paginas.length ?? 0;

  return (
    <header className="sticky top-0 z-20 border-b border-borda/80 bg-leitor/95 backdrop-blur-sm">
      <nav aria-label="Leitor" className="mx-auto flex h-14 max-w-5xl items-center gap-2 px-2 sm:gap-3 sm:px-4">
        <Link
          to={capitulo ? `/obras/${capitulo.obra_id}` : "/"}
          aria-label={capitulo ? `Voltar para ${capitulo.obra_titulo}` : "Voltar"}
          title="Voltar para a obra"
          className="inline-flex size-10 shrink-0 items-center justify-center rounded-full text-cacau transition-colors hover:bg-rosa-bebe hover:text-rosa-escuro"
        >
          <IconeVoltar tamanho={20} />
        </Link>

        <div className="min-w-0 flex-1 leading-tight">
          {capitulo && (
            <>
              <p className="truncate text-xs text-cacau">{capitulo.obra_titulo}</p>
              <h1 className="truncate text-[0.95rem] font-medium">
                Capítulo {formatarNumero(capitulo.numero)}
                {capitulo.titulo && <span className="font-normal text-cacau"> · {capitulo.titulo}</span>}
              </h1>
            </>
          )}
        </div>

        {capitulo && total > 0 && (
          // Link discreto para a revisão dos textos, já na página que está na tela.
          <Link
            to={`/capitulos/${capitulo.id}/textos?pagina=${pagina}`}
            title="Revisar textos"
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full px-2.5 text-sm text-cacau transition-colors hover:bg-rosa-bebe hover:text-rosa-escuro"
          >
            <IconeBalao tamanho={18} />
            <span className="sr-only md:not-sr-only">Revisar textos</span>
          </Link>
        )}

        {capitulo && total > 0 && (
          <p className="shrink-0 rounded-full border border-borda bg-white/80 px-3 py-1 text-sm text-cacau tabular-nums">
            <span className="sr-only sm:not-sr-only">Página </span>
            {pagina}
            <span className="sm:hidden">/</span>
            <span className="sr-only sm:not-sr-only"> de </span>
            {total}
          </p>
        )}

        {capitulo && (
          <div className="flex shrink-0 items-center">
            <BotaoNavegacao destino={capitulo.capitulo_anterior_id} rotulo="Capítulo anterior">
              <IconeAnterior tamanho={20} />
            </BotaoNavegacao>
            <BotaoNavegacao destino={capitulo.proximo_capitulo_id} rotulo="Próximo capítulo">
              <IconeProximo tamanho={20} />
            </BotaoNavegacao>
          </div>
        )}
      </nav>
    </header>
  );
}

function BotaoNavegacao({
  destino,
  rotulo,
  children,
}: {
  destino: number | null;
  rotulo: string;
  children: ReactNode;
}) {
  const classes =
    "inline-flex size-10 items-center justify-center rounded-full transition-colors";
  if (destino == null) {
    return (
      <span
        role="link"
        aria-disabled="true"
        aria-label={`${rotulo} (não há)`}
        title={`${rotulo}: não há`}
        className={`${classes} text-cacau/35`}
      >
        {children}
      </span>
    );
  }
  return (
    <Link
      to={`/capitulos/${destino}`}
      aria-label={rotulo}
      title={rotulo}
      className={`${classes} text-cacau hover:bg-rosa-bebe hover:text-rosa-escuro`}
    >
      {children}
    </Link>
  );
}

function Paginas({ capitulo }: { capitulo: CapituloDetalhe }) {
  if (capitulo.paginas.length === 0) {
    return (
      <p className="px-5 py-16 text-center text-cacau">Este capítulo não tem páginas.</p>
    );
  }

  return (
    <>
      <div className="mx-auto w-full max-w-[50rem]">
        {capitulo.paginas.map((pagina, i) => (
          <img
            key={pagina.id}
            data-pagina={i + 1}
            src={pagina.imagem_url}
            width={pagina.largura}
            height={pagina.altura}
            alt={`Página ${pagina.ordem} de ${capitulo.paginas.length}`}
            loading={i < 2 ? "eager" : "lazy"}
            decoding="async"
            // Nunca estica a página além do tamanho original (esticar deixa a arte borrada).
            style={{ maxWidth: pagina.largura }}
            className="mx-auto block h-auto w-full"
          />
        ))}
      </div>

      <FimDoCapitulo capitulo={capitulo} />
    </>
  );
}

function FimDoCapitulo({ capitulo }: { capitulo: CapituloDetalhe }) {
  return (
    <section className="mx-auto max-w-[50rem] px-5 pt-12 pb-20 text-center" aria-label="Fim do capítulo">
      <p className="font-titulo text-2xl font-semibold italic">
        Fim do capítulo {formatarNumero(capitulo.numero)}
      </p>
      <p className="mt-1 text-sm text-cacau">
        {capitulo.proximo_capitulo_id != null ? "Quer continuar lendo?" : "Este é o último capítulo por enquanto."}
      </p>
      <div className="mt-5 flex flex-wrap justify-center gap-2.5">
        <Link to={`/obras/${capitulo.obra_id}`} className={classesBotao("secundario")}>
          Voltar para a obra
        </Link>
        {capitulo.proximo_capitulo_id != null && (
          <Link to={`/capitulos/${capitulo.proximo_capitulo_id}`} className={classesBotao("primario")}>
            Próximo capítulo
            <IconeProximo tamanho={18} />
          </Link>
        )}
      </div>
    </section>
  );
}

/** Descobre qual página está na tela, olhando a rolagem (a que cruza ~1/3 da altura da janela). */
function usePaginaAtual(capitulo?: CapituloDetalhe): number {
  const [atual, setAtual] = useState(1);
  const quadro = useRef(0);

  useEffect(() => {
    setAtual(1);
    if (!capitulo || capitulo.paginas.length === 0) return;

    const medir = () => {
      quadro.current = 0;
      const imagens = document.querySelectorAll<HTMLImageElement>("img[data-pagina]");
      const linha = window.innerHeight / 3;
      let pagina = 1;
      for (const img of imagens) {
        if (img.getBoundingClientRect().top <= linha) pagina = Number(img.dataset.pagina);
        else break;
      }
      setAtual(pagina);
    };
    const agendar = () => {
      if (!quadro.current) quadro.current = requestAnimationFrame(medir);
    };

    agendar();
    window.addEventListener("scroll", agendar, { passive: true });
    window.addEventListener("resize", agendar);
    return () => {
      window.removeEventListener("scroll", agendar);
      window.removeEventListener("resize", agendar);
      cancelAnimationFrame(quadro.current);
      quadro.current = 0;
    };
  }, [capitulo]);

  return atual;
}

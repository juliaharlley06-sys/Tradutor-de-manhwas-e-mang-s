import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ErroApi } from "../api/cliente";
import { useCapitulo } from "../api/consultas";
import type { CapituloDetalhe, Pagina } from "../api/tipos";
import { classesBotao } from "../components/Botao";
import { Carregando, EstadoComMascote, EstadoErro } from "../components/Estados";
import { ExportarCapitulos } from "../components/ExportarCapitulos";
import { IconeAnterior, IconeBaixar, IconeOrganizar, IconeProximo, IconeVoltar } from "../components/Icones";
import { OrganizarPaginas } from "../components/OrganizarPaginas";
import { TrocaVersao, VERSOES, type Versao } from "../components/TrocaVersao";
import { useAvisoCurto } from "../utils/useAvisoCurto";
import { useTituloDaAba } from "../utils/useTituloDaAba";
import { formatarNumero } from "../utils/formatar";
import { duvidaDasPaginas, maiuscula } from "../utils/leitura";

/**
 * Leitor: páginas em rolagem vertical contínua, sobre fundo neutro e liso.
 * Nada de enfeites sobre ou entre as páginas — a arte é a estrela.
 */
export function Leitor() {
  const id = Number(useParams().id);
  const capitulo = useCapitulo(id);
  const dados = capitulo.data;
  // "?versao=limpa" mostra as páginas sem o texto original e "?versao=traduzida", com a tradução nos balões
  // (cada página que ainda não tem essa versão aparece na mais pronta que tiver).
  // Sem escolha no endereço, abre na versão mais pronta do capítulo.
  const [busca, setBusca] = useSearchParams();
  const pedida = busca.get("versao");
  const versao: Versao = VERSOES.includes(pedida as Versao)
    ? (pedida as Versao)
    : dados
      ? versaoMaisPronta(dados)
      : "original";
  const trocarVersao = (nova: Versao) => setBusca({ versao: nova }, { replace: true });

  useTituloDaAba(dados ? `${dados.obra_titulo} · Capítulo ${formatarNumero(dados.numero)}` : "Leitor");

  return (
    <div className="min-h-dvh bg-leitor text-espresso">
      <BarraSuperior capitulo={dados} versao={versao} aoTrocarVersao={trocarVersao} />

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
                <p>
                  Talvez ele tenha sido apagado. Se foi sem querer, procure nos{" "}
                  <Link to="/apagados" className="font-medium text-rosa-escuro underline underline-offset-2">
                    apagados
                  </Link>
                  .
                </p>
              </EstadoComMascote>
            ) : (
              <EstadoErro erro={capitulo.error} aoTentarDeNovo={() => capitulo.refetch()} />
            )}
          </div>
        )}

        {dados && <Paginas capitulo={dados} versao={versao} />}
      </main>
    </div>
  );
}

function BarraSuperior({
  capitulo,
  versao,
  aoTrocarVersao,
}: {
  capitulo?: CapituloDetalhe;
  versao: Versao;
  aoTrocarVersao: (versao: Versao) => void;
}) {
  const pagina = usePaginaAtual(capitulo);
  const total = capitulo?.paginas.length ?? 0;
  const limpas = capitulo?.paginas.filter((p) => p.imagem_limpa_url).length ?? 0;
  const traduzidas = capitulo?.paginas.filter((p) => p.imagem_traduzida_url).length ?? 0;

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

        {/* Troca Original / Limpa / Traduzida, só quando o capítulo tem páginas limpas (o que já veio em português é um só) */}
        {limpas > 0 && !capitulo?.em_portugues && (
          <TrocaVersao
            valor={versao}
            aoTrocar={aoTrocarVersao}
            rotulo="Ver as páginas"
            mostrar={traduzidas > 0 ? VERSOES : ["original", "limpa"]}
            dicas={{
              original: "Original: como a página foi importada.",
              limpa:
                limpas < total
                  ? `${limpas} de ${total} páginas limpas. As outras aparecem como no original.`
                  : "Limpa: sem o texto original, com o desenho reconstruído.",
              traduzida:
                traduzidas < total
                  ? `${traduzidas} de ${total} páginas com a tradução. As outras aparecem limpas ou como no original.`
                  : "Traduzida: com a tradução nos balões.",
            }}
          />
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

function Paginas({ capitulo, versao }: { capitulo: CapituloDetalhe; versao: Versao }) {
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
            src={imagemDaVersao(pagina, versao)}
            width={pagina.largura}
            height={pagina.altura}
            alt={`Página ${i + 1} de ${capitulo.paginas.length}`}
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

/** A versão mais pronta que alguma página do capítulo tem: traduzida > limpa > original. */
function versaoMaisPronta(capitulo: CapituloDetalhe): Versao {
  if (capitulo.paginas.some((p) => p.imagem_traduzida_url)) return "traduzida";
  if (capitulo.paginas.some((p) => p.imagem_limpa_url)) return "limpa";
  return "original";
}

/** A imagem da página na versão pedida; se ela ainda não existir, a mais pronta que houver antes dela. */
function imagemDaVersao(pagina: Pagina, versao: Versao): string {
  if (versao === "traduzida" && pagina.imagem_traduzida_url) return pagina.imagem_traduzida_url;
  if (versao !== "original" && pagina.imagem_limpa_url) return pagina.imagem_limpa_url;
  return pagina.imagem_url;
}

function FimDoCapitulo({ capitulo }: { capitulo: CapituloDetalhe }) {
  const [exportando, setExportando] = useState(false);
  const [organizando, setOrganizando] = useState(false);
  const [ordemSalva, avisarOrdemSalva] = useAvisoCurto();
  return (
    <section className="mx-auto max-w-[50rem] px-5 pt-12 pb-20 text-center" aria-label="Fim do capítulo">
      <p className="font-titulo text-2xl font-semibold italic">
        Fim do capítulo {formatarNumero(capitulo.numero)}
      </p>
      <p className="mt-1 text-sm text-cacau">
        {capitulo.proximo_capitulo_id != null ? "Quer continuar lendo?" : "Este é o último capítulo por enquanto."}
      </p>
      {capitulo.paginas_propaganda > 0 && (
        <p className="mt-2 text-xs text-cacau">
          {capitulo.paginas_propaganda === 1
            ? "Tirei 1 página que não é da história (propaganda, créditos do grupo ou página repetida)."
            : `Tirei ${capitulo.paginas_propaganda} páginas que não são da história (propaganda, créditos do grupo e páginas repetidas).`}
        </p>
      )}
      <OrdemDasPaginas ordem={capitulo.ordem} />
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
      {/* Baixar, discreto, só aqui no fim (nada por cima das páginas) */}
      <button
        type="button"
        onClick={() => setExportando(true)}
        className="mt-6 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-cacau transition-colors hover:bg-rosa-bebe hover:text-rosa-escuro"
      >
        <IconeBaixar tamanho={16} />
        Baixar este capítulo
        <span className="text-xs">(CBZ ou PDF)</span>
      </button>
      {capitulo.paginas.length > 1 && (
        <div>
          <button
            type="button"
            onClick={() => setOrganizando(true)}
            className="mt-1 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-cacau transition-colors hover:bg-rosa-bebe hover:text-rosa-escuro"
          >
            <IconeOrganizar tamanho={16} />
            Página fora do lugar? <span className="font-medium">Organizar páginas</span>
          </button>
          <p aria-live="polite" className="h-5 text-xs text-rosa-escuro">
            {ordemSalva && "ordem nova salva ♡"}
          </p>
        </div>
      )}
      <ExportarCapitulos
        aberto={exportando}
        aoFechar={() => setExportando(false)}
        obraId={capitulo.obra_id}
        umCapitulo={capitulo}
      />
      <OrganizarPaginas
        capitulo={organizando ? capitulo : null}
        obraId={capitulo.obra_id}
        aoFechar={() => setOrganizando(false)}
        aoSalvar={() => {
          setOrganizando(false);
          avisarOrdemSalva(true);
        }}
      />
    </section>
  );
}

/** O app confere a ordem das páginas de todo capítulo que chega. */
function OrdemDasPaginas({ ordem }: { ordem: CapituloDetalhe["ordem"] }) {
  let texto: string;
  if (ordem?.estado === "certa") texto = "Conferi a ordem das páginas: está certa.";
  else if (ordem?.estado === "arrumada") {
    texto =
      ordem.quantas === 1
        ? "1 página veio fora do lugar, e eu arrumei."
        : `${ordem.quantas} páginas vieram fora do lugar, e eu arrumei.`;
  } else if (ordem?.estado === "duvida") {
    texto = `${maiuscula(duvidaDasPaginas(ordem))}. Se você trouxer o capítulo de novo, eu troco sozinho.`;
  } else return null;
  return <p className="mt-2 text-xs text-cacau">{texto}</p>;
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

import { useId, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ErroApi } from "../api/cliente";
import { chaves, useApagarCapitulo, useApagarObra, useObra, useRenomearObra } from "../api/consultas";
import { erroDaLeitura, leituraEmAndamento, leituraTerminou, useLeituras, type Leitura } from "../api/leituras";
import {
  erroDaTraducao,
  traducaoEmAndamento,
  traducaoTerminou,
  useTraducoes,
  type Traducao,
} from "../api/traducoes";
import type { CapituloResumo } from "../api/tipos";
import { BarraProgresso } from "../components/BarraProgresso";
import { Botao, BotaoIcone, classesBotao } from "../components/Botao";
import { Capa } from "../components/Capa";
import { DialogoConfirmar } from "../components/DialogoConfirmar";
import { DialogoTitulo } from "../components/DialogoTitulo";
import { Carregando, EstadoComMascote, EstadoErro } from "../components/Estados";
import {
  IconeBalao,
  IconeFechar,
  IconeGlossario,
  IconeLapis,
  IconeLixeira,
  IconeMais,
  IconeRecomecar,
  IconeTraduzir,
  IconeVoltar,
} from "../components/Icones";
import { ConviteIdioma, SeletorIdioma } from "../components/Idioma";
import { ImportarCapitulo } from "../components/ImportarCapitulo";
import { LerTexto, type PedidoLeitura } from "../components/LerTexto";
import { Layout, TituloSecao } from "../components/Layout";
import { TraduzirCapitulo, type PedidoTraducao } from "../components/TraduzirCapitulo";
import { formatarNumero, plural } from "../utils/formatar";
import { useTituloDaAba } from "../utils/useTituloDaAba";

export function Obra() {
  const id = Number(useParams().id);
  const obra = useObra(id);
  const navegar = useNavigate();
  const clienteQuery = useQueryClient();

  const renomear = useRenomearObra(id);
  const apagarObra = useApagarObra();
  const apagarCapitulo = useApagarCapitulo(id);

  const [renomeando, setRenomeando] = useState(false);
  const [confirmarApagarObra, setConfirmarApagarObra] = useState(false);
  const [capituloParaApagar, setCapituloParaApagar] = useState<CapituloResumo | null>(null);
  const [importando, setImportando] = useState(false);
  const [importadoId, setImportadoId] = useState<number | null>(null);
  const [pedidoLeitura, setPedidoLeitura] = useState<PedidoLeitura | null>(null);
  const leituras = useLeituras();
  const [pedidoTraducao, setPedidoTraducao] = useState<PedidoTraducao | null>(null);
  const traducoes = useTraducoes();
  useTituloDaAba(obra.data?.titulo);

  const atualizar = () => {
    clienteQuery.invalidateQueries({ queryKey: chaves.obra(id) });
    clienteQuery.invalidateQueries({ queryKey: chaves.obras });
  };

  if (obra.isPending) {
    return (
      <Layout>
        <Carregando texto="Abrindo a obra…" />
      </Layout>
    );
  }

  if (obra.isError) {
    // 404: não existe; 422: endereço com id inválido (ex.: /obras/abc)
    const naoExiste = obra.error instanceof ErroApi && [404, 422].includes(obra.error.status);
    return (
      <Layout>
        <div className="pt-6">
          {naoExiste ? (
            <EstadoComMascote
              humor="preocupado"
              titulo="Não encontrei esta obra"
              acao={
                <Link to="/" className={classesBotao("primario")}>
                  Voltar para a biblioteca
                </Link>
              }
            >
              <p>Talvez ela tenha sido apagada.</p>
            </EstadoComMascote>
          ) : (
            <EstadoErro erro={obra.error} aoTentarDeNovo={() => obra.refetch()} />
          )}
        </div>
      </Layout>
    );
  }

  const dados = obra.data;
  const capitulos = dados.capitulos;
  const importado = capitulos.find((c) => c.id === importadoId);

  return (
    <Layout>
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 rounded-full py-1 pr-3 text-sm text-cacau transition-colors hover:text-rosa-escuro"
      >
        <IconeVoltar tamanho={16} />
        Biblioteca
      </Link>

      {/* Cabeçalho da obra */}
      <div className="mt-4 flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <div className="flex items-start gap-1">
            <h1 className="font-titulo text-[2.3rem] leading-[1.1] font-semibold break-words text-espresso italic sm:text-[2.8rem]">
              {dados.titulo}
            </h1>
            <BotaoIcone
              aria-label="Renomear obra"
              title="Renomear obra"
              className="mt-1.5"
              onClick={() => {
                renomear.reset();
                setRenomeando(true);
              }}
            >
              <IconeLapis tamanho={18} />
            </BotaoIcone>
          </div>
          <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-2 text-cacau">
            <span>{plural(capitulos.length, "capítulo", "capítulos")}</span>
            {dados.idioma_original && (
              <>
                <span aria-hidden="true" className="text-peonia-forte">
                  ·
                </span>
                <SeletorIdioma obraId={id} idioma={dados.idioma_original} />
              </>
            )}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to={`/obras/${id}/glossario`} className={classesBotao("secundario")}>
            <IconeGlossario tamanho={18} />
            Glossário
          </Link>
          <Botao variante="primario" onClick={() => setImportando(true)}>
            <IconeMais tamanho={18} />
            Importar capítulo
          </Botao>
        </div>
      </div>

      {/* Convite para escolher o idioma (precisa dele para ler os textos) */}
      {!dados.idioma_original && <ConviteIdioma obraId={id} />}

      {/* Aviso de sucesso depois de importar */}
      {importado && (
        <div
          role="status"
          className="mt-6 flex animate-aparecer flex-wrap items-center gap-3 rounded-cartao border border-menta bg-menta/60 px-4 py-3"
        >
          <span aria-hidden="true" className="text-lg">
            ✦
          </span>
          <p className="flex-1 text-espresso">
            <strong className="font-medium">Capítulo {formatarNumero(importado.numero)} importado</strong> com{" "}
            {plural(importado.total_paginas, "página", "páginas")} ♡
          </p>
          <Link to={`/capitulos/${importado.id}`} className={classesBotao("secundario", "sm")}>
            Abrir capítulo
          </Link>
          <BotaoIcone aria-label="Fechar aviso" onClick={() => setImportadoId(null)} className="size-9">
            <IconeFechar tamanho={16} />
          </BotaoIcone>
        </div>
      )}

      {/* Capítulos */}
      <section className="mt-10" aria-labelledby="titulo-capitulos">
        <div id="titulo-capitulos">
          <TituloSecao>Capítulos</TituloSecao>
        </div>

        {capitulos.length === 0 ? (
          <div className="mt-6">
            <EstadoComMascote
              humor="dormindo"
              titulo="Nenhum capítulo por aqui ainda"
              tamanhoMascote={108}
              acao={
                <Botao variante="primario" onClick={() => setImportando(true)}>
                  <IconeMais tamanho={18} />
                  Importar capítulo
                </Botao>
              }
            >
              <p>Traga um arquivo CBZ, ZIP ou PDF, uma pasta de imagens ou um link.</p>
            </EstadoComMascote>
          </div>
        ) : (
          <ol className="mt-5 grid gap-3">
            {capitulos.map((capitulo) => (
              <LinhaCapitulo
                key={capitulo.id}
                capitulo={capitulo}
                destacado={capitulo.id === importadoId}
                leitura={leituras[capitulo.id]}
                traducao={traducoes[capitulo.id]}
                aoLerTexto={(refazer) =>
                  setPedidoLeitura({ capituloId: capitulo.id, numero: capitulo.numero, refazer })
                }
                aoTraduzir={(refazer) =>
                  setPedidoTraducao({ capituloId: capitulo.id, numero: capitulo.numero, refazer })
                }
                aoApagar={() => {
                  apagarCapitulo.reset();
                  setCapituloParaApagar(capitulo);
                }}
              />
            ))}
          </ol>
        )}
      </section>

      {/* Zona de apagar a obra, discreta, no fim da página */}
      <div className="mt-14 flex justify-end border-t border-borda pt-5">
        <Botao
          variante="fantasma"
          tamanho="sm"
          onClick={() => {
            apagarObra.reset();
            setConfirmarApagarObra(true);
          }}
        >
          <IconeLixeira tamanho={16} />
          Apagar obra
        </Botao>
      </div>

      {/* Diálogos */}
      <ImportarCapitulo
        aberto={importando}
        aoFechar={() => setImportando(false)}
        obraId={id}
        numerosExistentes={capitulos.map((c) => c.numero)}
        aoAtualizar={atualizar}
        aoImportar={(capituloId) => {
          setImportando(false);
          setImportadoId(capituloId);
          atualizar();
        }}
      />

      <LerTexto
        pedido={pedidoLeitura}
        obraId={id}
        idiomaObra={dados.idioma_original}
        aoFechar={() => setPedidoLeitura(null)}
      />

      <TraduzirCapitulo pedido={pedidoTraducao} obraId={id} aoFechar={() => setPedidoTraducao(null)} />

      <DialogoTitulo
        aberto={renomeando}
        aoFechar={() => setRenomeando(false)}
        titulo="Renomear obra"
        textoBotao="Salvar nome"
        valorInicial={dados.titulo}
        ocupado={renomear.isPending}
        erro={renomear.error}
        aoSalvar={(titulo) => renomear.mutate(titulo, { onSuccess: () => setRenomeando(false) })}
      />

      <DialogoConfirmar
        aberto={confirmarApagarObra}
        aoFechar={() => setConfirmarApagarObra(false)}
        titulo="Apagar esta obra?"
        textoConfirmar="Apagar obra"
        ocupado={apagarObra.isPending}
        erro={apagarObra.error}
        aoConfirmar={() =>
          apagarObra.mutate(id, {
            onSuccess: () => {
              setConfirmarApagarObra(false);
              navegar("/");
            },
          })
        }
      >
        <p>
          <strong className="font-medium text-espresso">{dados.titulo}</strong> e{" "}
          {capitulos.length === 0 ? "tudo dela" : `os ${plural(capitulos.length, "capítulo", "capítulos")} dela`} vão
          sair da biblioteca. Não dá para desfazer.
        </p>
      </DialogoConfirmar>

      <DialogoConfirmar
        aberto={capituloParaApagar !== null}
        aoFechar={() => setCapituloParaApagar(null)}
        titulo="Apagar este capítulo?"
        textoConfirmar="Apagar capítulo"
        ocupado={apagarCapitulo.isPending}
        erro={apagarCapitulo.error}
        aoConfirmar={() => {
          if (!capituloParaApagar) return;
          const apagadoId = capituloParaApagar.id;
          apagarCapitulo.mutate(apagadoId, {
            onSuccess: () => {
              setCapituloParaApagar(null);
              if (importadoId === apagadoId) setImportadoId(null);
            },
          });
        }}
      >
        {capituloParaApagar && (
          <p>
            O <strong className="font-medium text-espresso">capítulo {formatarNumero(capituloParaApagar.numero)}</strong>{" "}
            e as {plural(capituloParaApagar.total_paginas, "página", "páginas")} dele vão sair da biblioteca. Não dá
            para desfazer.
          </p>
        )}
      </DialogoConfirmar>
    </Layout>
  );
}

function LinhaCapitulo({
  capitulo,
  destacado,
  leitura,
  traducao,
  aoLerTexto,
  aoTraduzir,
  aoApagar,
}: {
  capitulo: CapituloResumo;
  destacado: boolean;
  leitura: Leitura | undefined;
  traducao: Traducao | undefined;
  aoLerTexto: (refazer: boolean) => void;
  aoTraduzir: (refazer: boolean) => void;
  aoApagar: () => void;
}) {
  const numero = formatarNumero(capitulo.numero);
  const idStatus = useId();
  const lendo = leituraEmAndamento(leitura);
  const erroLeitura = leitura && leituraTerminou(leitura) ? erroDaLeitura(leitura) : null;
  const temPaginas = capitulo.total_paginas > 0;
  const completo = temPaginas && capitulo.paginas_lidas >= capitulo.total_paginas;
  const parcial = capitulo.paginas_lidas > 0 && !completo;
  const linkRevisar = `/capitulos/${capitulo.id}/textos`;
  const traduzindo = traducaoEmAndamento(traducao);
  const erroTraducao = traducao && traducaoTerminou(traducao) ? erroDaTraducao(traducao) : null;
  // Traduzir só faz sentido depois que algum texto foi lido.
  const podeTraduzir = capitulo.total_blocos > 0 && !lendo;

  return (
    <li
      className={
        "group flex flex-col gap-1 rounded-cartao border bg-white p-2.5 shadow-suave transition-colors hover:border-peonia " +
        "sm:flex-row sm:items-center sm:gap-2 " +
        (destacado ? "border-peonia ring-3 ring-rosa-bebe" : "border-borda")
      }
    >
      <Link
        to={`/capitulos/${capitulo.id}`}
        className="flex min-w-0 flex-1 items-center gap-4 rounded-miniatura"
        aria-label={`Ler capítulo ${numero}${capitulo.titulo ? `: ${capitulo.titulo}` : ""}`}
        aria-describedby={temPaginas ? idStatus : undefined}
      >
        <div className="h-[4.5rem] w-[3.25rem] shrink-0 overflow-hidden rounded-miniatura border border-borda bg-rosa-bebe">
          <Capa url={capitulo.capa_url} alt="" className="size-full" tamanhoIcone={16} />
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium text-espresso">
            Capítulo {numero}
            {capitulo.titulo && <span className="font-normal text-cacau"> · {capitulo.titulo}</span>}
          </p>
          <p className="mt-0.5 text-sm text-cacau">{plural(capitulo.total_paginas, "página", "páginas")}</p>
          {temPaginas && (
            <div id={idStatus} className="mt-1.5 flex flex-wrap items-center gap-1.5">
              <StatusTexto capitulo={capitulo} leitura={lendo ? leitura : undefined} erro={erroLeitura} />
              {podeTraduzir && (
                <StatusTraducao
                  capitulo={capitulo}
                  traducao={traduzindo ? traducao : undefined}
                  erro={erroTraducao}
                />
              )}
            </div>
          )}
        </div>
        <span
          aria-hidden="true"
          className="hidden rounded-full bg-rosa-bebe px-3.5 py-1.5 text-sm font-medium text-espresso transition-colors group-hover:bg-peonia md:inline"
        >
          Abrir
        </span>
      </Link>

      {/* Ações do texto (OCR), da tradução + apagar */}
      <div className="flex flex-wrap items-center justify-end gap-1.5 sm:flex-nowrap sm:justify-start">
        {temPaginas &&
          (lendo ? (
            <Botao variante="fantasma" tamanho="sm" onClick={() => aoLerTexto(false)}>
              Ver andamento
            </Botao>
          ) : completo ? (
            <>
              <Link to={linkRevisar} className={classesBotao("secundario", "sm")}>
                <IconeBalao tamanho={17} />
                Revisar textos
              </Link>
              {podeTraduzir && (
                <BotaoTraduzir capitulo={capitulo} traduzindo={traduzindo} aoTraduzir={aoTraduzir} />
              )}
              <BotaoIcone
                aria-label={`Ler o texto do capítulo ${numero} de novo`}
                title="Ler de novo"
                onClick={() => aoLerTexto(true)}
                className="size-9"
              >
                <IconeRecomecar tamanho={17} />
              </BotaoIcone>
            </>
          ) : (
            <>
              {parcial && (
                <Link to={linkRevisar} className={classesBotao("fantasma", "sm")}>
                  Revisar textos
                </Link>
              )}
              <Botao variante="secundario" tamanho="sm" onClick={() => aoLerTexto(false)}>
                <IconeBalao tamanho={17} />
                {erroLeitura ? "Tentar de novo" : parcial ? "Ler o resto" : "Ler texto"}
              </Botao>
              {podeTraduzir && (
                <BotaoTraduzir capitulo={capitulo} traduzindo={traduzindo} aoTraduzir={aoTraduzir} />
              )}
            </>
          ))}
        <BotaoIcone aria-label={`Apagar capítulo ${numero}`} title="Apagar capítulo" onClick={aoApagar}>
          <IconeLixeira tamanho={18} />
        </BotaoIcone>
      </div>
    </li>
  );
}

/**
 * Botão da tradução (Claude ou tradutor do computador): "Traduzir", "Traduzir o resto" ou, quando já está tudo
 * traduzido, "Traduzir de novo" (as correções feitas à mão ficam).
 */
function BotaoTraduzir({
  capitulo,
  traduzindo,
  aoTraduzir,
}: {
  capitulo: CapituloResumo;
  traduzindo: boolean;
  aoTraduzir: (refazer: boolean) => void;
}) {
  const numero = formatarNumero(capitulo.numero);
  const { blocos_traduzidos: traduzidos, total_blocos: total } = capitulo;

  if (traduzindo) {
    return (
      <Botao
        variante="fantasma"
        tamanho="sm"
        onClick={() => aoTraduzir(false)}
        aria-label={`Ver o andamento da tradução do capítulo ${numero}`}
      >
        <IconeTraduzir tamanho={17} />
        Traduzindo…
      </Botao>
    );
  }
  if (traduzidos > 0 && traduzidos >= total) {
    return (
      <Botao
        variante="fantasma"
        tamanho="sm"
        onClick={() => aoTraduzir(true)}
        aria-label={`Traduzir o capítulo ${numero} de novo`}
        title="Traduz de novo o que foi traduzido automaticamente. As traduções corrigidas à mão ficam."
      >
        <IconeTraduzir tamanho={17} />
        Traduzir de novo
      </Botao>
    );
  }
  return (
    <Botao
      variante="secundario"
      tamanho="sm"
      onClick={() => aoTraduzir(false)}
      aria-label={`${traduzidos > 0 ? "Traduzir o resto do" : "Traduzir o"} capítulo ${numero}`}
    >
      <IconeTraduzir tamanho={17} />
      {traduzidos > 0 ? "Traduzir o resto" : "Traduzir"}
    </Botao>
  );
}

/** Etiqueta com o estado da tradução: não traduzido, em parte, traduzido ou traduzindo agora. */
function StatusTraducao({
  capitulo,
  traducao,
  erro,
}: {
  capitulo: CapituloResumo;
  traducao?: Traducao;
  erro: string | null;
}) {
  const etiqueta = "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium";

  if (traducao) {
    const tarefa = traducao.tarefa;
    const fracao = tarefa?.total ? tarefa.feito / tarefa.total : null;
    const texto = tarefa?.total ? `Traduzindo… ${tarefa.feito} de ${tarefa.total}` : "Traduzindo…";
    return (
      <span className="flex items-center gap-2">
        <span className={`${etiqueta} bg-lavanda text-espresso`}>{texto}</span>
        <span className="w-20 sm:w-28">
          <BarraProgresso fracao={fracao} rotulo={texto} />
        </span>
      </span>
    );
  }
  if (erro) {
    return (
      <span className={`${etiqueta} bg-pessego text-espresso`} title={erro}>
        <span aria-hidden="true" className="font-bold text-rosa-escuro">
          !
        </span>
        A tradução parou
      </span>
    );
  }

  const { blocos_traduzidos: traduzidos, total_blocos: total } = capitulo;
  if (traduzidos === 0) {
    return <span className={`${etiqueta} border border-borda bg-creme text-cacau`}>Ainda não traduzido</span>;
  }
  if (traduzidos < total) {
    return (
      <span className={`${etiqueta} bg-baunilha text-espresso`}>
        {traduzidos} de {total} textos traduzidos
      </span>
    );
  }
  return (
    <span className={`${etiqueta} bg-lavanda text-espresso`}>
      <span aria-hidden="true">✦</span>
      Traduzido
    </span>
  );
}

/** Etiqueta com o estado do texto do capítulo: não lido, lido em parte, lido ou lendo agora. */
function StatusTexto({
  capitulo,
  leitura,
  erro,
}: {
  capitulo: CapituloResumo;
  leitura?: Leitura;
  erro: string | null;
}) {
  const etiqueta = "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium";

  if (leitura) {
    const tarefa = leitura.tarefa;
    const fracao = tarefa?.total ? tarefa.feito / tarefa.total : null;
    const texto = tarefa?.total ? `Lendo o texto… ${tarefa.feito} de ${tarefa.total}` : "Lendo o texto…";
    return (
      <span className="flex items-center gap-2">
        <span className={`${etiqueta} bg-rosa-bebe text-espresso`}>{texto}</span>
        <span className="w-20 sm:w-28">
          <BarraProgresso fracao={fracao} rotulo={texto} />
        </span>
      </span>
    );
  }
  if (erro) {
    return (
      <span className={`${etiqueta} bg-pessego text-espresso`} title={erro}>
        <span aria-hidden="true" className="font-bold text-rosa-escuro">
          !
        </span>
        A leitura parou. {erro}
      </span>
    );
  }

  const { paginas_lidas: lidas, total_paginas: total } = capitulo;
  if (lidas === 0) {
    return <span className={`${etiqueta} border border-borda bg-creme text-cacau`}>Texto ainda não lido</span>;
  }
  if (lidas < total) {
    return (
      <span className={`${etiqueta} bg-baunilha text-espresso`}>
        Lido em {lidas} de {total} páginas
      </span>
    );
  }
  return (
    <span className={`${etiqueta} bg-menta text-espresso`}>
      <span aria-hidden="true">✓</span>
      Texto lido · {plural(capitulo.total_blocos, "texto", "textos")}
    </span>
  );
}

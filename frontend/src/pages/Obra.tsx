import { useId, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { ErroApi, mensagemDeErro } from "../api/cliente";
import {
  chaves,
  useAdicionarNaFila,
  useApagarCapitulo,
  useApagarObra,
  useFila,
  useGlossario,
  useObra,
  useRenomearObra,
  useTarefa,
} from "../api/consultas";
import { erroDaInsercao, insercaoEmAndamento, insercaoTerminou, useInsercoes, type Insercao } from "../api/insercoes";
import { erroDaLeitura, leituraEmAndamento, leituraTerminou, useLeituras, type Leitura } from "../api/leituras";
import { erroDaLimpeza, limpezaEmAndamento, limpezaTerminou, useLimpezas, type Limpeza } from "../api/limpezas";
import {
  erroDoProcessamento,
  PASSOS_PROCESSAR,
  processamentoEmAndamento,
  processamentoTerminou,
  useProcessamentos,
  type Processamento,
} from "../api/processamentos";
import {
  erroDaTraducao,
  traducaoEmAndamento,
  traducaoTerminou,
  useTraducoes,
  type Traducao,
} from "../api/traducoes";
import type { CapituloResumo, Tarefa } from "../api/tipos";
import { BarraProgresso } from "../components/BarraProgresso";
import { Botao, BotaoIcone, classesBotao } from "../components/Botao";
import { Capa } from "../components/Capa";
import { ColocarTraducao, type PedidoColocar } from "../components/ColocarTraducao";
import { AvisoErro } from "../components/Dialogo";
import { DialogoConfirmar } from "../components/DialogoConfirmar";
import { DialogoTitulo } from "../components/DialogoTitulo";
import { ExportarCapitulos } from "../components/ExportarCapitulos";
import { Carregando, EstadoComMascote, EstadoErro } from "../components/Estados";
import {
  IconeBalao,
  IconeBaixar,
  IconeBorracha,
  IconeEscrever,
  IconeFechar,
  IconeFila,
  IconeGlossario,
  IconeLapis,
  IconeLixeira,
  IconeMais,
  IconeMaisAcoes,
  IconeProcessar,
  IconeRecomecar,
  IconeTraduzir,
  IconeVoltar,
} from "../components/Icones";
import { ConviteIdioma, SeletorIdioma } from "../components/Idioma";
import { ImportarCapitulo } from "../components/ImportarCapitulo";
import { LerTexto, type PedidoLeitura } from "../components/LerTexto";
import { Layout, TituloSecao } from "../components/Layout";
import { LimparCapitulo, type PedidoLimpeza } from "../components/LimparCapitulo";
import { Menu, type ItemMenu } from "../components/Menu";
import {
  capituloPronto,
  estadoDoCapitulo,
  EXPLICACAO_PROCESSAR,
  ProcessarCapitulo,
  type EstadoCapitulo,
  type PedidoProcessamento,
} from "../components/ProcessarCapitulo";
import { TraduzirCapitulo, type PedidoTraducao } from "../components/TraduzirCapitulo";
import { formatarNumero, plural } from "../utils/formatar";
import { useTituloDaAba } from "../utils/useTituloDaAba";

export function Obra() {
  const id = Number(useParams().id);
  const obra = useObra(id);
  // Só para mostrar quantos termos o glossário tem, ao lado do botão.
  const glossario = useGlossario(id);
  const totalTermos = glossario.data?.length;
  const navegar = useNavigate();
  const clienteQuery = useQueryClient();

  const renomear = useRenomearObra(id);
  const apagarObra = useApagarObra();
  const apagarCapitulo = useApagarCapitulo(id);

  const [renomeando, setRenomeando] = useState(false);
  const [confirmarApagarObra, setConfirmarApagarObra] = useState(false);
  const [capituloParaApagar, setCapituloParaApagar] = useState<CapituloResumo | null>(null);
  const [importando, setImportando] = useState(false);
  // Exportar: a obra (escolhe os capítulos) ou um capítulo só (pelo menu "⋯").
  const [exportando, setExportando] = useState<{ capitulo: CapituloResumo | null } | null>(null);
  const [importadoId, setImportadoId] = useState<number | null>(null);
  const [pedidoLeitura, setPedidoLeitura] = useState<PedidoLeitura | null>(null);
  const leituras = useLeituras();
  const [pedidoTraducao, setPedidoTraducao] = useState<PedidoTraducao | null>(null);
  const traducoes = useTraducoes();
  const [pedidoLimpeza, setPedidoLimpeza] = useState<PedidoLimpeza | null>(null);
  const limpezas = useLimpezas();
  const [pedidoColocar, setPedidoColocar] = useState<PedidoColocar | null>(null);
  const insercoes = useInsercoes();
  const [pedidoProcessar, setPedidoProcessar] = useState<PedidoProcessamento | null>(null);
  const processamentos = useProcessamentos();
  // Capítulos desta obra na fila de processamento (e o andamento do que está sendo feito agora).
  const fila = useFila();
  const itensFila = (fila.data?.itens ?? []).filter((item) => item.obra_id === id);
  const processandoNaFila = itensFila.find((item) => item.estado === "processando");
  const tarefaFila = useTarefa(processandoNaFila?.tarefa_id ?? null);
  const processarFaltam = useAdicionarNaFila();
  const [enfileirados, setEnfileirados] = useState<number | null>(null);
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
  // "Processar todos os que faltam": com páginas, ainda não prontos, fora da fila e sem nada rodando agora.
  const idsNaFila = new Set(itensFila.map((item) => item.capitulo_id));
  const faltam = capitulos.filter(
    (c) =>
      c.total_paginas > 0 &&
      !capituloPronto(estadoDoCapitulo(c)) &&
      !idsNaFila.has(c.id) &&
      !processamentoEmAndamento(processamentos[c.id]) &&
      !leituraEmAndamento(leituras[c.id]) &&
      !traducaoEmAndamento(traducoes[c.id]) &&
      !limpezaEmAndamento(limpezas[c.id]) &&
      !insercaoEmAndamento(insercoes[c.id]),
  );
  const processarTodos = () => {
    setEnfileirados(null);
    processarFaltam.mutate(
      faltam.map((c) => c.id),
      {
        onSuccess: ({ adicionados }) => {
          setEnfileirados(adicionados);
          atualizar();
        },
      },
    );
  };
  const naFilaDoCapitulo = (capituloId: number): NaFila | undefined => {
    const item = itensFila.find((i) => i.capitulo_id === capituloId);
    if (!item) return undefined;
    return item.estado === "processando"
      ? { estado: "processando", tarefa: tarefaFila.data ?? null }
      : { estado: "esperando", tarefa: null };
  };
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
        <div className="flex flex-wrap gap-2 lg:shrink-0 lg:flex-nowrap">
          <Link
            to={`/obras/${id}/glossario`}
            className={classesBotao("secundario")}
            aria-label={
              totalTermos === undefined ? undefined : `Glossário (${plural(totalTermos, "termo", "termos")})`
            }
          >
            <IconeGlossario tamanho={18} />
            Glossário
            {totalTermos !== undefined && totalTermos > 0 && (
              <span
                aria-hidden="true"
                className="-mr-1.5 inline-flex h-6 min-w-6 items-center justify-center rounded-full bg-rosa-bebe px-2 text-[0.8rem] font-semibold text-rosa-escuro-forte tabular-nums"
              >
                {totalTermos}
              </span>
            )}
          </Link>
          {capitulos.length > 0 && (
            <Botao
              variante="secundario"
              onClick={() => setExportando({ capitulo: null })}
              disabled={!capitulos.some((c) => c.total_paginas > 0)}
              title={
                capitulos.some((c) => c.total_paginas > 0)
                  ? "Baixar capítulos em CBZ ou PDF"
                  : "Os capítulos ainda não têm páginas."
              }
            >
              <IconeBaixar tamanho={18} />
              Exportar
            </Botao>
          )}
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
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div id="titulo-capitulos">
            <TituloSecao>Capítulos</TituloSecao>
          </div>
          {faltam.length > 0 && (
            <Botao
              variante="secundario"
              tamanho="sm"
              onClick={processarTodos}
              disabled={processarFaltam.isPending}
              title="Eles entram na fila e são processados um de cada vez, com o tradutor escolhido nas Configurações."
            >
              <IconeFila tamanho={17} />
              {processarFaltam.isPending
                ? "Pondo na fila…"
                : faltam.length === 1
                  ? "Processar o que falta"
                  : `Processar os ${faltam.length} que faltam`}
            </Botao>
          )}
        </div>

        {processarFaltam.isError && <AvisoErro>{mensagemDeErro(processarFaltam.error)}</AvisoErro>}

        {enfileirados !== null && (
          <div
            role="status"
            className="mt-4 flex animate-aparecer flex-wrap items-center gap-3 rounded-cartao border border-lavanda bg-lavanda/60 px-4 py-3"
          >
            <span aria-hidden="true" className="text-lg">
              ✦
            </span>
            <p className="flex-1 text-espresso">
              {enfileirados === 0
                ? "Esses capítulos já estavam na fila ♡"
                : `${enfileirados === 1 ? "1 capítulo entrou" : `${enfileirados} capítulos entraram`} na fila. Eu processo um de cada vez ♡`}
            </p>
            <Link to="/fila" className={classesBotao("secundario", "sm")}>
              Ver a fila
            </Link>
            <BotaoIcone aria-label="Fechar aviso" onClick={() => setEnfileirados(null)} className="size-9">
              <IconeFechar tamanho={16} />
            </BotaoIcone>
          </div>
        )}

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
                limpeza={limpezas[capitulo.id]}
                insercao={insercoes[capitulo.id]}
                processamento={processamentos[capitulo.id]}
                naFila={naFilaDoCapitulo(capitulo.id)}
                aoProcessar={() =>
                  setPedidoProcessar({
                    capituloId: capitulo.id,
                    numero: capitulo.numero,
                    feito: estadoDoCapitulo(capitulo),
                  })
                }
                aoLerTexto={(refazer) =>
                  setPedidoLeitura({ capituloId: capitulo.id, numero: capitulo.numero, refazer })
                }
                aoTraduzir={(refazer) =>
                  setPedidoTraducao({ capituloId: capitulo.id, numero: capitulo.numero, refazer })
                }
                aoLimpar={(refazer) =>
                  setPedidoLimpeza({ capituloId: capitulo.id, numero: capitulo.numero, refazer })
                }
                aoColocar={(refazer) =>
                  setPedidoColocar({ capituloId: capitulo.id, numero: capitulo.numero, refazer })
                }
                aoExportar={() => setExportando({ capitulo })}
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
        idiomaObra={dados.idioma_original}
        numerosExistentes={capitulos.map((c) => c.numero)}
        aoAtualizar={atualizar}
        aoImportar={(capituloId, processar) => {
          setImportando(false);
          setImportadoId(capituloId);
          atualizar();
          // "Já processar depois de importar": abre o andamento, que começa sozinho.
          if (processar) {
            setPedidoProcessar({ capituloId, numero: processar.numero, iniciarJa: true, idioma: processar.idioma });
          }
        }}
      />

      <ExportarCapitulos
        aberto={exportando !== null}
        aoFechar={() => setExportando(null)}
        obraId={id}
        capitulos={capitulos}
        umCapitulo={exportando?.capitulo}
      />

      <ProcessarCapitulo
        pedido={
          pedidoProcessar && {
            ...pedidoProcessar,
            // Depois de importar por link, o número só aparece quando a lista atualiza.
            numero: pedidoProcessar.numero ?? capitulos.find((c) => c.id === pedidoProcessar.capituloId)?.numero ?? null,
          }
        }
        obraId={id}
        idiomaObra={dados.idioma_original}
        aoFechar={() => setPedidoProcessar(null)}
      />

      <LerTexto
        pedido={pedidoLeitura}
        obraId={id}
        idiomaObra={dados.idioma_original}
        aoFechar={() => setPedidoLeitura(null)}
      />

      <TraduzirCapitulo pedido={pedidoTraducao} obraId={id} aoFechar={() => setPedidoTraducao(null)} />

      <LimparCapitulo pedido={pedidoLimpeza} obraId={id} aoFechar={() => setPedidoLimpeza(null)} />

      <ColocarTraducao pedido={pedidoColocar} obraId={id} aoFechar={() => setPedidoColocar(null)} />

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

/** O capítulo está na fila de processamento: sendo processado agora ou esperando a vez. */
type NaFila = { estado: "processando" | "esperando"; tarefa: Tarefa | null };

/** Qual tarefa está rodando agora neste capítulo (para "Ver andamento" e a linha de progresso). */
type Rodando = {
  /** "fila" = o "Processar capítulo" feito pela fila (o andamento fica na página da Fila). */
  tipo: "processar" | "fila" | "ler" | "traduzir" | "limpar" | "colocar";
  etapa: number;
  tarefa: Tarefa | null;
} | null;

/** Etapa da trilha de uma inserção: a limpeza que vem antes (página avulsa) conta como "Limpeza". */
const etapaDaInsercao = (insercao: Insercao) => (insercao.fase === "limpar" ? 2 : 3);

function LinhaCapitulo({
  capitulo,
  destacado,
  leitura,
  traducao,
  limpeza,
  insercao,
  processamento,
  naFila,
  aoProcessar,
  aoLerTexto,
  aoTraduzir,
  aoLimpar,
  aoColocar,
  aoExportar,
  aoApagar,
}: {
  capitulo: CapituloResumo;
  destacado: boolean;
  leitura: Leitura | undefined;
  traducao: Traducao | undefined;
  limpeza: Limpeza | undefined;
  insercao: Insercao | undefined;
  processamento: Processamento | undefined;
  naFila: NaFila | undefined;
  aoProcessar: () => void;
  aoLerTexto: (refazer: boolean) => void;
  aoTraduzir: (refazer: boolean) => void;
  aoLimpar: (refazer: boolean) => void;
  aoColocar: (refazer: boolean) => void;
  aoExportar: () => void;
  aoApagar: () => void;
}) {
  const numero = formatarNumero(capitulo.numero);
  const idStatus = useId();
  const temPaginas = capitulo.total_paginas > 0;
  const feito = estadoDoCapitulo(capitulo);
  const pronto = capituloPronto(feito);
  const linkRevisar = `/capitulos/${capitulo.id}/textos`;

  // O que está rodando agora (só uma tarefa por capítulo de cada vez).
  const rodando: Rodando = processamentoEmAndamento(processamento)
    ? { tipo: "processar", etapa: (processamento.tarefa?.passo ?? 1) - 1, tarefa: processamento.tarefa }
    : naFila?.estado === "processando"
      ? { tipo: "fila", etapa: (naFila.tarefa?.passo ?? 1) - 1, tarefa: naFila.tarefa }
      : leituraEmAndamento(leitura)
      ? { tipo: "ler", etapa: 0, tarefa: leitura.tarefa }
      : traducaoEmAndamento(traducao)
        ? { tipo: "traduzir", etapa: 1, tarefa: traducao.tarefa }
        : limpezaEmAndamento(limpeza)
          ? { tipo: "limpar", etapa: 2, tarefa: limpeza.tarefa }
          : insercaoEmAndamento(insercao)
            ? { tipo: "colocar", etapa: etapaDaInsercao(insercao), tarefa: insercao.tarefa }
            : null;

  // Onde parou, se a última tarefa deu erro.
  const erroProcessamento =
    processamento && processamentoTerminou(processamento) ? erroDoProcessamento(processamento) : null;
  const parou: { etapa: number; mensagem: string } | null = rodando
    ? null
    : erroProcessamento
      ? { etapa: (processamento?.tarefa?.passo ?? 1) - 1, mensagem: erroProcessamento }
      : leitura && leituraTerminou(leitura) && erroDaLeitura(leitura)
        ? { etapa: 0, mensagem: erroDaLeitura(leitura) ?? "" }
        : traducao && traducaoTerminou(traducao) && erroDaTraducao(traducao)
          ? { etapa: 1, mensagem: erroDaTraducao(traducao) ?? "" }
          : limpeza && limpezaTerminou(limpeza) && erroDaLimpeza(limpeza)
            ? { etapa: 2, mensagem: erroDaLimpeza(limpeza) ?? "" }
            : insercao && insercaoTerminou(insercao) && erroDaInsercao(insercao)
              ? { etapa: etapaDaInsercao(insercao), mensagem: erroDaInsercao(insercao) ?? "" }
              : null;

  function verAndamento() {
    if (!rodando) return;
    if (rodando.tipo === "processar") aoProcessar();
    else if (rodando.tipo === "ler") aoLerTexto(false);
    else if (rodando.tipo === "traduzir") aoTraduzir(false);
    else if (rodando.tipo === "limpar") aoLimpar(false);
    // A atualização de uma página só (feita na revisão) não tem janela própria: abre a do capítulo.
    else aoColocar(false);
  }

  // Etapas avulsas, no menu "⋯".
  const parcialTexto = capitulo.paginas_lidas > 0 && !feito.texto;
  const { blocos_traduzidos: traduzidos, total_blocos: totalBlocos } = capitulo;
  const tudoTraduzido = traduzidos > 0 && traduzidos >= totalBlocos;
  const { paginas_limpas: limpas } = capitulo;
  const tudoLimpo = limpas > 0 && feito.limpeza;
  const { paginas_prontas: prontas } = capitulo;
  const tudoColocado = prontas > 0 && feito.baloes;
  const ocupado = rodando != null;
  const dicaOcupado = ocupado ? "Espere terminar o que está rodando." : undefined;
  const itensMenu: ItemMenu[] = [
    ...(temPaginas
      ? ([
          { tipo: "titulo", rotulo: "Fazer uma etapa só" },
          {
            rotulo: feito.texto ? "Ler o texto de novo" : parcialTexto ? "Ler o resto do texto" : "Ler o texto",
            icone: <IconeBalao tamanho={17} />,
            aoEscolher: () => aoLerTexto(feito.texto),
            desabilitado: ocupado,
            dica: dicaOcupado ?? (feito.texto ? "Apaga as correções feitas à mão." : undefined),
          },
          {
            rotulo: tudoTraduzido ? "Traduzir de novo" : traduzidos > 0 ? "Traduzir o resto" : "Traduzir",
            icone: <IconeTraduzir tamanho={17} />,
            aoEscolher: () => aoTraduzir(tudoTraduzido),
            desabilitado: ocupado || totalBlocos === 0,
            dica:
              dicaOcupado ??
              (totalBlocos === 0
                ? "Depois de ler o texto."
                : tudoTraduzido
                  ? "As traduções corrigidas à mão ficam."
                  : undefined),
          },
          {
            rotulo: tudoLimpo ? "Limpar de novo" : limpas > 0 ? "Limpar o resto" : "Limpar as páginas",
            icone: <IconeBorracha tamanho={17} />,
            aoEscolher: () => aoLimpar(tudoLimpo),
            desabilitado: ocupado || capitulo.paginas_lidas === 0,
            dica: dicaOcupado ?? (capitulo.paginas_lidas === 0 ? "Depois de ler o texto." : "Apaga o texto original."),
          },
          {
            rotulo: tudoColocado
              ? "Colocar a tradução de novo"
              : prontas > 0
                ? "Colocar a tradução no resto"
                : "Colocar a tradução",
            icone: <IconeEscrever tamanho={17} />,
            aoEscolher: () => aoColocar(tudoColocado),
            desabilitado: ocupado || totalBlocos === 0 || traduzidos === 0 || limpas === 0,
            dica:
              dicaOcupado ??
              (totalBlocos === 0
                ? "Depois de ler o texto."
                : traduzidos === 0
                  ? "Depois de traduzir."
                  : limpas === 0
                    ? "Depois de limpar as páginas."
                    : tudoColocado
                      ? "Escreve de novo em todas as páginas."
                      : "Escreve a tradução nos balões."),
          },
          { tipo: "separador" },
          {
            rotulo: "Baixar este capítulo",
            icone: <IconeBaixar tamanho={17} />,
            aoEscolher: aoExportar,
            dica: "Em CBZ ou PDF.",
          },
          { tipo: "separador" },
        ] satisfies ItemMenu[])
      : []),
    {
      rotulo: "Apagar capítulo",
      icone: <IconeLixeira tamanho={17} />,
      aoEscolher: aoApagar,
      perigo: true,
    },
  ];

  return (
    <li
      className={
        "group flex flex-col gap-2 rounded-cartao border bg-white p-2.5 shadow-suave transition-colors hover:border-peonia " +
        "sm:flex-row sm:items-center sm:gap-2 " +
        (destacado ? "border-peonia ring-3 ring-rosa-bebe" : "border-borda")
      }
    >
      {/* O leitor abre sozinho na versão mais pronta (traduzida, limpa ou original). */}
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
            <span className="ml-2 text-sm font-normal text-cacau">
              {plural(capitulo.total_paginas, "página", "páginas")}
            </span>
          </p>
          {temPaginas && (
            <div id={idStatus} className="mt-1.5">
              <Trilha capitulo={capitulo} feito={feito} rodando={rodando} parou={parou} />
              {rodando ? (
                <LinhaAndamento rodando={rodando} />
              ) : (
                parou && (
                  <p className="mt-1 line-clamp-2 text-xs leading-snug text-rosa-escuro">
                    <strong className="font-semibold">Parou.</strong> {parou.mensagem}
                  </p>
                )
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

      {/* Ação principal (Processar / Continuar / Ver andamento), Revisar e o menu das etapas avulsas */}
      <div className="flex items-center justify-end gap-1.5 sm:flex-nowrap">
        {/* Traduções com aviso "Conferir": leva direto ao primeiro texto na revisão */}
        {capitulo.textos_para_conferir > 0 && !rodando && (
          <Link
            to={`${linkRevisar}?conferir`}
            title="Fiquei em dúvida em algumas traduções. Clique para ver na revisão."
            aria-label={`Capítulo ${numero}: ${plural(capitulo.textos_para_conferir, "texto", "textos")} para conferir`}
            className="inline-flex h-7 shrink-0 items-center gap-1.5 rounded-full border border-peonia-forte/60 bg-rosa-bebe py-0.5 pr-2.5 pl-1 text-xs font-medium text-espresso transition-colors hover:bg-peonia"
          >
            <span
              aria-hidden="true"
              className="flex h-5 min-w-5 items-center justify-center rounded-full bg-rosa-escuro px-1 text-[0.7rem] font-bold text-white tabular-nums"
            >
              {capitulo.textos_para_conferir}
            </span>
            para conferir
          </Link>
        )}
        {capitulo.paginas_lidas > 0 && !rodando && (
          <Link
            to={linkRevisar}
            className={classesBotao(pronto ? "secundario" : "fantasma", "sm")}
            aria-label={`Revisar o capítulo ${numero}`}
          >
            <IconeBalao tamanho={17} />
            Revisar
          </Link>
        )}
        {temPaginas &&
          (rodando?.tipo === "fila" ? (
            <Link
              to="/fila"
              className={classesBotao("secundario", "sm")}
              aria-label={`Capítulo ${numero}: sendo processado na fila. Ver a fila`}
            >
              <IconeFila tamanho={17} className="motion-safe:animate-brilho" />
              Ver na fila
            </Link>
          ) : !rodando && naFila?.estado === "esperando" ? (
            <Link
              to="/fila"
              title="Esperando a vez na fila de processamento"
              aria-label={`Capítulo ${numero}: esperando na fila. Ver a fila`}
              className="inline-flex h-7 shrink-0 items-center gap-1.5 rounded-full border border-white bg-lavanda px-2.5 text-xs font-medium text-espresso shadow-suave transition-colors hover:bg-rosa-bebe"
            >
              <IconeFila tamanho={14} />
              na fila
            </Link>
          ) : rodando ? (
            <Botao
              variante="secundario"
              tamanho="sm"
              onClick={verAndamento}
              aria-label={`Ver o andamento do capítulo ${numero}`}
            >
              <IconeProcessar tamanho={17} className="motion-safe:animate-brilho" />
              Ver andamento
            </Botao>
          ) : !pronto ? (
            <Botao
              variante="primario"
              tamanho="sm"
              onClick={aoProcessar}
              aria-label={
                parou
                  ? `Tentar de novo o capítulo ${numero}, continuando de onde parou`
                  : `${algoFeito(capitulo) ? "Continuar a processar" : "Processar"} o capítulo ${numero}`
              }
              title={EXPLICACAO_PROCESSAR}
            >
              {parou ? <IconeRecomecar tamanho={17} /> : <IconeProcessar tamanho={17} />}
              {parou ? "Tentar de novo" : algoFeito(capitulo) ? "Continuar" : "Processar"}
            </Botao>
          ) : null)}
        <Menu
          rotulo={`Mais ações do capítulo ${numero}`}
          title="Fazer uma etapa só, baixar ou apagar"
          conteudo={<IconeMaisAcoes tamanho={20} />}
          classeBotao="w-9"
          itens={itensMenu}
        />
      </div>
    </li>
  );
}

/** Já tem alguma etapa feita (texto lido em parte, alguma tradução, página limpa ou com a tradução)? */
const algoFeito = (c: CapituloResumo) =>
  c.paginas_lidas > 0 || c.blocos_traduzidos > 0 || c.paginas_limpas > 0 || c.paginas_prontas > 0;

const ETAPAS_TRILHA = [
  { nome: "Texto", completo: "Texto", cor: "bg-menta", pronto: "lido" },
  { nome: "Tradução", completo: "Tradução", cor: "bg-lavanda", pronto: "traduzida" },
  { nome: "Limpeza", completo: "Limpeza", cor: "bg-azul-bebe", pronto: "feita" },
  // A última etapa fica no rosa principal: é quando o capítulo está pronto para ler.
  { nome: "Balões", completo: "Tradução nos balões", cor: "bg-peonia", pronto: "colocada, capítulo pronto" },
] as const;

/** Texto · Tradução · Limpeza · Balões: onde o capítulo está, em quatro etiquetas pequenas. */
function Trilha({
  capitulo,
  feito,
  rodando,
  parou,
}: {
  capitulo: CapituloResumo;
  feito: EstadoCapitulo;
  rodando: Rodando;
  parou: { etapa: number } | null;
}) {
  const contagens: [number, number, string][] = [
    [capitulo.paginas_lidas, capitulo.total_paginas, "páginas"],
    [capitulo.blocos_traduzidos, capitulo.total_blocos, "textos"],
    [capitulo.paginas_limpas, capitulo.total_paginas, "páginas"],
    [capitulo.paginas_prontas, capitulo.total_paginas, "páginas"],
  ];
  const prontas = [feito.texto, feito.traducao, feito.limpeza, feito.baloes];
  const etiqueta = "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium";

  return (
    <ul className="flex flex-wrap items-center gap-1" aria-label="Andamento do capítulo">
      {ETAPAS_TRILHA.map((etapa, i) => {
        const [feitas, total, unidade] = contagens[i];
        const agora = rodando?.etapa === i;
        const comErro = parou?.etapa === i;
        let classe: string;
        let simbolo: string;
        let detalhe = "";
        let leitura: string;
        if (agora) {
          classe = `${etapa.cor} text-espresso ring-1 ring-rosa-escuro/40`;
          simbolo = "…";
          leitura = "fazendo agora";
        } else if (comErro) {
          classe = "bg-pessego text-espresso";
          simbolo = "!";
          leitura = "parou";
        } else if (prontas[i]) {
          classe = `${etapa.cor} text-espresso`;
          simbolo = "✓";
          leitura = i === 1 && total === 0 ? "sem texto para traduzir" : etapa.pronto;
        } else if (feitas > 0) {
          classe = "bg-baunilha text-espresso";
          simbolo = "◐";
          detalhe = ` ${feitas}/${total}`;
          leitura = `${feitas} de ${total} ${unidade}`;
        } else {
          classe = "border border-borda bg-creme text-cacau";
          simbolo = "○";
          leitura = "ainda não";
        }
        return (
          <li key={etapa.nome} className="flex items-center gap-1">
            {i > 0 && (
              <span aria-hidden="true" className="text-[0.7rem] text-peonia-forte">
                ›
              </span>
            )}
            <span className={`${etiqueta} ${classe}`} title={`${etapa.completo}: ${leitura}`}>
              <span
                aria-hidden="true"
                className={
                  (simbolo === "!" ? "font-bold text-rosa-escuro " : "") + (agora ? "motion-safe:animate-brilho" : "")
                }
              >
                {simbolo}
              </span>
              <span aria-hidden="true">
                {etapa.nome}
                <span className="tabular-nums">{detalhe}</span>
              </span>
              <span className="sr-only">
                {etapa.completo}: {leitura}.
              </span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** Linha de progresso da tarefa que está rodando: "Passo 2 de 4 · Traduzindo…" e a barrinha. */
function LinhaAndamento({ rodando }: { rodando: NonNullable<Rodando> }) {
  const tarefa = rodando.tarefa;
  const etapa = tarefa?.etapa || "Começando…";
  const baixando = /baixando|preparando/i.test(etapa);
  const fracao = !baixando && tarefa?.total ? tarefa.feito / tarefa.total : null;
  const texto =
    (rodando.tipo === "processar" || rodando.tipo === "fila") && tarefa?.passo ? `Passo ${tarefa.passo} de ${tarefa.total_passos ?? PASSOS_PROCESSAR.length} · ${etapa}` : etapa;
  return (
    <div className="mt-1.5 flex items-center gap-2">
      <span className="min-w-0 truncate text-xs text-cacau">{texto}</span>
      <span className="w-20 shrink-0 sm:w-28">
        <BarraProgresso fracao={fracao} rotulo={texto} />
      </span>
    </div>
  );
}

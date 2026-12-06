// "Vários capítulos de uma vez": a usuária escolhe UMA pasta com uma subpasta por capítulo
// ("Cap 12", "Chapter 012", "12.5"…). O servidor lê o número de cada uma; aqui mostramos a lista
// antes de enviar, importamos um capítulo de cada vez e (se a caixinha estiver marcada) cada um
// entra na fila de processamento assim que chega — o processamento começa enquanto o resto envia.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import {
  ErroApi,
  adicionarNaFila,
  definirIdiomaObra,
  importarCapitulo,
  mensagemDeErro,
  planejarLote,
} from "../api/cliente";
import { chaves } from "../api/consultas";
import type { ArquivoParaEnviar, Idioma } from "../api/tipos";
import { podeEscolherPasta } from "../utils/aparelho";
import { EXTENSOES_ACEITAS, EXTENSOES_CAPITULO, EXTENSOES_IMAGEM, extensao, oculto } from "../utils/arquivos";
import { formatarNumero, formatarTamanho, plural } from "../utils/formatar";
import { BarraProgresso } from "./BarraProgresso";
import { Botao, classesBotao } from "./Botao";
import { AvisoErro, RodapeDialogo } from "./Dialogo";
import { Carregando } from "./Estados";
import { IconeArquivo, IconeEnviar, IconeFila, IconePasta } from "./Icones";
import { Mascote } from "./Mascote";
import { OpcaoProcessar } from "./OpcaoProcessar";

/** Um capítulo encontrado na pasta: uma subpasta (com as imagens) ou um CBZ/ZIP/PDF solto. */
interface Grupo {
  nome: string;
  tipo: "pasta" | "arquivo";
  /** O caminho de cada arquivo é o de DENTRO da pasta do capítulo (ex.: "001.png"). */
  arquivos: ArquivoParaEnviar[];
  tamanho: number;
}

interface PastaEscolhida {
  nome: string;
  grupos: Grupo[];
  /** Arquivos que não dá para importar (soltos na pasta principal ou que não são imagens). */
  ignorados: number;
}

type EstadoItem = "esperando" | "importando" | "pronto" | "erro" | "pulado" | "parado";

interface ItemLote extends Grupo {
  numero: number;
  numeroAdivinhado: boolean;
  repetido: boolean;
  estado: EstadoItem;
  mensagem: string | null;
  capituloId: number | null;
  naFila: boolean;
}

type Fase = "escolhendo" | "planejando" | "importando" | "concluido";

interface PropsImportarVarios {
  obraId: number;
  idiomaObra: Idioma | null;
  /** Abas "Arquivo ou pasta / Colar link / Vários capítulos" (só aparecem antes de começar). */
  seletor: ReactNode;
  /** Avisa quando está enviando (a janela não pode fechar). */
  aoMudarOcupado: (ocupado: boolean) => void;
  /** Pede para atualizar a lista de capítulos da obra. */
  aoAtualizar: () => void;
  aoFechar: () => void;
}

export function ImportarVarios({ obraId, idiomaObra, seletor, aoMudarOcupado, aoAtualizar, aoFechar }: PropsImportarVarios) {
  const cliente = useQueryClient();
  const [fase, setFase] = useState<Fase>("escolhendo");
  const [pasta, setPasta] = useState<PastaEscolhida | null>(null);
  const [itens, setItens] = useState<ItemLote[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  const [emFila, setEmFila] = useState(true);
  const [idioma, setIdioma] = useState<Idioma | null>(null);
  const [erroIdioma, setErroIdioma] = useState<string | null>(null);
  const [atual, setAtual] = useState<{ posicao: number; progresso: number } | null>(null);
  const [avisoFila, setAvisoFila] = useState<string | null>(null);
  const controle = useRef<AbortController | null>(null);
  const pedidoPlano = useRef(0);
  const inputPasta = useRef<HTMLInputElement>(null);

  // Para o envio se a janela for desmontada.
  useEffect(() => () => controle.current?.abort(), []);

  const paraImportar = itens.filter((item) => !item.repetido);
  const repetidos = itens.length - paraImportar.length;

  async function receberPasta(arquivos: File[]) {
    setErro(null);
    const escolhida = montarPasta(arquivos);
    if (escolhida.grupos.length === 0) {
      setPasta(null);
      setItens([]);
      setErro(
        podeEscolherPasta
          ? "Não achei capítulos nesta pasta. Ela precisa ter uma subpasta com as imagens de cada capítulo (ou arquivos CBZ, ZIP ou PDF)."
          : "Não achei capítulos nesses arquivos. Escolha arquivos CBZ, ZIP ou PDF, um para cada capítulo.",
      );
      return;
    }
    setPasta(escolhida);
    setItens([]);
    setFase("planejando");
    const meu = ++pedidoPlano.current;
    try {
      const plano = await planejarLote(
        obraId,
        escolhida.grupos.map((g) => g.nome),
      );
      if (meu !== pedidoPlano.current) return;
      const porNome = new Map(escolhida.grupos.map((g) => [g.nome, g]));
      setItens(
        plano.flatMap((c) => {
          const grupo = porNome.get(c.nome);
          if (!grupo) return [];
          porNome.delete(c.nome);
          return [
            {
              ...grupo,
              numero: c.numero,
              numeroAdivinhado: c.numero_adivinhado,
              repetido: c.repetido,
              estado: c.repetido ? "pulado" : "esperando",
              mensagem: null,
              capituloId: null,
              naFila: false,
            } satisfies ItemLote,
          ];
        }),
      );
    } catch (e) {
      if (meu !== pedidoPlano.current) return;
      setPasta(null);
      setErro(mensagemDeErro(e));
    } finally {
      if (meu === pedidoPlano.current) setFase("escolhendo");
    }
  }

  function mudarItem(nome: string, mudanca: Partial<ItemLote>) {
    setItens((lista) => lista.map((item) => (item.nome === nome ? { ...item, ...mudanca } : item)));
  }

  async function comecar() {
    setErro(null);
    if (emFila && !idiomaObra && !idioma) {
      setErroIdioma("Escolha o idioma da obra (ou desmarque a fila).");
      return;
    }
    const ctrl = new AbortController();
    controle.current = ctrl;
    setFase("importando");
    aoMudarOcupado(true);
    setAvisoFila(null);

    // Sem idioma na obra, a fila não aceita: guarda o escolhido antes de começar.
    let enfileirar = emFila;
    if (enfileirar && !idiomaObra && idioma) {
      try {
        await definirIdiomaObra(obraId, idioma);
        cliente.invalidateQueries({ queryKey: chaves.obra(obraId) });
        cliente.invalidateQueries({ queryKey: chaves.obras });
      } catch (e) {
        setAvisoFila(`Não consegui guardar o idioma da obra, então os capítulos não entraram na fila. ${mensagemDeErro(e)}`);
        enfileirar = false;
      }
    }

    const fila = itens.filter((item) => !item.repetido);
    const faltouNaFila: { nome: string; id: number }[] = [];
    for (let i = 0; i < fila.length; i++) {
      const item = fila[i];
      if (ctrl.signal.aborted) break;
      setAtual({ posicao: i + 1, progresso: 0 });
      mudarItem(item.nome, { estado: "importando" });
      try {
        const capitulo = await importarCapitulo(obraId, {
          arquivos: item.arquivos,
          numero: item.numero,
          aoProgredir: (progresso) => setAtual({ posicao: i + 1, progresso }),
          sinal: ctrl.signal,
        });
        mudarItem(item.nome, { estado: "pronto", capituloId: capitulo.id });
        cliente.invalidateQueries({ queryKey: chaves.obra(obraId) });

        // Entra na fila assim que chega: o processamento começa enquanto o resto envia.
        if (enfileirar) {
          try {
            await adicionarNaFila([capitulo.id]);
            mudarItem(item.nome, { naFila: true });
            cliente.invalidateQueries({ queryKey: chaves.fila });
          } catch (e) {
            if (e instanceof ErroApi && e.status === 422) {
              // Falta a chave do Claude ou o idioma: avisa uma vez e continua só importando.
              setAvisoFila(mensagemDeErro(e));
              enfileirar = false;
            } else {
              // Falha passageira (ex.: o app ocupado): tenta de novo no fim, junto com os outros.
              faltouNaFila.push({ nome: item.nome, id: capitulo.id });
            }
          }
        }
      } catch (e) {
        if (e instanceof DOMException && e.name === "AbortError") {
          mudarItem(item.nome, { estado: "parado" });
          break;
        }
        mudarItem(item.nome, { estado: "erro", mensagem: mensagemDeErro(e) });
      }
    }

    // Os que não entraram na fila por uma falha passageira: mais algumas tentativas, todos juntos.
    if (enfileirar && faltouNaFila.length > 0) {
      let entrou = false;
      for (let tentativa = 0; tentativa < 3 && !entrou; tentativa++) {
        try {
          await adicionarNaFila(faltouNaFila.map((c) => c.id));
          entrou = true;
        } catch (e) {
          if (tentativa === 2 || (e instanceof ErroApi && e.status === 422)) {
            setAvisoFila(
              `${faltouNaFila.length === 1 ? "Um capítulo não entrou" : `${faltouNaFila.length} capítulos não entraram`} na fila. ` +
                `Use "Processar" na página da obra. (${mensagemDeErro(e)})`,
            );
            break;
          }
          await new Promise((resolver) => setTimeout(resolver, 2000));
        }
      }
      if (entrou) {
        for (const c of faltouNaFila) mudarItem(c.nome, { naFila: true });
        cliente.invalidateQueries({ queryKey: chaves.fila });
      }
    }

    // Os que não chegaram a começar (parou no meio) ficam como "não importado".
    setItens((lista) => lista.map((item) => (item.estado === "esperando" ? { ...item, estado: "parado" } : item)));
    setAtual(null);
    setFase("concluido");
    aoMudarOcupado(false);
    aoAtualizar();
    cliente.invalidateQueries({ queryKey: chaves.fila });
  }

  function aoEnviar() {
    if (fase === "escolhendo" && paraImportar.length > 0) void comecar();
  }

  const input = (
    <input
      ref={inputPasta}
      type="file"
      multiple
      // No computador: uma pasta inteira. No iPad (não escolhe pastas): vários CBZ/ZIP/PDF, um por capítulo.
      {...(podeEscolherPasta ? { webkitdirectory: "" } : {})}
      className="sr-only"
      tabIndex={-1}
      aria-hidden="true"
      onChange={(e) => {
        const arquivos = Array.from(e.target.files ?? []);
        e.target.value = "";
        if (arquivos.length) void receberPasta(arquivos);
      }}
    />
  );

  // ---------- Enviando ----------
  if (fase === "importando") {
    const total = paraImportar.length;
    const texto = atual
      ? `Importando capítulo ${atual.posicao} de ${total}…`
      : "Preparando…";
    const fracao = atual && total > 0 ? (atual.posicao - 1 + atual.progresso) / total : null;
    return (
      <>
        <div className="flex flex-col items-center text-center">
          <Mascote humor="pensando" tamanho={72} pulando />
          <p role="status" aria-live="polite" className="mt-2 font-medium text-espresso">
            {texto}
          </p>
          <div className="mt-3 w-full max-w-sm">
            <BarraProgresso fracao={fracao} rotulo={texto} />
          </div>
          <p className="mt-2.5 text-[0.8rem] leading-relaxed text-cacau">
            Não feche esta janela enquanto envia.
            {emFila && !avisoFila && " Os capítulos que já chegaram começam a ser processados na fila."}
          </p>
        </div>
        {avisoFila && <AvisoFila mensagem={avisoFila} />}
        <ListaLote itens={itens} fase={fase} atual={atual} />
        <RodapeDialogo>
          <Botao variante="secundario" onClick={() => controle.current?.abort()}>
            Parar de importar
          </Botao>
        </RodapeDialogo>
      </>
    );
  }

  // ---------- Fim ----------
  if (fase === "concluido") {
    const prontos = itens.filter((i) => i.estado === "pronto").length;
    const comErro = itens.filter((i) => i.estado === "erro").length;
    const parados = itens.filter((i) => i.estado === "parado").length;
    const naFila = itens.filter((i) => i.naFila).length;
    return (
      <>
        <div className="flex flex-col items-center text-center">
          <Mascote humor={prontos > 0 ? "feliz" : "preocupado"} tamanho={76} />
          <p role="status" className="mt-2 font-titulo text-[1.7rem] leading-tight font-semibold text-espresso italic">
            {prontos > 0 ? (
              <>
                {prontos === 1 ? "1 capítulo importado!" : `${prontos} capítulos importados!`}{" "}
                <span aria-hidden="true" className="font-sans text-xl not-italic">
                  ( ˶ᵔ ᵕ ᵔ˶ )
                </span>
              </>
            ) : (
              "Nenhum capítulo foi importado"
            )}
          </p>
          <ul className="mt-2 space-y-0.5 text-[0.9rem] text-cacau">
            {naFila > 0 && (
              <li>
                {naFila === 1 ? "1 entrou na fila" : `${naFila} entraram na fila`} e vão ser processados um de cada vez.
                Pode fechar esta janela ♡
              </li>
            )}
            {repetidos > 0 && <li>{plural(repetidos, "capítulo já existia e foi pulado", "capítulos já existiam e foram pulados")}.</li>}
            {comErro > 0 && <li className="font-medium text-rosa-escuro">{plural(comErro, "capítulo deu erro", "capítulos deram erro")} (veja abaixo).</li>}
            {parados > 0 && <li>{plural(parados, "capítulo ficou de fora", "capítulos ficaram de fora")}, porque você parou.</li>}
          </ul>
        </div>
        {avisoFila && <AvisoFila mensagem={avisoFila} />}
        <ListaLote itens={itens} fase={fase} atual={null} />
        <RodapeDialogo>
          <Botao variante={naFila > 0 ? "secundario" : "primario"} onClick={aoFechar} autoFocus={naFila === 0}>
            Fechar
          </Botao>
          {naFila > 0 && (
            <Link to="/fila" className={classesBotao("primario")} data-autofocus>
              <IconeFila tamanho={18} />
              Ver a fila
            </Link>
          )}
        </RodapeDialogo>
      </>
    );
  }

  // ---------- Escolhendo a pasta (e conferindo a lista) ----------
  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        aoEnviar();
      }}
    >
      {seletor}
      <div className="mt-5" role="tabpanel" id="painel-lote" aria-labelledby="aba-lote">
        {pasta && fase === "escolhendo" && itens.length > 0 ? (
          <>
            <div className="flex items-center gap-3 rounded-2xl bg-rosa-bebe/70 px-4 py-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-white text-rosa-escuro">
                <IconePasta tamanho={22} />
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium text-espresso" title={pasta.nome}>
                  {pasta.nome}
                </p>
                <p className="text-[0.8rem] text-cacau">
                  {plural(itens.length, "capítulo encontrado", "capítulos encontrados")} ·{" "}
                  {formatarTamanho(itens.reduce((soma, i) => soma + i.tamanho, 0))}
                </p>
              </div>
              <Botao variante="secundario" tamanho="sm" onClick={() => inputPasta.current?.click()}>
                {podeEscolherPasta ? "Trocar pasta" : "Trocar arquivos"}
              </Botao>
            </div>

            <ListaLote itens={itens} fase={fase} atual={null} />

            {pasta.ignorados > 0 && (
              <p className="mt-2 text-[0.75rem] text-cacau">
                <span aria-hidden="true">⋆ </span>
                {pasta.ignorados === 1
                  ? "1 arquivo que não é imagem nem capítulo ficou de fora."
                  : `${pasta.ignorados} arquivos que não são imagens nem capítulos ficaram de fora.`}
              </p>
            )}
            {paraImportar.length === 0 && (
              <p className="mt-3 rounded-2xl bg-baunilha px-4 py-2.5 text-[0.85rem] leading-relaxed text-espresso">
                <span aria-hidden="true">⋆ </span>
                Todos esses capítulos já existem nesta obra. Não há nada novo para importar.
              </p>
            )}

            {paraImportar.length > 0 && (
              <OpcaoProcessar
                marcado={emFila}
                aoMarcar={(v) => {
                  setEmFila(v);
                  setErroIdioma(null);
                }}
                pedirIdioma={!idiomaObra}
                idioma={idioma}
                aoEscolherIdioma={(i) => {
                  setIdioma(i);
                  setErroIdioma(null);
                }}
                erroIdioma={erroIdioma}
                rotulo="Começar a processar em fila depois de importar"
                dica="Cada capítulo entra na fila assim que chega, e eu processo um de cada vez: leio o texto, traduzo, limpo as páginas e coloco a tradução. Você não precisa fazer nada."
                textoSemChave="Falta colar a chave do Claude nas Configurações (ou escolher lá o tradutor grátis). Sem isso, a fila não começa."
              />
            )}
          </>
        ) : fase === "planejando" ? (
          <Carregando texto="Lendo os números dos capítulos…" />
        ) : (
          <EscolherPasta aoEscolher={() => inputPasta.current?.click()} />
        )}
      </div>
      {input}

      {erro && <AvisoErro>{erro}</AvisoErro>}

      <RodapeDialogo>
        <Botao variante="secundario" onClick={aoFechar}>
          Cancelar
        </Botao>
        <Botao variante="primario" type="submit" disabled={fase !== "escolhendo" || paraImportar.length === 0}>
          <IconeEnviar tamanho={18} />
          {paraImportar.length > 0
            ? `Importar ${paraImportar.length === 1 ? "1 capítulo" : `${paraImportar.length} capítulos`}`
            : "Importar"}
        </Botao>
      </RodapeDialogo>
    </form>
  );
}

// ---------- Pedaços da tela ----------

/** Caixa tracejada com o botão "Escolher pasta" e um desenho de como a pasta deve estar organizada. */
function EscolherPasta({ aoEscolher }: { aoEscolher: () => void }) {
  // iPad/iPhone: o Safari não escolhe pastas, então cada capítulo vem num arquivo CBZ/ZIP/PDF.
  if (!podeEscolherPasta) {
    return (
      <div className="flex flex-col items-center rounded-cartao border-2 border-dashed border-peonia bg-white px-5 py-6 text-center">
        <span className="flex size-12 items-center justify-center rounded-full bg-rosa-bebe text-rosa-escuro">
          <IconeArquivo tamanho={24} />
        </span>
        <p className="mt-3 font-medium text-espresso">Vários capítulos de uma vez</p>
        <p className="mt-1 max-w-sm text-[0.8rem] leading-relaxed text-cacau">
          Escolha vários arquivos CBZ, ZIP ou PDF, um para cada capítulo, com o número no nome (ex.: “Cap 12.cbz”).
        </p>
        <Botao variante="secundario" className="mt-4" onClick={aoEscolher}>
          <IconeArquivo tamanho={17} />
          Escolher arquivos
        </Botao>
        <p className="mt-3 text-[0.75rem] text-cacau">
          <span aria-hidden="true">⋆ </span>Importar uma pasta com subpastas só pelo computador.
        </p>
      </div>
    );
  }
  return (
    <div className="flex flex-col items-center rounded-cartao border-2 border-dashed border-peonia bg-white px-5 py-6 text-center">
      <span className="flex size-12 items-center justify-center rounded-full bg-rosa-bebe text-rosa-escuro">
        <IconePasta tamanho={24} />
      </span>
      <p className="mt-3 font-medium text-espresso">Vários capítulos de uma vez</p>
      <p className="mt-1 max-w-sm text-[0.8rem] leading-relaxed text-cacau">
        Escolha a pasta da obra. Dentro dela, cada capítulo fica numa subpasta com o número no nome. Arquivos CBZ, ZIP
        ou PDF soltos também contam como capítulos.
      </p>
      {/* Exemplo de como a pasta deve estar */}
      <div
        aria-hidden="true"
        className="mt-3 rounded-2xl border border-borda bg-creme px-4 py-2 text-left text-[0.8rem] leading-relaxed text-cacau"
      >
        <p className="flex items-center gap-1.5 font-medium text-espresso">
          <IconePasta tamanho={15} className="text-rosa-escuro" /> Minha obra
        </p>
        <p className="flex items-center gap-1.5 pl-4">
          <IconePasta tamanho={14} /> Cap 1
        </p>
        <p className="flex items-center gap-1.5 pl-4">
          <IconePasta tamanho={14} /> Cap 2
        </p>
        <p className="flex items-center gap-1.5 pl-4">
          <IconeArquivo tamanho={14} /> Cap 3.cbz
        </p>
      </div>
      <Botao variante="secundario" tamanho="sm" className="mt-4" onClick={aoEscolher}>
        <IconePasta tamanho={17} />
        Escolher pasta
      </Botao>
    </div>
  );
}

function AvisoFila({ mensagem }: { mensagem: string }) {
  return (
    <div role="alert" className="mt-4 rounded-2xl border border-estrela bg-baunilha/80 px-4 py-3 text-sm leading-relaxed text-espresso">
      <p>
        <span className="font-medium">Os capítulos não estão entrando na fila:</span> {mensagem}
      </p>
      <p className="mt-1 text-[0.8rem] text-cacau">
        Eu continuo importando. Depois, é só processar cada um na página da obra, ou arrumar nas{" "}
        <Link to="/configuracoes" className="font-medium text-rosa-escuro underline underline-offset-2">
          Configurações
        </Link>
        .
      </p>
    </div>
  );
}

function ListaLote({
  itens,
  fase,
  atual,
}: {
  itens: ItemLote[];
  fase: Fase;
  atual: { progresso: number } | null;
}) {
  return (
    <ol
      aria-label="Capítulos da pasta"
      className="mt-3 max-h-72 divide-y divide-borda overflow-y-auto rounded-2xl border border-borda bg-white"
    >
      {itens.map((item) => (
        <LinhaLote key={item.nome} item={item} fase={fase} progresso={item.estado === "importando" ? atual?.progresso ?? 0 : 0} />
      ))}
    </ol>
  );
}

function LinhaLote({ item, fase, progresso }: { item: ItemLote; fase: Fase; progresso: number }) {
  const numero = formatarNumero(item.numero);
  const conteudo =
    item.tipo === "arquivo"
      ? `arquivo ${extensao(item.nome).slice(1).toUpperCase()}`
      : item.arquivos.every((a) => EXTENSOES_IMAGEM.includes(extensao(a.caminho)))
        ? plural(item.arquivos.length, "imagem", "imagens")
        : plural(item.arquivos.length, "arquivo", "arquivos");

  return (
    <li className={"flex items-center gap-3 px-3 py-2.5 " + (item.repetido ? "bg-creme/60" : "")}>
      <span
        className={
          "inline-flex h-7 min-w-11 shrink-0 items-center justify-center rounded-full px-2 text-[0.8rem] font-semibold tabular-nums " +
          (item.repetido ? "border border-borda bg-white text-cacau" : "bg-rosa-bebe text-espresso")
        }
      >
        <span className="sr-only">Capítulo </span>
        {numero}
      </span>
      <div className="min-w-0 flex-1">
        <p className={"truncate text-[0.9rem] " + (item.repetido ? "text-cacau" : "text-espresso")} title={item.nome}>
          {item.nome}
        </p>
        <p className="text-[0.75rem] leading-snug text-cacau">
          {conteudo}
          {item.numeroAdivinhado && !item.repetido && (
            <span className="text-rosa-escuro"> · sem número no nome, vira o nº {numero}</span>
          )}
        </p>
        {item.estado === "erro" && item.mensagem && (
          <p className="mt-0.5 text-[0.75rem] leading-snug font-medium text-rosa-escuro">{item.mensagem}</p>
        )}
      </div>
      <SeloEstado item={item} fase={fase} progresso={progresso} />
    </li>
  );
}

const selo = "inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap";

function SeloEstado({ item, fase, progresso }: { item: ItemLote; fase: Fase; progresso: number }) {
  if (item.repetido) {
    return (
      <span className={`${selo} border border-white bg-pessego text-espresso shadow-suave`}>
        {fase === "escolhendo" ? "já existe — vai ser pulado" : "pulado (já existia)"}
      </span>
    );
  }
  if (fase === "escolhendo") return null;
  switch (item.estado) {
    case "esperando":
      return <span className={`${selo} border border-borda bg-creme text-cacau`}>esperando</span>;
    case "importando":
      return (
        <span className={`${selo} bg-peonia text-espresso`}>
          <span aria-hidden="true" className="motion-safe:animate-brilho">
            ♡
          </span>
          {progresso < 1 ? `enviando ${Math.round(progresso * 100)}%` : "organizando…"}
        </span>
      );
    case "pronto":
      return (
        <span className="flex shrink-0 flex-col items-end gap-0.5 sm:flex-row sm:items-center sm:gap-1">
          <span className={`${selo} bg-menta text-espresso`}>pronto ✓</span>
          {item.naFila && <span className={`${selo} bg-lavanda text-espresso`}>na fila</span>}
        </span>
      );
    case "erro":
      return <span className={`${selo} bg-pessego text-rosa-escuro`}>erro</span>;
    case "parado":
      return <span className={`${selo} border border-borda bg-creme text-cacau`}>não importado</span>;
    default:
      return null;
  }
}

// ---------- Auxiliares ----------

/**
 * Separa os arquivos da pasta escolhida em capítulos, pela PRIMEIRA subpasta
 * (`webkitRelativePath` = "Pasta/Sub/.../arquivo"). CBZ/ZIP/PDF soltos na pasta principal contam
 * como um capítulo cada. O resto que estiver solto, arquivos escondidos e o que não é imagem ficam de fora.
 */
function montarPasta(arquivos: File[]): PastaEscolhida {
  const grupos = new Map<string, Grupo>();
  let ignorados = 0;
  let nome = "";

  for (const arquivo of arquivos) {
    const caminho = (arquivo.webkitRelativePath || arquivo.name).replace(/\\/g, "/");
    const partes = caminho.split("/");
    if (!nome && partes.length > 1) nome = partes[0];
    if (oculto(caminho)) continue;

    if (partes.length <= 2) {
      // Solto na pasta principal: só CBZ/ZIP/PDF viram capítulo.
      const nomeArquivo = partes[partes.length - 1];
      if (EXTENSOES_CAPITULO.includes(extensao(nomeArquivo))) {
        grupos.set(`arquivo:${nomeArquivo}`, {
          nome: nomeArquivo,
          tipo: "arquivo",
          arquivos: [{ arquivo, caminho: nomeArquivo }],
          tamanho: arquivo.size,
        });
      } else {
        ignorados++;
      }
      continue;
    }

    const sub = partes[1];
    const dentro = partes.slice(2).join("/");
    if (!EXTENSOES_ACEITAS.includes(extensao(dentro))) {
      ignorados++;
      continue;
    }
    const chave = `pasta:${sub}`;
    const grupo = grupos.get(chave) ?? { nome: sub, tipo: "pasta" as const, arquivos: [], tamanho: 0 };
    grupo.arquivos.push({ arquivo, caminho: dentro });
    grupo.tamanho += arquivo.size;
    grupos.set(chave, grupo);
  }

  return {
    nome: nome || (podeEscolherPasta ? "Pasta escolhida" : "Arquivos escolhidos"),
    grupos: [...grupos.values()],
    ignorados,
  };
}

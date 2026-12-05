import { useEffect, useId, useRef, useState, type DragEvent, type KeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import {
  acompanharTarefa,
  ErroApi,
  importarCapitulo,
  importarCapituloPorUrl,
  mensagemDeErro,
} from "../api/cliente";
import { useConfiguracaoIA, useModeloLimpeza } from "../api/consultas";
import { iniciarProcessamento } from "../api/processamentos";
import type { ArquivoParaEnviar, Idioma, Tarefa } from "../api/tipos";
import { formatarNumero, formatarTamanho } from "../utils/formatar";
import { BarraProgresso } from "./BarraProgresso";
import { Botao } from "./Botao";
import { AreaTexto, CampoTexto } from "./Campo";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { nomeDoMotor } from "./EscolhaMotor";
import { IconeArquivo, IconeEnviar, IconeFechar, IconePasta, IconeProcessar } from "./Icones";
import { EscolhaIdioma } from "./Idioma";
import { Mascote } from "./Mascote";

const EXTENSOES_IMAGEM = [".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"];
const EXTENSOES_ACEITAS = [".cbz", ".zip", ".pdf", ...EXTENSOES_IMAGEM];
const ACCEPT = ".cbz,.zip,.pdf,.png,.jpg,.jpeg,.webp";

type Modo = "arquivo" | "link";
type Fase = "escolhendo" | "enviando" | "organizando" | "baixando" | "concluido";

interface Selecao {
  arquivos: ArquivoParaEnviar[];
  titulo: string;
  detalhe: string;
  icone: "arquivo" | "pasta";
}

/** "Já processar depois de importar": o que o diálogo do processamento precisa saber. */
export interface ProcessarDepois {
  /** null quando ainda não se sabe (importação por link sem número). */
  numero: number | null;
  /** Só quando a obra ainda não tinha idioma. */
  idioma: Idioma | null;
}

interface PropsImportar {
  aberto: boolean;
  aoFechar: () => void;
  obraId: number;
  /** Idioma da obra (sem ele, a opção "Já processar" pergunta junto). */
  idiomaObra: Idioma | null;
  /** Números de capítulo que já existem (para avisar antes de enviar). */
  numerosExistentes: number[];
  /** Chamado quando o capítulo foi importado com sucesso (fecha a janela). Com `processar`, já processa. */
  aoImportar: (capituloId: number, processar: ProcessarDepois | null) => void;
  /** Pede para atualizar a lista sem fechar (sucesso com aviso). */
  aoAtualizar: () => void;
}

export function ImportarCapitulo(props: PropsImportar) {
  // Só monta enquanto está aberto: cada abertura começa do zero.
  return props.aberto ? <JanelaImportar {...props} /> : null;
}

function JanelaImportar({ aoFechar, obraId, idiomaObra, numerosExistentes, aoImportar, aoAtualizar }: PropsImportar) {
  const navegar = useNavigate();
  const cliente = useQueryClient();
  const [modo, setModo] = useState<Modo>("arquivo");
  const [fase, setFase] = useState<Fase>("escolhendo");
  const [selecao, setSelecao] = useState<Selecao | null>(null);
  const [links, setLinks] = useState("");
  const [numero, setNumero] = useState("");
  const [titulo, setTitulo] = useState("");
  const [progresso, setProgresso] = useState(0);
  const [tarefa, setTarefa] = useState<Tarefa | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [concluido, setConcluido] = useState<{ capituloId: number; aviso: string } | null>(null);
  const [erroNumero, setErroNumero] = useState<string | null>(null);
  const [erroLinks, setErroLinks] = useState<string | null>(null);
  // "Já processar depois de importar" vem marcado; sem idioma na obra, pergunta junto.
  const [processarDepois, setProcessarDepois] = useState(true);
  const [idiomaProcessar, setIdiomaProcessar] = useState<Idioma | null>(null);
  const [erroIdioma, setErroIdioma] = useState<string | null>(null);
  const controle = useRef<AbortController | null>(null);
  // Id da tarefa de download por link em andamento (para continuar acompanhando se a janela fechar).
  const tarefaEmAndamento = useRef<string | null>(null);
  const idNumero = useId();
  const idTitulo = useId();
  const idLinks = useId();

  // Para o envio/consulta se a janela for fechada ou desmontada.
  useEffect(() => () => controle.current?.abort(), []);

  const trabalhando = fase === "enviando" || fase === "organizando" || fase === "baixando";
  const proximoNumero = Math.trunc(Math.max(0, ...numerosExistentes) + 1);

  function pedidoProcessar(numeroCapitulo: number | null): ProcessarDepois | null {
    return processarDepois ? { numero: numeroCapitulo, idioma: idiomaObra ? null : idiomaProcessar } : null;
  }

  /**
   * O servidor continua baixando mesmo com a janela fechada: acompanha em silêncio, atualiza a lista
   * quando terminar e, se "Já processar" estava marcado, começa o processamento (a lista mostra o andamento).
   */
  function continuarSemJanela(tarefaId: string) {
    const processar = pedidoProcessar(null);
    void acompanharTarefa(tarefaId).then((final) => {
      aoAtualizar();
      if (processar && final.estado === "concluida" && final.capitulo_id != null) {
        iniciarProcessamento(cliente, { capituloId: final.capitulo_id, obraId, idioma: processar.idioma }).catch(
          () => {},
        );
      }
    }, () => {});
  }

  function fechar() {
    controle.current?.abort();
    const tarefaId = tarefaEmAndamento.current;
    if (tarefaId) continuarSemJanela(tarefaId);
    aoFechar();
  }

  function validarNumero(): number | null | false {
    const texto = numero.trim().replace(",", ".");
    if (!texto) return null;
    const valor = Number(texto);
    if (!Number.isFinite(valor) || valor < 0) {
      setErroNumero("Use só números, como 12 ou 12.5.");
      return false;
    }
    if (numerosExistentes.includes(valor)) {
      setErroNumero(`Já existe o capítulo ${formatarNumero(valor)} nesta obra.`);
      return false;
    }
    setErroNumero(null);
    return valor;
  }

  async function enviarArquivos(valorNumero: number | null) {
    if (!selecao) return;
    const ctrl = new AbortController();
    controle.current = ctrl;
    setFase("enviando");
    setProgresso(0);
    try {
      const capitulo = await importarCapitulo(obraId, {
        arquivos: selecao.arquivos,
        numero: valorNumero ?? undefined,
        titulo: titulo.trim() || undefined,
        aoProgredir: setProgresso,
        aoEnviar: () => setFase("organizando"),
        sinal: ctrl.signal,
      });
      aoImportar(capitulo.id, pedidoProcessar(capitulo.numero));
    } catch (e) {
      if (ctrl.signal.aborted) return;
      tratarErro(e);
    }
  }

  async function enviarLinks(valorNumero: number | null) {
    const urls = links
      .split(/\r?\n/)
      .map((linha) => linha.trim())
      .filter(Boolean);
    if (urls.length === 0) {
      setErroLinks("Cole pelo menos um link.");
      return;
    }
    // Quem confere se os links são válidos é o servidor (responde 422 com a explicação).
    setErroLinks(null);

    const ctrl = new AbortController();
    controle.current = ctrl;
    setFase("baixando");
    setTarefa(null);
    try {
      const { tarefa_id } = await importarCapituloPorUrl(obraId, {
        urls,
        numero: valorNumero,
        titulo: titulo.trim() || null,
      });
      if (ctrl.signal.aborted) {
        continuarSemJanela(tarefa_id);
        return;
      }
      tarefaEmAndamento.current = tarefa_id;
      const final = await acompanharTarefa(tarefa_id, { aoAtualizar: setTarefa, sinal: ctrl.signal });
      tarefaEmAndamento.current = null;
      if (final.estado === "concluida" && final.capitulo_id != null) {
        if (final.aviso) {
          // Deu certo, mas com ressalvas: fica aberto para a usuária ler o recado.
          setConcluido({ capituloId: final.capitulo_id, aviso: final.aviso });
          setFase("concluido");
          aoAtualizar();
        } else {
          aoImportar(final.capitulo_id, pedidoProcessar(valorNumero));
        }
      } else {
        setErro(final.erro || "Não consegui importar esse capítulo. Tente de novo.");
        setFase("escolhendo");
      }
    } catch (e) {
      if (ctrl.signal.aborted) return;
      tratarErro(e);
    }
  }

  function tratarErro(e: unknown) {
    if (e instanceof DOMException && e.name === "AbortError") return;
    setErro(mensagemDeErro(e));
    if (e instanceof ErroApi && e.status === 409) setErroNumero(e.message);
    setFase("escolhendo");
  }

  function aoEnviarFormulario() {
    setErro(null);
    const valorNumero = validarNumero();
    if (valorNumero === false) return;
    if (processarDepois && !idiomaObra && !idiomaProcessar) {
      setErroIdioma("Escolha o idioma da obra (ou desmarque “Já processar”).");
      return;
    }
    if (modo === "arquivo") void enviarArquivos(valorNumero);
    else void enviarLinks(valorNumero);
  }

  const podeEnviar = modo === "arquivo" ? selecao !== null : links.trim().length > 0;

  return (
    <Dialogo
      aberto
      aoFechar={fechar}
      titulo="Importar capítulo"
      descricao="Traga as páginas de um arquivo, de uma pasta ou de um link."
      bloquearFechamento={fase === "organizando"}
      largura="largo"
    >
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          if (!trabalhando) aoEnviarFormulario();
        }}
      >
        {fase === "concluido" && concluido ? (
          <PainelConcluido aviso={concluido.aviso} />
        ) : trabalhando ? (
          <PainelAndamento fase={fase} progresso={progresso} tarefa={tarefa} />
        ) : (
          <>
            <SeletorModo modo={modo} aoMudar={(m) => { setModo(m); setErro(null); }} />

            <div className="mt-5" role="tabpanel" id={`painel-${modo}`} aria-labelledby={`aba-${modo}`}>
              {modo === "arquivo" ? (
                <EscolherArquivos
                  selecao={selecao}
                  aoEscolher={(s) => { setSelecao(s); setErro(null); }}
                  aoErro={setErro}
                />
              ) : (
                <div className="space-y-3">
                  <AreaTexto
                    id={idLinks}
                    rotulo="Link do capítulo"
                    value={links}
                    onChange={(e) => setLinks(e.target.value)}
                    placeholder="https://…"
                    rows={4}
                    spellCheck={false}
                    autoFocus
                    erro={erroLinks ?? undefined}
                    ajuda="Cole o link da página do capítulo. Também pode colar links diretos das imagens, um por linha, na ordem das páginas."
                  />
                  <p className="rounded-2xl bg-baunilha px-4 py-2.5 text-[0.8rem] leading-relaxed text-cacau">
                    <span aria-hidden="true">⋆ </span>
                    Alguns sites não deixam baixar as imagens. Se isso acontecer, salve as imagens no computador e use{" "}
                    <strong className="font-medium text-espresso">Arquivo ou pasta</strong>.
                  </p>
                </div>
              )}
            </div>

            <div className="mt-5 grid gap-4 sm:grid-cols-[9rem_1fr]">
              <CampoTexto
                id={idNumero}
                rotulo="Número"
                opcional
                inputMode="decimal"
                autoComplete="off"
                value={numero}
                onChange={(e) => { setNumero(e.target.value); setErroNumero(null); }}
                placeholder={`Auto: ${proximoNumero}`}
                erro={erroNumero ?? undefined}
              />
              <CampoTexto
                id={idTitulo}
                rotulo="Título do capítulo"
                opcional
                autoComplete="off"
                maxLength={200}
                value={titulo}
                onChange={(e) => setTitulo(e.target.value)}
                placeholder="Ex.: O reencontro"
              />
            </div>
            {!numero.trim() && !erroNumero && (
              <p className="mt-1.5 text-[0.8rem] text-cacau">
                Sem número, ele vira o capítulo {proximoNumero}.
              </p>
            )}

            <OpcaoProcessar
              marcado={processarDepois}
              aoMarcar={(v) => {
                setProcessarDepois(v);
                setErroIdioma(null);
              }}
              pedirIdioma={!idiomaObra}
              idioma={idiomaProcessar}
              aoEscolherIdioma={(i) => {
                setIdiomaProcessar(i);
                setErroIdioma(null);
              }}
              erroIdioma={erroIdioma}
            />
          </>
        )}

        {erro && <AvisoErro>{erro}</AvisoErro>}

        <RodapeDialogo>
          {fase === "escolhendo" && (
            <>
              <Botao variante="secundario" onClick={fechar}>
                Cancelar
              </Botao>
              <Botao variante="primario" type="submit" disabled={!podeEnviar}>
                <IconeEnviar tamanho={18} />
                {erro ? "Tentar de novo" : "Importar"}
              </Botao>
            </>
          )}
          {fase === "enviando" && (
            <Botao
              variante="secundario"
              onClick={() => {
                controle.current?.abort();
                setFase("escolhendo");
              }}
            >
              Cancelar envio
            </Botao>
          )}
          {fase === "baixando" && (
            <Botao variante="secundario" onClick={fechar}>
              Fechar
            </Botao>
          )}
          {fase === "concluido" && concluido && (
            processarDepois ? (
              <>
                <Botao variante="secundario" onClick={() => aoImportar(concluido.capituloId, null)}>
                  Só fechar
                </Botao>
                <Botao
                  variante="primario"
                  autoFocus
                  onClick={() => aoImportar(concluido.capituloId, pedidoProcessar(null))}
                >
                  <IconeProcessar tamanho={18} />
                  Processar agora
                </Botao>
              </>
            ) : (
              <>
                <Botao variante="secundario" onClick={() => aoImportar(concluido.capituloId, null)}>
                  Fechar
                </Botao>
                <Botao variante="primario" autoFocus onClick={() => navegar(`/capitulos/${concluido.capituloId}`)}>
                  Abrir capítulo
                </Botao>
              </>
            )
          )}
        </RodapeDialogo>
      </form>
    </Dialogo>
  );
}

// ---------- "Já processar depois de importar" ----------

function OpcaoProcessar({
  marcado,
  aoMarcar,
  pedirIdioma,
  idioma,
  aoEscolherIdioma,
  erroIdioma,
}: {
  marcado: boolean;
  aoMarcar: (marcado: boolean) => void;
  pedirIdioma: boolean;
  idioma: Idioma | null;
  aoEscolherIdioma: (idioma: Idioma) => void;
  erroIdioma: string | null;
}) {
  const idDica = useId();
  return (
    <div className="mt-5 rounded-2xl border border-borda bg-creme/70 px-4 py-3">
      <label className="flex cursor-pointer items-start gap-3">
        <input
          type="checkbox"
          checked={marcado}
          onChange={(e) => aoMarcar(e.target.checked)}
          aria-describedby={idDica}
          className="mt-0.5 size-[1.15rem] shrink-0 cursor-pointer accent-rosa-escuro"
        />
        <span>
          <span className="block font-medium text-espresso">Já processar depois de importar</span>
          <span id={idDica} className="mt-0.5 block text-[0.8rem] leading-relaxed text-cacau">
            Em seguida, eu leio o texto, traduzo, limpo as páginas e coloco a tradução. Você só acompanha.
          </span>
        </span>
      </label>
      {marcado && pedirIdioma && (
        <div className="mt-3 sm:pl-7.5">
          <p aria-hidden="true" className="mb-2 text-sm font-medium text-espresso">
            Em que idioma esta obra foi escrita?
          </p>
          <EscolhaIdioma valor={idioma} aoEscolher={aoEscolherIdioma} rotulo="Em que idioma esta obra foi escrita?" />
          {erroIdioma && (
            <p role="alert" className="mt-1.5 text-[0.8rem] font-medium text-rosa-escuro">
              {erroIdioma}
            </p>
          )}
        </div>
      )}
      {marcado && <ResumoProcessar />}
    </div>
  );
}

/** Uma linha: quem vai traduzir (o padrão) e o que será baixado na primeira vez. */
function ResumoProcessar() {
  const configuracao = useConfiguracaoIA();
  const modelo = useModeloLimpeza();
  const config = configuracao.data;
  if (!config) return null;
  const downloads = [
    config.motor === "local" && !config.local_baixado ? config.tamanho_local : null,
    modelo.data && !modelo.data.baixado ? modelo.data.tamanho : null,
  ].filter((t): t is string => t != null);
  const semChave = config.motor === "claude" && !config.configurada;
  return (
    <p className="mt-2.5 text-[0.75rem] leading-relaxed text-cacau sm:pl-7.5">
      <span aria-hidden="true" className="text-rosa-escuro">
        ⋆{" "}
      </span>
      Tradução com o {nomeDoMotor(config.motor)}
      {config.motor === "local" ? " (grátis)" : ""}.
      {semChave && " Falta colar a chave do Claude: no fim, eu mostro o que fazer."}
      {downloads.length > 0 && ` Na primeira vez, baixo ${downloads.join(" + ")} (uma vez só).`}
    </p>
  );
}

// ---------- Seletor "Arquivo ou pasta" / "Colar link" ----------

const MODOS: { valor: Modo; rotulo: string }[] = [
  { valor: "arquivo", rotulo: "Arquivo ou pasta" },
  { valor: "link", rotulo: "Colar link" },
];

function SeletorModo({ modo, aoMudar }: { modo: Modo; aoMudar: (modo: Modo) => void }) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);

  function aoTeclar(evento: KeyboardEvent<HTMLDivElement>) {
    if (evento.key !== "ArrowLeft" && evento.key !== "ArrowRight") return;
    evento.preventDefault();
    const atual = MODOS.findIndex((m) => m.valor === modo);
    const proximo = (atual + (evento.key === "ArrowRight" ? 1 : -1) + MODOS.length) % MODOS.length;
    aoMudar(MODOS[proximo].valor);
    refs.current[proximo]?.focus();
  }

  return (
    <div
      role="tablist"
      aria-label="Como importar"
      onKeyDown={aoTeclar}
      className="grid grid-cols-2 gap-1 rounded-full border border-borda bg-rosa-bebe p-1"
    >
      {MODOS.map((m, i) => {
        const ativo = m.valor === modo;
        return (
          <button
            key={m.valor}
            ref={(el) => {
              refs.current[i] = el;
            }}
            type="button"
            role="tab"
            id={`aba-${m.valor}`}
            aria-selected={ativo}
            aria-controls={`painel-${m.valor}`}
            tabIndex={ativo ? 0 : -1}
            onClick={() => aoMudar(m.valor)}
            className={
              "h-10 rounded-full text-sm font-medium transition-colors " +
              (ativo
                ? "bg-white text-espresso shadow-suave"
                : "text-cacau hover:bg-white/60 hover:text-espresso")
            }
          >
            {ativo && <span aria-hidden="true" className="mr-1 text-rosa-escuro">♡</span>}
            {m.rotulo}
          </button>
        );
      })}
    </div>
  );
}

// ---------- Escolha de arquivos (arrastar ou botões) ----------

function EscolherArquivos({
  selecao,
  aoEscolher,
  aoErro,
}: {
  selecao: Selecao | null;
  aoEscolher: (selecao: Selecao | null) => void;
  aoErro: (mensagem: string | null) => void;
}) {
  const [arrastando, setArrastando] = useState(false);
  const [lendo, setLendo] = useState(false);
  const inputArquivo = useRef<HTMLInputElement>(null);
  const inputPasta = useRef<HTMLInputElement>(null);

  function receber(lista: ArquivoParaEnviar[]) {
    const nova = montarSelecao(lista);
    if (!nova) {
      aoErro("Não encontrei nada que eu consiga abrir. Use CBZ, ZIP, PDF ou imagens (PNG, JPG, WEBP).");
      return;
    }
    aoErro(null);
    aoEscolher(nova);
  }

  async function aoSoltar(evento: DragEvent<HTMLDivElement>) {
    evento.preventDefault();
    setArrastando(false);
    // As entradas precisam ser lidas agora, antes de qualquer espera.
    const entradas = Array.from(evento.dataTransfer.items)
      .filter((item) => item.kind === "file")
      .map((item) => item.webkitGetAsEntry?.())
      .filter((e): e is FileSystemEntry => e != null);
    const arquivosSoltos = Array.from(evento.dataTransfer.files);

    if (entradas.length === 0) {
      receber(arquivosSoltos.map((arquivo) => ({ arquivo, caminho: arquivo.name })));
      return;
    }
    setLendo(true);
    try {
      const lista: ArquivoParaEnviar[] = [];
      for (const entrada of entradas) await percorrer(entrada, lista);
      receber(lista);
    } catch {
      aoErro("Não consegui ler o que foi solto aqui. Tente pelos botões abaixo.");
    } finally {
      setLendo(false);
    }
  }

  return (
    <div>
      <div
        onDragEnter={(e) => {
          e.preventDefault();
          setArrastando(true);
        }}
        onDragOver={(e) => {
          e.preventDefault();
          e.dataTransfer.dropEffect = "copy";
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setArrastando(false);
        }}
        onDrop={aoSoltar}
        className={
          "flex flex-col items-center rounded-cartao border-2 border-dashed px-5 py-6 text-center transition-colors " +
          (arrastando ? "border-rosa-escuro bg-rosa-bebe" : "border-peonia bg-white")
        }
      >
        {selecao ? (
          <ResumoSelecao selecao={selecao} aoLimpar={() => aoEscolher(null)} />
        ) : (
          <>
            <span className="flex size-12 items-center justify-center rounded-full bg-rosa-bebe text-rosa-escuro">
              <IconeEnviar tamanho={24} />
            </span>
            <p className="mt-3 font-medium text-espresso">
              {lendo ? "Lendo os arquivos…" : arrastando ? "Pode soltar aqui ♡" : "Arraste para cá um arquivo ou uma pasta"}
            </p>
            <p className="mt-1 text-[0.8rem] text-cacau">CBZ, ZIP, PDF ou imagens (PNG, JPG, WEBP)</p>
          </>
        )}

        <div className="mt-4 flex flex-wrap justify-center gap-2">
          <Botao variante="secundario" tamanho="sm" onClick={() => inputArquivo.current?.click()} disabled={lendo}>
            <IconeArquivo tamanho={17} />
            {selecao ? "Trocar arquivo" : "Escolher arquivo"}
          </Botao>
          <Botao variante="secundario" tamanho="sm" onClick={() => inputPasta.current?.click()} disabled={lendo}>
            <IconePasta tamanho={17} />
            {selecao ? "Trocar pasta" : "Escolher pasta"}
          </Botao>
        </div>
      </div>

      <input
        ref={inputArquivo}
        type="file"
        accept={ACCEPT}
        multiple
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(e) => {
          const arquivos = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (arquivos.length) receber(arquivos.map((arquivo) => ({ arquivo, caminho: arquivo.name })));
        }}
      />
      <input
        ref={inputPasta}
        type="file"
        multiple
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        {...{ webkitdirectory: "", directory: "" }}
        onChange={(e) => {
          const arquivos = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (arquivos.length) {
            receber(arquivos.map((arquivo) => ({ arquivo, caminho: arquivo.webkitRelativePath || arquivo.name })));
          }
        }}
      />
    </div>
  );
}

function ResumoSelecao({ selecao, aoLimpar }: { selecao: Selecao; aoLimpar: () => void }) {
  const Icone = selecao.icone === "pasta" ? IconePasta : IconeArquivo;
  return (
    <div className="flex w-full items-center gap-3 rounded-2xl bg-rosa-bebe/70 px-4 py-3 text-left">
      <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-white text-rosa-escuro">
        <Icone tamanho={22} />
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium text-espresso" title={selecao.titulo}>
          {selecao.titulo}
        </p>
        <p className="truncate text-[0.8rem] text-cacau" title={selecao.detalhe}>
          {selecao.detalhe}
        </p>
      </div>
      <button
        type="button"
        onClick={aoLimpar}
        aria-label="Tirar o que foi escolhido"
        className="inline-flex size-9 shrink-0 items-center justify-center rounded-full text-cacau hover:bg-white hover:text-rosa-escuro"
      >
        <IconeFechar tamanho={16} />
      </button>
    </div>
  );
}

// ---------- Andamento (envio, organização, download) ----------

function PainelAndamento({ fase, progresso, tarefa }: { fase: Fase; progresso: number; tarefa: Tarefa | null }) {
  let texto: string;
  let fracao: number | null = null;

  if (fase === "enviando") {
    texto = `Enviando os arquivos… ${Math.round(progresso * 100)}%`;
    fracao = progresso;
  } else if (fase === "organizando") {
    texto = "Organizando as páginas…";
  } else {
    texto = tarefa?.etapa || "Começando…";
    if (tarefa?.total) fracao = tarefa.feito / tarefa.total;
  }

  return (
    <div className="flex flex-col items-center py-4 text-center">
      <Mascote humor="pensando" tamanho={88} pulando />
      <p role="status" aria-live="polite" className="mt-3 font-medium text-espresso">
        {texto}
      </p>
      <div className="mt-4 w-full max-w-sm">
        <BarraProgresso fracao={fracao} rotulo={texto} />
      </div>
      <p className="mt-3 text-[0.8rem] text-cacau">
        {fase === "enviando" && "Não feche esta janela enquanto envia."}
        {fase === "organizando" && "Quase lá! Isso pode levar alguns segundos."}
        {fase === "baixando" && "Baixar pela internet pode demorar um pouquinho."}
      </p>
    </div>
  );
}

function PainelConcluido({ aviso }: { aviso: string }) {
  return (
    <div className="flex flex-col items-center py-2 text-center">
      <Mascote humor="feliz" tamanho={84} />
      <p role="status" className="mt-3 font-titulo text-[1.7rem] leading-tight font-semibold text-espresso italic">
        Capítulo importado! <span aria-hidden="true">( ˶ᵔ ᵕ ᵔ˶ )</span>
      </p>
      {/* Balão amarelo-estrela com o recado */}
      <div className="relative mt-4 w-full rounded-2xl border border-estrela bg-estrela/45 px-4 py-3 text-left text-sm leading-relaxed text-espresso">
        <span
          aria-hidden="true"
          className="absolute -top-2 left-1/2 size-4 -translate-x-1/2 rotate-45 border-t border-l border-estrela bg-[#fbf3cf]"
        />
        <p className="relative">
          <span className="font-medium">Só um recadinho:</span> {aviso}
        </p>
      </div>
      <p className="mt-3 text-[0.8rem] text-cacau">Abra o capítulo para conferir as páginas.</p>
    </div>
  );
}

// ---------- Auxiliares ----------

function extensao(nome: string): string {
  const i = nome.lastIndexOf(".");
  return i >= 0 ? nome.slice(i).toLowerCase() : "";
}

function oculto(caminho: string): boolean {
  return caminho.split("/").some((parte) => parte.startsWith(".") || parte === "__MACOSX");
}

/** Organiza o que foi escolhido e descreve em português ("38 imagens da pasta X"). */
function montarSelecao(lista: ArquivoParaEnviar[]): Selecao | null {
  const veioDePasta = lista.some((item) => item.caminho.includes("/"));

  if (veioDePasta) {
    const imagens = lista.filter(
      (item) => !oculto(item.caminho) && EXTENSOES_IMAGEM.includes(extensao(item.caminho)),
    );
    if (imagens.length === 0) return null;
    const pastas = new Set(imagens.map((item) => item.caminho.split("/")[0]));
    const nomePasta = [...pastas][0];
    const ignorados = lista.length - imagens.length;
    const total = imagens.reduce((soma, item) => soma + item.arquivo.size, 0);
    return {
      arquivos: imagens,
      icone: "pasta",
      titulo:
        pastas.size === 1
          ? `${imagens.length} ${imagens.length === 1 ? "imagem" : "imagens"} da pasta “${nomePasta}”`
          : `${imagens.length} imagens de ${pastas.size} pastas`,
      detalhe:
        formatarTamanho(total) +
        (ignorados > 0 ? ` · ${ignorados} ${ignorados === 1 ? "arquivo que não é imagem ficou" : "arquivos que não são imagens ficaram"} de fora` : ""),
    };
  }

  const validos = lista.filter((item) => EXTENSOES_ACEITAS.includes(extensao(item.caminho)));
  if (validos.length === 0) return null;
  const total = validos.reduce((soma, item) => soma + item.arquivo.size, 0);

  if (validos.length === 1) {
    return { arquivos: validos, icone: "arquivo", titulo: validos[0].caminho, detalhe: formatarTamanho(total) };
  }
  const todasImagens = validos.every((item) => EXTENSOES_IMAGEM.includes(extensao(item.caminho)));
  const nomes = validos.slice(0, 2).map((item) => item.caminho).join(", ");
  const resto = validos.length - 2;
  return {
    arquivos: validos,
    icone: "arquivo",
    titulo: `${validos.length} ${todasImagens ? "imagens" : "arquivos"}`,
    detalhe: `${nomes}${resto > 0 ? ` e mais ${resto}` : ""} · ${formatarTamanho(total)}`,
  };
}

function lerArquivo(entrada: FileSystemFileEntry): Promise<File> {
  return new Promise((resolver, rejeitar) => entrada.file(resolver, rejeitar));
}

async function lerPasta(pasta: FileSystemDirectoryEntry): Promise<FileSystemEntry[]> {
  const leitor = pasta.createReader();
  const todas: FileSystemEntry[] = [];
  // readEntries devolve em lotes; repete até vir vazio.
  for (;;) {
    const lote = await new Promise<FileSystemEntry[]>((resolver, rejeitar) => leitor.readEntries(resolver, rejeitar));
    if (lote.length === 0) return todas;
    todas.push(...lote);
  }
}

async function percorrer(entrada: FileSystemEntry, saida: ArquivoParaEnviar[]): Promise<void> {
  if (entrada.isFile) {
    const arquivo = await lerArquivo(entrada as FileSystemFileEntry);
    saida.push({ arquivo, caminho: entrada.fullPath.replace(/^\/+/, "") || arquivo.name });
  } else if (entrada.isDirectory) {
    for (const filha of await lerPasta(entrada as FileSystemDirectoryEntry)) await percorrer(filha, saida);
  }
}


import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ErroApi, mensagemDeErro } from "../api/cliente";
import { useApagarTermo, useCorrigirTermo, useCriarTermo, useGlossario, useObra } from "../api/consultas";
import type { Idioma, Termo } from "../api/tipos";
import { Botao, BotaoIcone, classesBotao } from "../components/Botao";
import { CampoTexto, classesEntrada } from "../components/Campo";
import { AvisoErro } from "../components/Dialogo";
import { DialogoConfirmar } from "../components/DialogoConfirmar";
import { Carregando, EstadoComMascote, EstadoErro } from "../components/Estados";
import { IconeLapis, IconeLixeira, IconeMais, IconeVoltar, IconeVisto } from "../components/Icones";
import { Layout, TituloSecao } from "../components/Layout";
import { plural } from "../utils/formatar";
import { useTituloDaAba } from "../utils/useTituloDaAba";

const LIMITE_TERMO = 200;
const LIMITE_OBSERVACAO = 500;

/** Exemplos para os campos vazios, no idioma da obra. */
const EXEMPLOS: Record<Idioma | "nenhum", { original: string; traducao: string }> = {
  ja: { original: "Ex.: 田中先輩", traducao: "Ex.: veterano Tanaka" },
  ko: { original: "Ex.: 김민수", traducao: "Ex.: Kim Minsu" },
  zh: { original: "Ex.: 李明", traducao: "Ex.: Li Ming" },
  en: { original: "Ex.: Hunter Guild", traducao: "Ex.: Guilda dos Caçadores" },
  nenhum: { original: "Ex.: um nome", traducao: "Ex.: como fica em PT" },
};

/**
 * Glossário da obra: nomes e termos que ficam iguais em todos os capítulos (os dois tradutores usam).
 * O Claude sugere termos ao traduzir ("sugerido pela IA") e a usuária confere, corrige ou apaga.
 */
export function Glossario() {
  const id = Number(useParams().id);
  const obra = useObra(id);
  const glossario = useGlossario(id);
  useTituloDaAba(obra.data ? `Glossário · ${obra.data.titulo}` : "Glossário");

  const erro = obra.error ?? glossario.error;
  const naoExiste = erro instanceof ErroApi && [404, 422].includes(erro.status);

  return (
    <Layout>
      <Link
        to={obra.data ? `/obras/${id}` : "/"}
        className="inline-flex max-w-full items-center gap-1.5 rounded-full py-1 pr-3 text-sm text-cacau transition-colors hover:text-rosa-escuro"
      >
        <IconeVoltar tamanho={16} className="shrink-0" />
        <span className="truncate">{obra.data?.titulo ?? "Voltar"}</span>
      </Link>

      {(obra.isPending || glossario.isPending) && !erro && <Carregando texto="Abrindo o glossário…" />}

      {erro != null && (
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
            <EstadoErro
              erro={erro}
              aoTentarDeNovo={() => {
                obra.refetch();
                glossario.refetch();
              }}
            />
          )}
        </div>
      )}

      {obra.data && glossario.data && (
        <ConteudoGlossario obraId={id} idioma={obra.data.idioma_original} termos={glossario.data} />
      )}
    </Layout>
  );
}

function ConteudoGlossario({ obraId, idioma, termos }: { obraId: number; idioma: Idioma | null; termos: Termo[] }) {
  const apagar = useApagarTermo(obraId);
  const [paraApagar, setParaApagar] = useState<Termo | null>(null);
  const [busca, setBusca] = useState("");
  const [soSugeridos, setSoSugeridos] = useState(false);
  const idBusca = useId();

  const sugeridos = termos.filter((t) => t.origem === "ia").length;
  // Sem sugestões, o filtro "só sugeridos" deixa de fazer sentido.
  const filtrandoSugeridos = soSugeridos && sugeridos > 0;
  const procura = busca.trim().toLocaleLowerCase("pt-BR");
  const visiveis = termos.filter(
    (t) =>
      (!filtrandoSugeridos || t.origem === "ia") &&
      (!procura ||
        [t.original, t.traducao, t.observacao].some((campo) => campo.toLocaleLowerCase("pt-BR").includes(procura))),
  );

  return (
    <>
      <div className="mt-4">
        <TituloSecao como="h1">Glossário</TituloSecao>
        <p className="mt-2 max-w-2xl text-cacau">
          Nomes e termos que devem ficar sempre iguais em todos os capítulos. Os dois tradutores (o Claude e o do computador) seguem esta lista toda vez que traduzem.
        </p>
      </div>

      {sugeridos > 0 && (
        <p className="mt-5 flex max-w-3xl gap-2.5 rounded-cartao border border-lavanda bg-lavanda/50 px-4 py-3 text-sm text-espresso">
          <span aria-hidden="true">✦</span>
          <span>
            A IA sugeriu {plural(sugeridos, "termo", "termos")} ao traduzir. Confira: se estiver certo, toque em{" "}
            <strong className="font-medium">Está certo</strong>; se não, corrija ou apague.
          </span>
        </p>
      )}

      <FormularioNovo obraId={obraId} idioma={idioma} />

      <section className="mt-10" aria-labelledby="titulo-termos">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="titulo-termos" className="font-titulo text-[1.7rem] leading-tight font-semibold text-espresso italic">
            <span className="marca-texto">Termos</span>
            <span className="ml-2 font-sans text-sm font-normal text-cacau not-italic">
              {plural(termos.length, "termo", "termos")}
            </span>
          </h2>

          {termos.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              {sugeridos > 0 && (
                <div role="group" aria-label="Mostrar" className="flex rounded-full border border-borda bg-white p-0.5">
                  {[
                    { valor: false, rotulo: "Todos" },
                    { valor: true, rotulo: `Sugeridos pela IA (${sugeridos})` },
                  ].map((opcao) => (
                    <button
                      key={String(opcao.valor)}
                      type="button"
                      aria-pressed={filtrandoSugeridos === opcao.valor}
                      onClick={() => setSoSugeridos(opcao.valor)}
                      className={
                        "h-8 rounded-full px-3 text-sm transition-colors " +
                        (filtrandoSugeridos === opcao.valor
                          ? "bg-peonia font-medium text-espresso"
                          : "text-cacau hover:bg-rosa-bebe hover:text-espresso")
                      }
                    >
                      {opcao.rotulo}
                    </button>
                  ))}
                </div>
              )}
              {termos.length > 6 && (
                <>
                  <label htmlFor={idBusca} className="sr-only">
                    Procurar no glossário
                  </label>
                  <input
                    id={idBusca}
                    type="search"
                    value={busca}
                    onChange={(e) => setBusca(e.target.value)}
                    placeholder="Procurar…"
                    className={`${classesEntrada} h-9 w-44 px-3.5 py-1 text-sm`}
                  />
                </>
              )}
            </div>
          )}
        </div>

        {termos.length === 0 ? (
          <div className="mt-6">
            <EstadoComMascote
              humor="feliz"
              titulo="Nenhum termo ainda"
              etiqueta="caderninho novo"
              tamanhoMascote={108}
            >
              <p>
                Adicione aqui os nomes de personagens, lugares e golpes especiais, e eles saem sempre iguais. Quando o Claude
                traduz, ele também anota sugestões aqui para você conferir ♡
              </p>
            </EstadoComMascote>
          </div>
        ) : visiveis.length === 0 ? (
          <p role="status" className="mt-6 rounded-cartao border border-dashed border-peonia bg-white/70 px-5 py-6 text-center text-cacau">
            Nenhum termo encontrado{procura ? ` para “${busca.trim()}”` : ""}.
          </p>
        ) : (
          <ul className="mt-5 grid gap-2.5">
            {visiveis.map((termo) => (
              <ItemTermo
                key={termo.id}
                termo={termo}
                obraId={obraId}
                idioma={idioma}
                aoApagar={() => {
                  apagar.reset();
                  setParaApagar(termo);
                }}
              />
            ))}
          </ul>
        )}
      </section>

      <DialogoConfirmar
        aberto={paraApagar !== null}
        aoFechar={() => setParaApagar(null)}
        titulo="Apagar este termo?"
        textoConfirmar="Apagar termo"
        ocupado={apagar.isPending}
        erro={apagar.error}
        aoConfirmar={() => {
          if (paraApagar) apagar.mutate(paraApagar, { onSuccess: () => setParaApagar(null) });
        }}
      >
        {paraApagar && (
          <p>
            <strong className="font-medium text-espresso">{paraApagar.original}</strong> →{" "}
            <strong className="font-medium text-espresso">{paraApagar.traducao}</strong> vai sair do glossário. As
            traduções já feitas não mudam.
          </p>
        )}
      </DialogoConfirmar>
    </>
  );
}

// ---------- Adicionar termo ----------

interface Rascunho {
  original: string;
  traducao: string;
  observacao: string;
}

/** Confere os campos; devolve as mensagens de problema (vazio = tudo certo). */
function conferir(r: Rascunho): Partial<Record<keyof Rascunho, string>> {
  const problemas: Partial<Record<keyof Rascunho, string>> = {};
  if (!r.original.trim()) problemas.original = "Escreva o termo como aparece no original.";
  if (!r.traducao.trim()) problemas.traducao = "Escreva como ele deve ficar em português.";
  return problemas;
}

function FormularioNovo({ obraId, idioma }: { obraId: number; idioma: Idioma | null }) {
  const criar = useCriarTermo(obraId);
  const vazio: Rascunho = { original: "", traducao: "", observacao: "" };
  const [rascunho, setRascunho] = useState<Rascunho>(vazio);
  const [tocado, setTocado] = useState(false);
  const [adicionado, setAdicionado] = useState<string | null>(null);
  const primeiro = useRef<HTMLInputElement>(null);
  const id = useId();
  const problemas = tocado ? conferir(rascunho) : {};
  const exemplo = EXEMPLOS[idioma ?? "nenhum"];

  useEffect(() => {
    if (!adicionado) return;
    const relogio = setTimeout(() => setAdicionado(null), 3000);
    return () => clearTimeout(relogio);
  }, [adicionado]);

  function mudar(campo: keyof Rascunho, valor: string) {
    setRascunho((r) => ({ ...r, [campo]: valor }));
    if (criar.isError) criar.reset();
  }

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    setTocado(true);
    if (Object.keys(conferir(rascunho)).length > 0) return;
    criar.mutate(
      {
        original: rascunho.original.trim(),
        traducao: rascunho.traducao.trim(),
        observacao: rascunho.observacao.trim(),
      },
      {
        onSuccess: (termo) => {
          setRascunho(vazio);
          setTocado(false);
          setAdicionado(termo.original);
          primeiro.current?.focus();
        },
      },
    );
  }

  return (
    <form
      onSubmit={enviar}
      noValidate
      aria-labelledby={`${id}-titulo`}
      className="mt-7 max-w-4xl rounded-cartao border border-borda bg-white px-5 py-5 shadow-suave sm:px-6"
    >
      <h2 id={`${id}-titulo`} className="flex items-center gap-2 font-medium text-espresso">
        <IconeMais tamanho={18} className="text-rosa-escuro" />
        Adicionar termo
      </h2>
      <div className="mt-3 grid gap-3 md:grid-cols-[1fr_1fr_1.3fr]">
        <CampoTexto
          ref={primeiro}
          id={`${id}-original`}
          rotulo="Original"
          lang={idioma ?? undefined}
          value={rascunho.original}
          onChange={(e) => mudar("original", e.target.value)}
          placeholder={exemplo.original}
          maxLength={LIMITE_TERMO}
          autoComplete="off"
          erro={problemas.original}
        />
        <CampoTexto
          id={`${id}-traducao`}
          rotulo="Em português"
          value={rascunho.traducao}
          onChange={(e) => mudar("traducao", e.target.value)}
          placeholder={exemplo.traducao}
          maxLength={LIMITE_TERMO}
          autoComplete="off"
          erro={problemas.traducao}
        />
        <CampoTexto
          id={`${id}-observacao`}
          rotulo="Observação"
          opcional
          value={rascunho.observacao}
          onChange={(e) => mudar("observacao", e.target.value)}
          placeholder="Ex.: protagonista"
          maxLength={LIMITE_OBSERVACAO}
          autoComplete="off"
        />
      </div>
      {criar.isError && <AvisoErro>{mensagemDeErro(criar.error)}</AvisoErro>}
      <div className="mt-4 flex flex-wrap items-center justify-end gap-3">
        <span aria-live="polite" className="text-sm text-rosa-escuro">
          {adicionado ? `“${adicionado}” entrou no glossário ♡` : ""}
        </span>
        <Botao variante="primario" type="submit" disabled={criar.isPending}>
          <IconeMais tamanho={18} />
          {criar.isPending ? "Adicionando…" : "Adicionar"}
        </Botao>
      </div>
    </form>
  );
}

// ---------- Cada termo ----------

function ItemTermo({
  termo,
  obraId,
  idioma,
  aoApagar,
}: {
  termo: Termo;
  obraId: number;
  idioma: Idioma | null;
  aoApagar: () => void;
}) {
  const corrigir = useCorrigirTermo(obraId);
  const [editando, setEditando] = useState(false);
  const botaoEditar = useRef<HTMLButtonElement>(null);
  const sugerido = termo.origem === "ia";

  if (editando) {
    return (
      <li className="animate-aparecer rounded-2xl border border-rosa-escuro bg-white p-3.5 ring-3 ring-rosa-bebe">
        <EdicaoTermo
          termo={termo}
          idioma={idioma}
          ocupado={corrigir.isPending}
          erro={corrigir.isError ? mensagemDeErro(corrigir.error) : null}
          aoCancelar={() => {
            corrigir.reset();
            setEditando(false);
            requestAnimationFrame(() => botaoEditar.current?.focus());
          }}
          aoSalvar={(correcao) =>
            corrigir.mutate(
              { termo, correcao },
              {
                onSuccess: () => {
                  setEditando(false);
                  requestAnimationFrame(() => botaoEditar.current?.focus());
                },
              },
            )
          }
        />
      </li>
    );
  }

  return (
    <li
      className={
        "flex items-center gap-2 rounded-2xl border bg-white py-2.5 pr-2 pl-4 transition-colors sm:gap-3 sm:py-3 " +
        (sugerido ? "border-lavanda hover:border-peonia" : "border-borda hover:border-peonia")
      }
    >
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span lang={idioma ?? undefined} className="font-medium break-words text-espresso">
            {termo.original}
          </span>
          <span aria-hidden="true" className="text-rosa-escuro">
            →
          </span>
          <span className="sr-only">em português:</span>
          <span className="break-words text-espresso">{termo.traducao}</span>
          {sugerido && (
            <span className="ml-1 inline-flex -rotate-1 items-center gap-1 rounded-full border-2 border-white bg-lavanda px-2 py-0.5 text-[0.7rem] font-medium text-espresso shadow-suave">
              <span aria-hidden="true">✦</span>
              sugerido pela IA
            </span>
          )}
        </p>
        {termo.observacao && <p className="mt-0.5 text-sm break-words text-cacau">{termo.observacao}</p>}
        {corrigir.isError && (
          <p role="alert" className="mt-1 text-[0.8rem] text-rosa-escuro">
            Não salvou: {mensagemDeErro(corrigir.error)}
          </p>
        )}
      </div>

      <div className="flex shrink-0 items-center gap-0.5 sm:gap-1">
        {sugerido && (
          <Botao
            variante="fantasma"
            tamanho="sm"
            disabled={corrigir.isPending}
            // Salvar sem mudar nada marca o termo como revisado ("usuaria").
            onClick={() => corrigir.mutate({ termo, correcao: { traducao: termo.traducao } })}
            aria-label={`Está certo: ${termo.original} → ${termo.traducao}`}
            title="Está certo (tira o selo de sugestão)"
          >
            <IconeVisto tamanho={16} />
            <span className="sr-only sm:not-sr-only">{corrigir.isPending ? "Salvando…" : "Está certo"}</span>
          </Botao>
        )}
        <BotaoIcone
          ref={botaoEditar}
          aria-label={`Editar o termo ${termo.original}`}
          title="Editar"
          onClick={() => {
            corrigir.reset();
            setEditando(true);
          }}
        >
          <IconeLapis tamanho={17} />
        </BotaoIcone>
        <BotaoIcone aria-label={`Apagar o termo ${termo.original}`} title="Apagar" onClick={aoApagar}>
          <IconeLixeira tamanho={17} />
        </BotaoIcone>
      </div>
    </li>
  );
}

function EdicaoTermo({
  termo,
  idioma,
  ocupado,
  erro,
  aoCancelar,
  aoSalvar,
}: {
  termo: Termo;
  idioma: Idioma | null;
  ocupado: boolean;
  erro: string | null;
  aoCancelar: () => void;
  aoSalvar: (correcao: { original?: string; traducao?: string; observacao?: string }) => void;
}) {
  const [rascunho, setRascunho] = useState<Rascunho>({
    original: termo.original,
    traducao: termo.traducao,
    observacao: termo.observacao,
  });
  const [tocado, setTocado] = useState(false);
  const id = useId();
  const problemas = tocado ? conferir(rascunho) : {};

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    setTocado(true);
    if (Object.keys(conferir(rascunho)).length > 0) return;
    // Manda só o que mudou.
    const correcao: { original?: string; traducao?: string; observacao?: string } = {};
    (["original", "traducao", "observacao"] as const).forEach((campo) => {
      const novo = rascunho[campo].trim();
      if (novo !== termo[campo]) correcao[campo] = novo;
    });
    if (Object.keys(correcao).length === 0) {
      // Nada mudou: vale como "revisado" se era sugestão da IA.
      if (termo.origem === "ia") aoSalvar({ traducao: termo.traducao });
      else aoCancelar();
      return;
    }
    aoSalvar(correcao);
  }

  return (
    <form
      onSubmit={enviar}
      noValidate
      aria-label={`Editar o termo ${termo.original}`}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          aoCancelar();
        }
      }}
    >
      <div className="grid gap-3 md:grid-cols-[1fr_1fr_1.3fr]">
        <CampoTexto
          id={`${id}-original`}
          rotulo="Original"
          lang={idioma ?? undefined}
          value={rascunho.original}
          onChange={(e) => setRascunho((r) => ({ ...r, original: e.target.value }))}
          maxLength={LIMITE_TERMO}
          autoComplete="off"
          erro={problemas.original}
          autoFocus
        />
        <CampoTexto
          id={`${id}-traducao`}
          rotulo="Em português"
          value={rascunho.traducao}
          onChange={(e) => setRascunho((r) => ({ ...r, traducao: e.target.value }))}
          maxLength={LIMITE_TERMO}
          autoComplete="off"
          erro={problemas.traducao}
        />
        <CampoTexto
          id={`${id}-observacao`}
          rotulo="Observação"
          opcional
          value={rascunho.observacao}
          onChange={(e) => setRascunho((r) => ({ ...r, observacao: e.target.value }))}
          maxLength={LIMITE_OBSERVACAO}
          autoComplete="off"
        />
      </div>
      {erro && <AvisoErro>{erro}</AvisoErro>}
      <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
        <span className="mr-auto text-[0.75rem] text-cacau">Esc cancela.</span>
        <Botao variante="secundario" tamanho="sm" onClick={aoCancelar} disabled={ocupado}>
          Cancelar
        </Botao>
        <Botao variante="primario" tamanho="sm" type="submit" disabled={ocupado}>
          {ocupado ? "Salvando…" : "Salvar"}
        </Botao>
      </div>
    </form>
  );
}

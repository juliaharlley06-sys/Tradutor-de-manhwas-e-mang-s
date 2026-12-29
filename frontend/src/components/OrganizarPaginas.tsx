// Janela "Organizar páginas": muda páginas de lugar num capítulo que veio com o arquivo embaralhado.
// Dois caminhos: arrastar a miniatura ou, para levar longe, clicar nela e dizer depois de qual página ela vem.
// Nada é gravado até "Salvar a ordem nova". Os números são sempre a posição na lista, nunca `Pagina.ordem`.
import { memo, useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode, type Ref } from "react";
import { ErroApi, mensagemDeErro } from "../api/cliente";
import { useCapitulo, useOrdenarPaginas } from "../api/consultas";
import type { CapituloResumo, Pagina } from "../api/tipos";
import { nomeDoCapitulo, plural } from "../utils/formatar";
import { adaptar, mover } from "../utils/ordemDasPaginas";
import { semAnimacao } from "../utils/semAnimacao";
import { useArrastar, type Alvo } from "../utils/useArrastar";
import { Botao, BotaoIcone } from "./Botao";
import { classesEntrada } from "./Campo";
import { Dialogo } from "./Dialogo";
import { Carregando, EstadoErro } from "./Estados";
import { IconeDesfazer, IconeFechar, IconeLupa } from "./Icones";
import { Mascote, type HumorMascote } from "./Mascote";
import { VerPagina } from "./VerPagina";

interface PropsOrganizar {
  /** null = janela fechada. */
  capitulo: CapituloResumo | null;
  obraId: number;
  aoFechar: () => void;
  /** A ordem nova foi gravada (feche a janela e dê o sinal de que deu certo). */
  aoSalvar: () => void;
}

export function OrganizarPaginas({ capitulo, ...resto }: PropsOrganizar) {
  // Só existe enquanto está aberta: cada vez começa do zero, com as páginas buscadas na hora.
  return capitulo && <Janela key={capitulo.id} capitulo={capitulo} {...resto} />;
}

interface Organizacao {
  /** As páginas como estão gravadas. */
  paginas: Pagina[];
  /** A ordem na tela (ids). */
  ordem: number[];
  /** Os movimentos, para desfazer um por um: qual página andou e como a ordem estava antes. */
  passos: { id: number; antes: number[] }[];
}

const ids = (paginas: Pagina[]) => paginas.map((p) => p.id);

/** Celular ou tablet: ali o dedo rola a grade, não arrasta as páginas. */
const noToque = () => matchMedia("(pointer: coarse)").matches;

/** Ao salvar: as páginas do capítulo mudaram enquanto ela organizava (a fila tirou uma de créditos, por exemplo). */
const paginasMudaram = (erro: unknown) => erro instanceof ErroApi && erro.status === 409;

function Janela({ capitulo, obraId, aoFechar, aoSalvar }: PropsOrganizar & { capitulo: CapituloResumo }) {
  const consulta = useCapitulo(capitulo.id, true);
  const salvar = useOrdenarPaginas(capitulo.id, obraId);
  const [estado, setEstado] = useState<Organizacao | null>(null);
  const [escolhida, setEscolhida] = useState<{ id: number; peloMouse: boolean } | null>(null);
  /** Página aberta em tamanho grande. */
  const [vendo, setVendo] = useState<number | null>(null);
  /** A página em que o teclado está (só ela entra no Tab; as setas andam pelas outras). */
  const [atual, setAtual] = useState<number | null>(null);
  /** O último movimento, em palavras (na barrinha e para leitores de tela). */
  const [feito, setFeito] = useState("");
  /** Pediu para fechar com mudanças por salvar. */
  const [saindo, setSaindo] = useState(false);
  const rolagem = useRef<HTMLDivElement>(null);
  const campo = useRef<HTMLInputElement>(null);
  const botaoSalvar = useRef<HTMLButtonElement>(null);
  const idAjuda = useId();

  // As páginas são copiadas uma vez: se a fila mexer no capítulo enquanto ela organiza, a grade não pula.
  if (!estado && consulta.isSuccess && consulta.isFetchedAfterMount) {
    const { paginas } = consulta.data;
    setEstado({ paginas, ordem: ids(paginas), passos: [] });
  }

  const { arraste, fantasma, aoPressionar } = useArrastar(rolagem, (id, lugar) => colocar(id, lugar));

  // Quando as páginas chegam, o teclado já começa na primeira (as setas andam a partir dela).
  const chegou = estado !== null;
  useLayoutEffect(() => {
    if (chegou) rolagem.current?.querySelector("button")?.focus();
  }, [chegou]);

  // Depois de um movimento, a página que andou fica à vista, com o foco e um brilho rápido.
  const mostrar = useRef<{ id: number; foco: boolean } | null>(null);
  useLayoutEffect(() => {
    const area = rolagem.current;
    const pedido = mostrar.current;
    if (!area || !pedido) return;
    mostrar.current = null;
    const cartao = area.querySelector<HTMLElement>(`[data-cartao="${pedido.id}"]`);
    if (!cartao) return;
    if (pedido.foco) cartao.querySelector("button")?.focus({ preventScroll: true });
    const { top, bottom } = cartao.getBoundingClientRect();
    const vista = area.getBoundingClientRect();
    if (top < vista.top || bottom > vista.bottom) {
      const ateOMeio = (top + bottom - vista.top - vista.bottom) / 2;
      area.scrollBy({ top: ateOMeio, behavior: semAnimacao() ? "auto" : "smooth" });
    }
    if (!semAnimacao()) {
      cartao.animate([{ boxShadow: "0 0 0 8px var(--color-peonia)" }, { boxShadow: "0 0 0 0 transparent" }], {
        duration: 1400,
        easing: "ease-out",
      });
    }
  });

  // Enquanto salva, a janela fica parada e sem foco. Se não deu certo, o teclado volta para o botão.
  useEffect(() => {
    if (salvar.isError) botaoSalvar.current?.focus();
  }, [salvar.isError]);

  if (!estado) {
    return (
      <Moldura capitulo={capitulo} aoFechar={aoFechar}>
        <div className="flex flex-1 items-center justify-center overflow-y-auto p-6">
          {consulta.isError && !consulta.isFetching ? (
            <EstadoErro erro={consulta.error} aoTentarDeNovo={() => consulta.refetch()} />
          ) : (
            <Carregando texto="Abrindo as páginas…" />
          )}
        </div>
      </Moldura>
    );
  }

  const { paginas, ordem, passos } = estado;
  const total = ordem.length;
  if (total < 2) {
    return (
      <Moldura capitulo={capitulo} aoFechar={aoFechar}>
        <div className="flex flex-1 flex-col items-center justify-center p-6 text-center">
          <Mascote humor="feliz" tamanho={104} pulando />
          <p className="mt-3 font-titulo text-[1.85rem] leading-tight font-semibold italic">Nada para organizar</p>
          <p className="mt-2 text-[0.95rem] text-cacau">
            {total === 1 ? "Este capítulo tem uma página só ♡" : "Este capítulo não tem páginas."}
          </p>
          <Botao variante="primario" className="mt-6" onClick={aoFechar} autoFocus>
            Fechar
          </Botao>
        </div>
      </Moldura>
    );
  }

  const porId = new Map(paginas.map((p) => [p.id, p]));
  const lugarDeAntes = new Map(paginas.map((p, i) => [p.id, i]));
  const naOrdem = ordem.map((id) => porId.get(id)!);
  const numero = (id: number) => ordem.indexOf(id) + 1;
  // Só as que ela levou: as outras só escorregaram para dar lugar. Uma que foi e voltou não conta.
  const levadas = new Set(passos.map((p) => p.id).filter((id) => lugarDeAntes.get(id) !== ordem.indexOf(id)));
  const mudou = levadas.size > 0;
  const noTeclado = atual !== null && ordem.includes(atual) ? atual : ordem[0];

  /** Limpa a barrinha antes de uma ação nova. */
  function recomecar() {
    setEscolhida(null);
    setSaindo(false);
    if (salvar.isError) salvar.reset();
  }

  /** Como fica com mais um movimento (o mesmo estado, se a página já está nesse lugar). */
  function movendo(id: number, lugar: number): Organizacao {
    const nova = mover(ordem, id, lugar);
    return nova === ordem ? estado! : { paginas, ordem: nova, passos: [...passos, { id, antes: ordem }] };
  }

  function colocar(id: number, lugar: number) {
    const novo = movendo(id, lugar);
    if (novo === estado) return;
    recomecar();
    setEstado(novo);
    setFeito(`A página ${numero(id)} agora é a ${novo.ordem.indexOf(id) + 1}.`);
    setAtual(id);
    mostrar.current = { id, foco: true };
  }

  function desfazer() {
    const ultimo = passos.at(-1);
    if (!ultimo) return;
    recomecar();
    setEstado({ paginas, ordem: ultimo.antes, passos: passos.slice(0, -1) });
    setFeito(`Desfeito: a página ${numero(ultimo.id)} voltou a ser a ${ultimo.antes.indexOf(ultimo.id) + 1}.`);
    setAtual(ultimo.id);
    // Sem mais nada para desfazer, o botão desliga: o foco vai para a página.
    mostrar.current = { id: ultimo.id, foco: passos.length === 1 };
  }

  function escolher(id: number, peloMouse: boolean) {
    recomecar();
    setFeito("");
    setAtual(id);
    if (escolhida?.id !== id) setEscolhida({ id, peloMouse }); // clicar de novo larga
  }

  function largar() {
    if (escolhida) focar(escolhida.id);
    setEscolhida(null);
  }

  function focar(id: number) {
    setAtual(id);
    rolagem.current?.querySelector<HTMLElement>(`[data-cartao="${id}"] button`)?.focus();
  }

  function gravar() {
    // Escreveu o número e veio direto salvar, sem clicar em "Colocar"? A página vai para o lugar junto.
    const digitado = escolhida && campo.current?.value;
    if (Number(digitado) > total) return campo.current?.focus(); // o recado já está na barrinha
    const novo = escolhida && digitado ? movendo(escolhida.id, Number(digitado)) : estado!;
    setEstado(novo);
    setEscolhida(null);
    setSaindo(false);
    salvar.mutate(novo.ordem, {
      onSuccess: aoSalvar,
      onError: async (erro) => {
        if (!paginasMudaram(erro)) return;
        // Busca as páginas de agora e mantém o que ela já tinha arrumado.
        const { data } = await consulta.refetch();
        if (!data) return;
        const agora = ids(data.paginas);
        setEstado({
          paginas: data.paginas,
          ordem: adaptar(novo.ordem, agora),
          passos: novo.passos
            .filter((p) => agora.includes(p.id))
            .map((p) => ({ id: p.id, antes: adaptar(p.antes, agora) })),
        });
      },
    });
  }

  function tentarFechar() {
    if (mudou) {
      setEscolhida(null);
      setSaindo(true);
    } else aoFechar();
  }

  function teclarNaGrade(e: KeyboardEvent<HTMLOListElement>) {
    const i = ordem.indexOf(noTeclado);
    const colunas = getComputedStyle(e.currentTarget).gridTemplateColumns.split(" ").length;
    const setas: Record<string, number> = {
      ArrowLeft: -1,
      ArrowRight: 1,
      ArrowUp: -colunas,
      ArrowDown: colunas,
      Home: -total,
      End: total,
    };
    const passo = setas[e.key];
    if (passo && !e.altKey && !e.shiftKey) {
      e.preventDefault();
      const destino = Math.min(total - 1, Math.max(0, i + passo));
      if (e.ctrlKey || e.metaKey) colocar(noTeclado, passo > 0 ? destino + 1 : destino);
      else focar(ordem[destino]);
    } else if (escolhida && /^\d$/.test(e.key)) {
      campo.current?.focus(); // com a página escolhida, é só digitar o número
    }
  }

  function teclarNaJanela(e: KeyboardEvent) {
    if (e.key === "Escape") {
      e.preventDefault(); // sem isso, o navegador fecharia a janela
      if (saindo) setSaindo(false);
      else if (escolhida) largar();
      else tentarFechar();
    } else if (e.key.toLowerCase() === "z" && (e.ctrlKey || e.metaKey) && e.target !== campo.current) {
      e.preventDefault();
      desfazer();
    }
  }

  return (
    <Moldura capitulo={capitulo} total={total} aoFechar={tentarFechar} bloqueada={salvar.isPending}>
      <div
        className={"flex min-h-0 flex-1 flex-col " + (arraste ? "**:cursor-grabbing!" : "")}
        onKeyDown={teclarNaJanela}
        inert={salvar.isPending}
      >
        <div ref={rolagem} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-5 sm:px-6">
          <p id={idAjuda} className="sr-only">
            As setas andam pelas páginas e Enter escolhe uma. Ctrl com as setas muda a página de lugar.
          </p>
          <ol
            aria-label="Páginas do capítulo, na ordem"
            aria-describedby={idAjuda}
            onKeyDown={teclarNaGrade}
            onPointerDown={(e) => {
              const alvo = noCartao(e.target);
              if (alvo && !alvo.lupa) aoPressionar(e, alvo.cartao);
            }}
            onClick={(e) => {
              const alvo = noCartao(e.target);
              if (!alvo) return;
              if (alvo.lupa) {
                setAtual(alvo.id);
                setVendo(alvo.id);
              } else if (e.detail < 2) {
                escolher(alvo.id, (e.nativeEvent as PointerEvent).pointerType === "mouse");
              }
            }}
            onDoubleClick={(e) => {
              const alvo = noCartao(e.target);
              if (alvo) setVendo(alvo.id);
            }}
            className="grid grid-cols-3 gap-x-3 gap-y-3 select-none sm:grid-cols-[repeat(auto-fill,minmax(8.25rem,1fr))] sm:gap-4"
          >
            {naOrdem.map((pagina, i) => (
              <Cartao
                key={pagina.id}
                pagina={pagina}
                numero={i + 1}
                era={levadas.has(pagina.id) ? lugarDeAntes.get(pagina.id)! + 1 : null}
                escolhida={escolhida?.id === pagina.id}
                noTeclado={pagina.id === noTeclado}
                arrastada={arraste?.id === pagina.id}
                linha={arraste && linhaNoCartao(ordem, arraste.id, arraste.alvo, pagina.id)}
              />
            ))}
          </ol>
        </div>

        <div
          className={
            "flex min-h-[5.75rem] shrink-0 items-center border-t border-borda px-4 py-3 transition-colors sm:px-6 " +
            (escolhida ? "bg-rosa-bebe/60" : "bg-white")
          }
        >
          {saindo ? (
            <Fala humor="preocupado" titulo="Sair sem salvar?" texto="A ordem nova ainda não foi gravada.">
              <Botao variante="secundario" tamanho="sm" onClick={() => setSaindo(false)} autoFocus>
                Continuar organizando
              </Botao>
              <Botao variante="secundario" tamanho="sm" onClick={aoFechar}>
                Sair sem salvar
              </Botao>
            </Fala>
          ) : salvar.isError ? (
            <Fala
              humor="preocupado"
              titulo={mensagemDeErro(salvar.error)}
              texto={
                paginasMudaram(salvar.error)
                  ? "Já abri de novo aqui, com as suas mudanças. Confira e salve outra vez."
                  : "A ordem nova ainda não foi gravada."
              }
              alerta
            />
          ) : escolhida ? (
            <MudarDeLugar
              key={escolhida.id}
              paginas={naOrdem}
              numero={numero(escolhida.id)}
              campo={campo}
              focarCampo={escolhida.peloMouse}
              aoColocar={(lugar) => colocar(escolhida.id, lugar)}
              aoLargar={largar}
            />
          ) : (
            <Fala
              humor="feliz"
              titulo={feito || "Qual página está fora do lugar?"}
              texto={
                feito && mudou
                  ? "Falta mais alguma? Quando terminar, clique em “Salvar a ordem nova”."
                  : noToque()
                    ? "Toque nela e diga depois de qual página ela vem."
                    : "Arraste até o lugar certo. Se for longe, clique nela e diga depois de qual página ela vem."
              }
            />
          )}
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-x-3 gap-y-2.5 border-t border-borda px-4 py-3 sm:px-6">
          <Botao
            variante="fantasma"
            onClick={desfazer}
            disabled={passos.length === 0 || salvar.isPending}
            className="-ml-2 px-3.5"
          >
            <IconeDesfazer tamanho={18} />
            Desfazer
          </Botao>
          {mudou && (
            <p className="rounded-full border border-white bg-lavanda px-3 py-1 text-xs font-medium shadow-suave">
              {plural(levadas.size, "página mudou de lugar", "páginas mudaram de lugar")}
            </p>
          )}
          <div className="ml-auto flex flex-wrap justify-end gap-2.5">
            {/* Com a pergunta de sair na tela, "Cancelar" pareceria cancelar a pergunta. */}
            {!saindo && (
              <Botao variante="secundario" onClick={aoFechar} disabled={salvar.isPending}>
                Cancelar
              </Botao>
            )}
            <Botao ref={botaoSalvar} variante="primario" onClick={gravar} disabled={!mudou || salvar.isPending}>
              {salvar.isPending ? "Salvando…" : "Salvar a ordem nova"}
            </Botao>
          </div>
        </div>

        <Fantasma
          ref={fantasma}
          pagina={arraste ? porId.get(arraste.id) : undefined}
          onde={arraste ? ondeCai(ordem, arraste.id, arraste.alvo) : ""}
        />
        <p role="status" className="sr-only">
          {escolhida
            ? `Página ${numero(escolhida.id)} escolhida. Digite o número da página que vem antes dela.`
            : feito}
        </p>
      </div>

      <VerPagina
        paginas={naOrdem}
        indice={vendo === null ? null : ordem.indexOf(vendo)}
        aoTrocar={(indice) => setVendo(ordem[indice])}
        aoFechar={() => setVendo(null)}
        colocar={
          vendo !== null && escolhida && mover(ordem, escolhida.id, ordem.indexOf(vendo) + 1) !== ordem
            ? numero(escolhida.id)
            : null
        }
        aoColocar={() => {
          if (vendo !== null && escolhida) colocar(escolhida.id, ordem.indexOf(vendo) + 1);
          setVendo(null);
        }}
      />
    </Moldura>
  );
}

function Moldura({
  capitulo,
  total,
  aoFechar,
  bloqueada,
  children,
}: {
  capitulo: CapituloResumo;
  total?: number;
  aoFechar: () => void;
  bloqueada?: boolean;
  children: ReactNode;
}) {
  const nome = nomeDoCapitulo(capitulo.numero, capitulo.titulo);
  return (
    <Dialogo
      aberto
      aoFechar={aoFechar}
      titulo="Organizar páginas"
      descricao={total ? `${nome} · ${plural(total, "página", "páginas")}` : nome}
      largura="grande"
      bloquearFechamento={bloqueada}
    >
      {children}
    </Dialogo>
  );
}

/** Em qual cartão da grade foi o clique, e se foi na lupa dele. */
function noCartao(alvo: EventTarget): { id: number; cartao: HTMLElement; lupa: boolean } | null {
  const cartao = (alvo as HTMLElement).closest<HTMLElement>("[data-cartao]");
  if (!cartao) return null;
  return { id: Number(cartao.dataset.cartao), cartao, lupa: (alvo as HTMLElement).closest("[data-lupa]") !== null };
}

/** Soltando no `alvo`, a página arrastada muda mesmo de lugar? (Nos dois vãos ao lado dela, não.) */
const mudaDeLugar = (ordem: number[], id: number, alvo: Alvo) => mover(ordem, id, alvo.lugar) !== ordem;

function linhaNoCartao(ordem: number[], arrastada: number, alvo: Alvo | null, id: number) {
  return alvo?.vizinho === id && mudaDeLugar(ordem, arrastada, alvo) ? alvo.lado : null;
}

function ondeCai(ordem: number[], id: number, alvo: Alvo | null): string {
  if (!alvo || !mudaDeLugar(ordem, id, alvo)) return "fica onde está";
  return alvo.lugar === 0 ? "no começo" : `depois da ${alvo.lugar}`;
}

/** Uma página na grade. O botão cobre o cartão todo; a lupa fica por cima dele. Nada sobre a arte. */
const Cartao = memo(function Cartao({
  pagina,
  numero,
  era,
  escolhida,
  noTeclado,
  arrastada,
  linha,
}: {
  pagina: Pagina;
  numero: number;
  /** O número que ela tinha, se foi levada para outro lugar. */
  era: number | null;
  escolhida: boolean;
  noTeclado: boolean;
  arrastada: boolean;
  /** Mostra a linha de onde a página arrastada vai cair, deste lado. */
  linha: "antes" | "depois" | null;
}) {
  return (
    <li
      data-cartao={pagina.id}
      className={
        "relative rounded-2xl border p-1.5 pb-1 shadow-suave transition-[background-color,border-color,opacity] " +
        (arrastada ? "opacity-40 " : "") +
        (escolhida
          ? "border-rosa-escuro bg-rosa-bebe ring-2 ring-rosa-escuro"
          : "border-borda bg-white hover:border-peonia-forte hover:bg-rosa-bebe/40")
      }
    >
      {linha && (
        <span
          aria-hidden="true"
          className={
            "absolute inset-y-0 z-10 w-1.5 rounded-full bg-rosa-escuro " +
            (linha === "antes" ? "-left-[0.6rem] sm:-left-[0.75rem]" : "-right-[0.6rem] sm:-right-[0.75rem]")
          }
        />
      )}
      <div className="aspect-[7/10] overflow-hidden rounded-lg border border-borda bg-leitor">
        <img
          src={pagina.miniatura_url}
          alt=""
          loading="lazy"
          decoding="async"
          draggable={false}
          className="size-full object-contain"
        />
      </div>
      <button
        type="button"
        aria-label={`Página ${numero}${era === null ? "" : `, era a ${era}`}`}
        aria-pressed={escolhida}
        tabIndex={noTeclado ? 0 : -1}
        className="absolute inset-0 cursor-grab rounded-2xl"
      />
      <div className="mt-1 flex h-8 items-center pl-1">
        {/* Se o "era a 39" não couber ao lado do número, ele cai para a linha de baixo, que fica escondida. */}
        <div aria-hidden="true" className="flex h-8 min-w-0 flex-1 flex-wrap items-center gap-x-1.5 overflow-hidden">
          <span
            className={
              "my-1 inline-flex h-6 min-w-6 items-center justify-center rounded-full px-1.5 text-[0.95rem] font-bold tabular-nums " +
              (era === null ? "" : "bg-lavanda")
            }
          >
            {numero}
          </span>
          {era !== null && <span className="text-[0.72rem] whitespace-nowrap text-cacau">era a {era}</span>}
        </div>
        <button
          type="button"
          data-lupa
          aria-label={`Ver a página ${numero} maior`}
          title="Ver maior"
          tabIndex={noTeclado ? 0 : -1}
          className="relative inline-flex size-8 shrink-0 items-center justify-center rounded-full text-cacau transition-colors hover:bg-peonia hover:text-espresso"
        >
          <IconeLupa tamanho={17} />
        </button>
      </div>
    </li>
  );
});

/** A barrinha quando nenhuma página está escolhida: o Mochi diz o que fazer ou o que acabou de acontecer. */
function Fala({
  humor,
  titulo,
  texto,
  alerta = false,
  children,
}: {
  humor: HumorMascote;
  titulo: string;
  texto: string;
  alerta?: boolean;
  children?: ReactNode;
}) {
  return (
    <div className="flex w-full flex-wrap items-center gap-x-4 gap-y-3">
      <Mascote humor={humor} tamanho={56} className="shrink-0" />
      <div className="min-w-0 flex-1 basis-56" role={alerta ? "alert" : undefined}>
        <p className="font-medium">{titulo}</p>
        <p className="mt-0.5 text-sm text-cacau">{texto}</p>
      </div>
      {children && <div className="flex flex-wrap gap-2.5">{children}</div>}
    </div>
  );
}

/** A barrinha com uma página escolhida: depois de qual ela vem? Mostra entre quais ela vai ficar. */
function MudarDeLugar({
  paginas,
  numero,
  campo,
  focarCampo,
  aoColocar,
  aoLargar,
}: {
  /** Na ordem em que estão na grade. */
  paginas: Pagina[];
  /** O número da página escolhida. */
  numero: number;
  campo: Ref<HTMLInputElement>;
  focarCampo: boolean;
  /** 0 = começo; 6 = depois da 6. */
  aoColocar: (lugar: number) => void;
  aoLargar: () => void;
}) {
  const [texto, setTexto] = useState("");
  const [tentou, setTentou] = useState(false);
  const id = useId();
  const total = paginas.length;
  const lugar = texto === "" ? null : Number(texto);
  const naoExiste = lugar !== null && lugar > total;
  const jaEsta = lugar === numero || lugar === numero - 1;
  const serve = lugar !== null && !naoExiste && !jaEsta;
  const problema = naoExiste
    ? `O capítulo só vai até a ${total}.`
    : jaEsta
      ? "Ela já está nesse lugar."
      : tentou && lugar === null
        ? "Escreva o número da página que vem antes dela."
        : null;
  const explicacao = !serve
    ? "O número está embaixo de cada página. Para ver a cena, use a lupa."
    : lugar === 0
      ? "Vai para o começo, antes da 1."
      : lugar === total
        ? `Vai para o fim, depois da ${total}.`
        : `Vai ficar entre a ${lugar} e a ${lugar + 1}.`;

  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        setTentou(true);
        if (serve) aoColocar(lugar);
      }}
      className="flex w-full flex-wrap items-center gap-x-5 gap-y-3"
    >
      <div aria-hidden="true" className="flex shrink-0 items-center gap-1.5">
        <Mini pagina={serve ? paginas[lugar - 1] : undefined} />
        <Mini pagina={paginas[numero - 1]} destaque />
        <Mini pagina={serve ? paginas[lugar] : undefined} />
      </div>
      <div className="min-w-0 flex-1 basis-72 max-sm:order-1 max-sm:basis-full">
        <div className="flex flex-wrap items-center gap-x-2.5 gap-y-2">
          <label htmlFor={id}>
            Colocar a <strong className="font-bold">página {numero}</strong> depois da página
          </label>
          <input
            ref={campo}
            id={id}
            inputMode="numeric"
            autoComplete="off"
            autoFocus={focarCampo}
            value={texto}
            maxLength={4}
            onChange={(e) => {
              setTexto(e.target.value.replace(/\D/g, ""));
              setTentou(false);
            }}
            aria-invalid={problema ? true : undefined}
            aria-describedby={`${id}-ajuda`}
            className={`${classesEntrada} h-10 max-w-18 px-2 text-center text-lg font-bold tabular-nums`}
          />
          <Botao type="submit" variante="primario" tamanho="sm" className="h-10">
            Colocar
          </Botao>
          <span className="text-sm text-cacau">ou</span>
          <Botao variante="secundario" tamanho="sm" className="h-10" disabled={numero === 1} onClick={() => aoColocar(0)}>
            Pôr no começo
          </Botao>
        </div>
        <p
          id={`${id}-ajuda`}
          aria-live="polite"
          className={"mt-1.5 text-sm " + (problema ? "text-rosa-escuro" : serve ? "text-espresso" : "text-cacau")}
        >
          {problema ?? explicacao}
        </p>
      </div>
      <BotaoIcone
        aria-label="Largar esta página"
        title="Largar esta página"
        onClick={aoLargar}
        className="size-9 max-sm:ml-auto"
      >
        <IconeFechar tamanho={16} />
      </BotaoIcone>
    </form>
  );
}

/** Miniatura pequenininha da barrinha; sem página, um lugar vazio tracejado. */
function Mini({ pagina, destaque = false }: { pagina?: Pagina; destaque?: boolean }) {
  if (!pagina) return <span className="h-14 w-10 rounded-md border-2 border-dashed border-peonia-forte bg-white/60" />;
  return (
    <img
      src={pagina.miniatura_url}
      alt=""
      draggable={false}
      className={
        "h-14 w-10 rounded-md bg-leitor object-cover object-top " +
        (destaque ? "ring-2 ring-rosa-escuro" : "border border-borda")
      }
    />
  );
}

/** O cartãozinho que acompanha o ponteiro no arraste, com o lugar em que a página vai cair. */
function Fantasma({ ref, pagina, onde }: { ref: Ref<HTMLDivElement>; pagina?: Pagina; onde: string }) {
  return (
    <div
      ref={ref}
      aria-hidden="true"
      className={"pointer-events-none fixed top-0 left-0 z-50 " + (pagina ? "" : "hidden")}
    >
      {pagina && (
        <div className="flex translate-x-3 translate-y-4 flex-col items-start gap-1.5">
          <span className="rounded-full border border-white bg-rosa-escuro px-3 py-1 text-sm font-medium whitespace-nowrap text-white shadow-elevada">
            {onde}
          </span>
          <img
            src={pagina.miniatura_url}
            alt=""
            className="ml-2 w-20 rotate-2 rounded-md border-2 border-white bg-white shadow-elevada"
          />
        </div>
      )}
    </div>
  );
}

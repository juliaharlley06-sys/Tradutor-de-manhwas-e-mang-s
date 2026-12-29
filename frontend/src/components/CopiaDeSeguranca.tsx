// "Cópia de segurança", nas Configurações. O app copia a biblioteca sozinho: aqui ela só bate o olho e vê que está tudo
// guardado. Voltar para uma cópia é coisa rara: a lista fica fechada, e o app pergunta antes.
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { mensagemDeErro } from "../api/cliente";
import { useApagados, useCopias } from "../api/consultas";
import type { Copia } from "../api/tipos";
import { ANTES_DE_VOLTAR, esquecerVolta, useVolta, voltaEmAndamento, voltarPara, type Volta } from "../api/volta";
import { diaEHora, emDiaEHora, plural } from "../utils/formatar";
import { BarraProgresso } from "./BarraProgresso";
import { Botao, BotaoIcone, classesBotao } from "./Botao";
import { AvisoErro } from "./Dialogo";
import { DialogoConfirmar } from "./DialogoConfirmar";
import { Carregando } from "./Estados";
import { IconeDesfazer, IconeFechar, IconeProximo } from "./Icones";

/** Com o app aberto sai uma cópia por dia, no mínimo: passou disso, as cópias não estão dando certo. */
const COPIA_ATRASADA = 25 * 3_600_000;

const conteudoDaCopia = (copia: Copia) =>
  `${plural(copia.obras, "obra", "obras")} e ${plural(copia.capitulos, "capítulo", "capítulos")}`;

export function CopiaDeSeguranca() {
  const clienteQuery = useQueryClient();
  const copias = useCopias();
  const apagados = useApagados();
  const volta = useVolta();
  const voltando = voltaEmAndamento(volta);
  const [listaAberta, setListaAberta] = useState(false);
  const [paraVoltar, setParaVoltar] = useState<Copia | null>(null);
  const andamento = useRef<HTMLDivElement>(null);

  // Começou a voltar: o andamento, no alto do cartão, vem para a vista (e o leitor de tela vai para ele).
  useEffect(() => {
    if (voltando) andamento.current?.focus();
  }, [voltando]);

  const lista = copias.data?.copias ?? [];
  const antes = lista.find((copia) => copia.nome === ANTES_DE_VOLTAR);
  const totalApagados = apagados.data?.length ?? 0;

  return (
    <>
      <div ref={andamento} role="status" tabIndex={-1} className="scroll-mt-6 rounded-2xl">
        {volta && (
          <AvisoDaVolta volta={volta} aoDesfazer={antes && (() => voltarPara(clienteQuery, antes))} />
        )}
      </div>

      {copias.isPending && <Carregando texto="Procurando as cópias…" />}
      {copias.isError && (
        <>
          <AvisoErro>{mensagemDeErro(copias.error)}</AvisoErro>
          <Botao className="mt-3" tamanho="sm" onClick={() => copias.refetch()}>
            Tentar de novo
          </Botao>
        </>
      )}
      {copias.data && <Situacao copia={lista.find((copia) => copia !== antes)} />}

      <p className="mt-3 text-[0.8rem] leading-relaxed text-cacau">
        <span aria-hidden="true" className="text-rosa-escuro">
          ⋆{" "}
        </span>
        As cópias ficam neste computador: se ele estragar, elas vão junto.
      </p>

      {lista.length > 0 && (
        <details
          open={listaAberta}
          onToggle={(e) => setListaAberta(e.currentTarget.open)}
          className="group mt-4"
        >
          <summary className="inline-flex cursor-pointer list-none items-center gap-1 rounded-full py-1 pr-3 text-sm text-cacau transition-colors hover:text-rosa-escuro [&::-webkit-details-marker]:hidden">
            <IconeProximo tamanho={15} className="transition-transform duration-150 group-open:rotate-90" />
            Voltar para uma cópia antiga
          </summary>
          <ul className="mt-2 divide-y divide-borda rounded-2xl border border-borda bg-creme">
            {lista.map((copia) => (
              <li key={copia.nome} className="flex flex-wrap items-center justify-end gap-x-3 gap-y-1 py-2 pr-2 pl-4">
                <div className="min-w-48 flex-1">
                  <p className="text-sm text-espresso first-letter:uppercase">{diaEHora(copia.quando)}</p>
                  <p className="text-[0.8rem] leading-snug text-cacau">
                    {copia === antes ? "Como estava antes de você voltar para uma cópia" : conteudoDaCopia(copia)}
                  </p>
                </div>
                <Botao
                  variante="fantasma"
                  tamanho="sm"
                  disabled={voltando}
                  aria-label={`Voltar para esta: ${diaEHora(copia.quando)}`}
                  onClick={() => setParaVoltar(copia)}
                >
                  Voltar para esta
                </Botao>
              </li>
            ))}
          </ul>
        </details>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-t border-borda pt-6">
        <div className="min-w-60 flex-1">
          <h3 className="font-titulo text-[1.45rem] leading-tight font-semibold text-espresso italic">
            O que você apagou
          </h3>
          <p className="mt-1 text-sm text-cacau">Fica guardado por 30 dias, e dá para devolver como estava.</p>
        </div>
        <Link to="/apagados" className={classesBotao("secundario")}>
          <IconeDesfazer tamanho={17} />
          Ver apagados{totalApagados > 0 && ` (${totalApagados})`}
        </Link>
      </div>

      <DialogoConfirmar
        aberto={paraVoltar !== null}
        aoFechar={() => setParaVoltar(null)}
        titulo="Voltar para esta cópia?"
        textoConfirmar="Voltar para esta"
        variante="primario"
        aoConfirmar={() => {
          if (!paraVoltar) return;
          setParaVoltar(null);
          setListaAberta(false);
          voltarPara(clienteQuery, paraVoltar);
        }}
      >
        {paraVoltar && (
          <p>
            As obras e os capítulos voltam a ser como eram{" "}
            <strong className="font-medium text-espresso">{emDiaEHora(paraVoltar.quando)}</strong>. O que você colocou na
            biblioteca depois continua lá, e dá para desfazer.
          </p>
        )}
      </DialogoConfirmar>
    </>
  );
}

/** A última cópia: está tudo guardado, ou por que ainda não está. */
function Situacao({ copia }: { copia: Copia | undefined }) {
  const emDia = copia !== undefined && Date.now() - new Date(copia.quando).getTime() < COPIA_ATRASADA;
  if (emDia) {
    return (
      <div className="flex gap-3 rounded-2xl border border-menta bg-menta/60 px-4 py-3.5">
        <span aria-hidden="true" className="font-bold text-espresso">
          ✓
        </span>
        <div>
          <p className="font-medium text-espresso">Está tudo guardado</p>
          <p className="mt-0.5 text-sm text-cacau">
            Última cópia <strong className="font-medium text-espresso">{emDiaEHora(copia.quando)}</strong>
            {copia.obras > 0 ? `, com ${conteudoDaCopia(copia)}.` : ". A biblioteca ainda está vazia."}
          </p>
        </div>
      </div>
    );
  }
  return (
    <div className="flex gap-3 rounded-2xl border border-estrela bg-baunilha/80 px-4 py-3.5">
      <span aria-hidden="true" className="text-rosa-escuro">
        ⋆
      </span>
      <div>
        <p className="font-medium text-espresso">
          {copia ? `A última cópia foi ${emDiaEHora(copia.quando)}` : "Ainda não há nenhuma cópia"}
        </p>
        <p className="mt-0.5 text-sm text-cacau">
          O app faz {copia ? "outra" : "a primeira"} sozinho, em poucos minutos. Se isto não mudar, veja se o computador
          está quase sem espaço.
        </p>
      </div>
    </div>
  );
}

/** A volta para uma cópia: o andamento e, no fim, como foi. */
function AvisoDaVolta({ volta, aoDesfazer }: { volta: Volta; aoDesfazer?: () => void }) {
  const { copia, tarefa, erro } = volta;
  const desfazendo = copia.nome === ANTES_DE_VOLTAR;
  const qual = `a cópia de ${diaEHora(copia.quando)}`;
  const detalhe =
    erro ??
    tarefa?.aviso ??
    (desfazendo ? "Se algo que você tinha apagado voltou com a cópia, continua na biblioteca." : null);

  if (voltaEmAndamento(volta)) {
    return (
      <div className="mb-4 rounded-2xl border border-lavanda bg-lavanda/50 px-4 pt-3.5 pb-4">
        <p className="font-medium text-espresso">{desfazendo ? "Desfazendo…" : `Voltando para ${qual}…`}</p>
        <p className="mt-0.5 mb-3 text-sm text-cacau">
          {/* "Voltando para a cópia…" o título já diz; o que importa contar é se está esperando a vez */}
          {tarefa && !tarefa.etapa.startsWith("Voltando") && `${tarefa.etapa} `}Pode sair desta tela: eu termino sozinho.
        </p>
        <BarraProgresso rotulo={desfazendo ? "Desfazendo" : `Voltando para ${qual}`} />
      </div>
    );
  }
  return (
    <div
      className={
        "mb-4 flex animate-aparecer flex-wrap items-center justify-end gap-x-2 gap-y-1.5 rounded-2xl border py-3 pr-2.5 pl-4 " +
        (erro ? "border-rosa-escuro/30 bg-pessego/60" : "border-lavanda bg-lavanda/50")
      }
    >
      <div className="mr-2 flex min-w-56 flex-1 gap-3">
        <span aria-hidden="true" className={erro ? "font-bold text-rosa-escuro" : "text-espresso"}>
          {erro ? "!" : "✦"}
        </span>
        <div>
          <p className="font-medium text-espresso">
            {erro
              ? `Não consegui voltar para ${qual}`
              : desfazendo
                ? "Pronto! Está desfeito ♡"
                : `Pronto! A biblioteca voltou para ${qual} ♡`}
          </p>
          {detalhe && <p className="mt-0.5 text-sm text-cacau">{detalhe}</p>}
        </div>
      </div>
      {!erro && !desfazendo && aoDesfazer && (
        <Botao variante="secundario" tamanho="sm" onClick={aoDesfazer}>
          <IconeDesfazer tamanho={16} />
          Desfazer
        </Botao>
      )}
      <BotaoIcone aria-label="Fechar aviso" onClick={esquecerVolta} className="size-9">
        <IconeFechar tamanho={16} />
      </BotaoIcone>
    </div>
  );
}

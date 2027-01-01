// Diálogo "Traduzir": avisa do download do tradutor na primeira vez e acompanha o andamento.
// Segue o mesmo jeito do "Ler texto".
import { useState } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { capituloOcupado, mensagemDeErro } from "../api/cliente";
import { useTradutor } from "../api/consultas";
import {
  erroDaTraducao,
  esquecerTraducao,
  iniciarTraducao,
  traducaoEmAndamento,
  traducaoTerminou,
  useTraducao,
  type Traducao,
} from "../api/traducoes";
import { formatarNumero } from "../utils/formatar";
import { BarraProgresso } from "./BarraProgresso";
import { Botao, classesBotao } from "./Botao";
import { CapituloOcupado } from "./CapituloOcupado";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { Carregando } from "./Estados";
import { IconeBaixar, IconeLivro, IconeRecomecar, IconeTraduzir, IconeVisto } from "./Icones";
import { Mascote } from "./Mascote";

export interface PedidoTraducao {
  capituloId: number;
  numero: number;
  /** true = "Traduzir de novo" (refaz o que já foi traduzido). */
  refazer: boolean;
}

interface PropsTraduzir {
  /** null = diálogo fechado. */
  pedido: PedidoTraducao | null;
  obraId: number;
  aoFechar: () => void;
}

export function TraduzirCapitulo({ pedido, ...resto }: PropsTraduzir) {
  // Só monta enquanto está aberto: cada abertura começa do zero.
  return pedido ? <JanelaTraduzir key={pedido.capituloId} pedido={pedido} {...resto} /> : null;
}

type Fase = "preparar" | "acompanhar";

function JanelaTraduzir({
  pedido,
  obraId,
  aoFechar,
}: PropsTraduzir & { pedido: PedidoTraducao }) {
  const { capituloId, numero, refazer } = pedido;
  const cliente = useQueryClient();
  const tradutor = useTradutor();
  const traducao = useTraducao(capituloId);

  // Se o capítulo já está sendo traduzido, a janela só mostra o andamento.
  const [jaTraduzindo] = useState(() => traducaoEmAndamento(traducao));
  const [fase, setFase] = useState<Fase>(jaTraduzindo ? "acompanhar" : "preparar");
  const [erroInicio, setErroInicio] = useState<{ mensagem: string; ocupado: boolean } | null>(null);
  // A tradução guardada só vale para esta janela depois que ela começou (ou se já estava em andamento).
  const [acompanhando, setAcompanhando] = useState(jaTraduzindo);

  function comecar(refazerAgora: boolean) {
    setErroInicio(null);
    setFase("acompanhar");
    setAcompanhando(true);
    esquecerTraducao(capituloId); // tira da memória uma tradução antiga que já terminou
    iniciarTraducao(cliente, { capituloId, obraId, refazer: refazerAgora }).catch((erro) => {
      setAcompanhando(false);
      setErroInicio({ mensagem: mensagemDeErro(erro), ocupado: capituloOcupado(erro) });
    });
  }

  function fechar() {
    // Se ainda estiver traduzindo, a tradução continua no servidor e a lista se atualiza sozinha.
    if (traducao && traducaoTerminou(traducao)) esquecerTraducao(capituloId);
    aoFechar();
  }

  const atual = acompanhando ? traducao : null;
  const terminou = atual != null && traducaoTerminou(atual);
  const erroTraducao = atual && terminou ? erroDaTraducao(atual) : null;
  const sucesso = terminou && !erroTraducao;
  const capituloTexto = `Capítulo ${formatarNumero(numero)}`;

  return (
    <Dialogo aberto aoFechar={fechar} titulo={refazer ? "Traduzir de novo" : "Traduzir"} descricao={capituloTexto}>
      {fase === "preparar" &&
        (tradutor.isPending ? (
          <Carregando texto="Preparando…" />
        ) : (
          <Preparar
            refazer={refazer}
            capituloTexto={capituloTexto}
            vaiBaixar={tradutor.data && !tradutor.data.baixado ? tradutor.data.tamanho : null}
            aoCancelar={fechar}
            aoComecar={() => comecar(refazer)}
          />
        ))}

      {fase === "acompanhar" &&
        (erroInicio?.ocupado ? (
          <CapituloOcupado aoFechar={fechar} />
        ) : erroInicio || erroTraducao ? (
          <>
            <div className="flex flex-col items-center pt-2 text-center">
              <Mascote humor="preocupado" tamanho={80} />
              <p className="mt-3 font-medium text-espresso">Não consegui traduzir</p>
            </div>
            <AvisoErro>{erroInicio?.mensagem ?? erroTraducao}</AvisoErro>
            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar}>
                Fechar
              </Botao>
              {/* Tentar de novo traduz só o que faltou (o que já foi traduzido fica). */}
              <Botao variante="primario" onClick={() => comecar(false)}>
                Tentar de novo
              </Botao>
            </RodapeDialogo>
          </>
        ) : sucesso && atual ? (
          <>
            <Concluido traducao={atual} />
            <RodapeDialogo>
              {atual.tarefa?.aviso && (
                <Botao variante="secundario" onClick={() => comecar(false)}>
                  Traduzir o que faltou
                </Botao>
              )}
              <Botao variante="secundario" onClick={fechar}>
                Fechar
              </Botao>
              <Link
                to={`/capitulos/${capituloId}`}
                onClick={() => esquecerTraducao(capituloId)}
                className={classesBotao("primario")}
                autoFocus
              >
                <IconeLivro tamanho={18} />
                Ver o capítulo
              </Link>
            </RodapeDialogo>
          </>
        ) : (
          <>
            <Andamento traducao={atual} />
            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar}>
                Fechar
              </Botao>
            </RodapeDialogo>
          </>
        ))}
    </Dialogo>
  );
}

/** Antes de começar: o que vai acontecer e o aviso do download na primeira vez. */
function Preparar({
  refazer,
  capituloTexto,
  vaiBaixar,
  aoCancelar,
  aoComecar,
}: {
  refazer: boolean;
  capituloTexto: string;
  /** O tamanho do download, se o tradutor ainda não foi baixado. */
  vaiBaixar: string | null;
  aoCancelar: () => void;
  aoComecar: () => void;
}) {
  return (
    <>
      {refazer && (
        <p className="mb-4 text-[0.95rem] leading-relaxed text-cacau">
          Vou traduzir outra vez os textos do {capituloTexto.toLowerCase()} que já tinham sido traduzidos.
        </p>
      )}

      {vaiBaixar ? (
        <div className="rounded-2xl border border-estrela bg-baunilha/80 px-4 py-3 text-sm leading-relaxed text-espresso">
          <p className="font-medium">
            <span aria-hidden="true" className="text-rosa-escuro">
              ⋆{" "}
            </span>
            Primeiro, um download de {vaiBaixar}
          </p>
          <p className="mt-1 text-cacau">
            Na primeira vez, o tradutor precisa ser baixado. É uma vez só: pode levar alguns minutos, dependendo da
            internet. Depois ele funciona até sem internet, e de graça.
          </p>
        </div>
      ) : (
        <p className="rounded-2xl bg-menta/50 px-4 py-2.5 text-[0.8rem] leading-relaxed text-cacau">
          <span aria-hidden="true">♡ </span>
          Eu leio as falas em volta para entender a cena, aprendo os nomes da obra e confiro cada tradução sozinho.
        </p>
      )}

      <RodapeDialogo>
        <Botao variante="secundario" onClick={aoCancelar}>
          Cancelar
        </Botao>
        <Botao variante="primario" onClick={aoComecar}>
          {vaiBaixar ? (
            <IconeBaixar tamanho={18} />
          ) : refazer ? (
            <IconeRecomecar tamanho={18} />
          ) : (
            <IconeTraduzir tamanho={18} />
          )}
          {vaiBaixar ? "Baixar e traduzir" : refazer ? "Traduzir de novo" : "Traduzir"}
        </Botao>
      </RodapeDialogo>
    </>
  );
}

function Andamento({ traducao }: { traducao: Traducao | null }) {
  const tarefa = traducao?.tarefa;
  const etapa = tarefa?.etapa || "Começando…";
  const fracao = tarefa?.total ? tarefa.feito / tarefa.total : null;
  const baixando = /baixando/i.test(etapa);
  // A etapa da tradução já diz "texto X de N".
  const mostrarContagem = tarefa?.total && !/texto \d+ de/i.test(etapa);

  return (
    <div className="flex flex-col items-center py-2 text-center">
      <Mascote humor="pensando" tamanho={88} pulando />
      <p role="status" aria-live="polite" className="mt-3 font-medium text-espresso">
        {etapa}
      </p>
      {mostrarContagem ? (
        <p className="mt-0.5 text-sm text-cacau tabular-nums">
          {tarefa.feito} de {tarefa.total} textos
        </p>
      ) : null}
      <div className="mt-4 w-full max-w-sm">
        <BarraProgresso fracao={baixando ? null : fracao} rotulo={etapa} />
      </div>
      {baixando ? (
        <p className="mt-4 rounded-2xl bg-baunilha px-4 py-2.5 text-[0.8rem] leading-relaxed text-cacau">
          <span aria-hidden="true">⋆ </span>
          Isso só acontece na primeira vez. Pode levar alguns minutos, dependendo da internet.{" "}
          <strong className="font-medium text-espresso">É normal ♡</strong>
        </p>
      ) : (
        <p className="mt-3 text-[0.8rem] leading-relaxed text-cacau">
          Os nomes do glossário são mantidos. Pode fechar esta janela: a tradução continua sozinha e a lista se atualiza quando terminar.
        </p>
      )}
    </div>
  );
}

function Concluido({ traducao }: { traducao: Traducao }) {
  const etapa = traducao.tarefa?.etapa;
  const aviso = traducao.tarefa?.aviso;
  return (
    <div className="flex flex-col items-center py-2 text-center">
      <Mascote humor="feliz" tamanho={84} />
      <p role="status" className="mt-3 font-titulo text-[1.7rem] leading-tight font-semibold text-espresso italic">
        Tradução pronta!{" "}
        {/* Kaomoji na fonte arredondada: na serifada itálica os sinais ficam tortos */}
        <span aria-hidden="true" className="font-sans text-xl not-italic">
          ( ˶ᵔ ᵕ ᵔ˶ )
        </span>
      </p>
      {etapa && <p className="mt-1 text-[0.95rem] leading-relaxed text-cacau">{etapa}</p>}
      {aviso && (
        <p className="mt-3 rounded-2xl bg-baunilha px-4 py-2.5 text-[0.85rem] leading-relaxed text-espresso">
          <span aria-hidden="true">⋆ </span>
          {aviso}
        </p>
      )}
      <RecadoConfereSozinho />
    </div>
  );
}

/** Recado do fim (traduzir ou processar): o app confere as traduções sozinho, não precisa revisar nada. */
export function RecadoConfereSozinho() {
  return (
    <p className="mt-3 inline-flex items-start gap-1.5 text-left text-[0.8rem] leading-relaxed text-cacau">
      <IconeVisto tamanho={15} className="mt-0.5 shrink-0 text-rosa-escuro" />
      <span>Eu confiro cada tradução e corrijo o que precisar: não precisa revisar nada ♡</span>
    </p>
  );
}

// Diálogo "Colocar a tradução": escreve o texto traduzido nos balões das páginas limpas.
// Confirma o "de novo" e mostra o andamento. Segue o mesmo jeito do "Limpar" e do "Traduzir".
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { capituloOcupado, mensagemDeErro } from "../api/cliente";
import {
  erroDaInsercao,
  esquecerInsercao,
  iniciarInsercao,
  insercaoEmAndamento,
  insercaoTerminou,
  useInsercao,
  type Insercao,
} from "../api/insercoes";
import { formatarNumero } from "../utils/formatar";
import { BarraProgresso } from "./BarraProgresso";
import { Botao, classesBotao } from "./Botao";
import { CapituloOcupado } from "./CapituloOcupado";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { IconeEscrever, IconeLivro, IconeRecomecar } from "./Icones";
import { Mascote } from "./Mascote";

/** Explicação de uma linha, usada também nas telas. */
export const EXPLICACAO_COLOCAR =
  "Escreve a tradução nos balões das páginas limpas, no tamanho que cabe em cada um. A imagem original fica guardada.";

export interface PedidoColocar {
  capituloId: number;
  numero: number;
  /** true = "Colocar de novo" (todas as páginas, do zero). */
  refazer: boolean;
}

interface PropsColocar {
  /** null = diálogo fechado. */
  pedido: PedidoColocar | null;
  obraId: number;
  aoFechar: () => void;
  /** Mostra o botão "Ver páginas traduzidas" no fim (leva ao leitor). */
  oferecerLeitor?: boolean;
}

export function ColocarTraducao({ pedido, ...resto }: PropsColocar) {
  // Só monta enquanto está aberto: cada abertura começa do zero.
  return pedido ? <JanelaColocar key={pedido.capituloId} pedido={pedido} {...resto} /> : null;
}

type Fase = "preparar" | "acompanhar";

function JanelaColocar({ pedido, obraId, aoFechar, oferecerLeitor = true }: PropsColocar & { pedido: PedidoColocar }) {
  const { capituloId, numero, refazer } = pedido;
  const cliente = useQueryClient();
  const insercao = useInsercao(capituloId);

  // Se o capítulo já está recebendo a tradução, a janela só mostra o andamento.
  const [jaColocando] = useState(() => insercaoEmAndamento(insercao));
  // Sem nada a confirmar (não é "de novo"), começa assim que abre.
  const [fase, setFase] = useState<Fase>(jaColocando || !refazer ? "acompanhar" : "preparar");
  const [erroInicio, setErroInicio] = useState<string | null>(null);
  // 409: o capítulo já tem outra tarefa rodando (ex.: está sendo processado).
  const [ocupado, setOcupado] = useState(false);
  const [acompanhando, setAcompanhando] = useState(jaColocando);
  const iniciou = useRef(false);

  function comecar(refazerAgora: boolean) {
    setErroInicio(null);
    setOcupado(false);
    setFase("acompanhar");
    setAcompanhando(true);
    esquecerInsercao(capituloId); // tira da memória uma inserção antiga que já terminou
    iniciarInsercao(cliente, { capituloId, obraId, refazer: refazerAgora }).catch((erro) => {
      setAcompanhando(false);
      setOcupado(capituloOcupado(erro));
      setErroInicio(mensagemDeErro(erro));
    });
  }

  useEffect(() => {
    if (!jaColocando && !refazer && !iniciou.current) {
      iniciou.current = true;
      comecar(false);
    }
  }, []); // só na abertura da janela

  function fechar() {
    // Se ainda estiver colocando, continua no servidor e a lista se atualiza sozinha.
    if (insercao && insercaoTerminou(insercao)) esquecerInsercao(capituloId);
    aoFechar();
  }

  const atual = acompanhando ? insercao : null;
  const terminou = atual != null && insercaoTerminou(atual);
  const erroInsercao = atual && terminou ? erroDaInsercao(atual) : null;
  const sucesso = terminou && !erroInsercao;
  const capituloTexto = `Capítulo ${formatarNumero(numero)}`;

  return (
    <Dialogo
      aberto
      aoFechar={fechar}
      titulo={refazer ? "Colocar a tradução de novo" : "Colocar a tradução"}
      descricao={capituloTexto}
    >
      {fase === "preparar" && (
        <>
          <p className="text-[0.95rem] leading-relaxed text-cacau">{EXPLICACAO_COLOCAR}</p>
          <p className="mt-3 text-[0.95rem] leading-relaxed text-cacau">
            Vou escrever outra vez em todas as páginas do {capituloTexto.toLowerCase()}, do zero. Vale a pena quando
            você corrigiu traduções ou limpou páginas de novo.
          </p>
          <RodapeDialogo>
            <Botao variante="secundario" onClick={fechar}>
              Cancelar
            </Botao>
            <Botao variante="primario" onClick={() => comecar(true)}>
              <IconeRecomecar tamanho={18} />
              Colocar de novo
            </Botao>
          </RodapeDialogo>
        </>
      )}

      {fase === "acompanhar" &&
        (ocupado ? (
          <CapituloOcupado aoFechar={fechar} />
        ) : erroInicio || erroInsercao ? (
          <>
            <div className="flex flex-col items-center pt-2 text-center">
              <Mascote humor="preocupado" tamanho={80} />
              <p className="mt-3 font-medium text-espresso">Não consegui colocar a tradução</p>
            </div>
            <AvisoErro>{erroInicio ?? erroInsercao}</AvisoErro>
            <p className="mt-3 text-[0.8rem] leading-relaxed text-cacau">
              <span aria-hidden="true">♡ </span>
              Dica: o botão “Processar” faz as etapas que faltam antes, na ordem certa.
            </p>
            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar}>
                Fechar
              </Botao>
              {/* Tentar de novo coloca só o que faltou. */}
              <Botao variante="primario" onClick={() => comecar(false)}>
                Tentar de novo
              </Botao>
            </RodapeDialogo>
          </>
        ) : sucesso && atual ? (
          <>
            <Concluido insercao={atual} />
            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar} data-autofocus={oferecerLeitor ? undefined : true}>
                {oferecerLeitor ? "Fechar" : "Pronto"}
              </Botao>
              {oferecerLeitor && (
                <Link
                  to={`/capitulos/${capituloId}?versao=traduzida`}
                  onClick={() => esquecerInsercao(capituloId)}
                  className={classesBotao("primario")}
                  autoFocus
                >
                  <IconeLivro tamanho={18} />
                  Ver páginas traduzidas
                </Link>
              )}
            </RodapeDialogo>
          </>
        ) : (
          <>
            <Andamento insercao={atual} />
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

function Andamento({ insercao }: { insercao: Insercao | null }) {
  const tarefa = insercao?.tarefa;
  const etapa = tarefa?.etapa || "Começando…";
  const fracao = tarefa?.total ? tarefa.feito / tarefa.total : null;

  return (
    <div className="flex flex-col items-center py-2 text-center">
      <Mascote humor="pensando" tamanho={88} pulando />
      <p role="status" aria-live="polite" className="mt-3 font-medium text-espresso">
        {etapa}
      </p>
      <div className="mt-4 w-full max-w-sm">
        <BarraProgresso fracao={fracao} rotulo={etapa} />
      </div>
      <p className="mt-3 text-[0.8rem] leading-relaxed text-cacau">
        É rapidinho: uns 2 segundos por página. Pode fechar esta janela: o trabalho continua sozinho e a lista se
        atualiza quando terminar.
      </p>
    </div>
  );
}

function Concluido({ insercao }: { insercao: Insercao }) {
  const etapa = insercao.tarefa?.etapa;
  const aviso = insercao.tarefa?.aviso;
  return (
    <div className="flex flex-col items-center py-2 text-center">
      <Mascote humor="feliz" tamanho={84} />
      <p role="status" className="mt-3 font-titulo text-[1.7rem] leading-tight font-semibold text-espresso italic">
        {/* Só limpou (atualização de uma página feita na revisão, que ainda não tinha a tradução) */}
        {insercao.fase === "limpar" ? "Página limpa!" : "Tradução nos balões!"}{" "}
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
      <p className="mt-3 inline-flex items-center gap-1.5 text-[0.8rem] text-cacau">
        <IconeEscrever tamanho={15} className="shrink-0 text-rosa-escuro" />
        Use a troca “Original / Limpa / Traduzida” para comparar.
      </p>
    </div>
  );
}

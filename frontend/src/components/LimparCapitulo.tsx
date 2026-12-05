// Diálogo "Limpar": apaga o texto original das páginas e reconstrói o desenho por trás.
// Avisa do download do modelo na primeira vez, confirma o "Limpar de novo"
// e mostra o andamento. Segue o mesmo jeito do "Ler texto" e do "Traduzir".
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { capituloOcupado, mensagemDeErro } from "../api/cliente";
import { useModeloLimpeza } from "../api/consultas";
import {
  erroDaLimpeza,
  esquecerLimpeza,
  iniciarLimpeza,
  limpezaEmAndamento,
  limpezaTerminou,
  useLimpeza,
  type Limpeza,
} from "../api/limpezas";
import { formatarNumero } from "../utils/formatar";
import { BarraProgresso } from "./BarraProgresso";
import { Botao, classesBotao } from "./Botao";
import { CapituloOcupado } from "./CapituloOcupado";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { Carregando } from "./Estados";
import { IconeBaixar, IconeBorracha, IconeLivro, IconeRecomecar } from "./Icones";
import { Mascote } from "./Mascote";

/** Explicação de uma linha, usada também nas telas. */
export const EXPLICACAO_LIMPEZA =
  "A limpeza apaga o texto original da página e reconstrói o desenho por trás. A imagem original fica guardada.";

export interface PedidoLimpeza {
  capituloId: number;
  numero: number;
  /** true = "Limpar de novo" (todas as páginas lidas, do zero). */
  refazer: boolean;
  /** Limpar só esta página (ex.: ela mudou depois da limpeza). */
  pagina?: { id: number; numero: number };
}

interface PropsLimpar {
  /** null = diálogo fechado. */
  pedido: PedidoLimpeza | null;
  obraId: number;
  aoFechar: () => void;
  /** Mostra o botão "Ver páginas limpas" no fim (leva ao leitor). */
  oferecerLeitor?: boolean;
}

export function LimparCapitulo({ pedido, ...resto }: PropsLimpar) {
  // Só monta enquanto está aberto: cada abertura começa do zero.
  return pedido ? <JanelaLimpar key={pedido.capituloId} pedido={pedido} {...resto} /> : null;
}

type Fase = "preparar" | "acompanhar";

function JanelaLimpar({ pedido, obraId, aoFechar, oferecerLeitor = true }: PropsLimpar & { pedido: PedidoLimpeza }) {
  const { capituloId, numero, refazer, pagina } = pedido;
  const cliente = useQueryClient();
  const modelo = useModeloLimpeza();
  const limpeza = useLimpeza(capituloId);

  // Se o capítulo já está sendo limpo, a janela só mostra o andamento.
  const [jaLimpando] = useState(() => limpezaEmAndamento(limpeza));
  const [fase, setFase] = useState<Fase>(jaLimpando ? "acompanhar" : "preparar");
  const [erroInicio, setErroInicio] = useState<string | null>(null);
  // 409: o capítulo já tem outra tarefa rodando (ex.: está sendo processado).
  const [ocupado, setOcupado] = useState(false);
  const [acompanhando, setAcompanhando] = useState(jaLimpando);
  const iniciou = useRef(false);

  const vaiBaixar = modelo.data != null && !modelo.data.baixado;
  // Sem nada a confirmar (modelo já baixado, nem "de novo"), começa assim que abre.
  const precisaConfirmar = refazer || vaiBaixar || modelo.isError;

  function comecar(refazerAgora: boolean) {
    setErroInicio(null);
    setOcupado(false);
    setFase("acompanhar");
    setAcompanhando(true);
    esquecerLimpeza(capituloId); // tira da memória uma limpeza antiga que já terminou
    iniciarLimpeza(cliente, { capituloId, obraId, refazer: refazerAgora, paginaId: pagina?.id ?? null }).catch(
      (erro) => {
        setAcompanhando(false);
        setOcupado(capituloOcupado(erro));
        setErroInicio(mensagemDeErro(erro));
      },
    );
  }

  useEffect(() => {
    if (fase === "preparar" && !iniciou.current && modelo.isSuccess && !precisaConfirmar) {
      iniciou.current = true;
      comecar(false);
    }
  }, [fase, modelo.isSuccess, precisaConfirmar]);

  function fechar() {
    // Se ainda estiver limpando, continua no servidor e a lista se atualiza sozinha.
    if (limpeza && limpezaTerminou(limpeza)) esquecerLimpeza(capituloId);
    aoFechar();
  }

  const atual = acompanhando ? limpeza : null;
  const terminou = atual != null && limpezaTerminou(atual);
  const erroLimpeza = atual && terminou ? erroDaLimpeza(atual) : null;
  const sucesso = terminou && !erroLimpeza;
  const capituloTexto = `Capítulo ${formatarNumero(numero)}`;

  return (
    <Dialogo
      aberto
      aoFechar={fechar}
      titulo={pagina ? "Limpar esta página" : refazer ? "Limpar de novo" : "Limpar as páginas"}
      descricao={pagina ? `${capituloTexto} · Página ${pagina.numero}` : capituloTexto}
    >
      {fase === "preparar" &&
        (modelo.isPending || !precisaConfirmar ? (
          <Carregando texto="Preparando…" />
        ) : (
          <>
            <p className="text-[0.95rem] leading-relaxed text-cacau">{EXPLICACAO_LIMPEZA}</p>
            {refazer && !pagina && (
              <p className="mt-3 text-[0.95rem] leading-relaxed text-cacau">
                Vou limpar outra vez todas as páginas lidas do {capituloTexto.toLowerCase()}, do zero. Vale a pena
                quando você mudou os textos ou as escolhas de apagar e manter.
              </p>
            )}
            {vaiBaixar && modelo.data && (
              <div className="mt-4 rounded-2xl border border-estrela bg-baunilha/80 px-4 py-3 text-sm leading-relaxed text-espresso">
                <p className="font-medium">
                  <span aria-hidden="true" className="text-rosa-escuro">
                    ⋆{" "}
                  </span>
                  Primeiro, um download de {modelo.data.tamanho}
                </p>
                <p className="mt-1 text-cacau">
                  Na primeira vez, eu baixo o que me ensina a reconstruir o desenho. É uma vez só e pode levar alguns
                  minutos, dependendo da internet. É grátis.
                </p>
              </div>
            )}
            {modelo.isError && (
              <AvisoErro>Não consegui ver se a limpeza já está pronta para usar. Dá para tentar mesmo assim.</AvisoErro>
            )}
            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar}>
                Cancelar
              </Botao>
              <Botao variante="primario" onClick={() => comecar(refazer)}>
                {vaiBaixar ? (
                  <IconeBaixar tamanho={18} />
                ) : refazer ? (
                  <IconeRecomecar tamanho={18} />
                ) : (
                  <IconeBorracha tamanho={18} />
                )}
                {vaiBaixar ? "Baixar e limpar" : refazer && !pagina ? "Limpar de novo" : "Limpar"}
              </Botao>
            </RodapeDialogo>
          </>
        ))}

      {fase === "acompanhar" &&
        (ocupado ? (
          <CapituloOcupado aoFechar={fechar} />
        ) : erroInicio || erroLimpeza ? (
          <>
            <div className="flex flex-col items-center pt-2 text-center">
              <Mascote humor="preocupado" tamanho={80} />
              <p className="mt-3 font-medium text-espresso">Não consegui limpar</p>
            </div>
            <AvisoErro>{erroInicio ?? erroLimpeza}</AvisoErro>
            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar}>
                Fechar
              </Botao>
              {/* Tentar de novo limpa só o que faltou. */}
              <Botao variante="primario" onClick={() => comecar(false)}>
                Tentar de novo
              </Botao>
            </RodapeDialogo>
          </>
        ) : sucesso && atual ? (
          <>
            <Concluido limpeza={atual} />
            <RodapeDialogo>
              {atual.tarefa?.aviso && (
                <Botao variante="secundario" onClick={() => comecar(false)}>
                  Limpar o que faltou
                </Botao>
              )}
              <Botao variante="secundario" onClick={fechar} data-autofocus={oferecerLeitor ? undefined : true}>
                {oferecerLeitor ? "Fechar" : "Pronto"}
              </Botao>
              {oferecerLeitor && (
                <Link
                  to={`/capitulos/${capituloId}?versao=limpa`}
                  onClick={() => esquecerLimpeza(capituloId)}
                  className={classesBotao("primario")}
                  autoFocus
                >
                  <IconeLivro tamanho={18} />
                  Ver páginas limpas
                </Link>
              )}
            </RodapeDialogo>
          </>
        ) : (
          <>
            <Andamento limpeza={atual} />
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

function Andamento({ limpeza }: { limpeza: Limpeza | null }) {
  const tarefa = limpeza?.tarefa;
  const etapa = tarefa?.etapa || "Começando…";
  const fracao = tarefa?.total ? tarefa.feito / tarefa.total : null;
  const baixando = /baixando/i.test(etapa);

  return (
    <div className="flex flex-col items-center py-2 text-center">
      <Mascote humor="pensando" tamanho={88} pulando />
      <p role="status" aria-live="polite" className="mt-3 font-medium text-espresso">
        {etapa}
      </p>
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
          Cada página leva alguns segundos (tiras longas, até uns 10). Pode fechar esta janela: a limpeza continua
          sozinha e a lista se atualiza quando terminar.
        </p>
      )}
    </div>
  );
}

function Concluido({ limpeza }: { limpeza: Limpeza }) {
  const etapa = limpeza.tarefa?.etapa;
  const aviso = limpeza.tarefa?.aviso;
  return (
    <div className="flex flex-col items-center py-2 text-center">
      <Mascote humor="feliz" tamanho={84} />
      <p role="status" className="mt-3 font-titulo text-[1.7rem] leading-tight font-semibold text-espresso italic">
        {limpeza.paginaId != null ? "Página limpa!" : "Páginas limpas!"}{" "}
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
        <IconeBorracha tamanho={15} className="shrink-0 text-rosa-escuro" />
        Use a troca “Original / Limpa” para comparar.
      </p>
    </div>
  );
}

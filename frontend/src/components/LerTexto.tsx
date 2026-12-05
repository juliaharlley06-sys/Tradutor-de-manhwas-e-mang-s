// Diálogo "Ler texto": pede o idioma (se faltar), confirma o "Ler de novo"
// e mostra o andamento da leitura (OCR) de um capítulo.
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { capituloOcupado, ErroApi, mensagemDeErro } from "../api/cliente";
import {
  erroDaLeitura,
  esquecerLeitura,
  iniciarLeitura,
  leituraEmAndamento,
  leituraTerminou,
  useLeitura,
  type Leitura,
} from "../api/leituras";
import type { Idioma } from "../api/tipos";
import { formatarNumero } from "../utils/formatar";
import { BarraProgresso } from "./BarraProgresso";
import { Botao, classesBotao } from "./Botao";
import { CapituloOcupado } from "./CapituloOcupado";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { IconeBalao, IconeRecomecar } from "./Icones";
import { EscolhaIdioma } from "./Idioma";
import { Mascote } from "./Mascote";

export interface PedidoLeitura {
  capituloId: number;
  numero: number;
  /** true = "Ler de novo" (apaga as correções feitas à mão). */
  refazer: boolean;
}

interface PropsLerTexto {
  /** null = diálogo fechado. */
  pedido: PedidoLeitura | null;
  obraId: number;
  idiomaObra: Idioma | null;
  aoFechar: () => void;
  /** Mostra o botão "Revisar textos" no fim (não faz sentido dentro da própria revisão). */
  oferecerRevisao?: boolean;
}

export function LerTexto({ pedido, ...resto }: PropsLerTexto) {
  // Só monta enquanto está aberto: cada abertura começa do zero.
  return pedido ? <JanelaLerTexto key={pedido.capituloId} pedido={pedido} {...resto} /> : null;
}

type Fase = "idioma" | "confirmar" | "acompanhar";

function JanelaLerTexto({
  pedido,
  obraId,
  idiomaObra,
  aoFechar,
  oferecerRevisao = true,
}: PropsLerTexto & { pedido: PedidoLeitura }) {
  const { capituloId, numero, refazer } = pedido;
  const cliente = useQueryClient();
  const leitura = useLeitura(capituloId);

  // Se o capítulo já está sendo lido, a janela só mostra o andamento.
  const [jaLendo] = useState(() => leituraEmAndamento(leitura));
  const [fase, setFase] = useState<Fase>(() => {
    if (jaLendo) return "acompanhar";
    if (!idiomaObra) return "idioma";
    return refazer ? "confirmar" : "acompanhar";
  });
  const [idioma, setIdioma] = useState<Idioma | null>(idiomaObra);
  const [erroInicio, setErroInicio] = useState<string | null>(null);
  // 409: o capítulo já tem outra tarefa rodando (ex.: está sendo processado).
  const [ocupado, setOcupado] = useState(false);
  // A leitura guardada só vale para esta janela depois que ela começou (ou se já estava em andamento).
  const [acompanhando, setAcompanhando] = useState(jaLendo);
  const iniciou = useRef(false);

  function comecar(refazerAgora: boolean) {
    setErroInicio(null);
    setOcupado(false);
    setFase("acompanhar");
    setAcompanhando(true);
    esquecerLeitura(capituloId); // tira da memória uma leitura antiga que já terminou
    iniciarLeitura(cliente, {
      capituloId,
      obraId,
      // Só manda o idioma quando a obra ainda não tinha um (ele vira o idioma da obra).
      idioma: idiomaObra ? null : idioma,
      refazer: refazerAgora,
    }).catch((erro) => {
      setAcompanhando(false);
      const mensagem = mensagemDeErro(erro);
      if (capituloOcupado(erro)) setOcupado(true);
      if (erro instanceof ErroApi && erro.status === 422 && !idiomaObra) {
        setFase("idioma");
      }
      setErroInicio(mensagem);
    });
  }

  // Ler texto (sem "de novo") com idioma já escolhido: começa assim que abre.
  useEffect(() => {
    if (fase === "acompanhar" && !jaLendo && !iniciou.current) {
      iniciou.current = true;
      comecar(false);
    }
  }, []); // só na abertura da janela

  function fechar() {
    // Se ainda estiver lendo, a leitura continua no servidor e a lista se atualiza sozinha.
    if (leitura && leituraTerminou(leitura)) esquecerLeitura(capituloId);
    aoFechar();
  }

  const atual = acompanhando ? leitura : null;
  const terminou = atual != null && leituraTerminou(atual);
  const erroLeitura = atual && terminou ? erroDaLeitura(atual) : null;
  const sucesso = terminou && !erroLeitura;
  const capituloTexto = `Capítulo ${formatarNumero(numero)}`;

  return (
    <Dialogo
      aberto
      aoFechar={fechar}
      titulo={refazer ? "Ler o texto de novo" : "Ler o texto"}
      descricao={capituloTexto}
    >
      {fase === "idioma" && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!idioma) return;
            if (refazer) setFase("confirmar");
            else comecar(false);
          }}
        >
          <p className="text-[0.95rem] leading-relaxed text-cacau">
            Antes de começar, me conte em que idioma esta obra foi escrita. Assim eu sei como ler os balões.
          </p>
          <div className="mt-4">
            <EscolhaIdioma valor={idioma} aoEscolher={setIdioma} />
          </div>
          {erroInicio && <AvisoErro>{erroInicio}</AvisoErro>}
          <RodapeDialogo>
            <Botao variante="secundario" onClick={fechar}>
              Cancelar
            </Botao>
            <Botao variante="primario" type="submit" disabled={!idioma}>
              <IconeBalao tamanho={18} />
              {refazer ? "Continuar" : "Ler texto"}
            </Botao>
          </RodapeDialogo>
        </form>
      )}

      {fase === "confirmar" && (
        <>
          <p className="text-[0.95rem] leading-relaxed text-cacau">
            Vou ler todas as páginas do {capituloTexto.toLowerCase()} outra vez, do zero.{" "}
            <strong className="font-medium text-espresso">
              As correções que você fez à mão e as áreas que você marcou serão apagadas.
            </strong>
          </p>
          <RodapeDialogo>
            <Botao variante="secundario" onClick={fechar} data-autofocus>
              Cancelar
            </Botao>
            <Botao variante="perigo" onClick={() => comecar(true)}>
              <IconeRecomecar tamanho={18} />
              Ler de novo
            </Botao>
          </RodapeDialogo>
        </>
      )}

      {fase === "acompanhar" &&
        (ocupado ? (
          <CapituloOcupado aoFechar={fechar} />
        ) : erroInicio || erroLeitura ? (
          <>
            <div className="flex flex-col items-center pt-2 text-center">
              <Mascote humor="preocupado" tamanho={80} />
              <p className="mt-3 font-medium text-espresso">Não consegui ler o texto</p>
            </div>
            <AvisoErro>{erroInicio ?? erroLeitura}</AvisoErro>
            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar}>
                Fechar
              </Botao>
              {/* Tentar de novo lê só as páginas que faltaram. */}
              <Botao variante="primario" onClick={() => comecar(false)}>
                Tentar de novo
              </Botao>
            </RodapeDialogo>
          </>
        ) : sucesso && atual ? (
          <>
            <Concluido leitura={atual} />
            <RodapeDialogo>
              <Botao variante="secundario" onClick={fechar} data-autofocus={oferecerRevisao ? undefined : true}>
                {oferecerRevisao ? "Fechar" : "Pronto"}
              </Botao>
              {oferecerRevisao && (
                <Link
                  to={`/capitulos/${capituloId}/textos`}
                  onClick={() => esquecerLeitura(capituloId)}
                  className={classesBotao("primario")}
                  autoFocus
                >
                  <IconeBalao tamanho={18} />
                  Revisar textos
                </Link>
              )}
            </RodapeDialogo>
          </>
        ) : (
          <>
            <Andamento leitura={atual} />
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

function Andamento({ leitura }: { leitura: Leitura | null }) {
  const tarefa = leitura?.tarefa;
  const etapa = tarefa?.etapa || "Começando…";
  const fracao = tarefa?.total ? tarefa.feito / tarefa.total : null;
  const preparando = /preparando/i.test(etapa);
  const esperando = /esperando/i.test(etapa);

  return (
    <div className="flex flex-col items-center py-2 text-center">
      <Mascote humor="pensando" tamanho={88} pulando />
      <p role="status" aria-live="polite" className="mt-3 font-medium text-espresso">
        {etapa}
      </p>
      <div className="mt-4 w-full max-w-sm">
        <BarraProgresso fracao={fracao} rotulo={etapa} />
      </div>
      {preparando ? (
        <p className="mt-4 rounded-2xl bg-baunilha px-4 py-2.5 text-[0.8rem] leading-relaxed text-cacau">
          <span aria-hidden="true">⋆ </span>
          Na primeira vez com cada idioma, eu baixo os arquivos que me ensinam a ler. Pode levar alguns minutos.{" "}
          <strong className="font-medium text-espresso">É normal ♡</strong>
        </p>
      ) : (
        <p className="mt-3 text-[0.8rem] leading-relaxed text-cacau">
          {esperando
            ? "Outro capítulo está sendo lido agora. Este começa logo depois."
            : "Cada página leva alguns segundos."}{" "}
          Pode fechar esta janela: a leitura continua sozinha e a lista se atualiza quando terminar.
        </p>
      )}
    </div>
  );
}

function Concluido({ leitura }: { leitura: Leitura }) {
  const etapa = leitura.tarefa?.etapa;
  return (
    <div className="flex flex-col items-center py-2 text-center">
      <Mascote humor="feliz" tamanho={84} />
      <p role="status" className="mt-3 font-titulo text-[1.7rem] leading-tight font-semibold text-espresso italic">
        Texto lido!{" "}
        {/* Kaomoji na fonte arredondada: na serifada itálica os sinais ficam tortos */}
        <span aria-hidden="true" className="font-sans text-xl not-italic">
          ( ˶ᵔ ᵕ ᵔ˶ )
        </span>
      </p>
      {etapa && <p className="mt-1 text-[0.95rem] text-cacau">{etapa}</p>}
      <p className="mt-3 text-[0.8rem] text-cacau">Se quiser, dá para conferir e corrigir cada texto.</p>
    </div>
  );
}

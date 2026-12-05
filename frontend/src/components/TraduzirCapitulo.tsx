// Diálogo "Traduzir": mostra quem vai traduzir (o Claude ou o tradutor gratuito do computador),
// deixa trocar só desta vez, avisa do download do tradutor gratuito na primeira vez
// e acompanha o andamento. Segue o mesmo jeito do "Ler texto".
import { useState } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { capituloOcupado, mensagemDeErro } from "../api/cliente";
import { useConfiguracaoIA, useObra } from "../api/consultas";
import {
  erroDaTraducao,
  esquecerTraducao,
  faltaChave,
  iniciarTraducao,
  traducaoEmAndamento,
  traducaoTerminou,
  useTraducao,
  type Traducao,
} from "../api/traducoes";
import type { ConfiguracaoIA, Motor } from "../api/tipos";
import { formatarNumero, plural } from "../utils/formatar";
import { BarraProgresso } from "./BarraProgresso";
import { Botao, classesBotao } from "./Botao";
import { CapituloOcupado } from "./CapituloOcupado";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { EscolhaMotor, nomeDoMotor } from "./EscolhaMotor";
import { Carregando } from "./Estados";
import { IconeBaixar, IconeBalao, IconeEngrenagem, IconeRecomecar, IconeTraduzir } from "./Icones";
import { Mascote } from "./Mascote";

export interface PedidoTraducao {
  capituloId: number;
  numero: number;
  /** true = "Traduzir de novo" (refaz o que foi traduzido automaticamente; as correções à mão ficam). */
  refazer: boolean;
}

interface PropsTraduzir {
  /** null = diálogo fechado. */
  pedido: PedidoTraducao | null;
  obraId: number;
  aoFechar: () => void;
  /** Mostra o botão "Revisar tradução" no fim (não faz sentido dentro da própria revisão). */
  oferecerRevisao?: boolean;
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
  oferecerRevisao = true,
}: PropsTraduzir & { pedido: PedidoTraducao }) {
  const { capituloId, numero, refazer } = pedido;
  const cliente = useQueryClient();
  const configuracao = useConfiguracaoIA();
  const traducao = useTraducao(capituloId);

  // Se o capítulo já está sendo traduzido, a janela só mostra o andamento.
  const [jaTraduzindo] = useState(() => traducaoEmAndamento(traducao));
  const [fase, setFase] = useState<Fase>(jaTraduzindo ? "acompanhar" : "preparar");
  // Escolha só desta vez; sem ela, vale o padrão das Configurações.
  const [motorEscolhido, setMotorEscolhido] = useState<Motor | null>(null);
  const [erroInicio, setErroInicio] = useState<{ mensagem: string; semChave: boolean; ocupado: boolean } | null>(
    null,
  );
  // A tradução guardada só vale para esta janela depois que ela começou (ou se já estava em andamento).
  const [acompanhando, setAcompanhando] = useState(jaTraduzindo);

  const config = configuracao.data;
  const motor: Motor | null = motorEscolhido ?? config?.motor ?? null;

  function comecar(motorAgora: Motor | null, refazerAgora: boolean) {
    setErroInicio(null);
    setFase("acompanhar");
    setAcompanhando(true);
    esquecerTraducao(capituloId); // tira da memória uma tradução antiga que já terminou
    iniciarTraducao(cliente, { capituloId, obraId, refazer: refazerAgora, motor: motorAgora }).catch((erro) => {
      setAcompanhando(false);
      setErroInicio({ mensagem: mensagemDeErro(erro), semChave: faltaChave(erro), ocupado: capituloOcupado(erro) });
    });
  }

  /** Sem chave do Claude: troca para o gratuito (avisando do download, se ainda não baixou). */
  function usarGratuito() {
    setMotorEscolhido("local");
    if (config?.local_baixado) {
      comecar("local", refazer);
    } else {
      setErroInicio(null);
      setFase("preparar");
    }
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
  const motorUsado = atual?.motor ?? motor;
  const capituloTexto = `Capítulo ${formatarNumero(numero)}`;

  return (
    <Dialogo aberto aoFechar={fechar} titulo={refazer ? "Traduzir de novo" : "Traduzir"} descricao={capituloTexto}>
      {fase === "preparar" &&
        (configuracao.isPending ? (
          <Carregando texto="Vendo os tradutores…" />
        ) : (
          <Preparar
            refazer={refazer}
            capituloTexto={capituloTexto}
            config={config ?? null}
            erroConfig={configuracao.isError ? mensagemDeErro(configuracao.error) : null}
            motor={motor}
            aoEscolher={setMotorEscolhido}
            aoCancelar={fechar}
            // Sem escolha desta vez, não manda o motor: o servidor usa o padrão.
            aoComecar={() => comecar(motorEscolhido, refazer)}
          />
        ))}

      {fase === "acompanhar" &&
        (erroInicio?.ocupado ? (
          <CapituloOcupado aoFechar={fechar} />
        ) : erroInicio?.semChave ? (
          <SemChave mensagem={erroInicio.mensagem} aoUsarGratuito={usarGratuito} />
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
              <Botao variante="primario" onClick={() => comecar(atual?.motor ?? motorEscolhido, false)}>
                Tentar de novo
              </Botao>
            </RodapeDialogo>
          </>
        ) : sucesso && atual ? (
          <>
            <Concluido traducao={atual} />
            <RodapeDialogo>
              {atual.tarefa?.aviso && (
                <Botao variante="secundario" onClick={() => comecar(atual.motor, false)}>
                  Traduzir o que faltou
                </Botao>
              )}
              <Botao variante="secundario" onClick={fechar} data-autofocus={oferecerRevisao ? undefined : true}>
                {oferecerRevisao ? "Fechar" : "Pronto"}
              </Botao>
              {oferecerRevisao && (
                <Link
                  to={`/capitulos/${capituloId}/textos`}
                  onClick={() => esquecerTraducao(capituloId)}
                  className={classesBotao("primario")}
                  autoFocus
                >
                  <IconeBalao tamanho={18} />
                  Revisar tradução
                </Link>
              )}
            </RodapeDialogo>
          </>
        ) : (
          <>
            <Andamento traducao={atual} motor={motorUsado} />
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

/** Antes de começar: quem traduz, o que custa e o aviso do download na primeira vez. */
function Preparar({
  refazer,
  capituloTexto,
  config,
  erroConfig,
  motor,
  aoEscolher,
  aoCancelar,
  aoComecar,
}: {
  refazer: boolean;
  capituloTexto: string;
  config: ConfiguracaoIA | null;
  erroConfig: string | null;
  motor: Motor | null;
  aoEscolher: (motor: Motor) => void;
  aoCancelar: () => void;
  aoComecar: () => void;
}) {
  const vaiBaixar = motor === "local" && config != null && !config.local_baixado;
  const claudeSemChave = motor === "claude" && config != null && !config.configurada;
  const soDestaVez = config != null && motor != null && motor !== config.motor;

  return (
    <>
      {refazer && (
        <p className="mb-4 text-[0.95rem] leading-relaxed text-cacau">
          Vou traduzir outra vez os textos do {capituloTexto.toLowerCase()} que já tinham sido traduzidos.{" "}
          <strong className="font-medium text-espresso">As traduções que você corrigiu à mão ficam como estão ♡</strong>
        </p>
      )}

      {config && motor ? (
        <EscolhaMotor
          nome={`motor-${capituloTexto}`}
          rotulo="Quem vai traduzir"
          valor={motor}
          aoEscolher={aoEscolher}
          configuracao={config}
          compacto
        />
      ) : (
        erroConfig && (
          <AvisoErro>Não consegui ver os tradutores ({erroConfig}). Se continuar, uso o tradutor padrão.</AvisoErro>
        )
      )}

      {soDestaVez && (
        <p className="mt-2 text-[0.75rem] text-cacau">
          Só para esta tradução. O padrão continua o {nomeDoMotor(config.motor)} (dá para mudar nas{" "}
          <Link to="/configuracoes" className="font-medium text-rosa-escuro underline underline-offset-2">
            Configurações
          </Link>
          ).
        </p>
      )}

      {/* Recado sobre o tradutor escolhido */}
      {vaiBaixar ? (
        <div className="mt-4 rounded-2xl border border-estrela bg-baunilha/80 px-4 py-3 text-sm leading-relaxed text-espresso">
          <p className="font-medium">
            <span aria-hidden="true" className="text-rosa-escuro">
              ⋆{" "}
            </span>
            Primeiro, um download de {config.tamanho_local}
          </p>
          <p className="mt-1 text-cacau">
            Na primeira vez, o tradutor do computador precisa ser baixado. É uma vez só: pode levar alguns minutos,
            dependendo da internet. Depois ele funciona até sem internet, e de graça.
          </p>
        </div>
      ) : claudeSemChave ? (
        <p className="mt-4 rounded-2xl bg-baunilha px-4 py-2.5 text-[0.8rem] leading-relaxed text-cacau">
          <span aria-hidden="true">⋆ </span>
          Para usar o Claude, falta colar a chave de acesso nas{" "}
          <Link to="/configuracoes" className="font-medium text-rosa-escuro underline underline-offset-2">
            Configurações
          </Link>
          . Ou escolha o tradutor do computador, que é grátis.
        </p>
      ) : motor === "claude" ? (
        <p className="mt-4 rounded-2xl bg-baunilha px-4 py-2.5 text-[0.8rem] leading-relaxed text-cacau">
          <span aria-hidden="true">⋆ </span>
          {refazer
            ? "O Claude cobra de novo por esta tradução (costuma ser centavos por capítulo)."
            : "O Claude é pago: costuma custar centavos por capítulo. O custo estimado aparece no fim."}
        </p>
      ) : motor === "local" ? (
        <p className="mt-4 rounded-2xl bg-menta/50 px-4 py-2.5 text-[0.8rem] leading-relaxed text-cacau">
          <span aria-hidden="true">♡ </span>
          Grátis. Ele traduz balão por balão e vai aprendendo sozinho os nomes da obra. Se ficar em dúvida em algum
          texto, ele avisa com “Conferir”.
        </p>
      ) : null}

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

/** Falta a chave do Claude: dois caminhos, colar a chave ou usar o tradutor gratuito. */
export function SemChave({ mensagem, aoUsarGratuito }: { mensagem: string; aoUsarGratuito: () => void }) {
  return (
    <>
      <div className="flex flex-col items-center pt-2 text-center">
        <Mascote humor="pensando" tamanho={80} />
        <p className="mt-3 font-medium text-espresso">Falta a chave do Claude</p>
        <p className="mt-1.5 text-[0.95rem] leading-relaxed text-cacau">{mensagem}</p>
        <p className="mt-2 text-[0.8rem] leading-relaxed text-cacau">
          A chave é colada uma vez só e fica guardada neste computador. O tradutor do computador é grátis e não precisa
          de chave.
        </p>
      </div>
      <RodapeDialogo>
        <Link to="/configuracoes" className={classesBotao("secundario")}>
          <IconeEngrenagem tamanho={18} />
          Abrir Configurações
        </Link>
        <Botao variante="primario" onClick={aoUsarGratuito} data-autofocus>
          <IconeTraduzir tamanho={18} />
          Usar o tradutor gratuito
        </Botao>
      </RodapeDialogo>
    </>
  );
}

function Andamento({ traducao, motor }: { traducao: Traducao | null; motor: Motor | null }) {
  const tarefa = traducao?.tarefa;
  const etapa = tarefa?.etapa || "Começando…";
  const fracao = tarefa?.total ? tarefa.feito / tarefa.total : null;
  const baixando = /baixando/i.test(etapa);
  // A etapa do tradutor do computador já diz "texto X de N".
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
          {motor === "local"
            ? "O tradutor do computador traduz balão por balão, usando os nomes do glossário."
            : motor === "claude"
              ? "O Claude traduz o capítulo em partes, mantendo os nomes do glossário."
              : "Os nomes do glossário são mantidos."}{" "}
          Pode fechar esta janela: a tradução continua sozinha e a lista se atualiza quando terminar.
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
      {/* A mensagem do servidor já traz o custo (Claude) ou "grátis" (computador). */}
      {etapa && <p className="mt-1 text-[0.95rem] leading-relaxed text-cacau">{etapa}</p>}
      {aviso && (
        <p className="mt-3 rounded-2xl bg-baunilha px-4 py-2.5 text-[0.85rem] leading-relaxed text-espresso">
          <span aria-hidden="true">⋆ </span>
          {aviso}
        </p>
      )}
      <RecadoConferir obraId={traducao.obraId} capituloId={traducao.capituloId} />
    </div>
  );
}

/**
 * Recado do fim (traduzir ou processar): o app cuida de tudo; só os textos em que ele ficou em dúvida
 * ganham o aviso "Conferir". Usa a contagem do capítulo na página da obra.
 */
export function RecadoConferir({ obraId, capituloId }: { obraId: number; capituloId: number }) {
  const obra = useObra(obraId);
  const capitulo = obra.data?.capitulos.find((c) => c.id === capituloId);
  // Enquanto a contagem atualiza, um recado que vale para qualquer caso.
  const quantos = obra.isFetching ? undefined : capitulo?.textos_para_conferir;
  return (
    <p className="mt-3 inline-flex items-start gap-1.5 text-left text-[0.8rem] leading-relaxed text-cacau">
      <IconeTraduzir tamanho={15} className="mt-0.5 shrink-0 text-rosa-escuro" />
      <span>
        {quantos === undefined
          ? "Se eu ficar em dúvida em alguma tradução, ela aparece com o aviso “Conferir” na revisão. O resto já está pronto."
          : quantos === 0
            ? "Não fiquei em dúvida em nenhuma tradução: não precisa conferir nada ♡"
            : `Fiquei em dúvida em ${plural(quantos, "texto", "textos")}: ${quantos === 1 ? "ele está" : "eles estão"} com o aviso “Conferir” na revisão. O resto já está pronto.`}
      </span>
    </p>
  );
}

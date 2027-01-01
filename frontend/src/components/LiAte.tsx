// "Li até…": ela diz em que capítulo parou. O número já vem escrito (o último que ela baixou, o próximo que está no iPad ou o
// palpite do app); quase sempre é só confirmar.
import { useId, useState, type ReactNode } from "react";
import { mensagemDeErro } from "../api/cliente";
import { useLiAte } from "../api/consultas";
import type { ObraResumo } from "../api/tipos";
import { formatarNumero } from "../utils/formatar";
import { lidoMaisProvavel, quaisCapitulos } from "../utils/leitura";
import { useAnotar } from "../utils/useAnotar";
import { avisarMudanca } from "./AvisoApagado";
import { Botao, BotaoIcone } from "./Botao";
import { classesEntrada } from "./Campo";
import { Capa } from "./Capa";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { IconeMais, IconeMenos, IconeVoltar } from "./Icones";

export function LiAte({ obra, aberto, aoFechar }: { obra: ObraResumo; aberto: boolean; aoFechar: () => void }) {
  return (
    <Dialogo aberto={aberto} aoFechar={aoFechar} titulo="Até qual capítulo você leu?" descricao={obra.titulo}>
      <UmaObra obra={obra} aoFechar={aoFechar} />
    </Dialogo>
  );
}

function UmaObra({ obra, aoFechar }: { obra: ObraResumo; aoFechar: () => void }) {
  const { liAte, ocupado, erro } = useAnotar();
  return (
    <Formulario
      obra={obra}
      inicial={lidoMaisProvavel(obra.leitura)}
      ocupado={ocupado}
      erro={erro}
      // O erro aparece na janela.
      aoResponder={(ate) => liAte(obra, ate).then(aoFechar, () => {})}
    />
  );
}

/**
 * A estreia da lista: uma obra depois da outra, na mesma janela. Cada resposta já fica guardada (se ela fechar no meio, o
 * que contou vale), e o aviso é um só, no fim.
 */
export function ContarLeituras({
  obras,
  aberto,
  aoFechar,
}: {
  obras: ObraResumo[];
  aberto: boolean;
  aoFechar: () => void;
}) {
  return (
    <Dialogo
      aberto={aberto}
      aoFechar={aoFechar}
      titulo="Até onde você leu?"
      descricao="Me conta agora, e depois eu só pergunto de vez em quando."
    >
      <UmaPorUma obras={obras} aoFechar={aoFechar} />
    </Dialogo>
  );
}

function UmaPorUma({ obras, aoFechar }: { obras: ObraResumo[]; aoFechar: () => void }) {
  // As que faltavam quando a janela abriu: a lista de fora muda a cada resposta.
  const [todas] = useState(obras);
  const [vez, setVez] = useState(0);
  const [respostas, setRespostas] = useState<Record<number, number | null>>({});
  const li = useLiAte();
  const obra = todas[vez];
  const { leitura } = obra;

  function seguir(contou: number) {
    if (vez + 1 < todas.length) return setVez(vez + 1);
    aoFechar();
    if (contou === 0) return;
    avisarMudanca({ texto: contou === todas.length ? "Pronto, sua lista está em dia ♡" : "Pronto, anotei o que você me contou ♡" });
  }

  return (
    <div key={obra.id} className="motion-safe:animate-aparecer">
      <div className="mb-5 flex items-center gap-4">
        <div className="aspect-[3/4] w-16 shrink-0 overflow-hidden rounded-miniatura border border-borda bg-rosa-bebe shadow-suave">
          <Capa
            url={obra.capa_url}
            alt=""
            className="size-full"
            tamanhoIcone={18}
            enquadramento={obra.capa_personalizada ? "centro" : "topo"}
          />
        </div>
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-1 text-sm text-cacau tabular-nums">
            {vez > 0 && (
              <BotaoIcone
                aria-label="Voltar para a obra anterior"
                title="Voltar para a anterior"
                onClick={() => setVez(vez - 1)}
                disabled={li.isPending}
                className="-my-2 -ml-2 size-8"
              >
                <IconeVoltar tamanho={16} />
              </BotaoIcone>
            )}
            {vez + 1} de {todas.length}
          </p>
          <p aria-live="polite" className="line-clamp-2 leading-snug font-medium break-words text-espresso">
            {obra.titulo}
          </p>
          <p className="mt-0.5 text-[0.8rem] text-cacau">
            No app: {obra.total_capitulos === 1 ? "1 capítulo" : `${obra.total_capitulos} capítulos`}
            {leitura.ultimo_no_app !== null && `, até o ${formatarNumero(leitura.ultimo_no_app)}`}
          </p>
        </div>
      </div>
      <Formulario
        obra={obra}
        inicial={respostas[obra.id] ?? lidoMaisProvavel(leitura)}
        ocupado={li.isPending}
        erro={li.error}
        aoResponder={(ate) =>
          li.mutate(
            { obraId: obra.id, ate },
            {
              onSuccess: () => {
                const novas = { ...respostas, [obra.id]: ate };
                setRespostas(novas);
                seguir(Object.keys(novas).length);
              },
            },
          )
        }
        aoLado={
          <Botao
            variante="fantasma"
            className="mr-auto -ml-3"
            disabled={li.isPending}
            onClick={() => {
              li.reset();
              seguir(Object.keys(respostas).length);
            }}
          >
            Pular
          </Botao>
        }
      />
    </div>
  );
}

/** O número, com − e +, e os botões. `aoLado`: um botão a mais, na ponta. */
function Formulario({
  obra,
  inicial,
  ocupado,
  erro,
  aoResponder,
  aoLado,
}: {
  obra: ObraResumo;
  inicial: number;
  ocupado: boolean;
  erro: unknown;
  /** null = ainda não começou. */
  aoResponder: (ate: number | null) => void;
  aoLado?: ReactNode;
}) {
  const { com_ela, no_ipad, ultimo_no_app } = obra.leitura;
  const [texto, setTexto] = useState(() => formatarNumero(inicial));
  const id = useId();
  const numero = /^\d+([.,]\d+)?$/.test(texto.trim()) ? Number(texto.trim().replace(",", ".")) : null;

  /** Um capítulo para trás ou para a frente (do 10,5 vai para o 10 ou para o 11). */
  const andar = (passo: 1 | -1) => {
    const n = numero ?? inicial;
    setTexto(formatarNumero(passo === 1 ? Math.floor(n) + 1 : Math.max(0, Math.ceil(n) - 1)));
  };

  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        if (numero !== null && !ocupado) aoResponder(numero);
      }}
    >
      <div className="flex items-center justify-center gap-3">
        <BotaoIcone
          aria-label="Um capítulo antes"
          onClick={() => andar(-1)}
          disabled={numero !== null && numero <= 1}
          className="size-12 border border-borda bg-white"
        >
          <IconeMenos tamanho={22} />
        </BotaoIcone>
        <input
          id={id}
          aria-label="Número do capítulo"
          aria-invalid={numero === null || undefined}
          aria-describedby={`${id}-ajuda`}
          inputMode="decimal"
          autoComplete="off"
          autoFocus
          data-autofocus
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          onFocus={(e) => e.target.select()}
          onKeyDown={(e) => {
            if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
            e.preventDefault();
            andar(e.key === "ArrowUp" ? 1 : -1);
          }}
          className={`${classesEntrada} h-16 max-w-32 text-center text-[2rem] font-medium tabular-nums`}
        />
        <BotaoIcone aria-label="Um capítulo depois" onClick={() => andar(1)} className="size-12 border border-borda bg-white">
          <IconeMais tamanho={22} />
        </BotaoIcone>
      </div>
      <p id={`${id}-ajuda`} className="mt-3 min-h-9 text-center text-sm leading-9 text-cacau">
        {numero === null ? (
          "Escreva só o número do capítulo."
        ) : ultimo_no_app !== null && numero < ultimo_no_app ? (
          <Botao variante="secundario" tamanho="sm" onClick={() => aoResponder(ultimo_no_app)} disabled={ocupado}>
            Já li todos os daqui, até o {formatarNumero(ultimo_no_app)}
          </Botao>
        ) : (
          com_ela && `${no_ipad ? "No seu iPad" : "Com você"}: ${quaisCapitulos(com_ela)}.`
        )}
      </p>

      {erro != null && <AvisoErro>{mensagemDeErro(erro)}</AvisoErro>}

      <RodapeDialogo>
        {aoLado}
        <Botao variante="secundario" onClick={() => aoResponder(null)} disabled={ocupado}>
          Ainda não comecei
        </Botao>
        <Botao variante="primario" type="submit" disabled={ocupado || numero === null}>
          {ocupado ? "Anotando…" : numero === null ? "Li até aqui" : `Li até o ${formatarNumero(numero)}`}
        </Botao>
      </RodapeDialogo>
    </form>
  );
}

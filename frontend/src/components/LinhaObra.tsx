import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { useOpcoes } from "../api/consultas";
import type { ObraResumo } from "../api/tipos";
import { ateOndeLeu, ePalpite, estadoDaObra, oQueTem } from "../utils/leitura";
import { semAnimacao } from "../utils/semAnimacao";
import { useAnotar } from "../utils/useAnotar";
import { AcaoDaObra } from "./AcaoDaObra";
import { avisarErro } from "./AvisoApagado";
import { BarraLeitura } from "./BarraLeitura";
import { Capa } from "./Capa";
import type { Janela } from "./JanelasDaObra";
import { MenuDaObra } from "./MenuDaObra";
import { SeloEstado, SeloNovidade } from "./SeloEstado";

interface PropsLinha {
  obra: ObraResumo;
  aoAbrir: (janela: Janela) => void;
  naFila: number;
  /** Acabou de entrar na lista: vem para a vista, com um contorno. */
  nova: boolean;
}

/** Uma obra na lista de leitura: a capa, onde ela está, o que falta e o que dá para fazer agora. */
export function LinhaObra({ obra, aoAbrir, naFila, nova }: PropsLinha) {
  const { leitura } = obra;
  const comBusca = useOpcoes().data?.catalogo !== false;
  const linha = useRef<HTMLLIElement>(null);
  const semCapitulos = obra.total_capitulos === 0;

  useEffect(() => {
    if (nova) linha.current?.scrollIntoView({ block: "center", behavior: semAnimacao() ? "auto" : "smooth" });
  }, [nova]);

  return (
    <li
      ref={linha}
      className={
        "relative flex flex-wrap items-center gap-x-4 gap-y-2 rounded-cartao border p-2.5 transition-colors hover:border-peonia-forte sm:flex-nowrap sm:pr-3 " +
        // Ainda não trouxe nenhum capítulo: o lugar dela está guardado, mas vazio.
        (semCapitulos ? "border-dashed border-peonia-forte bg-white/70 " : "border-borda bg-white shadow-suave ") +
        (nova ? "ring-3 ring-peonia" : "")
      }
    >
      <div className="aspect-[3/4] h-[5.5rem] shrink-0 overflow-hidden rounded-miniatura border border-borda bg-rosa-bebe">
        <Capa
          url={obra.capa_url}
          alt=""
          className="size-full"
          tamanhoIcone={18}
          enquadramento={obra.capa_personalizada ? "centro" : "topo"}
        />
      </div>

      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
          {/* A linha inteira abre a obra; o que é botão fica por cima. */}
          <h3 className="min-w-0 leading-snug font-medium break-words text-espresso">
            <Link
              to={`/obras/${obra.id}`}
              className="after:absolute after:inset-0 after:rounded-cartao focus-visible:outline-none focus-visible:after:outline-[2.5px] focus-visible:after:outline-offset-2 focus-visible:after:outline-rosa-escuro"
            >
              {obra.titulo}
            </Link>
          </h3>
          <SeloEstado leitura={leitura} />
          <SeloNovidade leitura={leitura} />
          {estadoDaObra(leitura) === null && !leitura.catalogo && comBusca && (
            <button
              type="button"
              onClick={() => aoAbrir("qual")}
              title="Assim eu sei se ela já terminou e quantos capítulos tem"
              className="relative inline-flex shrink-0 rounded-full border border-dashed border-peonia-forte bg-white px-2 py-0.5 text-xs leading-normal whitespace-nowrap text-cacau transition-colors hover:border-rosa-escuro hover:bg-rosa-bebe hover:text-rosa-escuro"
            >
              qual é esta obra?
            </button>
          )}
        </div>
        <BarraLeitura leitura={leitura} className="mt-2 h-2 max-w-md" />
        <FraseDaLeitura obra={obra} naFila={naFila} aoDizer={() => aoAbrir("li")} className="mt-1.5 text-[0.85rem]" />
      </div>

      <div className="relative flex items-center justify-end gap-1.5 max-sm:w-full">
        <AcaoDaObra obra={obra} aoAbrir={aoAbrir} naFila={naFila} />
        <MenuDaObra obra={obra} aoAbrir={aoAbrir} />
      </div>
    </li>
  );
}

/**
 * "Leu até o 12 · 6 prontos para baixar · faltam uns 27 no site". Enquanto ela não disse até onde leu, um botãozinho
 * confirma o palpite do app ("Isso mesmo") ou, se ele acha que ela não começou, deixa dizer o contrário ("Já li até…").
 */
export function FraseDaLeitura({
  obra,
  naFila = 0,
  aoDizer,
  className = "",
}: {
  obra: ObraResumo;
  naFila?: number;
  /** Abre o "Li até…". */
  aoDizer: () => void;
  className?: string;
}) {
  const { leitura } = obra;
  const { liAte, ocupado } = useAnotar();
  const ate = ateOndeLeu(leitura);
  const semDizer = !leitura.lido_ate_confirmado && !leitura.com_ela && ate !== null;
  const pedacos = [ate, ...oQueTem(leitura, naFila)].filter((pedaco) => pedaco !== null);
  if (pedacos.length === 0) pedacos.push("Ainda sem capítulos aqui");
  pedacos[0] = pedacos[0][0].toUpperCase() + pedacos[0].slice(1);
  const palpite = ePalpite(leitura);
  const botao =
    "relative ml-1.5 rounded-full border border-borda bg-white px-2 py-0.5 text-[0.8rem] font-medium whitespace-nowrap text-rosa-escuro " +
    "transition-colors hover:border-peonia-forte hover:bg-rosa-bebe disabled:opacity-60";

  return (
    // Cada pedaço fica inteiro: a linha quebra entre um e outro. O pontinho que separa vem antes dele, e o do começo de cada
    // linha cai fora da vista.
    <p className={`overflow-x-clip leading-relaxed text-cacau ${className}`}>
      <span className="-ml-4 block">
        {pedacos.map((pedaco, i) => (
          <span key={i} className="inline-block">
            <span aria-hidden="true" className="inline-block w-4 text-center text-peonia-forte">
              ·
            </span>
            {i > 0 && <span className="sr-only">, </span>}
            <span className={i === 0 && ate ? "text-espresso" : ""}>{pedaco}</span>
            {i === 0 && semDizer && (
              <button
                type="button"
                className={botao}
                disabled={ocupado}
                onClick={() => (palpite ? liAte(obra, leitura.lido_ate).catch(avisarErro) : aoDizer())}
              >
                {palpite ? "Isso mesmo" : "Já li até..."}
              </button>
            )}
          </span>
        ))}
      </span>
    </p>
  );
}

/** Esqueleto da linha, enquanto a lista carrega. */
export function LinhaObraEsqueleto() {
  return (
    <div aria-hidden="true" className="flex items-center gap-4 rounded-cartao border border-borda bg-white/80 p-2.5">
      <div className="aspect-[3/4] h-[5.5rem] shrink-0 rounded-miniatura bg-rosa-bebe motion-safe:animate-brilho" />
      <div className="flex-1 space-y-2.5">
        <div className="h-4 w-2/5 rounded-full bg-rosa-bebe motion-safe:animate-brilho" />
        <div className="h-2 w-3/5 rounded-full bg-rosa-bebe/80 motion-safe:animate-brilho" />
        <div className="h-3 w-1/2 rounded-full bg-rosa-bebe/80 motion-safe:animate-brilho" />
      </div>
    </div>
  );
}

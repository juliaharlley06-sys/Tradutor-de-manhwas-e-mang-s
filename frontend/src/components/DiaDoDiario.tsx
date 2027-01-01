// Um dia do diário aberto: o que ela leu e baixou, os carimbos, e como passar para outro dia ou tirar.
import { useId, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { mensagemDeErro } from "../api/cliente";
import { useApagarNota, useMudarNota } from "../api/consultas";
import type { Carimbo as QualCarimbo, NotaDoDiario } from "../api/tipos";
import { diaDoMes, diaPorExtenso } from "../utils/datas";
import { oQueTeve } from "../utils/diario";
import { avisarMudanca } from "./AvisoApagado";
import { Botao } from "./Botao";
import { classesEntrada } from "./Campo";
import { Capa } from "./Capa";
import { Carimbo, CARIMBOS } from "./Carimbos";
import { AvisoErro, Dialogo } from "./Dialogo";

interface PropsDia {
  /** null = fechado. */
  dia: string | null;
  hoje: string;
  notas: NotaDoDiario[];
  aoFechar: () => void;
}

export function DiaDoDiario({ dia, hoje, notas, aoFechar }: PropsDia) {
  return (
    <Dialogo
      aberto={dia !== null}
      aoFechar={aoFechar}
      titulo={dia ? diaPorExtenso(dia) : ""}
      descricao={dia === hoje ? "Hoje" : undefined}
      largura="largo"
    >
      <ul className="grid gap-4">
        {notas.map((nota) => (
          // Quando uma sai do dia, a janela fecha: dá para ver o calendário mudar, e o "Desfazer" fica à mão.
          <Nota key={nota.id} nota={nota} hoje={hoje} aoSair={aoFechar} />
        ))}
      </ul>
    </Dialogo>
  );
}

function Nota({ nota, hoje, aoSair }: { nota: NotaDoDiario; hoje: string; aoSair: () => void }) {
  const mudar = useMudarNota();
  const apagar = useApagarNota();
  const [fazendo, setFazendo] = useState<"mudar" | "tirar" | null>(null);
  // O botão que ela tinha clicado: ao cancelar, o foco volta para ele.
  const [cancelou, setCancelou] = useState<"mudar" | "tirar" | null>(null);
  const [dia, setDia] = useState(nota.dia);
  const id = useId();
  const erro = mudar.error ?? apagar.error;

  function cancelar() {
    setCancelou(fazendo);
    setFazendo(null);
    setDia(nota.dia);
    mudar.reset();
    apagar.reset();
  }

  // Os dois esperam pela promessa, e não pelo onSuccess do mutate: quando o dia é buscado de novo, esta nota já não está
  // nele, e o onSuccess de quem saiu da tela não roda.
  async function mudarDeDia(evento: FormEvent) {
    evento.preventDefault();
    if (mudar.isPending) return;
    if (!dia || dia === nota.dia) return cancelar();
    const deAntes = nota.dia;
    try {
      const mudada = await mudar.mutateAsync({ id: nota.id, dia });
      // Se a obra já estava naquele dia, as duas anotações viraram uma: não há como separar de novo.
      const juntou = mudada.id !== nota.id;
      avisarMudanca({
        texto: `${nota.obra_titulo} foi para ${diaDoMes(dia)}${juntou ? ", junto com o que já havia lá" : ""}.`,
        desfazer: juntou ? undefined : () => mudar.mutateAsync({ id: nota.id, dia: deAntes }),
      });
      aoSair();
    } catch {
      // O motivo aparece embaixo (`erro`).
    }
  }

  async function tirar() {
    try {
      await apagar.mutateAsync(nota.id);
      avisarMudanca({ texto: `Tirei ${nota.obra_titulo} de ${diaDoMes(nota.dia)}.` });
      aoSair();
    } catch {
      // Idem.
    }
  }

  const classesLink =
    "rounded-sm text-[0.85rem] font-medium text-rosa-escuro underline decoration-peonia-forte underline-offset-3 transition-colors hover:text-rosa-escuro-forte";

  return (
    <li className="rounded-cartao border border-borda bg-white p-4">
      {/* Os carimbos ficam ao lado da capa; no celular, embaixo dela. */}
      <div className="grid grid-cols-[5rem_minmax(0,1fr)] gap-x-4 gap-y-3">
        <div className="aspect-[3/4] self-start overflow-hidden rounded-miniatura border border-borda bg-rosa-bebe shadow-suave sm:row-span-2">
          <Capa url={nota.capa_url} alt="" className="size-full" tamanhoIcone={18} />
        </div>
        <div>
          <h3 className="leading-snug font-medium break-words text-espresso">
            {nota.obra_id === null ? (
              nota.obra_titulo
            ) : (
              <Link to={`/obras/${nota.obra_id}`} className="rounded-sm transition-colors hover:text-rosa-escuro">
                {nota.obra_titulo}
              </Link>
            )}
          </h3>
          <p className="mt-1 text-sm leading-relaxed text-cacau">{oQueTeve(nota)}</p>
          {nota.terminou && (
            <p className="mt-1.5 inline-flex rounded-full bg-peonia/60 px-2.5 py-0.5 text-xs font-medium text-espresso">
              ✦&nbsp;Você chegou ao fim ♡
            </p>
          )}
        </div>
        {(nota.lidos.length > 0 || nota.carimbos.length > 0) && <Carimbar nota={nota} />}
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-borda pt-3">
        {fazendo === "mudar" ? (
          <form onSubmit={mudarDeDia} className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <label htmlFor={id} className="text-sm text-espresso">
              Foi no dia
            </label>
            <input
              id={id}
              type="date"
              value={dia}
              min="2000-01-01"
              max={hoje}
              onChange={(e) => setDia(e.target.value)}
              autoFocus
              className={`${classesEntrada} h-9 w-auto! py-1! text-sm`}
            />
            <Botao type="submit" variante="primario" tamanho="sm" disabled={mudar.isPending || !dia}>
              {mudar.isPending ? "Mudando…" : "Mudar"}
            </Botao>
            <Botao variante="fantasma" tamanho="sm" onClick={cancelar} className="-ml-2">
              Cancelar
            </Botao>
          </form>
        ) : fazendo === "tirar" ? (
          <>
            <p className="text-sm text-espresso">Tirar desse dia? Na lista, nada muda.</p>
            <Botao variante="perigo" tamanho="sm" onClick={tirar} disabled={apagar.isPending}>
              {apagar.isPending ? "Tirando…" : "Tirar"}
            </Botao>
            <Botao variante="fantasma" tamanho="sm" onClick={cancelar} autoFocus className="-ml-2">
              Cancelar
            </Botao>
          </>
        ) : (
          <>
            <button
              type="button"
              className={classesLink}
              autoFocus={cancelou === "mudar"}
              onClick={() => setFazendo("mudar")}
            >
              Foi em outro dia
            </button>
            <button
              type="button"
              className={classesLink}
              autoFocus={cancelou === "tirar"}
              onClick={() => setFazendo("tirar")}
            >
              Tirar do diário
            </button>
          </>
        )}
      </div>
      {erro && <AvisoErro>{mensagemDeErro(erro)}</AvisoErro>}
    </li>
  );
}

/** Os cinco carimbos: um clique carimba, outro tira. */
function Carimbar({ nota }: { nota: NotaDoDiario }) {
  const mudar = useMudarNota();
  // Aparece na hora; se não der para guardar, volta ao que era.
  const [carimbos, setCarimbos] = useState(nota.carimbos);
  const [ultimo, setUltimo] = useState<QualCarimbo | null>(null);

  function alternar(qual: QualCarimbo) {
    const tem = carimbos.includes(qual);
    const novos = tem ? carimbos.filter((c) => c !== qual) : [...carimbos, qual];
    setCarimbos(novos);
    setUltimo(tem ? null : qual);
    mudar.mutate({ id: nota.id, carimbos: novos }, { onError: () => setCarimbos(nota.carimbos) });
  }

  return (
    <div className="max-sm:col-span-2">
      <p className="text-sm font-medium text-espresso">Como foi?</p>
      <div role="group" aria-label={`Carimbos de ${nota.obra_titulo}`} className="mt-1.5 grid grid-cols-5 gap-1">
        {CARIMBOS.map(({ valor, nome }) => {
          const tem = carimbos.includes(valor);
          return (
            <button
              key={valor}
              type="button"
              aria-pressed={tem}
              onClick={() => alternar(valor)}
              className={
                "group flex flex-col items-center gap-1.5 rounded-2xl px-1 pt-2.5 pb-1.5 text-xs transition-colors hover:bg-rosa-bebe/70 " +
                (tem ? "bg-rosa-bebe font-medium text-espresso" : "text-cacau")
              }
            >
              <Carimbo
                qual={valor}
                tamanho={46}
                className={
                  "transition-[opacity,filter] duration-200 " +
                  (tem ? "-rotate-6 " : "opacity-45 grayscale-[0.6] group-hover:opacity-90 group-hover:grayscale-0 ") +
                  (ultimo === valor ? "motion-safe:animate-carimbar" : "")
                }
              />
              {nome}
            </button>
          );
        })}
      </div>
      {mudar.isError && <AvisoErro>{mensagemDeErro(mudar.error)}</AvisoErro>}
    </div>
  );
}

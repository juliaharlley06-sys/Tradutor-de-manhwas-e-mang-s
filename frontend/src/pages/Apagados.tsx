// O que ela apagou (capítulos e obras) e ainda dá para devolver. Fica guardado por 30 dias.
import { useState } from "react";
import { Link } from "react-router-dom";
import { mensagemDeErro } from "../api/cliente";
import { useApagados, useApagarDeVez, useDevolver } from "../api/consultas";
import type { Apagado } from "../api/tipos";
import { avisarApagado } from "../components/AvisoApagado";
import { Botao, classesBotao } from "../components/Botao";
import { AvisoErro } from "../components/Dialogo";
import { DialogoConfirmar } from "../components/DialogoConfirmar";
import { Carregando, EstadoComMascote, EstadoErro } from "../components/Estados";
import { IconeArquivo, IconeDesfazer, IconeLivro, IconeVoltar } from "../components/Icones";
import { Layout, TituloSecao } from "../components/Layout";
import { diasEntre, emDiaEHora, nomeDoCapitulo, plural } from "../utils/formatar";
import { useTituloDaAba } from "../utils/useTituloDaAba";

export function Apagados() {
  const apagados = useApagados();
  const apagarDeVez = useApagarDeVez();
  const [paraApagar, setParaApagar] = useState<Apagado | null>(null);
  useTituloDaAba("Apagados");

  const lista = apagados.data ?? [];

  return (
    <Layout poa>
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 rounded-full py-1 pr-3 text-sm text-cacau transition-colors hover:text-rosa-escuro"
      >
        <IconeVoltar tamanho={16} />
        Biblioteca
      </Link>

      <div className="mt-4 max-w-2xl">
        <TituloSecao como="h1">Apagados</TituloSecao>
        <p className="mt-2 text-cacau">
          O que você apaga fica guardado aqui por 30 dias, e dá para devolver como estava ♡
        </p>
      </div>

      <div className="mt-8 max-w-3xl">
        {apagados.isPending && <Carregando texto="Procurando o que foi apagado…" />}

        {apagados.isError && <EstadoErro erro={apagados.error} aoTentarDeNovo={() => apagados.refetch()} />}

        {apagados.isSuccess && lista.length === 0 && (
          <EstadoComMascote
            titulo="Nada por aqui"
            etiqueta="tudo no lugar"
            acao={
              <Link to="/" className={classesBotao("primario")}>
                Ir para a biblioteca
              </Link>
            }
          >
            <p>Se um dia você apagar um capítulo ou uma obra sem querer, é só vir aqui buscar.</p>
          </EstadoComMascote>
        )}

        {lista.length > 0 && (
          <>
            <ul className="grid grid-cols-1 gap-2.5">
              {lista.map((item) => (
                <LinhaApagado
                  key={item.id}
                  item={item}
                  aoApagarDeVez={() => {
                    apagarDeVez.reset();
                    setParaApagar(item);
                  }}
                />
              ))}
            </ul>
            <p className="mt-4 text-[0.8rem] leading-relaxed text-cacau">
              <span aria-hidden="true" className="text-rosa-escuro">
                ⋆{" "}
              </span>
              Se o computador ficar quase sem espaço, o que foi apagado há mais tempo some antes.
            </p>
          </>
        )}
      </div>

      <DialogoConfirmar
        aberto={paraApagar !== null}
        aoFechar={() => setParaApagar(null)}
        titulo="Apagar de vez?"
        textoConfirmar="Apagar de vez"
        ocupado={apagarDeVez.isPending}
        erro={apagarDeVez.error}
        aoConfirmar={() => {
          if (paraApagar) apagarDeVez.mutate(paraApagar.id, { onSuccess: () => setParaApagar(null) });
        }}
      >
        {paraApagar && (
          <p>
            <strong className="font-medium text-espresso">{nomeDoApagado(paraApagar)}</strong>
            {!paraApagar.obra_inteira && `, de ${paraApagar.obra_titulo},`} vai sair do computador agora. Depois disso não
            dá mais para devolver.
          </p>
        )}
      </DialogoConfirmar>
    </Layout>
  );
}

const nomeDoApagado = (item: Apagado) =>
  item.obra_inteira ? item.obra_titulo : nomeDoCapitulo(item.numeros[0], item.titulo);

/** "menos de 1 MB", "85 MB", "1,2 GB". */
function espaco(megabytes: number): string {
  if (megabytes < 1) return "menos de 1 MB";
  if (megabytes < 1000) return `${megabytes} MB`;
  return `${(megabytes / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} GB`;
}

function LinhaApagado({ item, aoApagarDeVez }: { item: Apagado; aoApagarDeVez: () => void }) {
  const devolver = useDevolver();
  const nome = nomeDoApagado(item);
  const dias = diasEntre(new Date(), new Date(item.some_em));
  const some = dias <= 0 ? "some hoje" : dias === 1 ? "some amanhã" : `some em ${dias} dias`;

  return (
    <li className="rounded-cartao border border-borda bg-white px-4 py-3.5 shadow-suave sm:px-5">
      <div className="flex flex-wrap items-center justify-end gap-x-4 gap-y-3">
        <div className="flex min-w-60 flex-1 items-start gap-3.5">
          <span
            aria-hidden="true"
            className="mt-0.5 inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-rosa-bebe text-rosa-escuro"
          >
            {item.obra_inteira ? <IconeLivro tamanho={18} /> : <IconeArquivo tamanho={18} />}
          </span>
          <div className="min-w-0">
            <p className="text-sm break-words text-cacau">
              {!item.obra_inteira
                ? item.obra_titulo
                : item.numeros.length === 0
                  ? "Obra sem capítulos"
                  : `Obra inteira, com ${plural(item.numeros.length, "capítulo", "capítulos")}`}
            </p>
            <h2 className="font-medium break-words text-espresso">{nome}</h2>
            <p className="mt-0.5 text-[0.8rem] leading-relaxed text-cacau">
              {item.obra_inteira ? "Apagada" : "Apagado"} {emDiaEHora(item.quando)} ·{" "}
              <span className={"whitespace-nowrap " + (dias <= 3 ? "font-medium text-rosa-escuro" : "")}>{some}</span> ·{" "}
              <span className="whitespace-nowrap">{espaco(item.megabytes)}</span>
            </p>
          </div>
        </div>
        <div className="flex shrink-0 gap-1.5">
          <Botao variante="fantasma" tamanho="sm" onClick={aoApagarDeVez} aria-label={`Apagar de vez: ${nome}`}>
            Apagar de vez
          </Botao>
          <Botao
            variante="secundario"
            tamanho="sm"
            disabled={devolver.isPending}
            aria-label={`Devolver: ${nome}`}
            onClick={() =>
              devolver.mutate(item.id, {
                onSuccess: ({ obra_id }) =>
                  avisarApagado({
                    apagadoId: item.id,
                    obraId: obra_id,
                    obraTitulo: item.obra_titulo,
                    capitulo: item.obra_inteira ? undefined : item.numeros[0],
                    voltou: true,
                  }),
              })
            }
          >
            <IconeDesfazer tamanho={16} />
            {devolver.isPending ? "Devolvendo…" : "Devolver"}
          </Botao>
        </div>
      </div>
      {devolver.isError && <AvisoErro>{mensagemDeErro(devolver.error)}</AvisoErro>}
    </li>
  );
}

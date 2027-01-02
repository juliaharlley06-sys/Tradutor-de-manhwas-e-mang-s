import { useTrazendo, useTrazerCapitulos } from "../api/consultas";
import { formatarNumero, plural } from "../utils/formatar";
import { osCapitulos } from "../utils/leitura";
import { avisarErro } from "./AvisoApagado";
import { BarraProgresso } from "./BarraProgresso";
import { Botao } from "./Botao";

/** Na página da obra: o capítulo da busca que está chegando, quantos esperam a vez e os que não deram certo. */
export function VindoDaBusca({ obraId }: { obraId: number }) {
  const trazer = useTrazerCapitulos(obraId);
  const pedidos = (useTrazendo().data?.pedidos ?? []).filter((pedido) => pedido.obra_id === obraId);
  const erros = pedidos.filter((pedido) => pedido.estado === "erro");
  const faltam = pedidos.filter((pedido) => pedido.estado !== "erro");
  const vindo = faltam.find((pedido) => pedido.estado === "vindo");
  const depois = faltam.length - (vindo ? 1 : 0);

  return (
    <>
      {faltam.length > 0 && (
        <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2.5 rounded-cartao border border-lavanda bg-lavanda/60 px-4 py-3">
          <div className="min-w-56 flex-1">
            <p className="text-espresso">
              <span role="status">
                {vindo ? (
                  <>
                    Trazendo o <strong className="font-medium">capítulo {formatarNumero(vindo.numero)}</strong> em{" "}
                    {vindo.em_portugues ? "português" : "inglês, para traduzir"}
                  </>
                ) : (
                  `${plural(depois, "capítulo", "capítulos")} para trazer, esperando a vez`
                )}
              </span>
              <span className="text-sm text-cacau">
                {vindo && vindo.paginas > 0 && ` · página ${vindo.feitas} de ${vindo.paginas}`}
                {vindo && depois > 0 && ` · depois dele, mais ${depois}`}
              </span>
            </p>
            {vindo && (
              <div className="mt-2 max-w-md">
                <BarraProgresso
                  fracao={vindo.paginas > 0 ? vindo.feitas / vindo.paginas : null}
                  rotulo={`Trazendo o capítulo ${formatarNumero(vindo.numero)}`}
                />
              </div>
            )}
          </div>
          <Botao tamanho="sm" disabled={trazer.isPending} onClick={() => trazer.mutate(null, { onError: avisarErro })}>
            Parar
          </Botao>
        </div>
      )}

      {erros.length > 0 && (
        <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2.5 rounded-cartao bg-baunilha px-4 py-3">
          <p role="status" className="min-w-56 flex-1 text-sm leading-relaxed text-espresso">
            <strong className="font-medium">
              Não consegui trazer {osCapitulos(erros.map((pedido) => pedido.numero))}.
            </strong>{" "}
            {[...new Set(erros.map((pedido) => pedido.mensagem))].join(" ")}
          </p>
          <div className="flex flex-wrap gap-2">
            {/* Com outros a caminho, "Parar" já desiste de todos. */}
            {faltam.length === 0 && (
              <Botao
                variante="fantasma"
                tamanho="sm"
                disabled={trazer.isPending}
                onClick={() => trazer.mutate(null, { onError: avisarErro })}
              >
                Deixar para lá
              </Botao>
            )}
            <Botao
              tamanho="sm"
              disabled={trazer.isPending}
              onClick={() =>
                trazer.mutate(
                  erros.map((pedido) => pedido.numero),
                  { onError: avisarErro },
                )
              }
            >
              Tentar de novo
            </Botao>
          </div>
        </div>
      )}
    </>
  );
}

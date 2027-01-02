// "Qual é esta obra?": liga uma obra da biblioteca à da internet, para o app saber se ela terminou e quantos capítulos tem.
// Um clique na capa certa já liga (e dá para desfazer). Se ela não está lá, é ela quem conta.
import { useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { mensagemDeErro } from "../api/cliente";
import { useEscolherNoCatalogo, useMudarLista, useNomeParaProcurar, useOpcoes } from "../api/consultas";
import type { ObraDoCatalogo, ObraResumo } from "../api/tipos";
import { formatarNumero, numeroEscrito } from "../utils/formatar";
import { nomeDoEstado, uns } from "../utils/leitura";
import { avisarMudanca } from "./AvisoApagado";
import { Botao } from "./Botao";
import { BuscaCatalogo, CreditoBusca, CreditoCatalogo } from "./BuscaCatalogo";
import { CampoTexto } from "./Campo";
import { AvisoErro, Dialogo } from "./Dialogo";
import { Carregando } from "./Estados";
import { Segmentos } from "./Segmentos";

interface PropsQualObra {
  obra: ObraResumo;
  aberto: boolean;
  aoFechar: () => void;
}

export function QualObra({ obra, aberto, aoFechar }: PropsQualObra) {
  return (
    <Dialogo aberto={aberto} aoFechar={aoFechar} titulo="Qual é esta obra?" descricao={obra.titulo} largura="medio">
      <Conteudo obra={obra} aoFechar={aoFechar} />
    </Dialogo>
  );
}

function Conteudo({ obra, aoFechar }: { obra: ObraResumo; aoFechar: () => void }) {
  const { catalogo } = obra.leitura;
  const comBusca = useOpcoes().data?.catalogo !== false;
  const sugestao = useNomeParaProcurar(obra.id, comBusca);
  const escolher = useEscolherNoCatalogo();
  const [digitado, setDigitado] = useState<string | null>(null);
  const [contando, setContando] = useState(false);
  const id = useId();
  const nome = digitado ?? sugestao.data?.nome ?? obra.titulo;

  function ligar({ serie_id }: ObraDoCatalogo) {
    escolher.mutate(
      { obraId: obra.id, serieId: serie_id },
      {
        onSuccess: (ligada) => {
          aoFechar();
          const { ultimo_lancado, ultimo_de } = ligada.leitura;
          const estado = nomeDoEstado(ligada.leitura);
          const sei = [
            estado && `está ${estado}`,
            ultimo_de === "catalogo" && `tem ${uns(ultimo_lancado!)} capítulos em inglês`,
          ].filter(Boolean);
          avisarMudanca({
            texto: sei.length > 0 ? `Achei! Ela ${sei.join(" e ")}.` : `Pronto! Agora eu sei qual é ${obra.titulo} ♡`,
            // Se já estava ligada a outra, não dá para voltar para ela daqui: ela procura de novo.
            desfazer: catalogo ? undefined : () => escolher.mutateAsync({ obraId: obra.id, serieId: null }),
          });
        },
      },
    );
  }

  return (
    <>
      {catalogo && (
        <div className="mb-5 flex flex-wrap items-center justify-end gap-x-4 gap-y-3 rounded-2xl border border-borda bg-white px-4 py-3">
          <div className="min-w-56 flex-1">
            <p className="text-espresso">
              Para mim, ela é <strong className="font-medium">{catalogo.titulo}</strong>
            </p>
            <p className="mt-0.5 text-xs text-cacau">
              <CreditoCatalogo url={catalogo.url} />
            </p>
          </div>
          <Botao
            variante="secundario"
            tamanho="sm"
            disabled={escolher.isPending}
            onClick={() =>
              escolher.mutate(
                { obraId: obra.id, serieId: null },
                { onSuccess: () => document.getElementById(id)?.focus() }, // este botão some
              )
            }
          >
            Não era esta
          </Botao>
        </div>
      )}

      {!comBusca ? (
        <p className="rounded-2xl bg-baunilha px-4 py-3 text-sm leading-relaxed text-espresso">
          A busca na internet está desligada. Dá para ligar nas{" "}
          <Link to="/configuracoes" className="font-medium text-rosa-escuro underline underline-offset-2">
            Configurações
          </Link>
          .
        </p>
      ) : sugestao.isPending ? (
        <Carregando texto="Procurando…" />
      ) : (
        <>
          <CampoTexto
            id={id}
            rotulo={catalogo ? "Procurar outra" : "Nome para procurar"}
            value={nome}
            onChange={(e) => setDigitado(e.target.value)}
            data-autofocus
            autoFocus
            maxLength={200}
            autoComplete="off"
            ajuda="Clique na capa certa: assim eu sei se ela terminou e quantos capítulos tem."
          />
          <div className="mt-5">
            <BuscaCatalogo
              nome={nome}
              aoEscolher={ligar}
              ocupado={escolher.isPending}
              naoAchou={
                <p>Não achei nenhuma com esse nome. Tente em inglês{!catalogo && ", ou me conte você, aqui embaixo"}.</p>
              }
            />
          </div>
          <div className="mt-4">
            <CreditoBusca />
          </div>
        </>
      )}

      {escolher.isError && <AvisoErro>{mensagemDeErro(escolher.error)}</AvisoErro>}

      {/* Sem a busca, ou se a obra não está lá: o que ela souber já ajuda a lista. */}
      {!catalogo &&
        (contando || !comBusca ? (
          <EuConto obra={obra} aoFechar={aoFechar} focar={contando} />
        ) : (
          <div className="mt-5 border-t border-borda pt-4">
            <Botao variante="fantasma" tamanho="sm" onClick={() => setContando(true)} className="-ml-3">
              Não é nenhuma destas? Me conte você
            </Botao>
          </div>
        ))}
    </>
  );
}

/** Ela mesma diz se a obra terminou e qual é o último capítulo que saiu. */
function EuConto({ obra, aoFechar, focar }: { obra: ObraResumo; aoFechar: () => void; focar: boolean }) {
  const { leitura } = obra;
  const perguntas = useRef<HTMLFormElement>(null);
  // O botão que abriu as perguntas some: o foco vem para elas.
  useEffect(() => {
    if (focar) perguntas.current?.querySelector("button")?.focus();
  }, [focar]);
  const mudar = useMudarLista();
  const [terminou, setTerminou] = useState<"sim" | "nao" | "nao_sei">(
    leitura.completa === null ? "nao_sei" : leitura.completa ? "sim" : "nao",
  );
  // Se o app vê os capítulos, no site dela ou já em português, não precisa perguntar.
  const perguntarUltimo = leitura.ultimo_de !== "site" && leitura.ultimo_de !== "portugues";
  const [ultimo, setUltimo] = useState(leitura.ultimo_lancado === null ? "" : formatarNumero(leitura.ultimo_lancado));
  const id = useId();
  const numero = numeroEscrito(ultimo);
  const invalido = numero !== null && !(numero > 0);

  return (
    <form
      ref={perguntas}
      noValidate
      className="mt-5 border-t border-borda pt-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (invalido) return;
        mudar.mutate(
          {
            obraId: obra.id,
            completa: terminou === "nao_sei" ? null : terminou === "sim",
            ultimo_lancado: perguntarUltimo ? numero : undefined,
          },
          {
            onSuccess: () => {
              aoFechar();
              avisarMudanca({
                texto: `Anotei o que você me contou de ${obra.titulo} ♡`,
                desfazer: () =>
                  mudar.mutateAsync({
                    obraId: obra.id,
                    completa: leitura.completa,
                    ultimo_lancado: perguntarUltimo ? leitura.ultimo_lancado : undefined,
                  }),
              });
            },
          },
        );
      }}
    >
      <div className="flex flex-wrap items-start gap-x-8 gap-y-4">
        <div>
          <p className="mb-1.5 text-sm font-medium text-espresso">A história já terminou?</p>
          <Segmentos
            rotulo="A história já terminou?"
            opcoes={[
              { valor: "sim", rotulo: "Já" },
              { valor: "nao", rotulo: "Ainda não" },
              { valor: "nao_sei", rotulo: "Não sei" },
            ]}
            valor={terminou}
            aoTrocar={setTerminou}
          />
        </div>
        {perguntarUltimo && (
          <div className="w-64">
            <CampoTexto
              id={id}
              rotulo="Último capítulo que saiu"
              opcional
              inputMode="decimal"
              autoComplete="off"
              value={ultimo}
              onChange={(e) => setUltimo(e.target.value)}
              placeholder="Ex.: 45"
              erro={invalido ? "Escreva só o número." : undefined}
            />
          </div>
        )}
      </div>
      {mudar.isError && <AvisoErro>{mensagemDeErro(mudar.error)}</AvisoErro>}
      <div className="mt-5 flex justify-end">
        <Botao variante="primario" type="submit" disabled={mudar.isPending}>
          {mudar.isPending ? "Anotando…" : "Anotar"}
        </Botao>
      </div>
    </form>
  );
}

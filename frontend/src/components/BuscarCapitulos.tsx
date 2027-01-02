// "Buscar capítulos": os que já existem em português e, para o app traduzir, os que só existem em inglês. Ela escolhe a obra
// uma vez, pela capa, e marca os capítulos; o app traz um de cada vez.
import { useId, useState } from "react";
import { mensagemDeErro } from "../api/cliente";
import { useEscolherObraLa, useObraParaTrazer, useProcurarParaTrazer, useTrazerCapitulos } from "../api/consultas";
import type { CapituloLa, IdiomaDaBusca, ObraParaTrazer, ObraResumo } from "../api/tipos";
import { formatarNumero, plural } from "../utils/formatar";
import { juntar } from "../utils/leitura";
import { avisarMudanca } from "./AvisoApagado";
import { Botao } from "./Botao";
import { CampoTexto } from "./Campo";
import { Capa } from "./Capa";
import { AvisoErro, Dialogo, RodapeDialogo } from "./Dialogo";
import { Carregando } from "./Estados";
import { IconeBaixar, IconeProcurar } from "./Icones";
import { ListaParaMarcar } from "./ListaParaMarcar";
import { CapaNaPrateleira, Prateleira, PrateleiraEsqueleto } from "./Prateleira";
import { classesSelo } from "./SeloEstado";

/** Traduzir leva tempo: destes, só os primeiros já vêm marcados. */
const PARA_TRADUZIR_DE_CADA_VEZ = 10;

const IDIOMAS: Record<IdiomaDaBusca, string> = { pt: "português", en: "inglês" };

interface PropsBuscarCapitulos {
  obra: ObraResumo;
  aberto: boolean;
  aoFechar: () => void;
}

export function BuscarCapitulos({ obra, aberto, aoFechar }: PropsBuscarCapitulos) {
  return (
    <Dialogo aberto={aberto} aoFechar={aoFechar} titulo="Buscar capítulos" descricao={obra.titulo} largura="medio">
      <Conteudo obra={obra} aoFechar={aoFechar} />
    </Dialogo>
  );
}

function Conteudo({ obra, aoFechar }: { obra: ObraResumo; aoFechar: () => void }) {
  const la = useObraParaTrazer(obra.id);
  const [procurando, setProcurando] = useState(false);

  // Os capítulos já vêm marcados: só aparecem quando são os de agora.
  if (la.isFetching) {
    return <Carregando texto={obra.onde_buscar ? "Vendo os capítulos que já saíram…" : "Procurando…"} />;
  }
  if (la.isError && !procurando) {
    return (
      <>
        <Recado>{mensagemDeErro(la.error)}</Recado>
        <RodapeDialogo>
          <Botao variante="secundario" onClick={() => setProcurando(true)}>
            Procurar outra obra
          </Botao>
          <Botao variante="primario" autoFocus onClick={() => la.refetch()}>
            Tentar de novo
          </Botao>
        </RodapeDialogo>
      </>
    );
  }
  if (procurando || !la.data?.escolhida) {
    return (
      <Procurar
        obraId={obra.id}
        nome={la.data?.nome ?? obra.leitura.catalogo?.titulo ?? obra.titulo}
        soEmPortugues={la.data?.idiomas.length === 1}
        aoEscolher={() => setProcurando(false)}
      />
    );
  }
  return <Capitulos obra={obra} la={la.data} aoProcurar={() => setProcurando(true)} aoFechar={aoFechar} />;
}

const Recado = ({ children }: { children: string }) => (
  <p role="status" className="rounded-2xl bg-baunilha px-4 py-3 text-sm leading-relaxed text-espresso">
    {children}
  </p>
);

/** Já abre procurando o nome que o app conhece: é só clicar na capa. */
function Procurar({
  obraId,
  nome,
  soEmPortugues,
  aoEscolher,
}: {
  obraId: number;
  nome: string;
  /** O app não traduz esta obra do inglês: em inglês, ele não procura. */
  soEmPortugues: boolean;
  aoEscolher: () => void;
}) {
  const [texto, setTexto] = useState(nome);
  const [procurado, setProcurado] = useState(nome);
  const busca = useProcurarParaTrazer(obraId, procurado);
  const escolher = useEscolherObraLa(obraId);
  const id = useId();
  const limpo = texto.trim();

  return (
    <>
      <form
        noValidate
        className="flex items-end gap-2.5"
        onSubmit={(e) => {
          e.preventDefault();
          if (limpo.length < 2 || busca.isFetching) return;
          if (limpo === procurado) busca.refetch();
          else setProcurado(limpo);
        }}
      >
        <div className="min-w-0 flex-1">
          <CampoTexto
            id={id}
            rotulo="Nome para procurar"
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            data-autofocus
            autoFocus
            maxLength={200}
            autoComplete="off"
          />
        </div>
        <Botao type="submit" disabled={limpo.length < 2 || busca.isFetching}>
          <IconeProcurar tamanho={18} />
          Procurar
        </Botao>
      </form>

      <div className="mt-5">
        {busca.isFetching ? (
          <>
            <p role="status" className="mb-3 text-sm text-cacau">
              Procurando… Pode levar alguns segundos.
            </p>
            <PrateleiraEsqueleto />
          </>
        ) : busca.isError ? (
          <Recado>{mensagemDeErro(busca.error)}</Recado>
        ) : busca.data!.length === 0 ? (
          <Recado>
            {`Não achei “${procurado}”${soEmPortugues ? " em português" : ""}. Tente com outro nome dela, em inglês ou no original.`}
          </Recado>
        ) : (
          <>
            <p role="status" className="mb-3 text-sm text-cacau">
              {escolher.isPending ? "Vendo os capítulos que já saíram…" : "Clique na capa certa."}
            </p>
            <Prateleira>
              {busca.data!.map((achada) => (
                <CapaNaPrateleira
                  key={achada.ids[0]}
                  titulo={achada.titulo}
                  capaUrl={achada.capa_url}
                  ocupado={escolher.isPending}
                  aoEscolher={() => escolher.mutate(achada.ids, { onSuccess: aoEscolher })}
                >
                  <span className="mt-0.5 block text-xs text-espresso">
                    em {juntar(achada.idiomas.map((idioma) => IDIOMAS[idioma]))}
                  </span>
                  <span className="block text-xs text-cacau">{achada.fonte}</span>
                </CapaNaPrateleira>
              ))}
            </Prateleira>
          </>
        )}
      </div>
      {escolher.isError && <AvisoErro>{mensagemDeErro(escolher.error)}</AvisoErro>}
    </>
  );
}

const numerosDe = (capitulos: CapituloLa[]) => capitulos.map((c) => c.numero);

/** "12 capítulos em português e 40 só em inglês". */
function quantos(capitulos: CapituloLa[]): string {
  const emPortugues = capitulos.filter((c) => c.em_portugues).length;
  const emIngles = capitulos.length - emPortugues;
  if (emPortugues === 0) return `${plural(emIngles, "capítulo", "capítulos")} em inglês`;
  return `${plural(emPortugues, "capítulo", "capítulos")} em português${emIngles > 0 ? ` e ${emIngles} só em inglês` : ""}`;
}

/** O que o app faz com os marcados. */
function oQueAcontece(capitulos: CapituloLa[]): string {
  const emPortugues = capitulos.some((c) => c.em_portugues);
  const emIngles = capitulos.some((c) => !c.em_portugues);
  if (emPortugues && emIngles) {
    return "Dos em português, eu só tiro os anúncios do grupo de tradução. Os em inglês vão para a fila, e eu traduzo.";
  }
  return emIngles
    ? "Eu trago, ponho na fila e traduzo sozinho."
    : "Eu só tiro os anúncios do grupo de tradução, e uma cópia fica na pasta da obra.";
}

/** Os que há lá, já marcados os que ela não tem nem leu. */
function Capitulos({
  obra,
  la,
  aoProcurar,
  aoFechar,
}: {
  obra: ObraResumo;
  la: ObraParaTrazer;
  aoProcurar: () => void;
  aoFechar: () => void;
}) {
  const trazer = useTrazerCapitulos(obra.id);
  const escolhida = la.escolhida!;
  const faltam = la.capitulos.filter((c) => !c.no_app && !c.pedido);
  const novos = faltam.filter((c) => c.numero > (obra.leitura.lido_ate ?? -1));
  const emPortugues = novos.filter((c) => c.em_portugues);
  const [marcados, setMarcados] = useState(() => {
    const fica = novos.filter((c) => !c.em_portugues)[PARA_TRADUZIR_DE_CADA_VEZ];
    return new Set(numerosDe(fica ? novos.filter((c) => c.numero < fica.numero) : novos));
  });
  const osMarcados = la.capitulos.filter((c) => marcados.has(c.numero));
  const trocados = osMarcados.filter((c) => c.no_app).length;
  const doisIdiomas = new Set(la.capitulos.map((c) => c.em_portugues)).size === 2;

  return (
    <>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3 rounded-2xl border border-borda bg-white p-3">
        <div className="aspect-[3/4] h-[4.5rem] shrink-0 overflow-hidden rounded-miniatura border border-borda bg-rosa-bebe">
          <Capa url={escolhida.capa_url} alt="" className="size-full" enquadramento="centro" tamanhoIcone={16} />
        </div>
        <div className="min-w-44 flex-1">
          <p className="font-medium break-words text-espresso">{escolhida.titulo}</p>
          <p className="mt-0.5 text-[0.8rem] text-cacau">
            {escolhida.fonte}
            {la.capitulos.length > 0 && ` · ${quantos(la.capitulos)}`}
          </p>
        </div>
        <Botao variante="secundario" tamanho="sm" onClick={aoProcurar}>
          Não é esta
        </Botao>
      </div>

      {la.capitulos.length > 0 && (
        <ListaParaMarcar
          itens={la.capitulos.map(({ numero, em_portugues, no_app, pedido }) => ({
            chave: numero,
            conteudo: (
              <>
                <span className="font-medium">Capítulo {formatarNumero(numero)}</span>
                {doisIdiomas && <span className="text-cacau"> · {em_portugues ? "em português" : "em inglês"}</span>}
              </>
            ),
            selo: pedido ? (
              <span className={`${classesSelo} bg-lavanda`}>a caminho</span>
            ) : (
              no_app && <span className={`${classesSelo} bg-menta`}>já no app</span>
            ),
            travado: pedido,
          }))}
          marcados={marcados}
          aoMarcar={setMarcados}
          atalhos={[
            ...(novos.length > 10 ? [{ rotulo: "Os próximos 10", chaves: numerosDe(novos.slice(0, 10)) }] : []),
            ...(emPortugues.length > 0 && emPortugues.length < novos.length
              ? [{ rotulo: "Só em português", chaves: numerosDe(emPortugues) }]
              : []),
            ...(novos.length > 0 && novos.length < faltam.length
              ? [{ rotulo: "Os que não li", chaves: numerosDe(novos) }]
              : []),
            ...(faltam.length > 0 ? [{ rotulo: "Todos os que faltam", chaves: numerosDe(faltam) }] : []),
          ]}
        />
      )}

      <p className="mt-3 text-[0.85rem] leading-relaxed text-cacau">
        {la.capitulos.length === 0
          ? "Por enquanto, não há nenhum capítulo desta obra lá."
          : trocados > 0
            ? `${trocados === 1 ? "Um dos marcados já está no app. O que vem entra no lugar dele, e o de antes fica guardado" : `${trocados} dos marcados já estão no app. Os que vêm entram no lugar deles, e os de antes ficam guardados`} por 30 dias.`
            : faltam.length === 0
              ? "Você já tem todos os que existem lá ♡"
              : oQueAcontece(osMarcados.length > 0 ? osMarcados : faltam)}
      </p>
      {trazer.isError && <AvisoErro>{mensagemDeErro(trazer.error)}</AvisoErro>}

      <RodapeDialogo>
        <Botao variante="secundario" autoFocus={marcados.size === 0} onClick={aoFechar}>
          {faltam.length === 0 && marcados.size === 0 ? "Fechar" : "Cancelar"}
        </Botao>
        {la.capitulos.length > 0 && (
          <Botao
            variante="primario"
            disabled={marcados.size === 0 || trazer.isPending}
            autoFocus={marcados.size > 0}
            onClick={() =>
              trazer.mutate([...marcados], {
                onSuccess: () => {
                  aoFechar();
                  avisarMudanca({
                    texto:
                      marcados.size === 1
                        ? `Vou trazer 1 capítulo de ${obra.titulo} ♡`
                        : `Vou trazer ${marcados.size} capítulos de ${obra.titulo}, um de cada vez ♡`,
                  });
                },
              })
            }
          >
            <IconeBaixar tamanho={18} />
            {marcados.size === 0
              ? "Trazer"
              : `Trazer ${marcados.size === 1 ? "1 capítulo" : `${marcados.size} capítulos`}`}
          </Botao>
        )}
      </RodapeDialogo>
    </>
  );
}

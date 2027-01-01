import { useState } from "react";
import { useCopias, useObras } from "../api/consultas";
import { Botao } from "../components/Botao";
import { EstadoComMascote, EstadoErro } from "../components/Estados";
import { IconeCapas, IconeLista, IconeMais } from "../components/Icones";
import { JanelasDaObra, type Janela } from "../components/JanelasDaObra";
import { Layout, TituloSecao } from "../components/Layout";
import { ContarLeituras } from "../components/LiAte";
import { LinkApagados } from "../components/LinkApagados";
import { ListaDeLeitura, ListaEsqueleto, type Jeito } from "../components/ListaDeLeitura";
import { MochiRecado, MochiRecuperou } from "../components/MochiRecado";
import { NovaObra } from "../components/NovaObra";
import { faltaContar } from "../components/recados";
import { Segmentos } from "../components/Segmentos";
import { plural } from "../utils/formatar";
import { useAvisoCurto } from "../utils/useAvisoCurto";
import { useGuardado } from "../utils/useGuardado";
import { useTituloDaAba } from "../utils/useTituloDaAba";

export function Biblioteca() {
  const obras = useObras();
  const recuperada = useCopias().data?.recuperada;
  const [jeito, setJeito] = useGuardado<Jeito>("tradutor.jeitoDeVer", ["lista", "capas"]);
  const [criando, setCriando] = useState(false);
  // A janela aberta de uma obra (pela linha dela ou pelo Mochi).
  const [janela, setJanela] = useState<{ qual: Janela; obraId: number } | null>(null);
  const [contando, setContando] = useState(false);
  /** A obra que ela acabou de guardar na lista (o contorno some sozinho). */
  const [novaId, avisarNova] = useAvisoCurto<number>(6);
  useTituloDaAba("Biblioteca");

  const lista = obras.data ?? [];
  const vazia = obras.isSuccess && lista.length === 0;
  const daJanela = lista.find((obra) => obra.id === janela?.obraId);
  const abrirJanela = (qual: Janela, obraId: number) => setJanela({ qual, obraId });

  return (
    <Layout poa>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <TituloSecao como="h1">Minha biblioteca</TituloSecao>
          <p className="mt-2 text-cacau" aria-live="polite">
            {obras.isSuccess && lista.length > 0
              ? `${plural(lista.length, "obra guardada", "obras guardadas")} com carinho`
              : "Suas obras de mangá e manhwa ficam aqui."}
          </p>
        </div>
        {!vazia && !obras.isError && (
          <div className="flex flex-wrap items-center gap-3">
            <Segmentos
              rotulo="Jeito de ver a biblioteca"
              opcoes={[
                { valor: "lista", rotulo: "Lista", icone: <IconeLista tamanho={17} /> },
                { valor: "capas", rotulo: "Capas", icone: <IconeCapas tamanho={17} /> },
              ]}
              valor={jeito}
              aoTrocar={setJeito}
            />
            <Botao variante="primario" onClick={() => setCriando(true)}>
              <IconeMais tamanho={18} />
              Nova obra
            </Botao>
          </div>
        )}
      </div>

      {recuperada && (
        <div className="mt-6 lg:mt-8">
          <MochiRecuperou copia={recuperada.copia} />
        </div>
      )}

      {/* Com obras (ou carregando), o Mochi fica ao lado da lista; no celular, acima dela.
          Na estante vazia e no erro ele já aparece no cartão do meio, e contando que recuperou a biblioteca, em cima. */}
      <div className={vazia || obras.isError ? "mt-8" : "mt-6 lg:mt-8 lg:flex lg:items-start lg:gap-8"}>
        {!vazia && !obras.isError && !recuperada && (
          <aside aria-label="Recado do Mochi" className="mb-6 lg:sticky lg:top-6 lg:order-2 lg:mb-0 lg:w-56 lg:shrink-0">
            <MochiRecado aoAbrir={abrirJanela} aoContar={() => setContando(true)} />
          </aside>
        )}
        <div className="min-w-0 lg:flex-1">
          {obras.isPending && (
            <>
              <p role="status" className="sr-only">
                Carregando sua biblioteca…
              </p>
              <ListaEsqueleto jeito={jeito} />
            </>
          )}

          {obras.isError && <EstadoErro erro={obras.error} aoTentarDeNovo={() => obras.refetch()} />}

          {vazia && (
            <div className="pt-4">
              <EstadoComMascote
                titulo="Sua estante ainda está vazia"
                etiqueta="bem-vinda ♡"
                acao={
                  <Botao variante="primario" onClick={() => setCriando(true)}>
                    <IconeMais tamanho={18} />
                    Criar primeira obra
                  </Botao>
                }
              >
                <p>Crie uma obra para começar. Pode ser uma que você está lendo ou uma que quer ler um dia ♡</p>
              </EstadoComMascote>
            </div>
          )}

          {lista.length > 0 && <ListaDeLeitura obras={lista} jeito={jeito} aoAbrir={abrirJanela} novaId={novaId} />}
        </div>
      </div>

      {obras.isSuccess && (
        <div className="mt-10 flex justify-end">
          <LinkApagados />
        </div>
      )}

      <NovaObra aberto={criando} aoFechar={() => setCriando(false)} aoGuardar={(obra) => avisarNova(obra.id)} />
      {janela && daJanela && <JanelasDaObra obra={daJanela} janela={janela.qual} aoFechar={() => setJanela(null)} />}
      <ContarLeituras obras={faltaContar(lista)} aberto={contando} aoFechar={() => setContando(false)} />
    </Layout>
  );
}

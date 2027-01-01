import { useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useCopias, useCriarObra, useObras } from "../api/consultas";
import { Botao } from "../components/Botao";
import { CartaoObra, CartaoObraEsqueleto } from "../components/CartaoObra";
import { DialogoTitulo } from "../components/DialogoTitulo";
import { EstadoComMascote, EstadoErro } from "../components/Estados";
import { IconeMais } from "../components/Icones";
import { Layout, TituloSecao } from "../components/Layout";
import { LinkApagados } from "../components/LinkApagados";
import { MochiRecado, MochiRecuperou } from "../components/MochiRecado";
import { plural } from "../utils/formatar";
import { useTituloDaAba } from "../utils/useTituloDaAba";

export function Biblioteca() {
  const obras = useObras();
  const recuperada = useCopias().data?.recuperada;
  const criar = useCriarObra();
  const navegar = useNavigate();
  const [criando, setCriando] = useState(false);
  useTituloDaAba("Biblioteca");

  const abrirCriacao = () => {
    criar.reset();
    setCriando(true);
  };

  const lista = obras.data ?? [];
  const vazia = obras.isSuccess && lista.length === 0;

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
          <Botao variante="primario" onClick={abrirCriacao}>
            <IconeMais tamanho={18} />
            Nova obra
          </Botao>
        )}
      </div>

      {recuperada && (
        <div className="mt-6 lg:mt-8">
          <MochiRecuperou copia={recuperada.copia} />
        </div>
      )}

      {/* Com obras (ou carregando), o Mochi fica ao lado da estante; no celular, acima dela.
          Na estante vazia e no erro ele já aparece no cartão do meio, e contando que recuperou a biblioteca, em cima. */}
      <div className={vazia || obras.isError ? "mt-8" : "mt-6 lg:mt-8 lg:flex lg:items-start lg:gap-8"}>
        {!vazia && !obras.isError && !recuperada && (
          <aside aria-label="Recado do Mochi" className="mb-6 lg:sticky lg:top-6 lg:order-2 lg:mb-0 lg:w-56 lg:shrink-0">
            <MochiRecado />
          </aside>
        )}
        <div className="min-w-0 lg:flex-1">
          {obras.isPending && (
            <>
              <p role="status" className="sr-only">
                Carregando sua biblioteca…
              </p>
              <Grade>
                {Array.from({ length: 5 }, (_, i) => (
                  <li key={i}>
                    <CartaoObraEsqueleto />
                  </li>
                ))}
              </Grade>
            </>
          )}

          {obras.isError && <EstadoErro erro={obras.error} aoTentarDeNovo={() => obras.refetch()} />}

          {vazia && (
            <div className="pt-4">
              <EstadoComMascote
                titulo="Sua estante ainda está vazia"
                etiqueta="bem-vinda ♡"
                acao={
                  <Botao variante="primario" onClick={abrirCriacao}>
                    <IconeMais tamanho={18} />
                    Criar primeira obra
                  </Botao>
                }
              >
                <p>Crie uma obra para começar. Depois é só importar os capítulos dela ♡</p>
              </EstadoComMascote>
            </div>
          )}

          {lista.length > 0 && (
            <Grade>
              {lista.map((obra) => (
                <li key={obra.id} className="flex">
                  <CartaoObra obra={obra} />
                </li>
              ))}
            </Grade>
          )}
        </div>
      </div>

      {obras.isSuccess && (
        <div className="mt-10 flex justify-end">
          <LinkApagados />
        </div>
      )}

      <DialogoTitulo
        aberto={criando}
        aoFechar={() => setCriando(false)}
        titulo="Nova obra"
        descricao="Como se chama o mangá ou manhwa?"
        textoBotao="Criar obra"
        ocupado={criar.isPending}
        erro={criar.error}
        aoSalvar={(titulo) =>
          criar.mutate({ titulo }, {
            onSuccess: (obra) => {
              setCriando(false);
              navegar(`/obras/${obra.id}`);
            },
          })
        }
      />
    </Layout>
  );
}

function Grade({ children }: { children: ReactNode }) {
  return (
    <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 sm:gap-6 xl:grid-cols-4">{children}</ul>
  );
}

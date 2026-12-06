import { useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useCriarObra, useObras } from "../api/consultas";
import { useModo } from "../api/modo";
import { Botao } from "../components/Botao";
import { CartaoObra, CartaoObraEsqueleto } from "../components/CartaoObra";
import { DialogoTitulo } from "../components/DialogoTitulo";
import { EstadoComMascote, EstadoErro } from "../components/Estados";
import { IconeMais } from "../components/Icones";
import { Layout, TituloSecao } from "../components/Layout";
import { MochiRecado } from "../components/MochiRecado";
import { plural } from "../utils/formatar";
import { useTituloDaAba } from "../utils/useTituloDaAba";

export function Biblioteca() {
  const obras = useObras();
  const criar = useCriarObra();
  const navegar = useNavigate();
  const [criando, setCriando] = useState(false);
  // No site da internet é só para ler: sem "Nova obra".
  const { nuvem } = useModo();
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
              : nuvem
                ? "Suas obras prontas, para ler em qualquer lugar."
                : "Suas obras de mangá e manhwa ficam aqui."}
          </p>
        </div>
        {!nuvem && !vazia && !obras.isError && (
          <Botao variante="primario" onClick={abrirCriacao}>
            <IconeMais tamanho={18} />
            Nova obra
          </Botao>
        )}
      </div>

      {/* Com obras (ou carregando), o Mochi fica ao lado da estante; no celular, acima dela.
          Na estante vazia e no erro ele já aparece no cartão do meio. */}
      <div className={vazia || obras.isError ? "mt-8" : "mt-6 lg:mt-8 lg:flex lg:items-start lg:gap-8"}>
        {!vazia && !obras.isError && (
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

          {vazia && nuvem && (
            <div className="pt-4">
              <EstadoComMascote titulo="Nada por aqui ainda" etiqueta="em breve ♡" humor="dormindo">
                <p>Os capítulos aparecem aqui assim que ficam prontos no computador.</p>
              </EstadoComMascote>
            </div>
          )}

          {vazia && !nuvem && (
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

      <DialogoTitulo
        aberto={criando && !nuvem}
        aoFechar={() => setCriando(false)}
        titulo="Nova obra"
        descricao="Como se chama o mangá ou manhwa?"
        textoBotao="Criar obra"
        ocupado={criar.isPending}
        erro={criar.error}
        aoSalvar={(titulo) =>
          criar.mutate(titulo, {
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

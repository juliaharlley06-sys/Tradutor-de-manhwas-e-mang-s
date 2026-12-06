import { useEffect, useSyncExternalStore, type ReactNode } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { assinarPrecisaEntrar, lerPrecisaEntrar, recarregarParaEntrar } from "./api/cliente";
import { useSincronizarFila } from "./api/consultas";
import { useModo } from "./api/modo";
import { Botao, classesBotao } from "./components/Botao";
import { Carregando, EstadoComMascote } from "./components/Estados";
import { Layout } from "./components/Layout";
import { Biblioteca } from "./pages/Biblioteca";
import { Configuracoes } from "./pages/Configuracoes";
import { Fila } from "./pages/Fila";
import { Glossario } from "./pages/Glossario";
import { Glossarios } from "./pages/Glossarios";
import { Leitor } from "./pages/Leitor";
import { Obra } from "./pages/Obra";

export default function App() {
  const { pathname } = useLocation();
  const { nuvem, carregando } = useModo();
  const precisaEntrar = useSyncExternalStore(assinarPrecisaEntrar, lerPrecisaEntrar);
  // Cada tela nova começa no topo.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  // Um instante só, enquanto descobre se está no computador ou no site da internet.
  if (carregando) {
    return (
      <div className="flex min-h-dvh items-center justify-center bg-creme">
        <Carregando texto="Abrindo…" />
      </div>
    );
  }

  if (precisaEntrar) return <EntreDeNovo />;

  // Rotas que só existem no computador: no site, voltam para a biblioteca.
  const soNoComputador = (elemento: ReactNode) => (nuvem ? <Navigate to="/" replace /> : elemento);

  return (
    <>
      {/* A fila trabalha sozinha no computador: mantém a biblioteca e as obras em dia em qualquer tela. */}
      {!nuvem && <SincronizarFila />}
      <Routes>
        <Route path="/" element={<Biblioteca />} />
        <Route path="/obras/:id" element={<Obra />} />
        <Route path="/obras/:id/glossario" element={soNoComputador(<Glossario />)} />
        <Route path="/glossarios" element={soNoComputador(<Glossarios />)} />
        <Route path="/configuracoes" element={soNoComputador(<Configuracoes />)} />
        <Route path="/fila" element={soNoComputador(<Fila />)} />
        <Route path="/capitulos/:id" element={<Leitor />} />
        <Route path="*" element={<PaginaNaoEncontrada />} />
      </Routes>
    </>
  );
}

function SincronizarFila() {
  useSincronizarFila();
  return null;
}

/** No site da internet: o login venceu e recarregar não bastou. */
function EntreDeNovo() {
  return (
    <div className="fundo-poa flex min-h-dvh items-center justify-center px-5 py-10">
      <EstadoComMascote
        humor="dormindo"
        titulo="Entre de novo"
        acao={
          <Botao variante="primario" onClick={recarregarParaEntrar}>
            Recarregar
          </Botao>
        }
      >
        <p>
          Faz um tempinho que você entrou, então o site pede o login de novo. Toque em{" "}
          <strong className="font-medium text-espresso">Recarregar</strong> e entre com o seu e-mail e o código que
          chega nele ♡
        </p>
      </EstadoComMascote>
    </div>
  );
}

function PaginaNaoEncontrada() {
  return (
    <Layout>
      <div className="pt-6">
        <EstadoComMascote
          humor="preocupado"
          titulo="Esta página não existe"
          acao={
            <Link to="/" className={classesBotao("primario")}>
              Ir para a biblioteca
            </Link>
          }
        >
          <p>O endereço pode estar errado.</p>
        </EstadoComMascote>
      </div>
    </Layout>
  );
}

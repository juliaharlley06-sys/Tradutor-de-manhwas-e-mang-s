import { useEffect } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import {
  useSincronizarEmPortugues,
  useSincronizarFila,
  useSincronizarIpad,
  useSincronizarPasta,
  useSincronizarSites,
} from "./api/consultas";
import { AvisoApagado } from "./components/AvisoApagado";
import { classesBotao } from "./components/Botao";
import { EstadoComMascote } from "./components/Estados";
import { Layout } from "./components/Layout";
import { Apagados } from "./pages/Apagados";
import { Biblioteca } from "./pages/Biblioteca";
import { Configuracoes } from "./pages/Configuracoes";
import { Diario } from "./pages/Diario";
import { Fila } from "./pages/Fila";
import { Glossario } from "./pages/Glossario";
import { Glossarios } from "./pages/Glossarios";
import { Leitor } from "./pages/Leitor";
import { Obra } from "./pages/Obra";
import { Sites } from "./pages/Sites";

export default function App() {
  const { pathname } = useLocation();
  // O servidor trabalha sozinho (a fila, a pasta, os sites, o iPad, os capítulos em português): a biblioteca e as obras
  // ficam em dia em qualquer tela.
  useSincronizarFila();
  useSincronizarPasta();
  useSincronizarSites();
  useSincronizarIpad();
  useSincronizarEmPortugues();
  // Cada tela nova começa no topo.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  return (
    <>
      <Routes>
        <Route path="/" element={<Biblioteca />} />
        <Route path="/obras/:id" element={<Obra />} />
        <Route path="/obras/:id/glossario" element={<Glossario />} />
        <Route path="/glossarios" element={<Glossarios />} />
        <Route path="/sites" element={<Sites />} />
        <Route path="/diario" element={<Diario />} />
        <Route path="/configuracoes" element={<Configuracoes />} />
        <Route path="/apagados" element={<Apagados />} />
        <Route path="/fila" element={<Fila />} />
        <Route path="/capitulos/:id" element={<Leitor />} />
        <Route path="*" element={<PaginaNaoEncontrada />} />
      </Routes>
      <AvisoApagado />
    </>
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

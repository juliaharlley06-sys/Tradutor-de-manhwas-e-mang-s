import { useEffect } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import { classesBotao } from "./components/Botao";
import { EstadoComMascote } from "./components/Estados";
import { Layout } from "./components/Layout";
import { Biblioteca } from "./pages/Biblioteca";
import { Leitor } from "./pages/Leitor";
import { Obra } from "./pages/Obra";
import { RevisarTextos } from "./pages/RevisarTextos";

export default function App() {
  const { pathname } = useLocation();
  // Cada tela nova começa no topo.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  return (
    <Routes>
      <Route path="/" element={<Biblioteca />} />
      <Route path="/obras/:id" element={<Obra />} />
      <Route path="/capitulos/:id" element={<Leitor />} />
      <Route path="/capitulos/:id/textos" element={<RevisarTextos />} />
      <Route path="*" element={<PaginaNaoEncontrada />} />
    </Routes>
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

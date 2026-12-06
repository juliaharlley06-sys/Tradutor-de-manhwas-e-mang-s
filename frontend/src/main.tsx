import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { ErroApi } from "./api/cliente";
import App from "./App";
import { PortaoDoPin } from "./components/PortaoDoPin";
import "./index.css";

const clienteQuery = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      // Tenta de novo só uma vez, e nunca quando o pedido não existe (404/422) ou falta o PIN (401).
      retry: (tentativas, erro) =>
        tentativas < 1 &&
        !(erro instanceof ErroApi && (erro.status === 401 || erro.status === 404 || erro.status === 422)),
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={clienteQuery}>
      <BrowserRouter>
        {/* No iPad, pede o PIN antes de abrir o app (no computador, passa direto). */}
        <PortaoDoPin>
          <App />
        </PortaoDoPin>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);

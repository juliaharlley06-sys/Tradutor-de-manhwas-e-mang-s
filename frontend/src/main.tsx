import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import { ErroApi } from "./api/cliente";
import App from "./App";
import "./index.css";

const clienteQuery = new QueryClient({
  defaultOptions: {
    // O servidor é este computador: os pedidos não esperam a internet voltar.
    mutations: { networkMode: "always" },
    queries: {
      networkMode: "always",
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      // Tenta de novo só uma vez, e nunca quando o pedido não existe (404/422).
      retry: (tentativas, erro) =>
        tentativas < 1 && !(erro instanceof ErroApi && (erro.status === 404 || erro.status === 422)),
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={clienteQuery}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);

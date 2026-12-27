import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Só o que este arquivo usa do Node (sem instalar os tipos do Node inteiros).
declare const process: { env: Record<string, string | undefined> };

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // Encaminha as chamadas /api para o backend FastAPI (porta 8000; outra só nos testes)
    proxy: {
      "/api": `http://127.0.0.1:${process.env.TRADUTOR_PORTA_BACKEND ?? "8000"}`,
    },
  },
});

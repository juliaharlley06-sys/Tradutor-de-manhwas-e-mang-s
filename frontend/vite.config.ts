import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // Aceita outros aparelhos (iPad no Wi-Fi de casa ou pelo Tailscale). Eles só usam o app com o
    // PIN: o backend confere (backend/app/services/acesso.py).
    host: true,
    // Nomes do Tailscale (ex.: computador.tailnet.ts.net); endereços IP já são aceitos.
    allowedHosts: [".ts.net"],
    // Encaminha as chamadas /api para o backend FastAPI, que só escuta neste computador.
    // `xfwd` põe o endereço de quem pediu no X-Forwarded-For (é assim que o backend sabe se o
    // pedido veio do próprio computador ou de outro aparelho).
    proxy: {
      "/api": { target: "http://127.0.0.1:8000", xfwd: true },
    },
  },
});

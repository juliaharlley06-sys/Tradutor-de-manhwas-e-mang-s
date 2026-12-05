import { useEffect, useState } from "react";

type Estado = "carregando" | "ok" | "erro";

export default function App() {
  const [estado, setEstado] = useState<Estado>("carregando");
  const [mensagem, setMensagem] = useState("");

  useEffect(() => {
    fetch("/api/health")
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((dados) => {
        setEstado("ok");
        setMensagem(dados.mensagem);
      })
      .catch(() => {
        setEstado("erro");
        setMensagem("Não foi possível falar com o backend. Ele está rodando na porta 8000?");
      });
  }, []);

  const cor = {
    carregando: "text-slate-400",
    ok: "text-emerald-400",
    erro: "text-rose-400",
  }[estado];

  return (
    <main className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center">
      <div className="text-center space-y-3">
        <h1 className="text-3xl font-semibold">Tradutor de Manhwas e Mangás</h1>
        <p className={cor}>{estado === "carregando" ? "Conectando ao backend..." : mensagem}</p>
      </div>
    </main>
  );
}

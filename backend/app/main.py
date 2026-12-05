from fastapi import FastAPI

app = FastAPI(title="Tradutor de Manhwas e Mangás")


@app.get("/api/health")
def health() -> dict[str, str]:
    """Verifica se o backend está no ar."""
    return {"status": "ok", "mensagem": "Backend do tradutor funcionando"}

"""O ícone do Mochi (Tradutor.pyw) pergunta se o app está trabalhando antes de fechar."""

import threading

from fastapi.testclient import TestClient

from app.main import app
from app.services import tarefas


def test_diz_se_esta_trabalhando():
    with TestClient(app) as client:
        assert client.get("/api/ocupado").json() == {"trabalhando": False}
        liberar = threading.Event()
        tarefa_id = tarefas.iniciar(lambda _id: liberar.wait(10))
        try:
            assert client.get("/api/ocupado").json() == {"trabalhando": True}
        finally:
            liberar.set()
        for _ in range(100):  # a tarefa termina (sem se marcar como concluída: não importa)
            if tarefas.em_andamento() == 0:
                break
            threading.Event().wait(0.05)
        assert client.get("/api/ocupado").json() == {"trabalhando": False}

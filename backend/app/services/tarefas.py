"""Tarefas em segundo plano (ex.: baixar um capítulo por link), com progresso consultável.

As tarefas ficam só na memória: se o backend for desligado, as em andamento se perdem.
"""

import threading
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass

from app.pipeline.importacao import ErroImportacao


@dataclass
class Tarefa:
    id: str
    estado: str = "em_andamento"  # em_andamento | concluida | erro
    etapa: str = "Começando…"
    feito: int = 0
    total: int | None = None
    capitulo_id: int | None = None
    erro: str | None = None
    aviso: str | None = None


_tarefas: dict[str, Tarefa] = {}
_trava = threading.Lock()


def obter(tarefa_id: str) -> dict | None:
    with _trava:
        tarefa = _tarefas.get(tarefa_id)
        return asdict(tarefa) if tarefa else None


def atualizar(tarefa_id: str, **campos) -> None:
    with _trava:
        tarefa = _tarefas[tarefa_id]
        for nome, valor in campos.items():
            setattr(tarefa, nome, valor)


def iniciar(trabalho: Callable[[str], None]) -> str:
    """Roda `trabalho(tarefa_id)` numa thread e devolve o id da tarefa.

    Erros do tipo ErroImportacao viram mensagem amigável; outros viram uma mensagem genérica.
    """
    tarefa_id = uuid.uuid4().hex
    with _trava:
        _tarefas[tarefa_id] = Tarefa(id=tarefa_id)

    def executar() -> None:
        try:
            trabalho(tarefa_id)
        except ErroImportacao as erro:
            atualizar(tarefa_id, estado="erro", erro=str(erro))
        except Exception:  # noqa: BLE001
            atualizar(tarefa_id, estado="erro", erro="Aconteceu um erro inesperado. Tente de novo.")
            raise

    threading.Thread(target=executar, daemon=True).start()
    return tarefa_id

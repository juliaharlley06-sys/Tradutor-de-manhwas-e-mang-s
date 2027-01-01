"""Tarefas em segundo plano (ex.: baixar, ler, traduzir, limpar), com progresso consultável.

As tarefas ficam só na memória: se o backend for desligado, as em andamento se perdem.

Uma tarefa pode ser "encadeada" (o botão único "Processar capítulo"): várias etapas rodam uma
depois da outra na mesma tarefa. Nesse modo, quando uma etapa termina, a tarefa não é dada como
concluída: a mensagem final da etapa é guardada para o resumo do fim.
"""

import threading
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field

from app.pipeline.importacao import ErroImportacao


class CapituloOcupado(Exception):
    """Já existe uma tarefa mexendo neste capítulo."""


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
    # Só nas tarefas encadeadas: passo atual (começa em 1), quantos são e o nome do passo.
    passo: int | None = None
    total_passos: int | None = None
    nome_passo: str | None = None
    encadeada: bool = False
    resultados: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


_tarefas: dict[str, Tarefa] = {}
_trava = threading.Lock()
_capitulos_ocupados: set[int] = set()
_rodando = 0  # trabalhos rodando agora (ver `trabalhando`)


def obter(tarefa_id: str) -> dict | None:
    with _trava:
        tarefa = _tarefas.get(tarefa_id)
        return asdict(tarefa) if tarefa else None


def atualizar(tarefa_id: str, **campos) -> None:
    with _trava:
        tarefa = _tarefas[tarefa_id]
        if tarefa.encadeada and campos.get("estado") == "concluida":
            # Fim de uma etapa do processamento: guarda o resumo e segue para a próxima.
            campos.pop("estado")
            if etapa := campos.pop("etapa", None):
                tarefa.resultados.append(etapa)
            if aviso := campos.pop("aviso", None):
                tarefa.avisos.append(aviso)
        for nome, valor in campos.items():
            setattr(tarefa, nome, valor)


def em_andamento() -> int:
    """Quantas tarefas estão trabalhando agora (o ícone do Mochi pergunta antes de fechar o app)."""
    with _trava:
        return _rodando


@contextmanager
def trabalhando() -> Iterator[None]:
    """O app está ocupado: quem for fechar é avisado."""
    global _rodando
    with _trava:
        _rodando += 1
    try:
        yield
    finally:
        with _trava:
            _rodando -= 1


def capitulo_ocupado(capitulo_id: int) -> bool:
    with _trava:
        return capitulo_id in _capitulos_ocupados


def criar(capitulo_id: int | None = None) -> str:
    """Cria a tarefa (sem rodar). Com `capitulo_id`, reserva o capítulo: se outra tarefa já está
    mexendo nele, levanta CapituloOcupado. Depois, rode com `executar` (que libera o capítulo)."""
    tarefa_id = uuid.uuid4().hex
    with _trava:
        if capitulo_id is not None:
            if capitulo_id in _capitulos_ocupados:
                raise CapituloOcupado
            _capitulos_ocupados.add(capitulo_id)
        _tarefas[tarefa_id] = Tarefa(id=tarefa_id, capitulo_id=capitulo_id)
    return tarefa_id


def executar(tarefa_id: str, trabalho: Callable[[str], None], capitulo_id: int | None = None) -> None:
    """Roda `trabalho(tarefa_id)` aqui mesmo. Erros do tipo ErroImportacao viram mensagem amigável;
    outros viram uma mensagem genérica (e seguem adiante)."""
    try:
        with trabalhando():
            trabalho(tarefa_id)
    except ErroImportacao as erro:
        atualizar(tarefa_id, estado="erro", erro=str(erro))
    except Exception:  # noqa: BLE001
        atualizar(tarefa_id, estado="erro", erro="Aconteceu um erro inesperado. Tente de novo.")
        raise
    finally:
        with _trava:
            _capitulos_ocupados.discard(capitulo_id)


def iniciar(trabalho: Callable[[str], None], capitulo_id: int | None = None) -> str:
    """Roda `trabalho(tarefa_id)` numa thread e devolve o id da tarefa (ver `criar` e `executar`)."""
    tarefa_id = criar(capitulo_id)
    threading.Thread(target=executar, args=(tarefa_id, trabalho, capitulo_id), daemon=True).start()
    return tarefa_id

"""O botão único "Processar capítulo": ler o texto → traduzir → limpar → colocar a tradução,
numa tarefa só. (Exportar é um botão separado.)

Cada etapa pula o que já está feito, então rodar de novo continua de onde parou. O capítulo que já está em português tem só
duas etapas, ler e tirar os anúncios (ver ja_em_portugues.py), também quando é a leitura que descobre isso.

Uma etapa por vez no computador inteiro: cada uma carrega um modelo grande, e a máquina tem 8 GB. O capítulo que a
usuária manda processar na hora (ou acabou de importar) passa na frente da fila assim que a etapa atual termina.
"""

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Pagina
from app.services import ja_em_portugues, tarefas, tempo
from app.services.insercao import colocar_traducao
from app.services.leitura import ler_capitulo
from app.services.limpeza import limpar_capitulo
from app.services.traducao import traduzir_capitulo

# (nome, o que o tempo dela mede, o que faz). Sem medida: limpar só os anúncios não diz quanto leva limpar uma página.
Etapa = tuple[str, str | None, Callable[[], bool | None]]

_vez = threading.Condition()
_etapa_rodando = False
_na_frente = 0  # capítulos que ela mandou processar na hora e ainda não terminaram


@contextmanager
def minha_vez(tarefa_id: str | None = None, na_frente: bool = False) -> Iterator[None]:
    """Uma etapa, ou os ajustes de quando o app abre (sem `tarefa_id`). Os dois mexem nos mesmos capítulos: ao mesmo
    tempo, um apagava o texto que o outro ia mudar, e dava erro."""
    global _etapa_rodando

    def livre() -> bool:
        return not _etapa_rodando and (na_frente or not _na_frente)

    with _vez:
        if not livre():
            if tarefa_id:
                tarefas.atualizar(tarefa_id, etapa="Esperando a vez: o app está terminando outro trabalho…")
            _vez.wait_for(livre)
            if tarefa_id:
                tarefas.atualizar(tarefa_id, etapa="Começando…")
        _etapa_rodando = True
    try:
        yield
    finally:
        with _vez:
            _etapa_rodando = False
            _vez.notify_all()


@contextmanager
def _na_frente_da_fila() -> Iterator[None]:
    global _na_frente
    with _vez:
        _na_frente += 1
    try:
        yield
    finally:
        with _vez:
            _na_frente -= 1
            _vez.notify_all()


def processar_na_frente(tarefa_id: str, capitulo_id: int, idioma: str) -> None:
    """O capítulo que ela mandou processar na hora: a fila espera ele ficar pronto."""
    with _na_frente_da_fila():
        processar_capitulo(tarefa_id, capitulo_id, idioma, na_frente=True)


def so_uma_etapa(tarefa_id: str, etapa: Callable[[str], bool | None]) -> bool:
    """A etapa que ela pediu sozinha, no menu do capítulo. Devolve se a leitura descobriu que ele já está em português."""
    with _na_frente_da_fila(), minha_vez(tarefa_id, na_frente=True):
        return bool(etapa(tarefa_id))


def _pendente(capitulo_id: int) -> dict[str, float]:
    with SessionLocal() as db:
        capitulo = db.scalar(
            select(Capitulo).where(Capitulo.id == capitulo_id)
            .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        )
        return tempo.pendente(capitulo) if capitulo else tempo.NADA


def _medir_textos_por_megapixel(capitulo_id: int, antes: dict[str, float]) -> None:
    """Depois da leitura: quantos textos para traduzir cada megapixel lido tinha (para estimar a
    tradução de capítulos ainda não lidos)."""
    if antes["novas"] < 0.05:
        return
    conhecidos_antes = antes["traducao"] - antes["novas"] * tempo.taxas()["textos_por_mp"]
    depois = _pendente(capitulo_id)
    if depois["leitura"] < 0.01:
        medida = max(0.0, depois["traducao"] - conhecidos_antes) / antes["novas"]
        tempo.registrar("textos_por_mp", medida, antes["novas"])


def processar_capitulo(tarefa_id: str, capitulo_id: int, idioma: str, na_frente: bool = False) -> None:
    traduzir: list[Etapa] = [
        ("Ler o texto", "leitura", lambda: ler_capitulo(tarefa_id, capitulo_id, idioma, refazer=False)),
        ("Traduzir", "traducao", lambda: traduzir_capitulo(tarefa_id, capitulo_id, refazer=False)),
        ("Limpar as páginas", "limpeza", lambda: limpar_capitulo(tarefa_id, capitulo_id, refazer=False)),
        ("Colocar a tradução", "insercao", lambda: colocar_traducao(tarefa_id, capitulo_id, refazer=False)),
    ]
    so_os_anuncios: list[Etapa] = [
        ("Ler o texto", "leitura", lambda: ler_capitulo(tarefa_id, capitulo_id, ja_em_portugues.LEITOR, refazer=False)),
        ("Tirar os anúncios", None, lambda: _tirar_os_anuncios(tarefa_id, capitulo_id)),
    ]
    fim = "Pronto! O capítulo foi processado."
    if ja_em_portugues.esta(capitulo_id) or _uma_por_uma(tarefa_id, capitulo_id, traduzir, na_frente):
        fim = "Pronto! Este capítulo já está em português."
        _uma_por_uma(tarefa_id, capitulo_id, so_os_anuncios, na_frente)

    tarefas.atualizar(tarefa_id, encadeada=False)  # antes do fim, senão o fim seria guardado como etapa
    andamento = tarefas.obter(tarefa_id)
    resumo = [r.removeprefix("Pronto! ") for r in andamento["resultados"]]
    tarefas.atualizar(
        tarefa_id,
        estado="concluida",
        etapa=fim,
        aviso=" ".join(andamento["avisos"]) or None,
        resultados=resumo,
        feito=andamento["total_passos"],
        total=andamento["total_passos"],
    )


def _uma_por_uma(tarefa_id: str, capitulo_id: int, etapas: list[Etapa], na_frente: bool) -> bool:
    """Devolve True se a leitura descobriu que o capítulo já está em português, e parou ali."""
    tarefas.atualizar(tarefa_id, encadeada=True, total_passos=len(etapas), capitulo_id=capitulo_id)
    for numero, (nome, qual, etapa) in enumerate(etapas, start=1):
        tarefas.atualizar(tarefa_id, passo=numero, nome_passo=nome, etapa="Começando…", feito=0, total=None)
        with minha_vez(tarefa_id, na_frente):
            if qual is None:
                etapa()
                continue
            antes = _pendente(capitulo_id)
            # Mede quanto a etapa levou, para o tempo estimado ficar certo neste computador.
            if tempo.medir(qual, antes[qual], etapa):
                return True
        if qual == "leitura":
            _medir_textos_por_megapixel(capitulo_id, antes)
    return False


def _tirar_os_anuncios(tarefa_id: str, capitulo_id: int) -> None:
    limpar_capitulo(tarefa_id, capitulo_id, refazer=False)
    ja_em_portugues.terminar(capitulo_id)

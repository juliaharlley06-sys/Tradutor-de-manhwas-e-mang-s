"""Fila de processamento: vários capítulos processados um depois do outro ("Processar capítulo"
em cada um), sem a usuária precisar esperar um terminar para mandar o próximo.

Um de cada vez de propósito: os modelos (leitura, tradutor, limpeza) ocupam muita memória e a
máquina tem 8 GB. A ordem fica no banco (`Capitulo.fila_ordem`), então a fila continua quando o
app abre de novo (`retomar`). Cada capítulo usa o idioma da obra.

Os que já estão em português passam na frente: só perdem os anúncios (ver ja_em_portugues.py), em um ou dois minutos.
Capítulo que falha volta sozinho para o fim da fila (`TENTATIVAS`). O que o próprio app manda refazer
(um tradutor melhor chegou) entra "sem pressa": espera tudo o que a usuária pediu.
"""

import threading
import time
from collections import deque

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.models.tabelas import Capitulo
from app.services import tarefas, tempo
from app.services.lista import pronto

ESPERA_SE_OCUPADO = 2.0  # segundos, quando o capítulo está ocupado por outra tarefa
SEM_PRESSA = 1_000_000  # `fila_ordem` daqui para cima: trabalho que o próprio app pediu
TENTATIVAS = 3  # por capítulo (a internet caiu no meio de um download, faltou memória…)
ESPERA_DEPOIS_DE_FALHAR = 20.0  # segundos
VALIDADE_DA_ESTIMATIVA = 300.0  # segundos, para os capítulos que só esperam
_ORDEM = (Capitulo.fila_ordem >= SEM_PRESSA, Capitulo.em_portugues.is_not(True), Capitulo.fila_ordem)
_trava = threading.Lock()
_rodando = False
_atual: dict | None = None  # {"capitulo_id", "tarefa_id"} do capítulo em processamento
_recentes: deque = deque(maxlen=30)  # resultado dos últimos capítulos (o mais novo primeiro)
_falhas: dict[int, int] = {}  # quantas vezes cada capítulo da fila já falhou
_estimativas: dict[int, tuple[float, int]] = {}  # capítulo → (quando foi feita, segundos)


def _fim_da_fila(db: Session, sem_pressa: bool) -> int:
    parte = Capitulo.fila_ordem >= SEM_PRESSA if sem_pressa else Capitulo.fila_ordem < SEM_PRESSA
    return (db.scalar(select(func.max(Capitulo.fila_ordem)).where(parte)) or (SEM_PRESSA if sem_pressa else 0)) + 1


def adicionar(capitulo_ids: list[int], sem_pressa: bool = False) -> int:
    """Põe os capítulos no fim da fila (os que já estão nela ficam onde estão, a não ser que a usuária
    peça um que estava "sem pressa"). Devolve quantos entraram."""
    entraram = 0
    with SessionLocal() as db:
        proxima = _fim_da_fila(db, sem_pressa)
        for capitulo_id in capitulo_ids:
            capitulo = db.get(Capitulo, capitulo_id)
            if capitulo is None or (capitulo.em_portugues and pronto(capitulo)):
                continue
            if capitulo.fila_ordem is not None and (sem_pressa or capitulo.fila_ordem < SEM_PRESSA):
                continue
            capitulo.fila_ordem = proxima
            _estimativas.pop(capitulo_id, None)
            proxima += 1
            entraram += 1
        db.commit()
    _garantir_trabalhador()
    return entraram


def remover(capitulo_id: int) -> bool:
    """Tira da fila um capítulo que ainda está esperando (o que está em processamento continua). O que já está em português
    fica pronto como veio, com os anúncios."""
    from app.services.ja_em_portugues import deixar_pronto

    with _trava:
        if _atual and _atual["capitulo_id"] == capitulo_id:
            return False
    with SessionLocal() as db:
        capitulo = db.get(Capitulo, capitulo_id)
        if capitulo is None or capitulo.fila_ordem is None:
            return False
        capitulo.fila_ordem = None
        em_portugues = capitulo.em_portugues
        db.commit()
    if em_portugues:
        deixar_pronto(capitulo_id)
    return True


def retomar() -> None:
    """Ao abrir o app: continua a fila que ficou (se houver)."""
    _garantir_trabalhador()


def estado() -> dict:
    with _trava:
        atual = dict(_atual) if _atual else None
        recentes = list(_recentes)
    with SessionLocal() as db:
        capitulos = db.scalars(select(Capitulo).where(Capitulo.fila_ordem.is_not(None)).order_by(*_ORDEM)).all()
        itens = []
        for capitulo in capitulos:
            processando = atual is not None and atual["capitulo_id"] == capitulo.id
            itens.append(
                {
                    **_descricao(capitulo),
                    "estado": "processando" if processando else "esperando",
                    "tarefa_id": atual["tarefa_id"] if processando else None,
                }
            )
            itens[-1]["segundos_estimados"] = _segundos_estimados(capitulo, processando)
    itens.sort(key=lambda item: item["estado"] != "processando")  # o que está rodando primeiro
    return {"itens": itens, "recentes": recentes, "segundos_total": sum(i["segundos_estimados"] for i in itens)}


def _segundos_estimados(capitulo: Capitulo, processando: bool) -> int:
    """Para contar o que falta num capítulo é preciso ler todos os textos dele, e a tela pergunta a cada 3 segundos:
    com a biblioteca inteira na fila (80 capítulos), cada resposta levava 7. O que falta num capítulo que só espera
    quase não muda, então a conta dele vale por alguns minutos."""
    feita_em, segundos = _estimativas.get(capitulo.id, (0.0, 0))
    if processando or not feita_em or time.monotonic() - feita_em > VALIDADE_DA_ESTIMATIVA:
        segundos = tempo.segundos_estimados(capitulo)
        _estimativas[capitulo.id] = (time.monotonic(), segundos)
    return segundos


def _descricao(capitulo: Capitulo) -> dict:
    return {
        "capitulo_id": capitulo.id,
        "obra_id": capitulo.obra_id,
        "obra_titulo": capitulo.obra.titulo,
        "numero": capitulo.numero,
        "titulo": capitulo.titulo,
    }


def _garantir_trabalhador() -> None:
    global _rodando
    with _trava:
        if _rodando:
            return
        _rodando = True
    threading.Thread(target=_trabalhar, daemon=True).start()


def _proximo() -> int | None:
    with SessionLocal() as db:
        return db.scalar(select(Capitulo.id).where(Capitulo.fila_ordem.is_not(None)).order_by(*_ORDEM).limit(1))


def _trabalhar() -> None:
    global _rodando, _atual
    while True:
        with _trava:
            capitulo_id = _proximo()
            if capitulo_id is None:
                _rodando = False
                return
            # Já conta como "em processamento": não dá mais para tirar da fila.
            _atual = {"capitulo_id": capitulo_id, "tarefa_id": None}
        esperar = 0.0
        try:
            esperar = _processar_um(capitulo_id)
        except Exception:  # noqa: BLE001  (um capítulo com problema não para a fila)
            _sair_da_fila(capitulo_id)
        finally:
            with _trava:
                _atual = None
        time.sleep(esperar)


def _tentar_de_novo(capitulo_id: int) -> bool:
    """Capítulo que falhou volta para o fim da fila. False = já tentou demais."""
    _falhas[capitulo_id] = _falhas.get(capitulo_id, 0) + 1
    with SessionLocal() as db:
        capitulo = db.get(Capitulo, capitulo_id)
        if _falhas[capitulo_id] >= TENTATIVAS or capitulo is None or capitulo.fila_ordem is None:
            del _falhas[capitulo_id]
            return False
        capitulo.fila_ordem = _fim_da_fila(db, sem_pressa=capitulo.fila_ordem >= SEM_PRESSA)
        db.commit()
    return True


def _sair_da_fila(capitulo_id: int) -> None:
    with SessionLocal() as db:
        capitulo = db.get(Capitulo, capitulo_id)
        if capitulo is not None:
            capitulo.fila_ordem = None
            db.commit()


def _registrar(descricao: dict, estado: str, mensagem: str, tarefa_id: str | None) -> None:
    with _trava:
        _recentes.appendleft({**descricao, "estado": estado, "mensagem": mensagem, "tarefa_id": tarefa_id})


def _processar_um(capitulo_id: int) -> float:
    """Processa o capítulo e o tira da fila. Devolve quantos segundos esperar antes do próximo."""
    from app.services.ja_em_portugues import deixar_pronto, esta
    from app.services.processamento import processar_capitulo

    with SessionLocal() as db:
        capitulo = db.get(Capitulo, capitulo_id)
        descricao = _descricao(capitulo)
        idioma = capitulo.obra.idioma_original
    if not idioma and not esta(capitulo_id):
        _registrar(descricao, "erro", "Escolha o idioma original da obra antes de processar.", None)
        _sair_da_fila(capitulo_id)
        return 0.0

    try:
        tarefa_id = tarefas.criar(capitulo_id)
    except tarefas.CapituloOcupado:
        return ESPERA_SE_OCUPADO  # outra tarefa está mexendo nele: tenta de novo daqui a pouco
    with _trava:
        if _atual is not None:
            _atual["tarefa_id"] = tarefa_id
    try:
        tarefas.executar(tarefa_id, lambda tid: processar_capitulo(tid, capitulo_id, idioma), capitulo_id)
    except Exception:  # noqa: BLE001  (já virou mensagem na tarefa)
        pass
    resultado = tarefas.obter(tarefa_id) or {}
    if resultado.get("estado") == "erro":
        if _tentar_de_novo(capitulo_id):
            return ESPERA_DEPOIS_DE_FALHAR
        if esta(capitulo_id):
            deixar_pronto(capitulo_id)
            _registrar(descricao, "concluida", "Não consegui procurar os anúncios: o capítulo ficou como veio.", tarefa_id)
        else:
            _registrar(descricao, "erro", resultado.get("erro") or "Não consegui processar.", tarefa_id)
    else:
        _falhas.pop(capitulo_id, None)
        _registrar(descricao, "concluida", resultado.get("etapa") or "Pronto!", tarefa_id)
    _sair_da_fila(capitulo_id)
    return 0.0

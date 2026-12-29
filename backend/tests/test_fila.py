"""Testes da importação de vários capítulos de uma vez e da fila de processamento."""

import io
import threading
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Capitulo
from app.pipeline.lote import numero_do_nome, planejar
from app.services import configuracoes, fila, tarefas


# ---------- Número do capítulo pelo nome ----------

@pytest.mark.parametrize(
    "nome, numero",
    [
        ("Cap 12", 12),
        ("Capítulo 7", 7),
        ("Chapter 012", 12),
        ("ch.15", 15),
        ("Vol 2 Ch 15", 15),
        ("12.5", 12.5),
        ("Cap 3,5", 3.5),
        ("[Grupo] Titulo - 012 [1080p]", 12),
        ("My Hero 2024 - 101", 101),
        ("S2 - 05", 5),
        ("Episode 40.cbz", 40),
        ("#8", 8),
        ("Extra", None),
    ],
)
def test_numero_do_nome(nome, numero):
    assert numero_do_nome(nome) == numero


def test_planejar_ordena_marca_repetidos_e_numera_os_sem_numero():
    plano = planejar(["Cap 10", "Cap 2", "Especial", "Cap 1", "Chapter 2"], numeros_existentes={1.0})
    assert [(c.nome, c.numero, c.numero_adivinhado, c.repetido) for c in plano] == [
        ("Cap 1", 1, False, True),  # a obra já tem o 1
        ("Cap 2", 2, False, False),
        ("Chapter 2", 2, False, True),  # repete o 2 do lote
        ("Cap 10", 10, False, False),
        ("Especial", 11, True, False),  # sem número: depois do maior
    ]


# ---------- Fila ----------

def _png():
    buffer = io.BytesIO()
    Image.new("RGB", (60, 80), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def _obra_com_capitulos(client, numeros, idioma="en"):
    obra = client.post("/api/obras", json={"titulo": "Fila de capítulos", "idioma_original": idioma}).json()
    ids = []
    for numero in numeros:
        cap = client.post(
            f"/api/obras/{obra['id']}/capitulos",
            files=[("arquivos", ("1.png", _png(), "image/png"))],
            data={"numero": str(numero)},
        ).json()
        ids.append(cap["id"])
    return obra, ids


def _esperar_fila_vazia():
    for _ in range(500):
        if not fila.estado()["itens"] and not fila._rodando:
            return
        time.sleep(0.01)
    raise AssertionError("a fila não terminou")


@pytest.fixture
def processamento_falso(monkeypatch):
    """Troca o "Processar capítulo" por um que só anota a ordem (e falha no capítulo pedido)."""
    feitos: list[int] = []
    falhar: set[int] = set()
    liberar = threading.Event()
    liberar.set()

    def processar(tarefa_id, capitulo_id, idioma, motor):
        liberar.wait(5)
        feitos.append(capitulo_id)
        if capitulo_id in falhar:
            raise RuntimeError("deu errado")
        tarefas.atualizar(tarefa_id, estado="concluida", etapa="Pronto! O capítulo foi processado.")

    monkeypatch.setattr("app.services.processamento.processar_capitulo", processar)
    monkeypatch.setattr(configuracoes, "credencial_do_computador", lambda: False)
    monkeypatch.setattr(fila, "ESPERA_DEPOIS_DE_FALHAR", 0.0)
    configuracoes._gravar({})
    yield feitos, falhar, liberar
    liberar.set()
    _esperar_fila_vazia()
    configuracoes._gravar({})


def test_planejar_lote_pela_api():
    with TestClient(app) as client:
        obra, _ = _obra_com_capitulos(client, [1])
        resposta = client.post(
            f"/api/obras/{obra['id']}/capitulos/planejar-lote", json={"nomes": ["Cap 2", "Cap 1", "Extra"]}
        )
        assert resposta.status_code == 200
        assert [(c["nome"], c["numero"], c["repetido"]) for c in resposta.json()] == [
            ("Cap 1", 1, True),
            ("Cap 2", 2, False),
            ("Extra", 3, False),
        ]
        assert client.post("/api/obras/999999/capitulos/planejar-lote", json={"nomes": []}).status_code == 404


def test_fila_processa_um_de_cada_vez_na_ordem_e_continua_depois_de_erro(processamento_falso):
    feitos, falhar, liberar = processamento_falso
    with TestClient(app) as client:
        _, ids = _obra_com_capitulos(client, [1, 2, 3])
        falhar.add(ids[1])
        liberar.clear()  # segura o primeiro para ver a fila esperando
        resposta = client.post("/api/fila", json={"capitulo_ids": ids})
        assert resposta.status_code == 202 and resposta.json() == {"adicionados": 3}
        # Os que já estão na fila não entram de novo.
        assert client.post("/api/fila", json={"capitulo_ids": ids[:1]}).json() == {"adicionados": 0}

        for _ in range(200):
            estado = client.get("/api/fila").json()
            if estado["itens"] and estado["itens"][0]["estado"] == "processando":
                break
            time.sleep(0.01)
        assert [(i["capitulo_id"], i["estado"]) for i in estado["itens"]] == [
            (ids[0], "processando"),
            (ids[1], "esperando"),
            (ids[2], "esperando"),
        ]
        assert estado["itens"][0]["tarefa_id"]
        assert estado["itens"][0]["obra_titulo"] == "Fila de capítulos"

        liberar.set()
        _esperar_fila_vazia()
        # O que falhou volta para o fim da fila e tenta mais duas vezes antes de desistir.
        assert feitos == [ids[0], ids[1], ids[2], ids[1], ids[1]]
        recentes = client.get("/api/fila").json()["recentes"][:3]
        assert [(r["capitulo_id"], r["estado"]) for r in recentes] == [
            (ids[1], "erro"),
            (ids[2], "concluida"),
            (ids[0], "concluida"),
        ]
        with SessionLocal() as db:
            assert all(db.get(Capitulo, i).fila_ordem is None for i in ids)


def test_falha_passageira_se_resolve_sozinha(processamento_falso):
    feitos, falhar, liberar = processamento_falso
    with TestClient(app) as client:
        _, [um, dois] = _obra_com_capitulos(client, [1, 2])
        falhar.add(um)
        liberar.clear()
        client.post("/api/fila", json={"capitulo_ids": [um, dois]})
        liberar.set()
        for _ in range(500):
            if dois in feitos:
                falhar.clear()  # "a internet voltou"
                break
            time.sleep(0.001)
        _esperar_fila_vazia()
        recentes = client.get("/api/fila").json()["recentes"]
        assert next(r["estado"] for r in recentes if r["capitulo_id"] == um) == "concluida"
        assert fila._falhas == {}


def test_o_que_o_app_manda_refazer_espera_o_que_ela_pediu(processamento_falso):
    feitos, _, liberar = processamento_falso
    with TestClient(app) as client:
        _, ids = _obra_com_capitulos(client, [1, 2, 3, 4])
        liberar.clear()
        assert fila.adicionar(ids[:3], sem_pressa=True) == 3
        for _ in range(500):
            if fila._atual:
                break
            time.sleep(0.01)
        assert fila.adicionar(ids[:3], sem_pressa=True) == 0  # já estão na fila
        assert client.post("/api/fila", json={"capitulo_ids": [ids[3], ids[2]]}).json() == {"adicionados": 2}
        liberar.set()
        _esperar_fila_vazia()
    assert feitos == [ids[0], ids[3], ids[2], ids[1]]


def test_tirar_da_fila(processamento_falso):
    feitos, _, liberar = processamento_falso
    with TestClient(app) as client:
        _, ids = _obra_com_capitulos(client, [1, 2])
        liberar.clear()
        client.post("/api/fila", json={"capitulo_ids": ids})
        for _ in range(200):
            if fila._atual:
                break
            time.sleep(0.01)
        # O que está sendo processado não sai; o que espera sai.
        assert client.delete(f"/api/fila/{ids[0]}").status_code == 409
        assert client.delete(f"/api/fila/{ids[1]}").status_code == 204
        assert client.delete(f"/api/fila/{ids[1]}").status_code == 409
        liberar.set()
        _esperar_fila_vazia()
        assert feitos == [ids[0]]


def test_fila_continua_quando_o_app_abre_de_novo(processamento_falso):
    feitos, _, _ = processamento_falso
    with TestClient(app) as client:
        _, ids = _obra_com_capitulos(client, [1, 2])
    # Como se o app tivesse sido fechado com os dois na fila.
    with SessionLocal() as db:
        db.get(Capitulo, ids[1]).fila_ordem = 1001
        db.get(Capitulo, ids[0]).fila_ordem = 1000
        db.commit()
    with TestClient(app):  # abrir o app retoma a fila
        _esperar_fila_vazia()
    assert feitos == ids


def test_fila_recusa_sem_idioma_ou_sem_chave(processamento_falso):
    with TestClient(app) as client:
        _, sem_idioma = _obra_com_capitulos(client, [1], idioma=None)
        resposta = client.post("/api/fila", json={"capitulo_ids": sem_idioma})
        assert resposta.status_code == 422 and "idioma" in resposta.json()["detail"]
        assert client.post("/api/fila", json={"capitulo_ids": [999999]}).status_code == 404

        _, ids = _obra_com_capitulos(client, [2])
        configuracoes.salvar_motor("claude")
        resposta = client.post("/api/fila", json={"capitulo_ids": ids})
        assert resposta.status_code == 422 and "chave" in resposta.json()["detail"]

"""A cópia de segurança da biblioteca e o que foi apagado."""

import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.config import DATA_DIR, DB_PATH, OBRAS_DIR
from app.core.db import Base, SessionLocal, engine
from app.main import app
from app.models.tabelas import Bloco, Capitulo, Obra, Pagina, Termo
from app.pipeline import ia_local
from app.services import apagados, configuracoes, copias, tarefas
from tests.test_biblioteca import _png


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def limpo(monkeypatch):
    """Cada teste começa sem cópias, sem apagados e com a biblioteca vazia, e não deixa nada na fila: o que ficasse
    nela seria processado de verdade no meio dos testes dos outros arquivos."""
    import shutil

    from app.services import fila

    monkeypatch.setattr(fila, "_garantir_trabalhador", lambda: None)  # a fila guarda, mas não processa
    Base.metadata.create_all(engine)  # o primeiro teste pode ser um que não abre o app
    with SessionLocal() as db:
        for obra in db.scalars(select(Obra)).all():
            db.delete(obra)
        db.commit()
    for pasta in (copias.PASTA, apagados.PASTA, OBRAS_DIR):
        shutil.rmtree(pasta, ignore_errors=True)
    configuracoes.avisar_que_recuperou(None)
    yield
    with SessionLocal() as db:
        db.execute(update(Capitulo).values(fila_ordem=None))
        db.commit()


def _obra(client, titulo="A obra") -> int:
    return client.post("/api/obras", json={"titulo": titulo, "idioma_original": "en"}).json()["id"]


def _capitulo(client, obra_id: int, numero: float, cores=((10, 20, 30), (40, 50, 60))) -> int:
    """Capítulo pronto: duas páginas com um texto traduzido, limpas e com a tradução colocada."""
    # Cada página com um tamanho: páginas iguais no mesmo capítulo seriam tiradas.
    arquivos = [("arquivos", (f"{i}.png", _png(300 + i, 400, (*cor[:2], int(numero) % 256)), "image/png")) for i, cor in enumerate(cores)]
    resposta = client.post(f"/api/obras/{obra_id}/capitulos", files=arquivos, data={"numero": str(numero)})
    assert resposta.status_code == 201, resposta.text
    capitulo_id = resposta.json()["id"]
    with SessionLocal() as db:
        for pagina in db.scalars(select(Pagina).where(Pagina.capitulo_id == capitulo_id)).all():
            for tipo in ("limpas", "traduzidas"):
                arquivo = DATA_DIR / Path(pagina.arquivo).parent.parent / tipo / f"{pagina.ordem:04d}.png"
                arquivo.parent.mkdir(exist_ok=True)
                arquivo.write_bytes(_png(300, 400))
                setattr(pagina, "arquivo_limpo" if tipo == "limpas" else "arquivo_traduzido", arquivo.relative_to(DATA_DIR).as_posix())
            pagina.ocr_feito_em = pagina.limpeza_feita_em = pagina.insercao_feita_em = datetime.now()
            pagina.regra_leitura = pagina.regra_limpeza = 99  # feitas com as regras de hoje
            db.add(Bloco(pagina_id=pagina.id, ordem=1, x=1, y=2, largura=3, altura=4, texto_original="HELLO",
                         confianca=0.99, traducao=f"OLÁ {numero:g}", motor_traducao=ia_local.MARCA))
        db.commit()
    return capitulo_id


def _retrato(capitulo_id: int) -> list:
    """Tudo o que ela vê de um capítulo, sem os ids de páginas e textos."""
    with SessionLocal() as db:
        capitulo = db.get(Capitulo, capitulo_id)
        if capitulo is None:
            return []
        return [
            (capitulo.obra.titulo, capitulo.numero, capitulo.titulo, p.ordem, p.arquivo, p.arquivo_limpo, p.arquivo_traduzido,
             p.limpeza_desatualizada, p.insercao_desatualizada, p.propaganda, [(b.texto_original, b.traducao, b.x) for b in p.blocos])
            for p in capitulo.paginas
        ]


def _voltar(client, nome: str) -> dict:
    resposta = client.post(f"/api/copias/{nome}/voltar")
    assert resposta.status_code == 200, resposta.text
    limite = time.monotonic() + 20
    while time.monotonic() < limite:
        tarefa = client.get(f"/api/tarefas/{resposta.json()['tarefa_id']}").json()
        if tarefa["estado"] != "em_andamento":
            assert tarefa["estado"] == "concluida", tarefa
            return tarefa
        time.sleep(0.02)
    raise AssertionError("a volta não terminou")


# ---------- A cópia ----------

def test_uma_copia_por_dia_guardando_as_ultimas(client, monkeypatch):
    _capitulo(client, _obra(client), 1)
    dia = date(2026, 12, 20)

    class Hoje(date):
        @classmethod
        def today(cls):
            return dia

    monkeypatch.setattr(copias, "date", Hoje)
    for _ in range(copias.GUARDAR + 3):
        copias.conferir_ao_abrir()
        primeira = copias.arquivo_da_copia(str(dia)).stat().st_mtime_ns
        copias.conferir_ao_abrir()  # abriu de novo no mesmo dia: a da primeira vez fica (é a de antes dos ajustes)
        assert copias.arquivo_da_copia(str(dia)).stat().st_mtime_ns == primeira
        dia += timedelta(days=1)
    nomes = sorted(p.name for p in copias.PASTA.iterdir())
    assert nomes == [f"2026-12-{d}.db" for d in range(23, 30)]


def test_a_copia_tem_tudo(client):
    obra_id = _obra(client)
    _capitulo(client, obra_id, 1)
    copias.fazer("recente")
    assert "OLÁ 1".encode() in copias.arquivo_da_copia("recente").read_bytes()
    lista = client.get("/api/copias").json()
    assert [(c["nome"], c["obras"], c["capitulos"]) for c in lista["copias"]] == [("recente", 1, 1)]
    assert lista["recuperada"] is None


def test_banco_ocupado_nao_e_banco_estragado(tmp_path, monkeypatch):
    arquivo = tmp_path / "b.db"
    conexao = sqlite3.connect(arquivo)
    conexao.execute("CREATE TABLE obras (id INTEGER)")
    conexao.commit()
    assert not copias.estragado(arquivo)
    conexao.execute("BEGIN EXCLUSIVE")
    original = sqlite3.connect
    monkeypatch.setattr(copias.sqlite3, "connect", lambda *a, **k: original(*a, **{**k, "timeout": 0.05}))
    with pytest.raises(sqlite3.OperationalError):
        copias.estragado(arquivo)
    conexao.close()
    arquivo.write_bytes(b"\0" * 5000)
    assert copias.estragado(arquivo)
    arquivo.write_bytes(b"")
    assert copias.estragado(arquivo)
    assert copias.estragado(tmp_path / "nao-existe.db")
    assert not (tmp_path / "nao-existe.db").exists()


def test_voltar_para_a_copia(client):
    obra_id = _obra(client)
    um, dois = _capitulo(client, obra_id, 1), _capitulo(client, obra_id, 2)
    with SessionLocal() as db:
        db.add(Termo(obra_id=obra_id, original="Lucy", traducao="Lucy"))
        db.commit()
    antes = _retrato(um), _retrato(dois)
    copias.fazer("2026-12-29")

    # Depois da cópia: um texto e um termo mudam, a obra muda de nome, o capítulo 2 é apagado e o 3 chega.
    with SessionLocal() as db:
        db.get(Obra, obra_id).titulo = "Outro nome"
        db.scalars(select(Termo)).one().traducao = "Lúcia"
        db.get(Capitulo, um).paginas[0].blocos[0].traducao = "ESTRAGADO"
        db.commit()
    client.delete(f"/api/capitulos/{dois}")
    tres = _capitulo(client, obra_id, 3)
    novo = _retrato(tres)

    tarefa = _voltar(client, "2026-12-29")
    assert tarefa["aviso"] is None
    assert (_retrato(um), _retrato(dois)) == antes
    assert [linha[1:] for linha in _retrato(tres)] == [linha[1:] for linha in novo]  # o que entrou depois continua
    with SessionLocal() as db:
        assert [(t.original, t.traducao) for t in db.scalars(select(Termo))] == [("Lucy", "Lucy")]
        assert db.scalars(select(Obra.titulo)).all() == ["A obra"]
    assert client.get("/api/apagados").json() == []  # o 2 já está na biblioteca

    # A cópia mais nova já é a da biblioteca como ficou: é para ela que o app volta, se o banco estragar.
    assert copias.listar()[0].nome == "recente"
    with sqlite3.connect(copias.arquivo_da_copia("recente")) as conexao:
        assert conexao.execute("SELECT titulo FROM obras").fetchall() == [("A obra",)]
    conexao.close()

    # E dá para desfazer: antes de mexer, o app copiou como estava.
    _voltar(client, "antes-de-voltar")
    assert _retrato(um)[0][-1] == [("HELLO", "ESTRAGADO", 1)]
    assert _retrato(um)[0][0] == "Outro nome"


def test_o_que_foi_refeito_depois_da_copia_e_feito_de_novo(client):
    """O banco volta, mas as imagens do disco são as de hoje: as páginas são escritas de novo com os textos da cópia."""
    obra_id = _obra(client)
    refeito, sem_arquivo, igual = (_capitulo(client, obra_id, n) for n in (1, 2, 3))
    copias.fazer("2026-12-29")
    with SessionLocal() as db:
        pagina = db.get(Capitulo, refeito).paginas[0]
        depois = datetime.now().timestamp() + 60
        os.utime(DATA_DIR / pagina.arquivo_traduzido, (depois, depois))
        (DATA_DIR / db.get(Capitulo, sem_arquivo).paginas[1].arquivo_limpo).unlink()
    _voltar(client, "2026-12-29")
    with SessionLocal() as db:
        def estado(capitulo_id):
            return [(p.limpeza_feita_em is not None, p.limpeza_desatualizada, p.insercao_desatualizada) for p in db.get(Capitulo, capitulo_id).paginas]

        assert estado(refeito) == [(True, False, True), (True, False, False)]
        assert estado(sem_arquivo) == [(True, False, False), (False, False, True)]
        assert estado(igual) == [(True, False, False)] * 2
        na_fila = db.scalars(select(Capitulo.id).where(Capitulo.fila_ordem.is_not(None))).all()
    assert sorted(na_fila) == [refeito, sem_arquivo]


def test_capitulo_da_copia_sem_as_imagens_nao_volta(client):
    """Apagado de vez, e a pasta já é de outro capítulo: as imagens de um não podem aparecer no outro."""
    obra_id = _obra(client)
    _capitulo(client, obra_id, 1)
    antigo = _capitulo(client, obra_id, 2)
    copias.fazer("2026-12-01")
    client.delete(f"/api/capitulos/{antigo}")
    apagados.apagar_de_vez(client.get("/api/apagados").json()[0]["id"])
    outro = _capitulo(client, obra_id, 7, cores=((200, 1, 1),))
    assert outro == antigo  # o número foi dado a outro
    retrato = _retrato(outro)
    tarefa = _voltar(client, "2026-12-01")
    assert tarefa["aviso"].endswith("apagadas de vez: 1.")
    assert _retrato(outro) == retrato


def test_copia_de_antes_de_uma_coluna_nova(client):
    um = _capitulo(client, _obra(client), 1)
    antes = _retrato(um)
    copias.fazer("2026-12-01")
    with sqlite3.connect(copias.arquivo_da_copia("2026-12-01")) as conexao:
        conexao.execute("ALTER TABLE blocos DROP COLUMN alertas_json")
        conexao.execute("ALTER TABLE paginas DROP COLUMN regra_leitura")
    conexao.close()
    _voltar(client, "2026-12-01")
    assert _retrato(um) == antes


def test_voltar_refaz_os_ajustes_que_a_copia_nao_tinha(client, monkeypatch):
    from app.services import manutencao

    rodou = []
    monkeypatch.setattr(manutencao, "ajustes_em_segundo_plano", lambda: rodou.append(1))
    _capitulo(client, _obra(client), 1)
    configuracoes.marcar_versao_feita("insercao", 2)
    copias.fazer("2026-12-01")
    configuracoes.marcar_versao_feita("insercao", 3)
    configuracoes.marcar_versao_feita("nova", 1)
    _voltar(client, "2026-12-01")
    assert configuracoes.versao_feita("insercao") == 2 and configuracoes.versao_feita("nova") == 0
    time.sleep(0.1)
    assert rodou == [1]


def test_copia_que_nao_existe(client):
    assert client.post("/api/copias/2020-01-01/voltar").status_code == 404
    assert client.post("/api/copias/..%5Cbiblioteca/voltar").status_code == 404


ESTRAGA_E_ABRE = r"""
import json, os, sqlite3, sys
from pathlib import Path
from fastapi.testclient import TestClient
from app.core.config import DATA_DIR, DB_PATH
from app.core.db import SessionLocal, engine
from app.main import app
from app.models.tabelas import Obra
from app.services import copias
from tests.test_copias import _capitulo, _obra, _retrato

saida = {}
with TestClient(app) as c:
    obra = _obra(c); um = _capitulo(c, obra, 1)
    antes = _retrato(um)
    copias.fazer("recente")
for nome, estrago in {
    "zerado": lambda: DB_PATH.write_bytes(b"\0" * DB_PATH.stat().st_size),
    "cortado": lambda: DB_PATH.write_bytes(DB_PATH.read_bytes()[: DB_PATH.stat().st_size // 2]),
    "vazio": lambda: DB_PATH.write_bytes(b""),
    "sumiu": lambda: DB_PATH.unlink(),
}.items():
    engine.dispose()
    with sqlite3.connect(DB_PATH) as q:
        q.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    q.close()
    estrago()
    with TestClient(app) as c:
        lista = c.get("/api/copias").json()
        saida[nome] = [_retrato(um) == antes, lista["recuperada"] is not None, c.get("/api/obras").json()[0]["titulo"]]
        c.delete("/api/copias/aviso")
        assert c.get("/api/copias").json()["recuperada"] is None
engine.dispose()
with TestClient(app) as c:
    saida["inteiro"] = c.get("/api/copias").json()["recuperada"]
    copias.arquivo_da_copia("recente").replace(copias.arquivo_da_copia("2026-12-01"))
    with SessionLocal() as db:
        db.get(Obra, obra).titulo = "Mais nova"
        db.commit()
    copias.fazer("recente")
# A cópia mais nova também está estragada, só na parte dos textos (ela ainda abre e aparece na lista): vale a anterior.
novissima = bytearray(copias.arquivo_da_copia("recente").read_bytes())
pagina = novissima.index("OLÁ 1".encode()) // 4096 * 4096
novissima[pagina : pagina + 4096] = bytes(4096)
copias.arquivo_da_copia("recente").write_bytes(novissima)
assert copias.listar()[0].nome == "recente"
engine.dispose()
DB_PATH.write_bytes(b"\0" * 9000)
with TestClient(app) as c:
    saida["a_anterior"] = c.get("/api/obras").json()[0]["titulo"]
saida["guardados"] = len(list(copias.PASTA.glob("estragada-*")))
for p in copias.PASTA.glob("*.db"):
    p.write_bytes(b"\0" * 9000)
engine.dispose()
saida["listar"] = len(copias.listar())
print("SAIDA" + json.dumps(saida))
"""


def test_banco_estragado_volta_sozinho_ao_abrir(tmp_path):
    """O computador desligou no meio de uma gravação: ao abrir, a biblioteca está lá, com um aviso."""
    raiz = Path(__file__).resolve().parents[1]
    resultado = subprocess.run(
        [sys.executable, "-c", ESTRAGA_E_ABRE], cwd=raiz, capture_output=True, text=True, encoding="utf-8",
        env={**os.environ, "TRADUTOR_DATA_DIR": str(tmp_path), "PYTHONUTF8": "1", "PYTHONPATH": str(raiz)}, timeout=120,
    )
    assert "SAIDA" in resultado.stdout, resultado.stderr[-3000:]
    saida = json.loads(resultado.stdout.split("SAIDA")[1])
    assert {k: saida[k] for k in ("zerado", "cortado", "vazio", "sumiu")} == dict.fromkeys(
        ("zerado", "cortado", "vazio", "sumiu"), [True, True, "A obra"]
    )
    assert saida["inteiro"] is None
    assert saida["a_anterior"] == "A obra"
    assert saida["guardados"] >= 1  # o estragado fica guardado, para um conserto à mão
    assert saida["listar"] == 0  # cópia estragada não é oferecida


# ---------- O que foi apagado ----------

def test_devolver_um_capitulo(client):
    obra_id = _obra(client)
    _capitulo(client, obra_id, 1)
    dois = _capitulo(client, obra_id, 2)
    antes = _retrato(dois)
    apagado_id = client.delete(f"/api/capitulos/{dois}").json()["apagado_id"]
    assert client.get(f"/api/capitulos/{dois}").status_code == 404
    item, = client.get("/api/apagados").json()
    assert (item["id"], item["numeros"], item["obra_titulo"], item["obra_inteira"]) == (apagado_id, [2.0], "A obra", False)
    assert (datetime.fromisoformat(item["some_em"]) - datetime.fromisoformat(item["quando"])).days == apagados.DIAS
    imagens = [f for f in (OBRAS_DIR / str(obra_id) / "capitulos" / str(dois)).rglob("*") if f.is_file()]
    assert len(imagens) >= 6 and apagados.listar()[0].bytes == sum(f.stat().st_size for f in imagens)

    tres = _capitulo(client, obra_id, 3)  # chega outro no meio tempo: não pode ficar com a pasta nem com os ids do 2
    assert tres != dois
    novo = _retrato(tres)
    assert client.post(f"/api/apagados/{apagado_id}/devolver").json() == {"obra_id": obra_id}
    assert _retrato(dois) == antes and _retrato(tres) == novo
    assert client.get("/api/apagados").json() == []
    assert client.post(f"/api/apagados/{apagado_id}/devolver").status_code == 404
    for pagina in client.get(f"/api/capitulos/{dois}").json()["paginas"]:
        assert client.get(pagina["imagem_traduzida_url"]).status_code == 200


def test_pagina_nova_nao_mostra_a_imagem_da_apagada(client):
    """O id da página apagada é dado à nova. O navegador guarda a imagem pelo endereço: ele precisa mudar."""
    obra_id = _obra(client)
    enderecos = []
    for cor in ((1, 1, 1), (2, 2, 2)):
        capitulo = _capitulo(client, obra_id, 1, cores=(cor,))
        enderecos.append(client.get(f"/api/capitulos/{capitulo}").json()["paginas"][0]["imagem_url"])
        client.delete(f"/api/capitulos/{capitulo}")
    antiga, nova = enderecos
    assert antiga.split("?")[0] == nova.split("?")[0] and antiga != nova


def test_devolver_uma_obra_inteira(client):
    outra = _obra(client, "Outra")
    obra_id = _obra(client)
    capitulos = [_capitulo(client, obra_id, n) for n in (1, 2)]
    with SessionLocal() as db:
        db.add(Termo(obra_id=obra_id, original="Lucy", traducao="Lucy", origem="usuaria"))
        db.commit()
    antes = [_retrato(c) for c in capitulos]
    apagado_id = client.delete(f"/api/obras/{obra_id}").json()["apagado_id"]
    assert [o["id"] for o in client.get("/api/obras").json()] == [outra]
    assert _obra(client, "Depois") != obra_id
    assert client.get("/api/apagados").json()[0]["numeros"] == [1.0, 2.0]
    client.post(f"/api/apagados/{apagado_id}/devolver")
    assert [_retrato(c) for c in capitulos] == antes
    with SessionLocal() as db:
        assert [t.original for t in db.get(Obra, obra_id).termos] == ["Lucy"]


def test_capitulo_e_depois_a_obra(client):
    """Ela apagou um capítulo e depois a obra. Cada um volta, em qualquer ordem, sem repetir nada."""
    obra_id = _obra(client)
    um, dois = _capitulo(client, obra_id, 1), _capitulo(client, obra_id, 2)
    antes = _retrato(um), _retrato(dois)
    do_capitulo = client.delete(f"/api/capitulos/{um}").json()["apagado_id"]
    da_obra = client.delete(f"/api/obras/{obra_id}").json()["apagado_id"]
    client.post(f"/api/apagados/{do_capitulo}/devolver")  # a obra volta junto, só com ele
    assert _retrato(um) == antes[0] and _retrato(dois) == []
    client.post(f"/api/apagados/{da_obra}/devolver")
    assert (_retrato(um), _retrato(dois)) == antes
    assert len(client.get("/api/obras").json()) == 1


def test_numero_que_ja_e_de_outro(client):
    obra_id = _obra(client)
    um = _capitulo(client, obra_id, 1)
    apagado_id = client.delete(f"/api/capitulos/{um}").json()["apagado_id"]
    novo = _capitulo(client, obra_id, 1, cores=((9, 9, 9),))
    resposta = client.post(f"/api/apagados/{apagado_id}/devolver")
    assert resposta.status_code == 409 and "capítulo 1" in resposta.json()["detail"]
    client.patch(f"/api/capitulos/{novo}", json={"numero": 5})
    assert client.post(f"/api/apagados/{apagado_id}/devolver").status_code == 200


def test_apagado_de_vez_depois_do_prazo(client, monkeypatch):
    obra_id = _obra(client)
    um, dois, tres = (_capitulo(client, obra_id, n) for n in (1, 2, 3))
    antigo = client.delete(f"/api/capitulos/{um}").json()["apagado_id"]
    client.delete(f"/api/capitulos/{dois}")
    # O 3 foi apagado e voltou com uma cópia: o prazo dele não pode levar as imagens.
    copias.fazer("2026-12-29")
    que_voltou = client.delete(f"/api/capitulos/{tres}").json()["apagado_id"]
    _voltar(client, "2026-12-29")

    def pastas():
        return {int(p.name) for p in (OBRAS_DIR / str(obra_id) / "capitulos").iterdir()}

    apagados.esvaziar()
    assert pastas() == {um, dois, tres}
    for id_ in (antigo, que_voltou):
        with sqlite3.connect(apagados.PASTA / f"{id_}.db") as conexao:
            conexao.execute("UPDATE sobre_a_copia SET quando = ?", ((datetime.now() - timedelta(days=31)).isoformat(),))
        conexao.close()
    apagados.esvaziar()
    assert pastas() == {dois, tres}
    assert [item["numeros"] for item in client.get("/api/apagados").json()] == [[2.0]]

    # Disco quase cheio: sai primeiro o que foi apagado há mais tempo, até sobrar espaço.
    client.delete(f"/api/capitulos/{tres}")
    livre = iter([1, 10**12])
    monkeypatch.setattr(apagados.shutil, "disk_usage", lambda _p: type("Uso", (), {"free": next(livre)}))
    apagados.esvaziar()
    assert pastas() == {tres}


def test_apagar_de_novo_o_que_voltou_com_uma_copia(client):
    """Aparece uma vez só, e "apagar de vez" leva mesmo as imagens."""
    obra_id = _obra(client)
    um, dois = _capitulo(client, obra_id, 1), _capitulo(client, obra_id, 2)
    copias.fazer("2026-12-29")
    client.delete(f"/api/capitulos/{um}")
    client.delete(f"/api/obras/{obra_id}")
    _voltar(client, "2026-12-29")
    apagado_id = client.delete(f"/api/capitulos/{um}").json()["apagado_id"]
    assert [item["id"] for item in client.get("/api/apagados").json()] == [apagado_id]
    client.delete(f"/api/apagados/{apagado_id}")
    assert client.get("/api/apagados").json() == []
    assert [p.name for p in (OBRAS_DIR / str(obra_id) / "capitulos").iterdir()] == [str(dois)]


def test_apagar_de_vez_uma_obra(client):
    obra_id = _obra(client)
    _capitulo(client, obra_id, 1)
    apagado_id = client.delete(f"/api/obras/{obra_id}").json()["apagado_id"]
    assert (OBRAS_DIR / str(obra_id)).is_dir()
    assert client.delete(f"/api/apagados/{apagado_id}").status_code == 204
    assert not (OBRAS_DIR / str(obra_id)).exists()
    assert client.get("/api/apagados").json() == []
    assert client.delete("/api/apagados/..%5Cbiblioteca").status_code == 404
    assert DB_PATH.exists()


def test_disco_cheio_nao_apaga(client, monkeypatch):
    um = _capitulo(client, _obra(client), 1)

    def cheio(*_a):
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(apagados, "guardar", cheio)
    resposta = client.delete(f"/api/capitulos/{um}")
    assert resposta.status_code == 507 and "Nada foi apagado" in resposta.json()["detail"]
    assert client.get(f"/api/capitulos/{um}").status_code == 200


def test_a_copia_espera_a_etapa_que_esta_rodando(client):
    from app.services.processamento import minha_vez

    _capitulo(client, _obra(client), 1)
    copias.fazer("2026-12-29")
    with minha_vez():
        tarefa_id = client.post("/api/copias/2026-12-29/voltar").json()["tarefa_id"]
        time.sleep(0.3)
        assert tarefas.obter(tarefa_id)["estado"] == "em_andamento"
        assert "Esperando a vez" in tarefas.obter(tarefa_id)["etapa"]
    limite = time.monotonic() + 10
    while tarefas.obter(tarefa_id)["estado"] == "em_andamento" and time.monotonic() < limite:
        time.sleep(0.02)
    assert tarefas.obter(tarefa_id)["estado"] == "concluida"

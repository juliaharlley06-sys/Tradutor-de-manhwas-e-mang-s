"""Os capítulos que já vêm em português: ficam prontos como vieram, e o app percebe isso sozinho quando lê o texto."""

import io
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Bloco, Capitulo
from app.pipeline import ia_local
from app.pipeline import limpeza as motor_limpeza
from app.pipeline.ja_em_portugues import parece
from app.pipeline.ocr import BlocoDetectado, Linha
from app.services import apagados, configuracoes, fila, tarefas
from app.services.capitulos import salvar_capitulo
from app.services.processamento import processar_capitulo
from app.pipeline.importacao import extrair_paginas
from tests.test_biblioteca import _png
from tests.test_processamento import LeitorFalso, ReconstrutorFalso, _esperar, _tradutor

EM_PORTUGUES = ["VOCÉ NÄO ESTÁ BEM?", "EU TAMBEM NAO SEI, MAS ACHO QUE SIM.", "ENTAO VAMOS, MEU AMIGO! JÁ E MUITO TARDE, E ELA AINDA NAO VEIO."]
EM_INGLES = ["ARE YOU ALL RIGHT?", "I DON'T KNOW, BUT I THINK SO.", "THEN LET'S GO, MY FRIEND! IT'S TOO LATE, AND SHE IS NOT HERE."]


def test_sabe_se_o_texto_ja_esta_em_portugues():
    assert parece(EM_PORTUGUES)  # com os acentos mal lidos
    assert not parece(EM_INGLES)
    assert not parece(EM_PORTUGUES[:1]), "poucas palavras: pode ser uma frase solta numa obra em inglês"
    assert not parece([*EM_PORTUGUES, *EM_INGLES * 2])
    assert not parece(["NO SÉ SI ELLA ESTÁ BIEN, PERO TÚ ERES MUY BUENO CONMIGO. ¿POR QUÉ NO VIENES AHORA?"] * 10)
    assert not parece(["NON SO SE LEI STA BENE, MA QUANDO DEVE SEMPRE ESSERE CERTO... POSSO VENIRE CON TE?"] * 10)
    assert not parece([])


class LeitorDePortugues(LeitorFalso):
    def __init__(self, textos=EM_PORTUGUES):
        super().__init__()
        self.textos = textos

    def ler_pagina(self, caminho, idioma):
        self.paginas_lidas += 1
        caixa = [[20, 20], [200, 20], [200, 50], [20, 50]]
        return [BlocoDetectado(20, 20, 181, 31, t, 0.97, False, [Linha(t, 0.97, caixa)]) for t in self.textos]


@pytest.fixture
def leitor(monkeypatch):
    leitor = LeitorDePortugues()
    monkeypatch.setattr("app.services.leitura.leitor", leitor)
    monkeypatch.setattr(ia_local, "tradutor_ia", _tradutor())
    monkeypatch.setattr(motor_limpeza, "reconstrutor", ReconstrutorFalso())
    configuracoes._gravar({})
    yield leitor
    configuracoes._gravar({})


@pytest.fixture
def client(leitor):
    with TestClient(app) as c:
        yield c


def _importar(client, paginas=3, **campos):
    obra = client.post("/api/obras", json={"titulo": "Já em português", "idioma_original": "en"}).json()
    arquivos = [("arquivos", (f"{n}.png", _png(300, 400, (n, 9, 9)), "image/png")) for n in range(1, paginas + 1)]
    return obra["id"], client.post(f"/api/obras/{obra['id']}/capitulos", files=arquivos, data=campos).json()


def _resumo(client, obra_id):
    return client.get(f"/api/obras/{obra_id}").json()["capitulos"][0]


def _textos(capitulo_id):
    with SessionLocal() as db:
        capitulo = db.get(Capitulo, capitulo_id)
        return db.scalars(select(Bloco).where(Bloco.pagina_id.in_([p.id for p in capitulo.paginas]))).all()


def test_importado_em_portugues_ja_fica_pronto_e_nao_passa_pela_traducao(client, leitor):
    obra_id, cap = _importar(client, em_portugues="true")
    assert cap["em_portugues"] and cap["paginas_prontas"] == cap["total_paginas"] == 3
    assert cap["segundos_estimados"] == 0
    assert client.get(f"/api/obras/{obra_id}").json()["leitura"]["para_baixar"]["ids"] == [cap["id"]]

    assert client.post("/api/fila", json={"capitulo_ids": [cap["id"]]}).json() == {"adicionados": 0}
    for rota in ("processar", "ler-texto", "traduzir", "limpar", "colocar-traducao"):
        resposta = client.post(f"/api/capitulos/{cap['id']}/{rota}", json={})
        assert resposta.status_code == 409 and "português" in resposta.json()["detail"], rota
    assert leitor.paginas_lidas == 0

    baixado = client.get(f"/api/capitulos/{cap['id']}/exportar?formato=cbz")
    with zipfile.ZipFile(io.BytesIO(baixado.content)) as cbz:
        assert cbz.read("001.png") == _png(300, 400, (1, 9, 9)), "a página vai como veio"


def test_o_app_percebe_sozinho_quando_le(client, leitor):
    obra_id, cap = _importar(client)
    assert not cap["em_portugues"] and cap["paginas_prontas"] == 0
    tarefa = _esperar(client, client.post(f"/api/capitulos/{cap['id']}/processar", json={}).json()["tarefa_id"])
    assert tarefa["estado"] == "concluida" and "português" in tarefa["etapa"], tarefa
    assert leitor.paginas_lidas == 1, "a primeira página já bastou"
    cap = _resumo(client, obra_id)
    assert cap["em_portugues"] and cap["paginas_prontas"] == 3 and cap["segundos_estimados"] == 0
    assert _textos(cap["id"]) == []
    assert configuracoes.tempos_medidos() == {}, "uma leitura que parou no meio não serve para estimar as outras"


def test_ela_diz_que_nao_esta_em_portugues(client, leitor, monkeypatch):
    obra_id, cap = _importar(client, em_portugues="true")
    na_fila = []
    monkeypatch.setattr(fila, "adicionar", lambda ids, **_: na_fila.extend(ids))
    resumo = client.patch(f"/api/capitulos/{cap['id']}", json={"em_portugues": False}).json()
    assert not resumo["em_portugues"] and resumo["paginas_prontas"] == 0 and resumo["segundos_estimados"] > 0
    assert na_fila == [cap["id"]]

    tarefa_id = tarefas.criar(cap["id"])
    tarefas.executar(tarefa_id, lambda tid: processar_capitulo(tid, cap["id"], "en"), cap["id"])
    assert leitor.paginas_lidas == 3, "o que ela disse vale mais do que o que o app acha"
    assert _resumo(client, obra_id)["paginas_prontas"] == 3 and len(_textos(cap["id"])) == 9


def test_ela_diz_que_ja_esta_em_portugues_depois_de_traduzido(client, leitor):
    leitor.textos = ["HELLO, MY FRIEND!"]
    obra_id, cap = _importar(client)
    _esperar(client, client.post(f"/api/capitulos/{cap['id']}/processar", json={}).json()["tarefa_id"])
    pagina = client.get(f"/api/capitulos/{cap['id']}").json()["paginas"][0]
    original = client.get(pagina["imagem_url"]).content
    assert client.get(pagina["imagem_traduzida_url"]).content != original

    tarefa_id = tarefas.criar(cap["id"])
    assert client.patch(f"/api/capitulos/{cap['id']}", json={"em_portugues": True}).status_code == 409, "em uso"
    tarefas.executar(tarefa_id, lambda _tid: None, cap["id"])
    assert client.patch(f"/api/capitulos/{cap['id']}", json={"em_portugues": True}).json()["em_portugues"]
    pagina = client.get(f"/api/capitulos/{cap['id']}").json()["paginas"][0]
    assert pagina["blocos"] == [] and client.get(pagina["imagem_traduzida_url"]).content == original


def test_o_que_veio_em_portugues_entra_no_lugar_do_que_o_app_traduziu(client):
    obra_id, cap = _importar(client, numero="5")
    novo = extrair_paginas([("1.png", io.BytesIO(_png(300, 400, (77, 9, 9))))])
    with SessionLocal() as db:
        novo_id = salvar_capitulo(db, obra_id, 5, None, novo, em_portugues=True, substituir=True)
    capitulos = client.get(f"/api/obras/{obra_id}").json()["capitulos"]
    assert [(c["id"], c["numero"], c["em_portugues"]) for c in capitulos] == [(novo_id, 5, True)]
    assert [item.capitulos[0][0] for item in apagados.listar() if item.obra_id == obra_id] == [cap["id"]], "dá para devolver"

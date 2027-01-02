"""Os capítulos que já vêm em português: só perdem o que é do grupo de tradução, e o app percebe isso sozinho quando lê o
texto."""

import io
import time
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Bloco, Capitulo
from app.pipeline import ia_local
from app.pipeline import limpeza as motor_limpeza
from app.pipeline.importacao import extrair_paginas
from app.pipeline.ja_em_portugues import parece
from app.pipeline.ocr import BlocoDetectado, Linha
from app.services import apagados, capas, configuracoes, copias, fila, manutencao, tarefas
from app.services.capitulos import salvar_capitulo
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


COR_DA_LETRA = (20, 20, 20)
CREDITOS = ["TRADUÇÃO: FULANA", "REVISÃO: BELTRANO", "LIMPEZA: CICRANA"]
MARCA = "LEIA PRIMEIRO EM: EXEMPLO.COM/"


def _caixa(i: int) -> tuple[int, int, int, int]:
    return 20, 20 + 90 * i, 180, 30


def _pagina(n: int, fundo=(255, 255, 255)) -> bytes:
    """Página lisa com um retângulo escuro no lugar de cada texto."""
    imagem = Image.new("RGB", (300, 400), fundo)
    imagem.putpixel((299, 399), (n, n, n))
    for i in range(3):
        x, y, largura, altura = _caixa(i)
        imagem.paste(COR_DA_LETRA, (x + 4, y + 4, x + largura - 4, y + altura - 4))
    saida = io.BytesIO()
    imagem.save(saida, format="PNG")
    return saida.getvalue()


class LeitorDePortugues(LeitorFalso):
    """`textos`: os de todas as páginas; `da_pagina[n]`: os da página n."""

    def __init__(self):
        super().__init__()
        self.textos, self.da_pagina = EM_PORTUGUES, {}
        self.leituras: list[tuple[int, str, bool]] = []
        self.falha = False

    def ler_pagina(self, caminho, idioma, so_uma_vez=False):
        if self.falha:
            raise RuntimeError("não deu para ler")
        n = int(caminho.stem)
        self.leituras.append((n, idioma, so_uma_vez))
        blocos = []
        for i, texto in enumerate(self.da_pagina.get(n, self.textos)):
            x, y, largura, altura = _caixa(i)
            caixa = [[x, y], [x + largura, y], [x + largura, y + altura], [x, y + altura]]
            blocos.append(BlocoDetectado(x, y, largura, altura, texto, 0.97, False, [Linha(texto, 0.97, caixa)]))
        return blocos


@pytest.fixture
def leitor(monkeypatch):
    leitor = LeitorDePortugues()
    monkeypatch.setattr("app.services.leitura.leitor", leitor)
    monkeypatch.setattr(ia_local, "tradutor_ia", _tradutor())
    monkeypatch.setattr(motor_limpeza, "reconstrutor", ReconstrutorFalso())
    monkeypatch.setattr(fila, "ESPERA_DEPOIS_DE_FALHAR", 0.01)
    configuracoes._gravar({})
    yield leitor
    _fila_vazia()
    configuracoes._gravar({})


@pytest.fixture
def client(leitor):
    with TestClient(app) as c:
        yield c


def _fila_vazia():
    limite = time.monotonic() + 20
    while fila._rodando:
        assert time.monotonic() < limite, "a fila não terminou"
        time.sleep(0.01)


def _importar(client, paginas=3, idioma="en", **campos):
    obra = client.post("/api/obras", json={"titulo": "Já em português", "idioma_original": idioma}).json()
    arquivos = [("arquivos", (f"{n}.png", _pagina(n), "image/png")) for n in range(1, paginas + 1)]
    return obra["id"], client.post(f"/api/obras/{obra['id']}/capitulos", files=arquivos, data=campos).json()


def _resumo(client, obra_id):
    return client.get(f"/api/obras/{obra_id}").json()["capitulos"][0]


def _textos(capitulo_id):
    with SessionLocal() as db:
        capitulo = db.get(Capitulo, capitulo_id)
        return db.scalars(select(Bloco).where(Bloco.pagina_id.in_([p.id for p in capitulo.paginas]))).all()


def _imagens(client, capitulo_id) -> list[bytes]:
    """As páginas como ela vê."""
    paginas = client.get(f"/api/capitulos/{capitulo_id}").json()["paginas"]
    return [client.get(p["imagem_traduzida_url"] or p["imagem_url"]).content for p in paginas]


def _cores_dos_textos(imagem: bytes) -> list[tuple]:
    with Image.open(io.BytesIO(imagem)) as aberta:
        return [aberta.convert("RGB").getpixel((100, _caixa(i)[1] + 15)) for i in range(3)]


def test_importado_em_portugues_so_perde_o_que_e_do_grupo(client, leitor):
    leitor.da_pagina = {1: CREDITOS, 3: [*EM_PORTUGUES[:2], MARCA]}
    obra_id, cap = _importar(client, paginas=4, idioma=None, em_portugues="true")
    assert cap["em_portugues"] and cap["total_blocos"] == 0
    _fila_vazia()
    assert leitor.leituras == [(n, "en", True) for n in (1, 2, 3, 4)], "uma leitura basta"

    cap = _resumo(client, obra_id)
    assert cap["em_portugues"] and cap["paginas_prontas"] == cap["total_paginas"] == 3, "a página de créditos saiu"
    assert cap["segundos_estimados"] == 0 and _textos(cap["id"]) == []
    assert client.get(f"/api/obras/{obra_id}").json()["leitura"]["para_baixar"]["ids"] == [cap["id"]]
    vistas = _imagens(client, cap["id"])
    assert (vistas[0], vistas[2]) == (_pagina(2), _pagina(4)), "a página sem anúncio fica como veio"
    assert _cores_dos_textos(vistas[1]) == [COR_DA_LETRA, COR_DA_LETRA, (255, 255, 255)]
    with zipfile.ZipFile(io.BytesIO(client.get(f"/api/capitulos/{cap['id']}/exportar?formato=cbz").content)) as cbz:
        assert [cbz.read(f"{n:03d}.png") for n in (1, 2, 3)] == vistas

    feito = next(r for r in client.get("/api/fila").json()["recentes"] if r["capitulo_id"] == cap["id"])
    assert feito["estado"] == "concluida" and "português" in feito["mensagem"]
    assert client.post("/api/fila", json={"capitulo_ids": [cap["id"]]}).json() == {"adicionados": 0}
    for rota in ("processar", "ler-texto", "traduzir", "limpar", "colocar-traducao"):
        resposta = client.post(f"/api/capitulos/{cap['id']}/{rota}", json={"idioma": "en"})
        assert resposta.status_code == 409 and "português" in resposta.json()["detail"], rota


def test_o_app_percebe_sozinho_quando_le(client, leitor):
    obra_id, cap = _importar(client)
    assert not cap["em_portugues"] and cap["paginas_prontas"] == 0
    tarefa = _esperar(client, client.post(f"/api/capitulos/{cap['id']}/processar", json={}).json()["tarefa_id"])
    assert tarefa["estado"] == "concluida" and "português" in tarefa["etapa"] and tarefa["total_passos"] == 2, tarefa
    assert leitor.leituras == [(1, "en", False), *((n, "en", True) for n in (1, 2, 3))], "a primeira página já bastou"
    cap = _resumo(client, obra_id)
    assert cap["em_portugues"] and cap["paginas_prontas"] == 3 and cap["segundos_estimados"] == 0
    assert _textos(cap["id"]) == []
    assert configuracoes.tempos_medidos() == {}, "uma leitura que parou no meio não serve para estimar as outras"


def test_se_ela_so_pediu_a_leitura_o_resto_vai_para_a_fila(client, leitor):
    obra_id, cap = _importar(client)
    _esperar(client, client.post(f"/api/capitulos/{cap['id']}/ler-texto", json={"idioma": "en"}).json()["tarefa_id"])
    _fila_vazia()
    cap = _resumo(client, obra_id)
    assert cap["em_portugues"] and cap["paginas_prontas"] == 3


def test_ela_diz_que_nao_esta_em_portugues(client, leitor):
    obra_id, cap = _importar(client, em_portugues="true")
    _fila_vazia()
    leitor.leituras.clear()
    resumo = client.patch(f"/api/capitulos/{cap['id']}", json={"em_portugues": False}).json()
    assert not resumo["em_portugues"] and resumo["paginas_prontas"] < 3 and resumo["segundos_estimados"] > 0
    _fila_vazia()
    assert leitor.leituras == [(n, "en", False) for n in (1, 2, 3)], "o que ela disse vale mais do que o que o app acha"
    cap = _resumo(client, obra_id)
    assert not cap["em_portugues"] and cap["paginas_prontas"] == 3 and len(_textos(cap["id"])) == 9


def test_ela_diz_que_ja_esta_em_portugues_depois_de_traduzido(client, leitor):
    leitor.textos = ["HELLO, MY FRIEND!"]
    obra_id, cap = _importar(client)
    _esperar(client, client.post(f"/api/capitulos/{cap['id']}/processar", json={}).json()["tarefa_id"])
    originais = [_pagina(n) for n in (1, 2, 3)]
    assert _imagens(client, cap["id"])[0] != originais[0]

    tarefa_id = tarefas.criar(cap["id"])
    assert client.patch(f"/api/capitulos/{cap['id']}", json={"em_portugues": True}).status_code == 409, "em uso"
    tarefas.executar(tarefa_id, lambda _tid: None, cap["id"])
    assert client.patch(f"/api/capitulos/{cap['id']}", json={"em_portugues": True}).json()["em_portugues"]
    _fila_vazia()
    assert _textos(cap["id"]) == [] and _imagens(client, cap["id"]) == originais


@pytest.mark.parametrize("o_que", ["falha", "ela tira da fila"])
def test_sem_poder_procurar_os_anuncios_ele_fica_como_veio(client, leitor, monkeypatch, o_que):
    leitor.falha = o_que == "falha"
    if not leitor.falha:
        monkeypatch.setattr(fila, "_garantir_trabalhador", lambda: None)
    obra_id, cap = _importar(client, em_portugues="true")
    if leitor.falha:
        _fila_vazia()
        assert "como veio" in client.get("/api/fila").json()["recentes"][0]["mensagem"]
    else:
        assert cap["paginas_prontas"] == 0
        assert client.delete(f"/api/fila/{cap['id']}").status_code == 204
    cap = _resumo(client, obra_id)
    assert cap["em_portugues"] and cap["paginas_prontas"] == 3 and cap["segundos_estimados"] == 0
    assert _imagens(client, cap["id"]) == [_pagina(n) for n in (1, 2, 3)]


def test_os_em_portugues_passam_na_frente_na_fila(client, leitor, monkeypatch):
    monkeypatch.setattr(fila, "_garantir_trabalhador", lambda: None)
    (_, para_traduzir), (_, outro) = _importar(client), _importar(client)
    client.post("/api/fila", json={"capitulo_ids": [para_traduzir["id"]]})
    fila.adicionar([outro["id"]], sem_pressa=True)
    _, em_portugues = _importar(client, em_portugues="true")
    itens = client.get("/api/fila").json()["itens"]
    assert [i["capitulo_id"] for i in itens] == [em_portugues["id"], para_traduzir["id"], outro["id"]]
    assert fila._proximo() == em_portugues["id"]
    assert 0 < itens[0]["segundos_estimados"] < itens[1]["segundos_estimados"]
    for item in itens:
        fila.remover(item["capitulo_id"])


def test_a_capa_foge_dos_textos(client, leitor, monkeypatch):
    quantos = []
    monkeypatch.setattr(capas, "gerar", lambda ids: quantos.append([len(_textos(i)) for i in ids]))
    _importar(client, em_portugues="true")
    _fila_vazia()
    assert quantos[-1] == [9], "os textos só saem depois"


def test_os_de_antes_sao_vistos_de_novo_uma_vez(client, leitor):
    obra_id, cap = _importar(client, em_portugues="true")
    _fila_vazia()
    leitor.da_pagina = {2: [*EM_PORTUGUES[:2], MARCA]}  # a regra de hoje acha o que a de antes não achava
    assert cap["id"] in manutencao.rever_anuncios() and _resumo(client, obra_id)["paginas_prontas"] == 0
    fila.adicionar([cap["id"]], sem_pressa=True)
    _fila_vazia()
    assert _resumo(client, obra_id)["paginas_prontas"] == 3
    assert _cores_dos_textos(_imagens(client, cap["id"])[1])[2] == (255, 255, 255)
    assert manutencao.rever_anuncios() == []


def test_se_a_pagina_sem_anuncio_sumiu_do_disco_ela_e_feita_de_novo(client, leitor):
    leitor.da_pagina = {2: [*EM_PORTUGUES[:2], MARCA]}
    _, cap = _importar(client, em_portugues="true")
    _fila_vazia()
    antes = _imagens(client, cap["id"])
    with SessionLocal() as db:
        (limpa,) = [p.arquivo_limpo for p in db.get(Capitulo, cap["id"]).paginas if p.arquivo_limpo]
    (DATA_DIR / limpa).unlink()
    assert copias.acertar_imagens([cap["id"]]) == [cap["id"]]
    leitor.leituras.clear()
    fila.adicionar([cap["id"]])
    _fila_vazia()
    assert leitor.leituras == [(2, "en", True)] and _imagens(client, cap["id"]) == antes


def test_o_que_veio_em_portugues_entra_no_lugar_do_que_o_app_traduziu(client):
    obra_id, cap = _importar(client, numero="5")
    novo = extrair_paginas([("1.png", io.BytesIO(_pagina(77)))])
    with SessionLocal() as db:
        novo_id = salvar_capitulo(db, obra_id, 5, None, novo, em_portugues=True, substituir=True)
    capitulos = client.get(f"/api/obras/{obra_id}").json()["capitulos"]
    assert [(c["id"], c["numero"], c["em_portugues"]) for c in capitulos] == [(novo_id, 5, True)]
    assert [item.capitulos[0][0] for item in apagados.listar() if item.obra_id == obra_id] == [cap["id"]], "dá para devolver"

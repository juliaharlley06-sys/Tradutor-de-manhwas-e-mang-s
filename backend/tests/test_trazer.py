"""A busca de capítulos, já em português ou em inglês, com um Suwayomi de mentira: escolher a obra, pedir, trazer, desistir e
os erros."""

import contextlib
import io
import json
import shutil
import time
import zipfile
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import ATrazer, Capitulo, Obra
from app.pipeline import suwayomi
from app.pipeline.importacao import extrair_paginas, ler_imagem
from app.pipeline.no_site import NoSite
from app.pipeline.suwayomi import CapituloLa, NaoAdiantaInsistir, ObraLa, SuwayomiFora
from app.services import apagados, capas, fila, no_site, pasta_automatica, tarefas, trazer
from tests.test_biblioteca import _png
from tests.test_copias import limpo  # noqa: F401  (cada teste começa com a biblioteca vazia, e a fila só guarda)
from tests.test_ja_em_portugues import EM_PORTUGUES, MARCA, _imagens, _pagina, leitor  # noqa: F401

LA = ObraLa(7, "A Obra", "a-obra", "Uma Fonte", "pt")
LA_EM_INGLES = ObraLa(8, "A Obra", "a-obra", "Uma Fonte", "en")
OUTRA = ObraLa(9, "A Obra: outra", "a-obra-outra", "Uma Fonte", "en")


def _cap(numero, quando=None, grupo="Grupo A", idioma="pt"):
    """O número do capítulo na fonte é 10x em português e 20x em inglês."""
    id_ = {"pt": 100, "en": 200}[idioma] + int(numero)
    return CapituloLa(id_, float(numero), f"cap-{id_}", grupo, numero if quando is None else quando, idioma)


class SuwayomiFalso:
    """Três páginas por capítulo; a cor diz de qual capítulo e de que página é. A obra só existe em inglês nos testes que
    enchem `em_ingles`."""

    def __init__(self):
        self.capitulos_la = [_cap(n) for n in range(1, 5)]
        self.em_ingles: list[CapituloLa] = []
        self.procuras: list[tuple[str, str]] = []
        self.pedidas: list[str] = []
        self.falhas: dict[str, list] = {}  # rota → o que acontece nas próximas vezes (um erro ou outros bytes)
        self.antes_da_pagina = lambda _rota: None
        self.instalado = True

    def procurar(self, nome, idioma):
        self.procuras.append((nome, idioma))
        la = [LA] * bool(self.capitulos_la) if idioma == "pt" else [OUTRA, LA_EM_INGLES] if self.em_ingles else []
        return [obra for obra in la if nome.lower() in obra.titulo.lower()]

    def capitulos(self, id_, endereco=None):
        la = {LA.id: (LA, self.capitulos_la), LA_EM_INGLES.id: (LA_EM_INGLES, self.em_ingles)}.get(id_)
        if la is None or endereco not in (None, la[0].endereco):
            raise SuwayomiFora("Não achei mais esta obra. Procure de novo.")
        return la

    def paginas(self, id_, endereco):
        assert endereco == next(c.endereco for c in [*self.capitulos_la, *self.em_ingles] if c.id == id_)
        return [f"{id_}/{i}" for i in range(1, 4)]

    def imagem(self, rota):
        self.antes_da_pagina(rota)
        self.pedidas.append(rota)
        if self.falhas.get(rota):
            falha = self.falhas[rota].pop(0)
            if isinstance(falha, Exception):
                raise falha
            return falha
        return self.pagina(*map(int, rota.split("/")))

    @staticmethod
    def pagina(id_, i):
        return _pagina(id_ % 250, fundo=(255, 255 - i, 255))


@pytest.fixture
def la(monkeypatch, leitor):  # noqa: F811
    falso = SuwayomiFalso()
    monkeypatch.setattr(suwayomi, "instalado", lambda: falso.instalado)
    monkeypatch.setattr(suwayomi.programa, "ligado", contextlib.nullcontext)
    for nome in ("procurar", "capitulos", "paginas", "imagem"):
        monkeypatch.setattr(suwayomi, nome, getattr(falso, nome))
    monkeypatch.setattr(suwayomi, "capa", lambda id_: _png(200, 300))
    monkeypatch.setattr(suwayomi, "esquecer_paginas", lambda: None)
    for espera in ("ESPERA_DEPOIS_DE_FALHAR", "ENTRE_CAPITULOS", "ESPERA_SE_OCUPADO"):
        monkeypatch.setattr(trazer, espera, 0.01)
    trazer._chegaram.clear()
    trazer._vistos.clear()
    assert pasta_automatica.raiz().is_relative_to(DATA_DIR)  # nunca a pasta de verdade, nos Documentos dela
    shutil.rmtree(pasta_automatica.raiz(), ignore_errors=True)
    yield falso
    _parado()


@pytest.fixture
def client(la):
    with TestClient(app) as c:
        yield c


def _parado():
    limite = time.monotonic() + 20
    while trazer._rodando:
        assert time.monotonic() < limite, "ainda está trazendo"
        time.sleep(0.01)


def _obra(client, escolher=(LA.id,), **campos):
    obra_id = client.post("/api/obras", json={"titulo": "Minha obra", "idioma_original": "en", **campos}).json()["id"]
    if escolher:
        assert client.put(f"/api/obras/{obra_id}/trazer", json={"ids": escolher}).status_code == 200
    return obra_id


def _trazer(client, obra_id, *numeros):
    resposta = client.post(f"/api/obras/{obra_id}/trazer", json={"numeros": numeros})
    assert resposta.status_code == 200, resposta.text
    _parado()
    return client.get("/api/trazer").json()


def _la(client, obra_id):
    """Os capítulos que a janela mostra: o número e se já está em português."""
    resposta = client.get(f"/api/obras/{obra_id}/trazer")
    assert resposta.status_code == 200, resposta.text
    return [(c["numero"], c["em_portugues"]) for c in resposta.json()["capitulos"]]


def _capitulos(client, obra_id):
    return {c["numero"]: c for c in client.get(f"/api/obras/{obra_id}").json()["capitulos"]}


def _guardados(obra_id):
    with SessionLocal() as db:
        pasta = pasta_automatica.pasta_da_obra(db, db.get(Obra, obra_id)) / pasta_automatica.JA_NO_APP
    return {f.name: f for f in pasta.iterdir()} if pasta.is_dir() else {}


def _paginas_guardadas(obra_id, nome):
    with zipfile.ZipFile(_guardados(obra_id)[nome]) as cbz:
        return [cbz.read(pagina) for pagina in sorted(cbz.namelist()) if pagina.endswith(".png")]


# ---------- Escolher a obra ----------

def test_procurar_escolher_e_ver_os_capitulos(client, la):
    obra_id = _obra(client, escolher=None, titulo="A obra")
    onde = lambda: client.get(f"/api/obras/{obra_id}").json()["onde_buscar"]  # noqa: E731
    assert onde() is None
    antes = client.get(f"/api/obras/{obra_id}/trazer").json()
    assert antes == {"nome": "A obra", "idiomas": ["pt", "en"], "escolhida": None, "capitulos": []}
    assert client.post(f"/api/obras/{obra_id}/trazer", json={"numeros": [1]}).status_code == 409

    (achada,) = client.get(f"/api/obras/{obra_id}/trazer/procurar", params={"nome": "a obra"}).json()
    assert (achada["titulo"], achada["fonte"], achada["ids"], achada["idiomas"]) == ("A Obra", "Uma Fonte", [LA.id], ["pt"])
    capa = client.get(achada["capa_url"])
    assert capa.headers["content-type"] == "image/png" and Image.open(io.BytesIO(capa.content)).size == (200, 300)

    agora = client.put(f"/api/obras/{obra_id}/trazer", json={"ids": achada["ids"]}).json()
    assert agora["escolhida"] == achada
    assert agora["capitulos"] == [
        {"numero": n, "em_portugues": True, "no_app": False, "pedido": False} for n in (1.0, 2.0, 3.0, 4.0)
    ]
    la.capitulos_la.append(_cap(5))
    assert len(_la(client, obra_id)) == 5, "o que há lá agora"
    assert (onde()["fonte"], onde()["em_portugues"], onde()["em_ingles"]) == ("Uma Fonte", 5, None)
    la.instalado = False
    assert onde() is None, "sem o Suwayomi, não dá para buscar lá"


def test_a_mesma_obra_nos_dois_idiomas_e_uma_so_e_o_portugues_vale_mais(client, la):
    la.em_ingles = [_cap(n, idioma="en") for n in range(3, 8)]
    obra_id = _obra(client, escolher=None)
    achadas = client.get(f"/api/obras/{obra_id}/trazer/procurar", params={"nome": "a obra"}).json()
    assert [(a["ids"], a["idiomas"]) for a in achadas] == [([LA.id, LA_EM_INGLES.id], ["pt", "en"]), ([OUTRA.id], ["en"])], (
        "a que aparece primeiro num dos idiomas vem antes"
    )
    la_agora = client.put(f"/api/obras/{obra_id}/trazer", json={"ids": achadas[0]["ids"]}).json()
    assert la_agora["escolhida"] == achadas[0]
    misturados = [(n, n <= 4) for n in range(1, 8)]
    assert [(c["numero"], c["em_portugues"]) for c in la_agora["capitulos"]] == misturados == _la(client, obra_id)
    onde = client.get(f"/api/obras/{obra_id}").json()["onde_buscar"]
    assert (onde["em_portugues"], onde["em_ingles"]) == (4, 7)


@pytest.mark.parametrize(("idioma", "procura"), [(None, ["pt", "en"]), ("en", ["pt", "en"]), ("ko", ["pt"]), ("ja", ["pt"])])
def test_em_ingles_so_para_as_obras_que_o_app_traduz_do_ingles(client, la, idioma, procura):
    la.em_ingles = [_cap(9, idioma="en")]
    obra_id = _obra(client, escolher=None, idioma_original=idioma)
    assert client.get(f"/api/obras/{obra_id}/trazer").json()["idiomas"] == procura
    (achada, *_) = client.get(f"/api/obras/{obra_id}/trazer/procurar", params={"nome": "a obra"}).json()
    assert achada["idiomas"] == procura == [i for _nome, i in la.procuras]


def test_a_obra_escolhida_num_idioma_ganha_o_outro_quando_ele_aparece(client, la, monkeypatch):
    def olhou_em_ingles(quando):
        with SessionLocal() as db:
            db.get(Obra, obra_id).ingles_json = quando and json.dumps({"em": quando.isoformat()})
            db.commit()

    ha_oito_dias = datetime.now() - timedelta(days=8)
    em_portugues, nos_dois = [(n, True) for n in range(1, 5)], [*((n, True) for n in range(1, 5)), (5, False)]
    obra_id = _obra(client)
    la.em_ingles = [_cap(5, idioma="en")]
    assert _la(client, obra_id) == em_portugues and la.procuras == [], "a busca de agora há pouco já tinha olhado"

    with monkeypatch.context() as so_a_outra:
        so_a_outra.setattr(suwayomi, "procurar", lambda nome, idioma: [OUTRA])
        olhou_em_ingles(ha_oito_dias)
        assert _la(client, obra_id) == em_portugues, "parecida não serve"
    assert _la(client, obra_id) == em_portugues and la.procuras == [], "e só volta a procurar na outra semana"

    for quando in (ha_oito_dias, None):  # None: quem a escolheu foi uma versão de antes do app
        olhou_em_ingles(quando)
        la.procuras.clear()
        assert _la(client, obra_id) == nos_dois == _la(client, obra_id)
        assert la.procuras == [(LA.titulo, "en")]


def test_sem_a_do_catalogo_a_capa_da_obra_e_a_de_la(client, la, monkeypatch):
    obra_id = _obra(client, escolher=None)
    assert client.get(f"/api/obras/{obra_id}").json()["capa_url"] is None
    client.put(f"/api/obras/{obra_id}/trazer", json={"ids": [LA.id]})
    _trazer(client, obra_id, 1)
    obra = client.get(f"/api/obras/{obra_id}").json()
    capa = Image.open(io.BytesIO(client.get(obra["capa_url"]).content))
    assert (capa.format, capa.size, obra["capa_personalizada"]) == ("JPEG", (200, 300), False), "nem com um capítulo ela muda"

    def fora(_id):
        raise SuwayomiFora("O site não respondeu.")

    monkeypatch.setattr(suwayomi, "capa", fora)
    obra_id = _obra(client, titulo="Sem capa lá")
    with SessionLocal() as db:
        assert capas.original(db.get(Obra, obra_id)) is None


def test_a_lista_de_leitura_conta_com_os_que_ja_existem_em_portugues(client, la):
    def leitura(*campos):
        lida = client.get(f"/api/obras/{obra_id}").json()["leitura"]
        return tuple(lida[c] for c in campos)

    resumo = ("situacao", "ultimo_de", "ultimo_lancado", "faltam_no_site", "em_portugues", "faltam_ler")
    obra_id = _obra(client, escolher=None)
    assert leitura(*resumo) == ("quero_ler", None, None, None, 0, 0)
    client.put(f"/api/obras/{obra_id}/trazer", json={"ids": [LA.id]})
    assert leitura(*resumo) == ("quero_ler", "portugues", 4, 4, 4, 4)
    _trazer(client, obra_id, 1, 2)
    client.post(f"/api/obras/{obra_id}/li", json={"ate": 2})
    assert leitura(*resumo) == ("lendo", "portugues", 4, 2, 2, 2), "ela leu tudo o que trouxe, mas lá tem mais"
    _trazer(client, obra_id, 4)
    assert leitura("faltando", "faltam_no_site", "em_portugues") == ([{"de": 3, "ate": 3}], 0, 1)
    _trazer(client, obra_id, 3)
    client.post(f"/api/obras/{obra_id}/li", json={"ate": 4})
    assert leitura(*resumo) == ("em_dia", "portugues", 4, 0, 0, 0)
    # Saiu outro: o app só sabe quando ela olha de novo, e aí não é novidade.
    la.capitulos_la.append(_cap(5))
    assert leitura("situacao") == ("em_dia",)
    _la(client, obra_id)
    assert leitura(*resumo, "novidade") == ("lendo", "portugues", 5, 1, 1, 1, None)
    la.instalado = False
    assert leitura("situacao", "ultimo_de") == ("em_dia", None)


def test_a_lista_de_leitura_conta_com_os_que_existem_em_ingles(client, la):
    def leitura(*campos):
        lida = client.get(f"/api/obras/{obra_id}").json()["leitura"]
        return tuple(lida[c] for c in campos)

    la.capitulos_la, la.em_ingles = [_cap(n) for n in (1, 2)], [_cap(n, idioma="en") for n in range(1, 7)]
    obra_id = _obra(client, escolher=(LA.id, LA_EM_INGLES.id))
    resumo = ("ultimo_de", "ultimo_lancado", "faltam_no_site", "em_portugues", "para_trazer")
    assert leitura(*resumo) == ("ingles", 6, 6, 2, 6)
    client.patch(f"/api/obras/{obra_id}", json={"ultimo_lancado": 50})
    assert leitura(*resumo) == ("ingles", 6, 6, 2, 6), "sem o link de um site, é só ali que ela tem onde pegar"
    client.patch(f"/api/obras/{obra_id}", json={"site_url": "https://exemplo.com/obra/x"})
    assert leitura(*resumo) == ("ela", 50, 50, 2, 6)
    client.patch(f"/api/obras/{obra_id}", json={"ultimo_lancado": 5})
    assert leitura(*resumo) == ("ingles", 6, 6, 2, 6)
    client.patch(f"/api/obras/{obra_id}", json={"idioma_original": "ko"})
    assert leitura(*resumo) == ("ela", 5, 5, 2, 2), "agora o app lê esta obra em coreano"


def test_o_site_dela_e_o_que_ja_existe_em_portugues_contam_juntos(client, la):
    def site(capitulos, trancados=()):
        with SessionLocal() as db:
            obra = db.get(Obra, obra_id)
            no_site._guardar(obra, NoSite("ok", tuple(map(float, capitulos)), tuple(map(float, trancados))))
            db.commit()

    def leitura():
        lida = client.get(f"/api/obras/{obra_id}").json()["leitura"]
        return tuple(lida[c] for c in ("ultimo_de", "faltam_no_site", "em_portugues", "trancados", "novidade"))

    obra_id = _obra(client, escolher=None)
    client.patch(f"/api/obras/{obra_id}", json={"site_url": "https://exemplo.com/obra/x"})
    site([1, 2, 3], trancados=[4])
    assert leitura() == ("site", 3, 0, [4], None)
    client.put(f"/api/obras/{obra_id}/trazer", json={"ids": [LA.id]})
    assert leitura() == ("portugues", 4, 4, [], None), "o que o site cobra já existe em português; e ela acabou de ver"
    site([1, 2, 3, 4, 5, 6])
    assert leitura() == ("site", 6, 4, [], None), "quem tem mais é o site"
    _trazer(client, obra_id, 1, 2, 3, 4)
    client.post(f"/api/obras/{obra_id}/li", json={"ate": 4})
    assert leitura() == ("site", 2, 0, [], {"de": 5, "ate": 6}), "os que faltam só há lá, e ela ainda não sabe"


def test_o_mesmo_capitulo_de_varios_grupos_fica_com_o_grupo_da_obra():
    la = [
        _cap(numero, quando, grupo)
        for numero, grupo, quando in [(1, "A", 1), (2, "A", 2), (3, "A", 3), (2, "B", 9), (3, "A", 4), (-1, "A", 5), (4, "B", 6)]
    ]
    assert [(c.numero, c.grupo, c.quando) for c in trazer._um_de_cada(la)] == [
        (1, "A", 1), (2, "A", 2), (3, "A", 4), (4, "B", 6),
    ]


def test_o_nome_para_procurar():
    def nome(**campos):
        return trazer.nome_para_procurar(Obra(titulo="O Título Dela", **campos))

    assert nome() == "O Título Dela"
    assert nome(site_url="https://site.com/manga/the-name-there") == "the name there"
    assert nome(site_url="https://site.com/manga/the-name-there", catalogo_json='{"titulo": "The Name"}') == "The Name"


# ---------- Trazer ----------

def test_trazer_e_tirar_os_anuncios(client, la, leitor):  # noqa: F811
    leitor.da_pagina = {2: [*EM_PORTUGUES[:2], MARCA]}
    obra_id = _obra(client)
    estado = _trazer(client, obra_id, 2, 1)
    assert estado["pedidos"] == [] and [c["numero"] for c in estado["chegaram"]] == [2.0, 1.0], "na ordem dos números"
    assert [i["numero"] for i in client.get("/api/fila").json()["itens"]] == [1.0, 2.0]
    capitulos = _capitulos(client, obra_id)
    assert sorted(capitulos) == [1.0, 2.0]
    for c in capitulos.values():
        assert c["em_portugues"] and c["paginas_prontas"] == 0 and c["total_paginas"] == 3 and c["ordem"]["estado"] == "certa"
        assert c["titulo"] is None, "o título do capítulo pode contar a história"
    vieram = [la.pagina(101, i) for i in (1, 2, 3)]
    assert _imagens(client, capitulos[1.0]["id"]) == vieram == _paginas_guardadas(obra_id, "Capítulo 1.cbz")
    dela = _guardados(obra_id)["Capítulo 2.cbz"]
    dela.write_bytes(b"um arquivo dela")
    la_agora = client.get(f"/api/obras/{obra_id}/trazer").json()["capitulos"]
    assert [c["no_app"] for c in la_agora] == [True, True, False, False]

    fila._trabalhar()
    assert [c["paginas_prontas"] for c in _capitulos(client, obra_id).values()] == [3, 3]
    agora = _imagens(client, capitulos[1.0]["id"])
    assert (agora[0], agora[2]) == (vieram[0], vieram[2]) and agora[1] != vieram[1]
    assert _paginas_guardadas(obra_id, "Capítulo 1.cbz") == agora, "a cópia também perde os anúncios"
    assert sorted(_guardados(obra_id)) == ["Capítulo 1.cbz", "Capítulo 2.cbz"]
    assert dela.read_bytes() == b"um arquivo dela"


def test_os_em_ingles_vao_para_a_fila_de_traducao(client, la):
    la.capitulos_la, la.em_ingles = [_cap(1)], [_cap(n, idioma="en") for n in range(1, 4)]
    obra_id = _obra(client, escolher=(LA.id, LA_EM_INGLES.id), idioma_original=None)
    la_antes = []
    la.antes_da_pagina = lambda rota: la_antes.extend(client.get("/api/trazer").json()["pedidos"]) if rota == "101/1" else None
    estado = _trazer(client, obra_id, 3, 1, 2)
    assert [(p["numero"], p["em_portugues"]) for p in la_antes] == [(1, True), (2, False), (3, False)]
    assert [(c["numero"], c["em_portugues"]) for c in estado["chegaram"]] == [(3, False), (2, False), (1, True)]

    capitulos = _capitulos(client, obra_id)
    assert {n: c["em_portugues"] for n, c in capitulos.items()} == {1: True, 2: False, 3: False}
    assert client.get(f"/api/obras/{obra_id}").json()["idioma_original"] == "en", "é assim que o app vai ler as páginas"
    assert [i["numero"] for i in client.get("/api/fila").json()["itens"]] == [1, 2, 3]
    assert list(_guardados(obra_id)) == ["Capítulo 1.cbz"], "o que ainda vai ser traduzido não serve para ela ler"
    assert _imagens(client, capitulos[3]["id"]) == [la.pagina(203, i) for i in (1, 2, 3)]


def test_substitui_o_que_ja_esta_no_app(client, la, monkeypatch):
    monkeypatch.setattr(fila, "_garantir_trabalhador", lambda: None)
    obra_id = _obra(client)
    antigo = client.post(
        f"/api/obras/{obra_id}/capitulos", files=[("arquivos", ("1.png", _png(300, 400), "image/png"))], data={"numero": 3}
    ).json()
    client.post("/api/fila", json={"capitulo_ids": [antigo["id"]]})

    tarefa = tarefas.criar(antigo["id"])  # o app está mexendo nele agora: espera terminar
    client.post(f"/api/obras/{obra_id}/trazer", json={"numeros": [3]})
    assert client.get("/api/fila").json()["itens"] == [], "não precisa mais ser traduzido"
    limite = time.monotonic() + 10
    while len(la.pedidas) < 3 and time.monotonic() < limite:
        time.sleep(0.01)
    time.sleep(0.05)
    assert _capitulos(client, obra_id)[3.0]["id"] == antigo["id"]
    tarefas.executar(tarefa, lambda _tid: None, antigo["id"])
    _parado()

    novo = _capitulos(client, obra_id)[3.0]
    assert novo["id"] != antigo["id"] and novo["em_portugues"] and novo["total_paginas"] == 3
    assert [[c[0] for c in a.capitulos] for a in apagados.listar()] == [[antigo["id"]]], "o de antes dá para devolver"


def test_uma_pagina_que_falha_nunca_fica_de_fora(client, la):
    obra_id = _obra(client)
    la.falhas = {"101/2": [b"isto nao e uma imagem"], "102/3": [SuwayomiFora("O site não respondeu.")] * 3}
    estado = _trazer(client, obra_id, 1, 2, 3)
    capitulos = _capitulos(client, obra_id)
    assert sorted(capitulos) == [1.0, 3.0] and capitulos[1.0]["total_paginas"] == 3, "o 1 veio na segunda vez"
    (pedido,) = estado["pedidos"]
    assert (pedido["numero"], pedido["estado"], pedido["mensagem"]) == (2.0, "erro", "O site não respondeu.")
    assert _trazer(client, obra_id, 2)["pedidos"] == [], "pedir de novo tenta outra vez"
    assert sorted(_capitulos(client, obra_id)) == [1.0, 2.0, 3.0]


def test_se_o_site_nao_deixa_entrar_o_app_nao_insiste(client, la):
    obra_id = _obra(client)
    la.falhas = {"101/1": [NaoAdiantaInsistir("O site não está deixando o app entrar agora.")]}
    estado = _trazer(client, obra_id, 1, 2, 3)
    assert la.pedidas == ["101/1"]
    assert [p["estado"] for p in estado["pedidos"]] == ["erro"] * 3
    client.delete(f"/api/obras/{obra_id}/trazer")
    assert client.get("/api/trazer").json()["pedidos"] == []


def test_para_com_o_disco_quase_cheio(client, la, monkeypatch):
    obra_id = _obra(client)
    monkeypatch.setattr(apagados, "DISCO_QUASE_CHEIO", 10**18)
    estado = _trazer(client, obra_id, 1)
    assert la.pedidas == [] and "sem espaço" in estado["pedidos"][0]["mensagem"]


def test_desistir_no_meio(client, la):
    obra_id = _obra(client)
    vindo = []

    def parar(rota):
        if rota == "101/2":
            vindo.extend(client.get("/api/trazer").json()["pedidos"])
            client.delete(f"/api/obras/{obra_id}/trazer")

    la.antes_da_pagina = parar
    estado = _trazer(client, obra_id, 1, 2)
    assert [(p["estado"], p["feitas"], p["paginas"]) for p in vindo] == [("vindo", 1, 3), ("esperando", 0, 0)]
    assert estado["pedidos"] == [] and _capitulos(client, obra_id) == {} and la.pedidas == ["101/1", "101/2"]


def test_apagar_a_obra_no_meio(client, la):
    obra_id = _obra(client)
    la.antes_da_pagina = lambda rota: client.delete(f"/api/obras/{obra_id}") if rota == "101/3" else None
    assert _trazer(client, obra_id, 1, 2)["pedidos"] == []
    with SessionLocal() as db:
        assert db.scalars(select(Capitulo)).all() == []


def test_continua_quando_o_app_abre_de_novo(client, la):
    obra_id = _obra(client)
    la.instalado = False
    _trazer(client, obra_id, 1)
    with SessionLocal() as db:
        assert [p.numero for p in db.scalars(select(ATrazer))] == [1.0]
    assert la.pedidas == [] and client.get("/api/trazer").json()["instalado"] is False
    la.instalado = True
    with TestClient(app):
        _parado()
        assert sorted(_capitulos(client, obra_id)) == [1.0]


def test_as_mensagens_de_erro_chegam_na_tela(client, la, monkeypatch):
    obra_id = _obra(client)

    def fora(*_):
        raise NaoAdiantaInsistir("Não consegui abrir o programa.")

    monkeypatch.setattr(suwayomi, "procurar", fora)
    monkeypatch.setattr(suwayomi, "capitulos", fora)
    for resposta in (
        client.get(f"/api/obras/{obra_id}/trazer/procurar", params={"nome": "obra"}),
        client.get(f"/api/obras/{obra_id}/trazer"),
        client.put(f"/api/obras/{obra_id}/trazer", json={"ids": [1]}),
    ):
        assert resposta.status_code == 503 and resposta.json()["detail"] == "Não consegui abrir o programa."


# ---------- O Suwayomi ----------

def test_sem_ele_instalado_nada_acontece():
    assert not suwayomi.instalado()
    with TestClient(app) as client:
        obra_id = client.post("/api/obras", json={"titulo": "Uma obra"}).json()["id"]
        resposta = client.get(f"/api/obras/{obra_id}/trazer/procurar", params={"nome": "obra"})
    assert resposta.status_code == 503 and "não está neste computador" in resposta.json()["detail"]
    assert not suwayomi.PASTA.exists()


def test_pede_de_novo_so_se_a_extensao_ganhou_uma_versao_nova(monkeypatch):
    tem_nova = True
    monkeypatch.setattr(suwayomi, "_atualizar_extensoes", lambda: tem_nova)
    respostas = [SuwayomiFora("x"), ["achou"]]

    def pedir():
        resposta = respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    assert suwayomi._com_a_extensao_em_dia(pedir) == ["achou"]
    respostas = [[], ["achou"]]
    assert suwayomi._com_a_extensao_em_dia(pedir) == ["achou"]
    respostas = [NaoAdiantaInsistir("o site recusou"), ["achou"]]
    with pytest.raises(NaoAdiantaInsistir):
        suwayomi._com_a_extensao_em_dia(pedir)
    tem_nova = False
    respostas = [[], ["achou"]]
    assert suwayomi._com_a_extensao_em_dia(pedir) == []
    respostas = [SuwayomiFora("x"), ["achou"]]
    with pytest.raises(SuwayomiFora):
        suwayomi._com_a_extensao_em_dia(pedir)


def test_entende_os_erros_dele():
    recusou = "Exception while fetching data (/fetchSourceManga) : HTTP error 403\n\njava.lang.Exception"
    assert isinstance(suwayomi._explicar(recusou), NaoAdiantaInsistir)
    sem_recusa = "Exception while fetching data : HTTP error 500\n\n at okhttp.CloudflareInterceptor.intercept"
    assert type(suwayomi._explicar(sem_recusa)) is SuwayomiFora, "o resto é o caminho do erro dentro do programa"
    assert "internet" in str(suwayomi._explicar('Unable to resolve host "site"'))


# ---------- AVIF ----------

def test_as_imagens_avif_viram_png_sem_perda():
    saida = io.BytesIO()
    original = Image.effect_noise((300, 400), 30).convert("RGB")
    original.save(saida, "AVIF", quality=60)
    with Image.open(io.BytesIO(saida.getvalue())) as imagem:
        pixels = imagem.convert("RGB").tobytes()
    pagina = ler_imagem(saida.getvalue(), "1")
    assert pagina.extensao == ".png" and (pagina.largura, pagina.altura) == (300, 400)
    assert Image.open(io.BytesIO(pagina.dados)).convert("RGB").tobytes() == pixels
    extraido = extrair_paginas([("1.avif", io.BytesIO(saida.getvalue()))])
    assert [p.extensao for p in extraido.paginas] == [".png"]

"""Os capítulos que já existem em português, com um Suwayomi de mentira: escolher a obra, pedir, trazer, desistir e os erros."""

import contextlib
import io
import shutil
import time
import zipfile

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
from app.services import apagados, em_portugues, fila, no_site, pasta_automatica, tarefas
from tests.test_biblioteca import _png
from tests.test_copias import limpo  # noqa: F401  (cada teste começa com a biblioteca vazia)

LA = ObraLa(7, "A Obra", "a-obra", "Uma Fonte")


class SuwayomiFalso:
    """Três páginas por capítulo; a cor diz de qual capítulo e de que página é."""

    def __init__(self):
        self.capitulos_la = [CapituloLa(100 + n, float(n), f"cap-{n}", "Grupo A", n) for n in range(1, 5)]
        self.pedidas: list[str] = []
        self.falhas: dict[str, list] = {}  # rota → o que acontece nas próximas vezes (um erro ou outros bytes)
        self.antes_da_pagina = lambda _rota: None
        self.instalado = True

    def capitulos(self, id_, endereco=None):
        if id_ != LA.id or endereco not in (None, LA.endereco):
            raise SuwayomiFora("Não achei mais esta obra. Procure de novo.")
        return LA, self.capitulos_la

    def paginas(self, id_, endereco):
        assert endereco == next(c.endereco for c in self.capitulos_la if c.id == id_)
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
        return _png(300, 400, (id_ % 250, i, 50))


@pytest.fixture
def la(monkeypatch):
    falso = SuwayomiFalso()
    monkeypatch.setattr(suwayomi, "instalado", lambda: falso.instalado)
    monkeypatch.setattr(suwayomi.programa, "ligado", contextlib.nullcontext)
    monkeypatch.setattr(suwayomi, "procurar", lambda nome: [LA] if nome.lower() in LA.titulo.lower() else [])
    for nome in ("capitulos", "paginas", "imagem"):
        monkeypatch.setattr(suwayomi, nome, getattr(falso, nome))
    monkeypatch.setattr(suwayomi, "capa", lambda id_: _png(200, 300))
    monkeypatch.setattr(suwayomi, "esquecer_paginas", lambda: None)
    for espera in ("ESPERA_DEPOIS_DE_FALHAR", "ENTRE_CAPITULOS", "ESPERA_SE_OCUPADO"):
        monkeypatch.setattr(em_portugues, espera, 0.01)
    em_portugues._chegaram.clear()
    em_portugues._vistos.clear()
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
    while em_portugues._rodando:
        assert time.monotonic() < limite, "ainda está trazendo"
        time.sleep(0.01)


def _obra(client, escolher=True, **campos):
    obra_id = client.post("/api/obras", json={"titulo": "Minha obra", "idioma_original": "en", **campos}).json()["id"]
    if escolher:
        assert client.put(f"/api/obras/{obra_id}/em-portugues", json={"id": LA.id}).status_code == 200
    return obra_id


def _trazer(client, obra_id, *numeros):
    resposta = client.post(f"/api/obras/{obra_id}/em-portugues/trazer", json={"numeros": numeros})
    assert resposta.status_code == 200, resposta.text
    _parado()
    return client.get("/api/em-portugues").json()


def _capitulos(client, obra_id):
    return {c["numero"]: c for c in client.get(f"/api/obras/{obra_id}").json()["capitulos"]}


def _guardados(obra_id):
    with SessionLocal() as db:
        pasta = pasta_automatica.pasta_da_obra(db, db.get(Obra, obra_id)) / pasta_automatica.JA_NO_APP
    return {f.name: f for f in pasta.iterdir()} if pasta.is_dir() else {}


# ---------- Escolher a obra ----------

def test_procurar_escolher_e_ver_os_capitulos(client, la):
    obra_id = _obra(client, escolher=False, titulo="A obra")
    onde = lambda: client.get(f"/api/obras/{obra_id}").json()["em_portugues"]  # noqa: E731
    assert onde() is None
    antes = client.get(f"/api/obras/{obra_id}/em-portugues").json()
    assert antes == {"nome": "A obra", "escolhida": None, "capitulos": []}
    assert client.post(f"/api/obras/{obra_id}/em-portugues/trazer", json={"numeros": [1]}).status_code == 409

    (achada,) = client.get("/api/em-portugues/procurar", params={"nome": "a obra"}).json()
    assert achada["titulo"] == "A Obra" and achada["fonte"] == "Uma Fonte"
    capa = client.get(achada["capa_url"])
    assert capa.headers["content-type"] == "image/png" and Image.open(io.BytesIO(capa.content)).size == (200, 300)

    agora = client.put(f"/api/obras/{obra_id}/em-portugues", json={"id": achada["id"]}).json()
    assert agora["escolhida"] == achada
    assert agora["capitulos"] == [{"numero": n, "no_app": False, "pedido": False} for n in (1.0, 2.0, 3.0, 4.0)]
    la.capitulos_la.append(CapituloLa(105, 5.0, "cap-5", "Grupo A", 5))
    assert len(client.get(f"/api/obras/{obra_id}/em-portugues").json()["capitulos"]) == 5, "o que há lá agora"
    assert (onde()["fonte"], onde()["ultimo"]) == ("Uma Fonte", 5)
    la.instalado = False
    assert onde() is None, "sem o Suwayomi, não dá para buscar lá"


def test_a_lista_de_leitura_conta_com_os_que_ja_existem_em_portugues(client, la):
    def leitura(*campos):
        lida = client.get(f"/api/obras/{obra_id}").json()["leitura"]
        return tuple(lida[c] for c in campos)

    resumo = ("situacao", "ultimo_de", "ultimo_lancado", "faltam_no_site", "em_portugues", "faltam_ler")
    obra_id = _obra(client, escolher=False)
    assert leitura(*resumo) == ("quero_ler", None, None, None, 0, 0)
    client.put(f"/api/obras/{obra_id}/em-portugues", json={"id": LA.id})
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
    la.capitulos_la.append(CapituloLa(105, 5.0, "cap-5", "Grupo A", 5))
    assert leitura("situacao") == ("em_dia",)
    client.get(f"/api/obras/{obra_id}/em-portugues")
    assert leitura(*resumo, "novidade") == ("lendo", "portugues", 5, 1, 1, 1, None)
    la.instalado = False
    assert leitura("situacao", "ultimo_de") == ("em_dia", None)


def test_o_site_dela_e_o_que_ja_existe_em_portugues_contam_juntos(client, la):
    def site(capitulos, trancados=()):
        with SessionLocal() as db:
            obra = db.get(Obra, obra_id)
            no_site._guardar(obra, NoSite("ok", tuple(map(float, capitulos)), tuple(map(float, trancados))))
            db.commit()

    def leitura():
        lida = client.get(f"/api/obras/{obra_id}").json()["leitura"]
        return tuple(lida[c] for c in ("ultimo_de", "faltam_no_site", "em_portugues", "trancados", "novidade"))

    obra_id = _obra(client, escolher=False)
    client.patch(f"/api/obras/{obra_id}", json={"site_url": "https://exemplo.com/obra/x"})
    site([1, 2, 3], trancados=[4])
    assert leitura() == ("site", 3, 0, [4], None)
    client.put(f"/api/obras/{obra_id}/em-portugues", json={"id": LA.id})
    assert leitura() == ("portugues", 4, 4, [], None), "o que o site cobra já existe em português; e ela acabou de ver"
    site([1, 2, 3, 4, 5, 6])
    assert leitura() == ("site", 6, 4, [], None), "quem tem mais é o site"
    _trazer(client, obra_id, 1, 2, 3, 4)
    client.post(f"/api/obras/{obra_id}/li", json={"ate": 4})
    assert leitura() == ("site", 2, 0, [], {"de": 5, "ate": 6}), "os que faltam só há lá, e ela ainda não sabe"


def test_o_mesmo_capitulo_de_varios_grupos_fica_com_o_grupo_da_obra():
    def cap(numero, grupo, quando):
        return CapituloLa(int(numero * 1000 + quando), numero, f"{numero}-{grupo}-{quando}", grupo, quando)

    la = [cap(1, "A", 1), cap(2, "A", 2), cap(3, "A", 3), cap(2, "B", 9), cap(3, "A", 4), cap(-1, "A", 5), cap(4, "B", 6)]
    assert [(c.numero, c.grupo, c.quando) for c in em_portugues._um_de_cada(la)] == [
        (1, "A", 1), (2, "A", 2), (3, "A", 4), (4, "B", 6),
    ]


def test_o_nome_para_procurar():
    def nome(**campos):
        return em_portugues.nome_para_procurar(Obra(titulo="O Título Dela", **campos))

    assert nome() == "O Título Dela"
    assert nome(site_url="https://site.com/manga/the-name-there") == "the name there"
    assert nome(site_url="https://site.com/manga/the-name-there", catalogo_json='{"titulo": "The Name"}') == "The Name"


# ---------- Trazer ----------

def test_trazer_deixa_os_capitulos_prontos(client, la):
    obra_id = _obra(client)
    estado = _trazer(client, obra_id, 2, 1)
    assert estado["pedidos"] == [] and [c["numero"] for c in estado["chegaram"]] == [2.0, 1.0], "na ordem dos números"
    capitulos = _capitulos(client, obra_id)
    assert sorted(capitulos) == [1.0, 2.0]
    for c in capitulos.values():
        assert c["em_portugues"] and c["paginas_prontas"] == c["total_paginas"] == 3 and c["ordem"]["estado"] == "certa"
        assert c["titulo"] is None, "o título do capítulo pode contar a história"
    pagina = client.get(f"/api/capitulos/{capitulos[1.0]['id']}").json()["paginas"][0]
    assert client.get(pagina["imagem_url"]).content == la.pagina(101, 1), "a imagem fica como veio"
    assert sorted(_guardados(obra_id)) == ["Capítulo 1.cbz", "Capítulo 2.cbz"]
    with zipfile.ZipFile(_guardados(obra_id)["Capítulo 1.cbz"]) as cbz:
        assert cbz.read("003.png") == la.pagina(101, 3)
    assert client.get("/api/fila").json()["itens"] == []
    la_agora = client.get(f"/api/obras/{obra_id}/em-portugues").json()["capitulos"]
    assert [c["no_app"] for c in la_agora] == [True, True, False, False]


def test_substitui_o_que_ja_esta_no_app(client, la, monkeypatch):
    monkeypatch.setattr(fila, "_garantir_trabalhador", lambda: None)
    obra_id = _obra(client)
    antigo = client.post(
        f"/api/obras/{obra_id}/capitulos", files=[("arquivos", ("1.png", _png(300, 400), "image/png"))], data={"numero": 3}
    ).json()
    client.post("/api/fila", json={"capitulo_ids": [antigo["id"]]})

    tarefa = tarefas.criar(antigo["id"])  # o app está mexendo nele agora: espera terminar
    client.post(f"/api/obras/{obra_id}/em-portugues/trazer", json={"numeros": [3]})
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
    client.delete(f"/api/obras/{obra_id}/em-portugues/trazer")
    assert client.get("/api/em-portugues").json()["pedidos"] == []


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
            vindo.extend(client.get("/api/em-portugues").json()["pedidos"])
            client.delete(f"/api/obras/{obra_id}/em-portugues/trazer")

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
    assert la.pedidas == [] and client.get("/api/em-portugues").json()["instalado"] is False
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
        client.get("/api/em-portugues/procurar", params={"nome": "obra"}),
        client.get(f"/api/obras/{obra_id}/em-portugues"),
        client.put(f"/api/obras/{obra_id}/em-portugues", json={"id": 1}),
    ):
        assert resposta.status_code == 503 and resposta.json()["detail"] == "Não consegui abrir o programa."


# ---------- O Suwayomi ----------

def test_sem_ele_instalado_nada_acontece():
    assert not suwayomi.instalado()
    with TestClient(app) as client:
        resposta = client.get("/api/em-portugues/procurar", params={"nome": "obra"})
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

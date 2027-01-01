"""Testes da tradução de um capítulo, do glossário e do que é revisto quando o app abre. O tradutor é sempre de mentira."""

import io
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Bloco
from app.pipeline import ia_local, portugues, preparo
from app.services import configuracoes
from tests.falsos import IAFalsa


def _png():
    buffer = io.BytesIO()
    Image.new("RGB", (300, 400), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def _esperar(client, tarefa_id):
    for _ in range(300):
        tarefa = client.get(f"/api/tarefas/{tarefa_id}").json()
        if tarefa["estado"] != "em_andamento":
            return tarefa
        time.sleep(0.02)
    raise AssertionError("a tarefa não terminou")


def _bloco(pagina_id, ordem, texto, **extra):
    extra.setdefault("confianca", 0.95)  # lido com segurança (senão parece desenho e fica na página)
    return Bloco(pagina_id=pagina_id, ordem=ordem, x=10, y=10 + ordem * 50, largura=100, altura=40,
                 texto_original=texto, **extra)


@pytest.fixture
def sem_configuracoes():
    configuracoes._gravar({})
    yield
    configuracoes._gravar({})


@pytest.fixture
def capitulo(sem_configuracoes):
    """Obra em inglês com um capítulo de 2 páginas e textos já lidos."""
    with TestClient(app) as client:
        obra = client.post("/api/obras", json={"titulo": "Teste IA", "idioma_original": "en"}).json()
        cap = client.post(
            f"/api/obras/{obra['id']}/capitulos",
            files=[("arquivos", (f"{n}.png", _png(), "image/png")) for n in (1, 2)],
        ).json()
        paginas = client.get(f"/api/capitulos/{cap['id']}").json()["paginas"]
    with SessionLocal() as db:
        p1, p2 = paginas[0]["id"], paginas[1]["id"]
        blocos = [
            _bloco(p1, 1, "HELLO, MINA!"),
            _bloco(p1, 2, ""),  # vazio: não vai para a IA
            _bloco(p2, 1, "I'M HUNGRY."),
            _bloco(p2, 2, "BYE", traducao="TCHAUZINHO", traducao_editada=True),  # corrigido à mão
        ]
        db.add_all(blocos)
        db.commit()
        ids = [b.id for b in blocos]
    return {"obra_id": obra["id"], "capitulo_id": cap["id"], "blocos": ids}


# ---------- Tradução ----------

def test_a_chave_do_claude_e_apagada_ao_abrir(sem_configuracoes):
    """O app já teve a opção de traduzir com o Claude. Sem ela, a chave guardada não pode ficar no computador."""
    configuracoes._gravar({"chave_claude": "sk-ant-de-mentira", "motor_traducao": "claude", "versoes": {"textos": 1}})
    with TestClient(app) as client:
        dados = configuracoes._ler()
        assert dados.keys() == {"versoes"} and dados["versoes"]["textos"] == 1
        assert client.get("/api/configuracoes/ia").status_code == 404


def test_tradutor_baixado_ou_nao(monkeypatch):
    with TestClient(app) as client:
        for baixado in (False, True):
            monkeypatch.setattr(ia_local, "esta_baixado", lambda b=baixado: b)
            assert client.get("/api/traducao/modelo").json() == {"baixado": baixado, "tamanho": ia_local.TAMANHO_DOWNLOAD}


def test_capitulo_sem_texto_lido_pede_leitura(sem_configuracoes):
    with TestClient(app) as client:
        obra = client.post("/api/obras", json={"titulo": "Sem OCR"}).json()
        cap = client.post(f"/api/obras/{obra['id']}/capitulos",
                          files=[("arquivos", ("1.png", _png(), "image/png"))]).json()
        tarefa = _esperar(client, client.post(f"/api/capitulos/{cap['id']}/traduzir", json={}).json()["tarefa_id"])
    assert tarefa["estado"] == "erro"
    assert "Leia o texto" in tarefa["erro"]


# ---------- Glossário ----------

def test_glossario_criar_editar_apagar(capitulo):
    obra_id = capitulo["obra_id"]
    with TestClient(app) as client:
        termo = client.post(f"/api/obras/{obra_id}/glossario",
                            json={"original": " Hunter ", "traducao": "Caçador", "observacao": "classe"}).json()
        assert (termo["original"], termo["origem"]) == ("Hunter", "usuaria")

        repetido = client.post(f"/api/obras/{obra_id}/glossario", json={"original": "hunter", "traducao": "x"})
        assert repetido.status_code == 409

        with SessionLocal() as db:  # um termo que o tradutor aprendeu
            from app.models.tabelas import Termo
            db.add(Termo(obra_id=obra_id, original="Gate", traducao="Portal", origem="auto"))
            db.commit()
        gate = next(t for t in client.get(f"/api/obras/{obra_id}/glossario").json() if t["original"] == "Gate")
        editado = client.patch(f"/api/termos/{gate['id']}", json={"traducao": "Fenda"}).json()
        assert (editado["traducao"], editado["origem"]) == ("Fenda", "usuaria")
        assert client.patch(f"/api/termos/{gate['id']}", json={"original": "HUNTER"}).status_code == 409

        assert client.delete(f"/api/termos/{termo['id']}").status_code == 204
        assert [t["original"] for t in client.get(f"/api/obras/{obra_id}/glossario").json()] == ["Gate"]
        assert client.get("/api/obras/99999/glossario").status_code == 404


# ---------- Tradutor ----------

def test_traduzir_capitulo(capitulo, monkeypatch):
    falso = IAFalsa({"Hello, Mina!": ["Olá, Mina!"], "I'm hungry.": ["Estou hungry."], "I'm faminto.": ["Estou faminto."]})
    monkeypatch.setattr(ia_local, "tradutor_ia", falso)
    ola, vazio, fome, tchau = capitulo["blocos"]
    with SessionLocal() as db:  # uma marca d'água: não é traduzida (é apagada da imagem)
        pagina_id = db.get(Bloco, ola).pagina_id
        marca = Bloco(pagina_id=pagina_id, ordem=3, x=0, y=300, largura=50, altura=20,
                      texto_original="VISIT OUR WEBSITE: EZMANGA.ORG")
        db.add(marca)
        db.commit()
        marca_id = marca.id
    with TestClient(app) as client:
        client.post(f"/api/obras/{capitulo['obra_id']}/glossario", json={"original": "Mina", "traducao": "Mina"})
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={}).json()["tarefa_id"])
        assert tarefa["estado"] == "concluida", tarefa
        assert tarefa["etapa"] == "Pronto! Traduzi 2 textos."
        assert falso.ligada is False  # liberou a memória no fim
        # Caixa alta vira frase normal (e o nome do glossário fica igual).
        assert set(falso.recebidos) == {"Hello, Mina!", "I'm hungry."}

        paginas = client.get(f"/api/capitulos/{capitulo['capitulo_id']}").json()["paginas"]
        blocos = {b["id"]: b for p in paginas for b in p["blocos"]}
        assert blocos[ola]["traducao"] == "OLÁ, MINA!"  # voltou para caixa alta
        assert blocos[marca_id]["traducao"] is None
        assert blocos[marca_id]["marca_dagua"] and blocos[marca_id]["sera_apagado"]
        # Não conta como texto a traduzir.
        resumo = client.get(f"/api/capitulos/{capitulo['capitulo_id']}").json()
        assert (resumo["total_blocos"], resumo["blocos_traduzidos"]) == (3, 3)
        assert blocos[tchau]["traducao"] == "TCHAUZINHO"
        assert blocos[vazio]["traducao"] is None

        # "HUNGRY" ficou em inglês na tradução: vira alerta "Conferir".
        assert [a["tipo"] for a in blocos[fome]["alertas"]] == ["ingles"]
        assert "hungry" in blocos[fome]["alertas"][0]["mensagem"]
        assert blocos[fome]["alertas"][0]["palavras"] == ["hungry"]
        assert blocos[marca_id]["alertas"] == [] and blocos[ola]["alertas"] == []
        capitulo_api = f"/api/capitulos/{capitulo['capitulo_id']}"
        resumo = client.get(f"/api/obras/{capitulo['obra_id']}").json()["capitulos"][0]
        assert resumo["textos_para_conferir"] == 1
        # "Está certo": o alerta some.
        conferido = client.patch(f"/api/blocos/{fome}", json={"conferido": True}).json()
        assert conferido["conferido"] is True and conferido["alertas"] == []
        resumo = client.get(f"/api/obras/{capitulo['obra_id']}").json()["capitulos"][0]
        assert resumo["textos_para_conferir"] == 0

        # Ensinar no glossário e traduzir de novo só aquele texto: a tradução muda e volta a ser conferida.
        client.post(f"/api/obras/{capitulo['obra_id']}/glossario", json={"original": "hungry", "traducao": "faminto"})
        tarefa = _esperar(client, client.post(f"{capitulo_api}/traduzir", json={"blocos": [fome]}).json()["tarefa_id"])
        assert tarefa["estado"] == "concluida", tarefa
        assert falso.recebidos[-1] == "I'm faminto."
        bloco = next(b for p in client.get(capitulo_api).json()["paginas"] for b in p["blocos"] if b["id"] == fome)
        assert bloco["traducao"] == "ESTOU FAMINTO." and bloco["conferido"] is False and bloco["alertas"] == []

        # Sem refazer, não há nada para traduzir. Refazendo, o que ela corrigiu à mão fica.
        pedidos = len(falso.pedidos)
        tarefa = _esperar(client, client.post(f"{capitulo_api}/traduzir", json={}).json()["tarefa_id"])
        assert "já estão traduzidos" in tarefa["etapa"] and len(falso.pedidos) == pedidos
        corrigido = client.patch(f"/api/blocos/{ola}", json={"traducao": "  OI, MINA!  "}).json()
        assert (corrigido["traducao"], corrigido["traducao_editada"], corrigido["editado"]) == ("OI, MINA!", True, False)
        tarefa = _esperar(client, client.post(f"{capitulo_api}/traduzir", json={"refazer": True}).json()["tarefa_id"])
        assert tarefa["etapa"] == "Pronto! Traduzi 1 texto." and set(falso.recebidos[pedidos:]) == {"I'm faminto."}


def test_preparar_texto_para_o_tradutor():
    glossario = [preparo.TermoTroca("Shadow Monarch", "Monarca das Sombras"), preparo.TermoTroca("미나", "Mina")]
    assert preparo.preparar_texto("I AM THE\nSHADOW MONARCH. I KNOW.", glossario) == (
        "I am the Monarca das Sombras. I know.", True
    )
    assert preparo.preparar_texto("미나야, 어디 가?", glossario) == ("Mina야, 어디 가?", False)
    assert preparo.preparar_texto("Hello there", glossario) == ("Hello there", False)
    # A leitura errou uma letra ou outra: continua sendo CAIXA ALTA.
    assert preparo.preparar_texto("...you BROUGHT THIS ON YOURSELF!", []) == ("...you brought this on yourself!", True)
    assert not preparo.esta_em_caixa_alta("Oh, OK")
    assert preparo.deve_manter("www.site.com") and preparo.deve_manter("...!?") and preparo.deve_manter("READ AT XYZ.ORG")
    assert not preparo.deve_manter("ドキドキ") and not preparo.deve_manter("Oi!")


def test_abrasileirar_troca_formas_de_portugal():
    casos = {
        "Se não queres morrer, afasta-te.": "Se não quer morrer, se afaste.",
        "Não te metas comigo, miúdo.": "Não se meta comigo, garoto.",
        "O que é que estás a fazer aqui?": "O que está fazendo aqui?",
        "QUEM PENSAS QUE ÉS?!": "QUEM PENSA QUE É?!",
        "Diz a verdade .": "Diz a verdade.",
        "Mas porquê...!?": "Mas por quê...!?",
        "E ajude-a!": "E ajude-a!",  # no Brasil também se escreve assim
        "Estas são as nossas metas e falas.": "Estas são as nossas metas e falas.",  # substantivos ficam
    }
    for portugal, brasil in casos.items():
        assert portugues.abrasileirar(portugal) == brasil


def test_honorificos_e_creditos():
    assert preparo.preparar_texto("先輩、おはよう！", [], "ja")[0] == "Senpai、おはよう！"
    assert preparo.preparar_texto("형, 배고파!", [], "ko")[0] == "Hyung, 배고파!"
    assert preparo.preparar_texto("이 인형 예쁘다.", [], "ko")[0] == "이 인형 예쁘다."  # 형 dentro de "boneca"
    assert preparo.deve_manter("Visit our website:") and preparo.deve_manter("Translated by Moon Scans")


def test_glossario_aprende_nomes_sozinho(capitulo, monkeypatch):
    """Nomes que se repetem entram como "fica igual" antes de traduzir, e o tradutor já os recebe com
    maiúscula (num texto em CAIXA ALTA ele não teria como saber que é nome)."""
    falso = IAFalsa()
    monkeypatch.setattr(ia_local, "tradutor_ia", falso)
    with SessionLocal() as db:
        pagina_id = db.get(Bloco, capitulo["blocos"][0]).pagina_id
        db.add_all([
            _bloco(pagina_id, 5, "THE GRIM REAPER MARQUIS IS HERE."),
            _bloco(pagina_id, 6, "LUCE, THE GRIM REAPER MARQUIS CAME."),
            _bloco(pagina_id, 7, "I MISS LUCE."),
        ])
        db.commit()
    with TestClient(app) as client:
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={}).json()["tarefa_id"])
        assert tarefa["estado"] == "concluida", tarefa
        assert "Aprendi 1 nome novo para o glossário da obra (Luce)" in tarefa["etapa"]
        [luce] = client.get(f"/api/obras/{capitulo['obra_id']}/glossario").json()
        assert (luce["original"], luce["traducao"], luce["origem"]) == ("Luce", "Luce", "auto")
    assert "I miss Luce." in falso.recebidos


def test_lista_de_glossarios_de_todas_as_obras(sem_configuracoes):
    with TestClient(app) as client:
        b = client.post("/api/obras", json={"titulo": "B obra", "idioma_original": "en"}).json()
        a = client.post("/api/obras", json={"titulo": "a obra", "idioma_original": "ko"}).json()
        client.post(f"/api/obras/{b['id']}/glossario", json={"original": "Reaper", "traducao": "Ceifador"})
        with SessionLocal() as db:
            from app.models.tabelas import Termo

            db.add(Termo(obra_id=b["id"], original="Luce", traducao="Luce", origem="auto"))
            db.commit()
        lista = [g for g in client.get("/api/glossarios").json() if g["obra"]["id"] in (a["id"], b["id"])]
        assert [g["obra"]["titulo"] for g in lista] == ["a obra", "B obra"]
        assert lista[0]["termos"] == [] and lista[0]["aprendidos_sozinho"] == 0
        assert [t["original"] for t in lista[1]["termos"]] == ["Luce", "Reaper"]
        assert lista[1]["aprendidos_sozinho"] == 1
        assert lista[1]["termos"][1]["criado_em"] is not None


def test_paginas_limpas_com_regra_antiga_sao_revistas_ao_abrir(capitulo):
    """Página limpa quando marca d'água ficava no desenho: ao abrir o app, fica para limpar de novo."""
    from datetime import datetime

    from app.models.tabelas import Pagina
    from app.pipeline.limpeza import REGRA_LIMPEZA
    from app.services.manutencao import rever_paginas_limpas_com_regra_antiga

    ola = capitulo["blocos"][0]
    with SessionLocal() as db:
        pagina = db.get(Bloco, ola).pagina
        pagina.limpeza_feita_em = datetime.now()
        pagina.limpeza_desatualizada = False
        pagina.regra_limpeza = 1
        db.add(_bloco(pagina.id, 9, "VISIT OUR WEBSITE: EZMANGA.ORG"))
        outra = db.get(Bloco, capitulo["blocos"][2]).pagina  # sem marca d'água
        outra.limpeza_feita_em = datetime.now()
        outra.regra_limpeza = 1
        db.commit()
        pagina_id, outra_id = pagina.id, outra.id

    assert rever_paginas_limpas_com_regra_antiga() == 1
    assert rever_paginas_limpas_com_regra_antiga() == 0  # só uma vez
    with SessionLocal() as db:
        assert db.get(Pagina, pagina_id).limpeza_desatualizada
        assert not db.get(Pagina, outra_id).limpeza_desatualizada
        assert db.get(Pagina, outra_id).regra_limpeza == REGRA_LIMPEZA


def test_tira_que_ja_perdeu_a_marca_dagua_nao_e_limpa_de_novo(capitulo):
    """Quase toda tira tem a marca d'água do site. Limpar todas de novo a cada regra nova levava mais de uma hora."""
    from datetime import datetime

    from app.models.tabelas import Pagina
    from app.pipeline.limpeza import REGRA_LIMPEZA
    from app.services.manutencao import rever_paginas_limpas_com_regra_antiga

    with SessionLocal() as db:
        tira = db.get(Bloco, capitulo["blocos"][0]).pagina
        manga = db.get(Bloco, capitulo["blocos"][2]).pagina
        for pagina, altura in ((tira, 9000), (manga, 1000)):
            pagina.largura, pagina.altura = 700, altura
            pagina.limpeza_feita_em, pagina.arquivo_limpo = datetime.now(), "limpa.png"
            pagina.limpeza_desatualizada, pagina.regra_limpeza = False, 3
            db.add(_bloco(pagina.id, 9, "VISIT OUR WEBSITE: EZMANGA.ORG"))
        db.commit()
        tira_id, manga_id = tira.id, manga.id

    assert rever_paginas_limpas_com_regra_antiga() == 1
    with SessionLocal() as db:
        assert not db.get(Pagina, tira_id).limpeza_desatualizada
        assert db.get(Pagina, tira_id).regra_limpeza == REGRA_LIMPEZA
        assert db.get(Pagina, manga_id).limpeza_desatualizada  # os balões pequenos saem inteiros agora

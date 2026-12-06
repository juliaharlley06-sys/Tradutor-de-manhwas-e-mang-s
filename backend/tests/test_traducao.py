"""Testes da tradução com IA. O Claude é sempre simulado: nenhum teste usa a internet nem gasta créditos."""

import io
import json
import re
import time
from types import SimpleNamespace

import anthropic
import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Bloco
from app.pipeline import traducao as motor
from app.pipeline.importacao import ErroImportacao
from app.services import configuracoes

CHAVE_FALSA = "sk-ant-teste-0000000000000000abcd"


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
def sem_credencial_no_computador(monkeypatch):
    monkeypatch.setattr(configuracoes, "credencial_do_computador", lambda: False)
    configuracoes._gravar({})
    yield
    configuracoes._gravar({})


@pytest.fixture
def capitulo(sem_credencial_no_computador):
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


class ClaudeFalso:
    """Responde traduzindo cada texto com o prefixo 'PT:' e sugere o termo 'Mina'."""

    def __init__(self):
        self.pedidos = []

    def __call__(self, contexto_da_obra, pedido):
        self.pedidos.append((contexto_da_obra, pedido))
        itens = re.findall(r"^\[(\d+)\] (.*)$", pedido, flags=re.M)
        dados = {
            "traducoes": [{"id": int(i), "traducao": f"PT: {t}"} for i, t in itens],
            "novos_termos": [{"original": "Mina", "traducao": "Mina", "observacao": "protagonista"}],
        }
        return dados, motor.Uso(entrada=1000, saida=500)


@pytest.fixture
def claude_falso(monkeypatch):
    falso = ClaudeFalso()
    monkeypatch.setattr(motor, "chamar_modelo", falso)
    return falso


# ---------- Configuração da chave ----------

def test_salvar_testar_e_remover_chave(sem_credencial_no_computador, monkeypatch):
    with TestClient(app) as client:
        inicial = client.get("/api/configuracoes/ia").json()
        assert inicial["configurada"] is False
        assert inicial["motor"] == "local"  # sem chave, o padrão é o tradutor gratuito
        assert inicial["tamanho_local"] == "1,4 GB"
        resultado = client.post("/api/configuracoes/ia/testar").json()
        assert resultado["ok"] is False and "Configurações" in resultado["mensagem"]

        resposta = client.put("/api/configuracoes/ia", json={"chave": "isso-nao-e-uma-chave-valida"})
        assert resposta.status_code == 422
        assert "sk-ant-" in resposta.json()["detail"]

        config = client.put("/api/configuracoes/ia", json={"chave": f"  {CHAVE_FALSA}  "}).json()
        assert {k: config[k] for k in ("configurada", "origem", "final_da_chave", "modelo", "motor")} == {
            "configurada": True, "origem": "app", "final_da_chave": "abcd", "modelo": "claude-opus-5-5", "motor": "claude"
        }
        # A chave inteira nunca sai do backend.
        assert CHAVE_FALSA not in client.get("/api/configuracoes/ia").text
        assert configuracoes.chave_salva() == CHAVE_FALSA

        monkeypatch.setattr(motor, "testar_conexao", lambda: "Conexão com o Claude funcionando!")
        assert client.post("/api/configuracoes/ia/testar").json()["ok"] is True

        def recusar():
            raise ErroImportacao("A chave de acesso do Claude não foi aceita.")

        monkeypatch.setattr(motor, "testar_conexao", recusar)
        assert client.post("/api/configuracoes/ia/testar").json() == {
            "ok": False, "mensagem": "A chave de acesso do Claude não foi aceita."
        }

        assert client.delete("/api/configuracoes/ia").json()["configurada"] is False
        assert configuracoes.chave_salva() is None


def test_credencial_do_computador_conta_como_configurada(sem_credencial_no_computador, monkeypatch):
    monkeypatch.setattr(configuracoes, "credencial_do_computador", lambda: True)
    with TestClient(app) as client:
        config = client.get("/api/configuracoes/ia").json()
    assert (config["configurada"], config["origem"], config["final_da_chave"]) == (True, "computador", None)


# ---------- Tradução do capítulo ----------

def test_traduzir_sem_chave_pede_a_chave(capitulo, claude_falso):
    with TestClient(app) as client:
        resposta = client.post(f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={"motor": "claude"})
    assert resposta.status_code == 422
    assert "chave" in resposta.json()["detail"]
    assert claude_falso.pedidos == []


def test_traduzir_capitulo_salva_traducoes_e_glossario(capitulo, claude_falso):
    ola, vazio, fome, tchau = capitulo["blocos"]
    configuracoes.salvar_chave(CHAVE_FALSA)
    with TestClient(app) as client:
        client.post(f"/api/obras/{capitulo['obra_id']}/glossario",
                    json={"original": "Seoul", "traducao": "Seul"})

        tarefa_id = client.post(f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={}).json()["tarefa_id"]
        tarefa = _esperar(client, tarefa_id)
        assert tarefa["estado"] == "concluida", tarefa
        assert "Traduzi 2 textos" in tarefa["etapa"]
        assert "1 termo ao glossário" in tarefa["etapa"]
        assert "US$ 0.01" in tarefa["etapa"]  # 1000 × $4 + 500 × $20 por milhão = US$ 0,014

        # Um só pedido, com o glossário no contexto e só os textos que precisavam de tradução.
        [(contexto, pedido)] = claude_falso.pedidos
        assert "Seoul → Seul" in contexto and "inglês" in contexto
        assert f"[{ola}] HELLO, MINA!" in pedido and f"[{fome}] I'M HUNGRY." in pedido
        assert f"[{vazio}]" not in pedido and f"[{tchau}]" not in pedido
        assert "Página 1" in pedido and "Página 2" in pedido

        paginas = client.get(f"/api/capitulos/{capitulo['capitulo_id']}").json()["paginas"]
        blocos = {b["id"]: b for p in paginas for b in p["blocos"]}
        assert blocos[ola]["traducao"] == "PT: HELLO, MINA!"
        assert blocos[ola]["traducao_editada"] is False
        assert blocos[vazio]["traducao"] is None
        assert blocos[tchau]["traducao"] == "TCHAUZINHO"  # a correção à mão foi mantida

        glossario = client.get(f"/api/obras/{capitulo['obra_id']}/glossario").json()
        assert [(t["original"], t["origem"]) for t in glossario] == [("Mina", "ia"), ("Seoul", "usuaria")]

        resumo = client.get(f"/api/obras/{capitulo['obra_id']}").json()["capitulos"][0]
        assert resumo["blocos_traduzidos"] == 3

        # Sem refazer, não pede nada de novo.
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={}).json()["tarefa_id"])
        assert "já estão traduzidos" in tarefa["etapa"]
        assert len(claude_falso.pedidos) == 1

        # Corrigir uma tradução à mão protege o texto quando a usuária pede para refazer.
        corrigido = client.patch(f"/api/blocos/{ola}", json={"traducao": "  OI, MINA!  "}).json()
        assert (corrigido["traducao"], corrigido["traducao_editada"], corrigido["editado"]) == ("OI, MINA!", True, False)
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={"refazer": True}).json()["tarefa_id"])
        assert "Traduzi 1 texto" in tarefa["etapa"]
        assert "glossário" not in tarefa["etapa"]  # "Mina" já estava lá
        assert f"[{ola}]" not in claude_falso.pedidos[-1][1]


def test_capitulo_grande_vai_em_partes_com_contexto(capitulo, claude_falso, monkeypatch):
    monkeypatch.setattr(motor, "TAMANHO_PARTE", 1)
    configuracoes.salvar_chave(CHAVE_FALSA)
    with TestClient(app) as client:
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={}).json()["tarefa_id"])
    assert tarefa["estado"] == "concluida"
    assert len(claude_falso.pedidos) == 2
    contexto2, pedido2 = claude_falso.pedidos[1]
    # A segunda parte recebe o termo sugerido na primeira e o trecho anterior já traduzido.
    assert "Mina → Mina (protagonista)" in contexto2
    assert "HELLO, MINA! → PT: HELLO, MINA!" in pedido2


def test_instrucoes_do_claude_explicam_o_portugues_do_brasil():
    instrucoes = motor.INSTRUCOES
    assert "Português do Brasil, não de Portugal" in instrucoes
    assert "O público é brasileiro" in instrucoes
    for armadilha in ["tu és", "estou a comer", "amo-te", "casa de banho", "ecrã", "rapariga", "miúdo", "giro",
                      "demasiado", "à sua espera", "porquê", "consigo", "é suposto", "até ao", "acabámos"]:
        assert armadilha in instrucoes, armadilha
    # casos que dependem do contexto ficam para o Claude decidir
    for ambiguo in ["aborrecido", "secretária", "adorava", "magoar"]:
        assert ambiguo in instrucoes, ambiguo


class ClaudeComPortugal(ClaudeFalso):
    """Primeiro pedido: devolve traduções com formas de Portugal. Pedido de revisão: devolve a
    versão do Brasil para uns textos e, para outros, ainda com cara de Portugal."""

    def __init__(self, primeira, revisao):
        super().__init__()
        self.primeira, self.revisao = primeira, revisao

    def __call__(self, contexto_da_obra, pedido):
        self.pedidos.append((contexto_da_obra, pedido))
        ids = [int(i) for i in re.findall(r"^\[(\d+)\]", pedido, flags=re.M)]
        tabela = self.revisao if "soaram como português de Portugal" in pedido else self.primeira
        dados = {"traducoes": [{"id": i, "traducao": tabela[i]} for i in ids if i in tabela], "novos_termos": []}
        return dados, motor.Uso(entrada=1000, saida=500)


def _mais_blocos(capitulo, *textos):
    with SessionLocal() as db:
        pagina_id = db.get(Bloco, capitulo["blocos"][0]).pagina_id
        novos = [_bloco(pagina_id, 10 + k, t) for k, t in enumerate(textos)]
        db.add_all(novos)
        db.commit()
        return [b.id for b in novos]


def _traducoes(capitulo):
    with SessionLocal() as db:
        return {b.id: (b.traducao, b.traducao_editada) for b in db.query(Bloco).all()}


def test_traducao_do_claude_passa_pelas_regras_do_brasil(capitulo, monkeypatch):
    ola, _vazio, fome, tchau = capitulo["blocos"]
    cansado, ajuda = _mais_blocos(capitulo, "I'M TIRED, BUT...", "PLEASE, HELP HER!")
    falso = ClaudeComPortugal(
        primeira={
            ola: "OLÁ, MINA! ESTÁS BEM?",  # as regras resolvem: não volta ao Claude
            fome: "ESTOU COM FOME, A DESMAIAR.",  # o detector ainda marca: volta ao Claude
            cansado: "OS MEUS SENTIMENTOS A DESAPARECER.",  # volta, e a resposta ainda é de Portugal
            ajuda: "POR FAVOR, AJUDE-A!",  # do Brasil: fica igual
        },
        revisao={fome: "ESTOU MORRENDO DE FOME.", cansado: "TODOS OS SENTIMENTOS A DESAPARECER."},
    )
    monkeypatch.setattr(motor, "chamar_modelo", falso)
    configuracoes.salvar_chave(CHAVE_FALSA)
    with TestClient(app) as client:
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={}).json()["tarefa_id"])
    assert tarefa["estado"] == "concluida", tarefa
    assert "Traduzi 4 textos" in tarefa["etapa"]
    assert "US$ 0.03" in tarefa["etapa"]  # os dois pedidos: 2 × (1000 × $4 + 500 × $20) por milhão

    # Um pedido normal e um pedido de revisão só com as duas que o detector ainda marcou.
    assert len(falso.pedidos) == 2
    (contexto1, _), (contexto2, revisao) = falso.pedidos
    assert contexto1 == contexto2  # mesmo "system": o cache continua valendo
    assert set(map(int, re.findall(r"^\[(\d+)\]", revisao, flags=re.M))) == {fome, cansado}
    assert "O que soou de Portugal" in revisao and "ESTOU COM FOME, A DESMAIAR." in revisao
    assert all(f"[{tchau}]" not in pedido for _, pedido in falso.pedidos)

    salvas = _traducoes(capitulo)
    assert salvas[ola] == ("OLÁ, MINA! ESTÁ BEM?", False)
    assert salvas[fome] == ("ESTOU MORRENDO DE FOME.", False)
    assert salvas[cansado] == ("MEUS SENTIMENTOS A DESAPARECER.", False)  # fica a versão das regras
    assert salvas[ajuda] == ("POR FAVOR, AJUDE-A!", False)
    assert salvas[tchau] == ("TCHAUZINHO", True)  # corrigida à mão: nunca muda


def test_sem_nada_de_portugal_nao_ha_pedido_extra(capitulo, claude_falso):
    configuracoes.salvar_chave(CHAVE_FALSA)
    with TestClient(app) as client:
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={}).json()["tarefa_id"])
    assert tarefa["estado"] == "concluida"
    assert len(claude_falso.pedidos) == 1
    assert "US$ 0.01" in tarefa["etapa"]


def test_falha_no_pedido_de_revisao_mantem_a_traducao(capitulo, monkeypatch):
    _ola, _vazio, fome, _tchau = capitulo["blocos"]
    primeira = ClaudeComPortugal(primeira={fome: "ESTOU A MORRER DE FOME, A DESMAIAR."}, revisao={})

    def falha_na_revisao(contexto, pedido):
        if "soaram como português de Portugal" in pedido:
            raise ErroImportacao("O serviço do Claude está com instabilidade.")
        return primeira(contexto, pedido)

    monkeypatch.setattr(motor, "chamar_modelo", falha_na_revisao)
    configuracoes.salvar_chave(CHAVE_FALSA)
    with TestClient(app) as client:
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={}).json()["tarefa_id"])
    assert tarefa["estado"] == "concluida", tarefa
    assert _traducoes(capitulo)[fome] == ("ESTOU MORRENDO DE FOME, A DESMAIAR.", False)


def test_regras_do_brasil_nao_mexem_no_glossario():
    from app.services.traducao import _abrasileirar_do_claude

    assert _abrasileirar_do_claude("Tu Ming chegou.", ["Tu Ming"]) == "Tu Ming chegou."
    assert _abrasileirar_do_claude("Tu és o Ming?", ["Ming"]) == "Você é o Ming?"


def test_pedido_de_revisao_explica_o_que_soou_de_portugal():
    pedido = motor.montar_pedido_de_revisao(
        [motor.TextoParaRevisar(7, "I'M EATING.", "ESTOU A COMER.", ["estar a + infinitivo"])]
    )
    assert "[7] Original: I'M EATING." in pedido
    assert "Tradução: ESTOU A COMER." in pedido
    assert "gerúndio" in pedido
    assert "lista vazia" in pedido


def test_erro_do_claude_aparece_na_tarefa(capitulo, monkeypatch):
    def sem_creditos(_contexto, _pedido):
        raise ErroImportacao("A conta da Anthropic está sem créditos.")

    monkeypatch.setattr(motor, "chamar_modelo", sem_creditos)
    configuracoes.salvar_chave(CHAVE_FALSA)
    with TestClient(app) as client:
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={}).json()["tarefa_id"])
        assert (tarefa["estado"], tarefa["erro"]) == ("erro", "A conta da Anthropic está sem créditos.")
        # Depois do erro, dá para tentar de novo (o capítulo não fica "preso").
        monkeypatch.setattr(motor, "chamar_modelo", ClaudeFalso())
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={}).json()["tarefa_id"])
        assert tarefa["estado"] == "concluida"


def test_capitulo_sem_texto_lido_pede_leitura(sem_credencial_no_computador, claude_falso):
    configuracoes.salvar_chave(CHAVE_FALSA)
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

        with SessionLocal() as db:  # simula um termo sugerido pela IA
            from app.models.tabelas import Termo
            db.add(Termo(obra_id=obra_id, original="Gate", traducao="Portal", origem="ia"))
            db.commit()
        gate = next(t for t in client.get(f"/api/obras/{obra_id}/glossario").json() if t["original"] == "Gate")
        editado = client.patch(f"/api/termos/{gate['id']}", json={"traducao": "Fenda"}).json()
        assert (editado["traducao"], editado["origem"]) == ("Fenda", "usuaria")
        assert client.patch(f"/api/termos/{gate['id']}", json={"original": "HUNTER"}).status_code == 409

        assert client.delete(f"/api/termos/{termo['id']}").status_code == 204
        assert [t["original"] for t in client.get(f"/api/obras/{obra_id}/glossario").json()] == ["Gate"]
        assert client.get("/api/obras/99999/glossario").status_code == 404


# ---------- Montagem do pedido e chamada ao SDK (sem rede) ----------

def test_interpretar_resposta_ignora_ids_estranhos_e_termos_repetidos():
    glossario = [motor.TermoGlossario("Mina", "Mina")]
    resultado = motor.interpretar_resposta(
        {
            "traducoes": [{"id": 1, "traducao": " Oi "}, {"id": 99, "traducao": "intruso"}, {"id": 2, "traducao": " "}],
            "novos_termos": [
                {"original": "mina", "traducao": "Mina", "observacao": ""},
                {"original": "Jun", "traducao": "Jun", "observacao": "irmão"},
                {"original": "jun", "traducao": "Jun", "observacao": ""},
            ],
        },
        {1, 2},
        glossario,
    )
    assert resultado.traducoes == {1: "Oi"}
    assert [(t.original, t.observacao) for t in resultado.novos_termos] == [("Jun", "irmão")]


def _resposta(texto, stop_reason="end_turn"):
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text=texto)],
        usage=SimpleNamespace(input_tokens=100, output_tokens=50,
                              cache_read_input_tokens=900, cache_creation_input_tokens=None),
    )


class ClienteFalso:
    def __init__(self, resposta=None, erro=None):
        self.argumentos = None
        self.resposta, self.erro = resposta, erro
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **argumentos):
        self.argumentos = argumentos
        if self.erro:
            raise self.erro
        resposta = self.resposta

        class Fluxo:
            def __enter__(self):
                return SimpleNamespace(get_final_message=lambda: resposta)

            def __exit__(self, *_):
                return False

        return Fluxo()


def test_chamar_modelo_usa_opus_com_fallback_cache_e_esquema(monkeypatch):
    cliente = ClienteFalso(_resposta(json.dumps({"traducoes": [{"id": 1, "traducao": "Oi"}], "novos_termos": []})))
    monkeypatch.setattr(motor, "criar_cliente", lambda: cliente)
    dados, uso = motor.chamar_modelo("Obra: X", "[1] Hi")
    assert dados["traducoes"] == [{"id": 1, "traducao": "Oi"}]
    assert (uso.entrada, uso.saida, uso.cache_leitura, uso.cache_escrita) == (100, 50, 900, 0)

    a = cliente.argumentos
    assert a["model"] == "claude-opus-5-5"
    assert a["fallbacks"] == "default" and a["betas"] == ["server-side-fallback-2026-07-01"]
    assert a["output_config"]["format"]["type"] == "json_schema"
    assert a["system"][-1]["cache_control"] == {"type": "ephemeral"}
    assert a["system"][0]["text"] == motor.INSTRUCOES  # texto fixo: o cache funciona
    assert "temperature" not in a and "thinking" not in a


def test_chamar_modelo_trata_recusa(monkeypatch):
    monkeypatch.setattr(motor, "criar_cliente", lambda: ClienteFalso(_resposta("", stop_reason="refusal")))
    with pytest.raises(ErroImportacao, match="recusou"):
        motor.chamar_modelo("Obra: X", "[1] Hi")


@pytest.mark.parametrize(
    ("classe", "codigo", "corpo", "trecho"),
    [
        (anthropic.AuthenticationError, 401, "invalid x-api-key", "não foi aceita"),
        (anthropic.BadRequestError, 400, "Your credit balance is too low", "sem créditos"),
        (anthropic.RateLimitError, 429, "rate limited", "Espere um minuto"),
        (anthropic.InternalServerError, 500, "oops", "instabilidade"),
    ],
)
def test_erros_do_claude_viram_mensagens_amigaveis(monkeypatch, classe, codigo, corpo, trecho):
    resposta = httpx.Response(codigo, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    erro = classe(corpo, response=resposta, body=None)
    monkeypatch.setattr(motor, "criar_cliente", lambda: ClienteFalso(erro=erro))
    with pytest.raises(ErroImportacao, match=trecho):
        motor.chamar_modelo("Obra: X", "[1] Hi")


def test_sem_internet_vira_mensagem_amigavel(monkeypatch):
    erro = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    monkeypatch.setattr(motor, "criar_cliente", lambda: ClienteFalso(erro=erro))
    with pytest.raises(ErroImportacao, match="internet"):
        motor.chamar_modelo("Obra: X", "[1] Hi")


# ---------- Tradutor gratuito do computador ----------

from app.pipeline import traducao_local as local  # noqa: E402


class TradutorLocalFalso:
    def __init__(self):
        import threading

        self.trava = threading.Lock()
        self.recebidos = []
        self.carregado = False
        self.dicionario = {}  # termos que o "tradutor" sabe traduzir sozinho
        self.termos_pedidos = []

    def baixar(self, ao_avisar):
        ao_avisar("Baixando o tradutor gratuito…")

    def carregar(self):
        self.carregado = True

    def descarregar(self):
        self.carregado = False

    def traduzir_e_conferir(self, textos, idioma):
        self.recebidos.append((list(textos), idioma))
        return [(f"pt {t.lower()}", t) for t in textos]  # (tradução, tradução de volta)

    def traduzir_termos(self, termos, idioma):
        self.termos_pedidos = list(termos)
        return {t: self.dicionario[t] for t in termos if t in self.dicionario}


def test_escolher_tradutor_padrao(sem_credencial_no_computador):
    with TestClient(app) as client:
        assert client.put("/api/configuracoes/ia/motor", json={"motor": "claude"}).json()["motor"] == "claude"
        assert client.get("/api/configuracoes/ia").json()["motor"] == "claude"
        assert client.put("/api/configuracoes/ia/motor", json={"motor": "outro"}).status_code == 422
        # Claude escolhido, mas sem chave: pede a chave.
        assert client.put("/api/configuracoes/ia/motor", json={"motor": "local"}).json()["motor"] == "local"


def test_traduzir_com_tradutor_gratuito(capitulo, claude_falso, monkeypatch):
    falso = TradutorLocalFalso()
    monkeypatch.setattr(local, "tradutor_local", falso)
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
        # Sem chave do Claude, o padrão é o gratuito.
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={}).json()["tarefa_id"])
        assert tarefa["estado"] == "concluida", tarefa
        assert "Traduzi 2 textos com o tradutor gratuito" in tarefa["etapa"]
        assert "grátis" in tarefa["etapa"]
        assert claude_falso.pedidos == []
        assert falso.carregado is False  # liberou a memória no fim

        [(textos, idioma)] = falso.recebidos[:1]
        assert idioma == "en"
        # Caixa alta vira frase normal (e o nome do glossário fica igual).
        assert textos == ["Hello, Mina!", "I'm hungry."]

        paginas = client.get(f"/api/capitulos/{capitulo['capitulo_id']}").json()["paginas"]
        blocos = {b["id"]: b for p in paginas for b in p["blocos"]}
        assert blocos[ola]["traducao"] == "PT HELLO, MINA!"  # voltou para caixa alta
        assert blocos[marca_id]["traducao"] is None
        assert blocos[marca_id]["marca_dagua"] and blocos[marca_id]["sera_apagado"]
        # Não conta como texto a traduzir.
        resumo = client.get(f"/api/capitulos/{capitulo['capitulo_id']}").json()
        assert (resumo["total_blocos"], resumo["blocos_traduzidos"]) == (3, 3)
        assert blocos[tchau]["traducao"] == "TCHAUZINHO"
        assert blocos[vazio]["traducao"] is None

        # "HUNGRY" ficou em inglês na tradução: vira alerta "Conferir".
        assert [a["tipo"] for a in blocos[fome]["alertas"]] == ["ingles"]
        assert "HUNGRY" in blocos[fome]["alertas"][0]["mensagem"]
        assert blocos[fome]["alertas"][0]["palavras"] == ["HUNGRY"]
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
        assert falso.recebidos[-1][0] == ["I'm faminto."]
        bloco = next(b for p in client.get(capitulo_api).json()["paginas"] for b in p["blocos"] if b["id"] == fome)
        assert bloco["traducao"] == "PT I'M FAMINTO." and bloco["conferido"] is False and bloco["alertas"] == []


def test_preparar_texto_para_o_tradutor_gratuito():
    glossario = [local.TermoTroca("Shadow Monarch", "Monarca das Sombras"), local.TermoTroca("미나", "Mina")]
    assert local.preparar_texto("I AM THE\nSHADOW MONARCH. I KNOW.", glossario) == (
        "I am the Monarca das Sombras. I know.", True
    )
    assert local.preparar_texto("미나야, 어디 가?", glossario) == ("Mina야, 어디 가?", False)
    assert local.preparar_texto("Hello there", glossario) == ("Hello there", False)
    assert local.deve_manter("www.site.com") and local.deve_manter("...!?") and local.deve_manter("READ AT XYZ.ORG")
    assert not local.deve_manter("ドキドキ") and not local.deve_manter("Oi!")


def test_abrasileirar_troca_formas_de_portugal():
    casos = {
        "Se não queres morrer, afasta-te.": "Se não quer morrer, te afasta.",
        "Não te metas comigo, miúdo.": "Não se meta comigo, garoto.",
        "O que é que estás a fazer aqui?": "O que está fazendo aqui?",
        "QUEM PENSAS QUE ÉS?!": "QUEM PENSA QUE É?!",
        "Diz-me a verdade .": "Me diz a verdade.",
        "Mas porquê...!?": "Mas por quê...!?",
        "E desafia-o a um duelo!": "E o desafia a um duelo!",
        "Estas são as nossas metas e falas.": "Estas são as nossas metas e falas.",  # substantivos ficam
    }
    for portugal, brasil in casos.items():
        assert local.abrasileirar(portugal) == brasil


def test_honorificos_e_creditos():
    assert local.preparar_texto("先輩、おはよう！", [], "ja")[0] == "Senpai、おはよう！"
    assert local.preparar_texto("형, 배고파!", [], "ko")[0] == "Hyung, 배고파!"
    assert local.preparar_texto("이 인형 예쁘다.", [], "ko")[0] == "이 인형 예쁘다."  # 형 dentro de "boneca"
    assert local.deve_manter("Visit our website:") and local.deve_manter("Translated by Moon Scans")


def test_glossario_aprende_sozinho_com_o_tradutor_gratuito(capitulo, monkeypatch):
    """Nomes repetidos entram como "fica igual"; palavra que ficou em inglês vira termo traduzido,
    e os textos com ela são traduzidos de novo, sem a usuária fazer nada."""
    falso = TradutorLocalFalso()
    falso.dicionario = {"Grim Reaper": "Ceifador"}
    monkeypatch.setattr(local, "tradutor_local", falso)
    ola, _vazio, fome, _tchau = capitulo["blocos"]
    with SessionLocal() as db:
        pagina_id = db.get(Bloco, ola).pagina_id
        extras = [
            _bloco(pagina_id, 5, "THE GRIM REAPER MARQUIS IS HERE."),
            _bloco(pagina_id, 6, "LUCE, THE GRIM REAPER MARQUIS CAME."),
            _bloco(pagina_id, 7, "I MISS LUCE."),
        ]
        db.add_all(extras)
        db.commit()
        marques = extras[0].id
    with TestClient(app) as client:
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={"motor": "local"}).json()["tarefa_id"])
        assert tarefa["estado"] == "concluida", tarefa
        assert "Aprendi 2 termos novos" in tarefa["etapa"] and "Grim Reaper → Ceifador" in tarefa["etapa"]
        # Tentou a expressão inteira antes das menores.
        assert falso.termos_pedidos[0] == "Grim Reaper Marquis"

        termos = {t["original"]: t for t in client.get(f"/api/obras/{capitulo['obra_id']}/glossario").json()}
        assert termos["Grim Reaper"]["traducao"] == "Ceifador" and termos["Grim Reaper"]["origem"] == "auto"
        assert termos["Luce"]["traducao"] == "Luce" and termos["Luce"]["origem"] == "auto"

        # O texto foi traduzido de novo já com o termo, e o alerta de inglês sumiu.
        assert falso.recebidos[-1][0][0] == "The Ceifador marquis is here."
        bloco = next(b for p in client.get(f"/api/capitulos/{capitulo['capitulo_id']}").json()["paginas"]
                     for b in p["blocos"] if b["id"] == marques)
        assert bloco["traducao"] == "PT THE CEIFADOR MARQUIS IS HERE."
        assert [a for a in bloco["alertas"] if "Grim" in a["mensagem"] or "GRIM" in a["mensagem"]] == []


def test_fala_com_pedaco_pulado_e_traduzida_por_partes(capitulo, monkeypatch):
    class Pulador(TradutorLocalFalso):
        def traduzir_e_conferir(self, textos, idioma):
            self.recebidos.append((list(textos), idioma))
            # Pula o "Hey" quando recebe a fala inteira.
            return [("Ouviu?" if t.startswith("Hey") else f"pt {t.lower()}", t) for t in textos]

    falso = Pulador()
    monkeypatch.setattr(local, "tradutor_local", falso)
    ola = capitulo["blocos"][0]
    with SessionLocal() as db:
        pagina_id = db.get(Bloco, ola).pagina_id
        bloco = _bloco(pagina_id, 5, "HEY, DID YOU HEAR ABOUT THE DUEL TODAY?!")
        db.add(bloco)
        db.commit()
        bloco_id = bloco.id
    with TestClient(app) as client:
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={"motor": "local"}).json()["tarefa_id"])
        assert tarefa["estado"] == "concluida", tarefa
        bloco = next(b for p in client.get(f"/api/capitulos/{capitulo['capitulo_id']}").json()["paginas"]
                     for b in p["blocos"] if b["id"] == bloco_id)
        # "HEY," veio da lista pronta e o resto foi traduzido sozinho.
        assert bloco["traducao"] == "EI, PT DID YOU HEAR ABOUT THE DUEL TODAY?!"


def test_lista_de_glossarios_de_todas_as_obras(sem_credencial_no_computador):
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

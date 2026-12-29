"""I.A. de tradução do computador (llama.cpp), sempre simulada: nenhum teste baixa ou liga o modelo."""

import hashlib

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Bloco, Termo
from app.pipeline import conferencia, ia_local
from app.pipeline import traducao as motor
from app.pipeline import traducao_local as local
from app.pipeline.correcao_ocr import corrigir_texto_lido
from app.pipeline.importacao import ErroImportacao
from app.services import configuracoes, manutencao, tempo
from app.services.traducao import _GlossarioDaIA
from tests.test_traducao import (  # noqa: F401 — fixtures
    TradutorLocalFalso, _bloco, _esperar, capitulo, sem_credencial_no_computador,
)


class IAFalsa:
    """Responde com `respostas[texto]` (uma lista: a resposta de cada tentativa) ou "pt <texto>"."""

    def __init__(self, respostas=None, falha_em=None, nao_liga=False):
        self.respostas, self.falha_em, self.nao_liga = respostas or {}, falha_em, nao_liga
        self.pedidos = []
        self.ligada = False

    def baixar(self, ao_avisar):
        ao_avisar("Baixando o tradutor gratuito…")

    def carregar(self):
        if self.nao_liga:
            raise ErroImportacao("Não consegui ligar o tradutor gratuito neste computador.")
        self.ligada = True

    def descarregar(self):
        self.ligada = False

    def traduzir(self, texto, antes=(), tentativa=0):
        assert self.ligada
        if texto == self.falha_em:
            raise ErroImportacao("O tradutor gratuito parou de responder.")
        self.pedidos.append((texto, list(antes), tentativa))
        opcoes = self.respostas.get(texto, [f"Fala número {len(self.pedidos)}."])
        return opcoes[min(tentativa, len(opcoes) - 1)]


@pytest.fixture
def usar(monkeypatch, capitulo):  # noqa: F811
    with SessionLocal() as db:
        db.add(Termo(obra_id=capitulo["obra_id"], original="Mina", traducao="Mina", origem="usuaria"))
        db.commit()

    def _usar(ia):
        antigo = TradutorLocalFalso()
        monkeypatch.setattr(ia_local, "ligada", lambda: True)
        monkeypatch.setattr(ia_local, "tradutor_ia", ia)
        monkeypatch.setattr(local, "tradutor_local", antigo)
        return antigo

    return _usar


def _traduzir(cap):
    with TestClient(app) as client:
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{cap['capitulo_id']}/traduzir", json={"motor": "local"}).json()["tarefa_id"])
    assert tarefa["estado"] == "concluida", tarefa
    with SessionLocal() as db:
        return tarefa, {b: (db.get(Bloco, b).traducao, db.get(Bloco, b).motor_traducao) for b in cap["blocos"]}


def _mais_textos(cap, *textos):
    with SessionLocal() as db:
        pagina_id = db.get(Bloco, cap["blocos"][0]).pagina_id
        novos = [_bloco(pagina_id, 5 + n, t) for n, t in enumerate(textos)]
        db.add_all(novos)
        db.commit()
        ids = [b.id for b in novos]
    cap["blocos"] = [*cap["blocos"], *ids]
    return ids


def test_traduz_com_as_falas_anteriores_como_contexto(capitulo, usar):
    ia = IAFalsa({"Hello, Mina!": ["Olá, Mina!"], "I'm hungry.": ["Estou com fome."],
                  "The neighborhood is quiet today.": ["O bairro está quieto hoje."]})
    antigo = usar(ia)
    [bairro, som] = _mais_textos(capitulo, "THE NEIGHBOR- HOOD IS QUIET TODAY.", "CLICK")
    ola, _vazio, fome, tchau = capitulo["blocos"][:4]
    tarefa, blocos = _traduzir(capitulo)
    assert "Traduzi 4 textos com o tradutor gratuito" in tarefa["etapa"]
    assert blocos[ola] == ("OLÁ, MINA!", "ia")  # voltou para caixa alta
    assert blocos[fome][0].upper() == "ESTOU COM FOME."
    assert blocos[bairro] == ("O BAIRRO ESTÁ QUIETO HOJE.", "ia")  # a palavra cortada foi juntada
    assert blocos[som] == ("CLIC", "ia")  # som: lista pronta, sem ir para o modelo
    assert blocos[tchau][0] == "TCHAUZINHO"  # corrigida à mão: não muda

    assert antigo.recebidos == [] and not ia.ligada  # o tradutor antigo não foi usado; a I.A. desligou
    contextos = {texto: antes for texto, antes, _ in ia.pedidos}
    assert contextos["Hello, Mina!"] == []
    assert ("Hello, Mina!", "Olá, Mina!") in contextos["I'm hungry."]


def test_tenta_de_novo_quando_a_traducao_sai_com_problema(capitulo, usar):
    pulou = "Hug you while you were so confused, how insensitive of me!"
    ia = IAFalsa({
        "Hello, Mina!": ["Agarrer Mina!", "Olá, Mina!"],  # palavra que não existe
        "I'm hungry.": ["Os sentimentos a desaparecer.", "Estou com fome."],  # Portugal
        pulou: ["Que?", "Que?", "Te abraçar enquanto você estava tão confusa, que falta de sensibilidade!"],
    })
    usar(ia)
    [abraco] = _mais_textos(capitulo, pulou.upper())
    ola, _vazio, fome = capitulo["blocos"][:3]
    _tarefa, blocos = _traduzir(capitulo)
    assert blocos[ola][0] == "OLÁ, MINA!" and blocos[fome][0].upper() == "ESTOU COM FOME."
    assert blocos[abraco][0].startswith("TE ABRAÇAR ENQUANTO")
    ultima = [(antes, n) for texto, antes, n in ia.pedidos if texto == pulou][-1]
    assert ultima == ([], 2)  # a última tentativa vai sem contexto


@pytest.mark.parametrize("problema", [{"nao_liga": True}, {"falha_em": "I'm hungry."}])
def test_se_a_ia_nao_rodar_o_tradutor_antigo_termina(capitulo, usar, problema):
    ia = IAFalsa({"Hello, Mina!": ["Olá, Mina!"]}, **problema)
    antigo = usar(ia)
    ola, _vazio, fome, _tchau = capitulo["blocos"]
    tarefa, blocos = _traduzir(capitulo)
    assert "Traduzi 2 textos" in tarefa["etapa"] and not tarefa.get("aviso")
    assert blocos[fome][1] == "local" and "I'm hungry." in antigo.recebidos[0][0]
    assert blocos[ola] == (("OLÁ, MINA!", "ia") if "falha_em" in problema else ("PT HELLO, MINA!", "local"))
    assert not ia.ligada and not antigo.carregado and not antigo.trava.locked()


def test_avisa_quando_o_tradutor_de_reserva_foi_usado(capitulo, usar):
    usar(IAFalsa(nao_liga=True))
    assert "usei o de reserva" in _traduzir(capitulo)[0]["etapa"]


def test_fala_que_a_ia_nao_consegue_vai_para_o_reserva(capitulo, usar):
    antigo = usar(IAFalsa({"I'm hungry.": [""], "Hello, Mina!": ["Olá, Mina!"]}))
    ola, _vazio, fome, _tchau = capitulo["blocos"]
    tarefa, blocos = _traduzir(capitulo)
    assert antigo.recebidos[0][0] == ["I'm hungry."]  # só ela
    assert blocos[ola] == ("OLÁ, MINA!", "ia") and blocos[fome][1] == "local"
    assert "não conseguiu fazer 1 texto," in tarefa["etapa"]


def test_nao_avisa_reserva_quando_a_ia_fez_tudo(capitulo, usar):
    usar(IAFalsa())
    assert "reserva" not in _traduzir(capitulo)[0]["etapa"]


def _termos(cap, *termos):
    with SessionLocal() as db:
        db.add_all(Termo(obra_id=cap["obra_id"], original=o, traducao=t, origem=g) for o, t, g in termos)
        db.commit()


def test_glossario_do_jeito_que_a_ia_obedece(capitulo, usar):
    ia = IAFalsa({
        "You're such a Stalker, Haewon!": ["Você é mesmo um Stalker, Haewon!"],
        "Inhale, my Ceifador.": ["Inspire, meu Ceifador."],
    })
    usar(ia)
    _termos(capitulo, ("Haewon", "Haewon", "auto"), ("Inhale", "inalador", "auto"), ("Reaper", "Ceifador", "usuaria"),
            ("Stalker", "perseguidor", "auto"))
    [stalker, inspire] = _mais_textos(capitulo, "YOU'RE SUCH A STALKER, HAE- WON!", "Inhale, my reaper.")
    _tarefa, blocos = _traduzir(capitulo)
    # O nome cortado foi juntado, "stalker" fica como o Brasil usa, e o "inalador" que o tradutor antigo
    # aprendeu sozinho não entra. O termo dela entra.
    assert blocos[stalker][0] == "VOCÊ É MESMO UM STALKER, HAEWON!"
    assert blocos[inspire][0] == "Inspire, meu Ceifador."


def test_termo_da_usuaria_vale_mais_que_a_lista_pronta(capitulo, usar):
    ia = IAFalsa({"You're my perseguidora.": ["Você é minha perseguidora."]})
    usar(ia)
    _termos(capitulo, ("Stalker", "perseguidora", "usuaria"))
    [bloco] = _mais_textos(capitulo, "You're my stalker.")
    assert _traduzir(capitulo)[1][bloco][0] == "Você é minha perseguidora."


def test_maiuscula_que_so_servia_para_a_ia():
    glossario = _GlossarioDaIA([motor.TermoGlossario("Mina", "Mina", "")], set())
    assert glossario.arrumar("Você virou um Stalker, Mina.") == "Você virou um stalker, Mina."
    assert glossario.arrumar("Agora, Srta. Stalker") == "Agora, Srta. Stalker"  # nome


def test_o_corretor_de_leitura_nao_quebra_nomes_do_glossario(capitulo, usar):
    assert corrigir_texto_lido("HAEWON!", "en") == "HAE WON!"  # sem o glossário, não dá para saber
    assert corrigir_texto_lido("HAEWON, HAE- WON!", "en", {"haewon"}) == "HAEWON, HAEWON!"
    antigo = usar(IAFalsa(nao_liga=True))  # vale também para o tradutor de reserva
    _termos(capitulo, ("Haewon", "Haewon", "auto"))
    _mais_textos(capitulo, "I LIKE HAEWON A LOT.")
    _traduzir(capitulo)
    assert any("I like Haewon a lot." in textos for textos, _ in antigo.recebidos)


def test_tempo_estimado_do_tradutor_novo(monkeypatch):
    configuracoes._gravar({"tempos": {"traducao_local": 9.0}})  # medida do tradutor antigo: não atrapalha
    assert tempo._chave("traducao", "local") == "traducao_local"
    monkeypatch.setattr(ia_local, "ligada", lambda: True)
    assert tempo._chave("traducao", "local") == "traducao_ia"
    assert tempo._chave("traducao", "claude") == "traducao_claude"
    relogio = [0.0]
    monkeypatch.setattr(tempo.time, "monotonic", lambda: relogio[0])

    def traduzir():
        relogio[0] += tempo.INICIO["traducao_ia"] + 50.0

    for baixado, medida in ((False, None), (True, 0.5)):  # a vez em que baixa 2 GB não conta como velocidade
        monkeypatch.setattr(ia_local, "esta_baixado", lambda b=baixado: b)
        tempo.medir("traducao", "local", lambda: {"traducao": 100}, traduzir)
        assert configuracoes.tempos_medidos().get("traducao_ia") == medida
    monkeypatch.undo()
    configuracoes._gravar({})
    tempo._guardado = None


def test_revisao_ao_abrir_nao_estraga_o_portugues_da_ia(capitulo, usar):
    ola, _vazio, fome, _tchau = capitulo["blocos"]
    with SessionLocal() as db:  # "percebeu" é troca do tradutor antigo, mas é português do Brasil
        for i, motor in ((ola, "ia"), (fome, "local")):
            db.get(Bloco, i).traducao, db.get(Bloco, i).motor_traducao = "Ninguém percebeu nada.", motor
        db.commit()
    configuracoes._gravar({})
    manutencao.rever_traducoes_antigas()
    with SessionLocal() as db:
        assert db.get(Bloco, ola).traducao == "Ninguém percebeu nada."
        assert db.get(Bloco, fome).traducao != "Ninguém percebeu nada."


def test_janela_do_contexto():
    tamanhos = [n - ia_local.janela(n) for n in range(100)]
    assert tamanhos[:12] == list(range(12))  # no começo, tudo o que já foi dito
    assert min(tamanhos[12:]) == ia_local.FALAS_ANTES
    assert max(tamanhos) == ia_local.FALAS_ANTES + ia_local.PASSO - 1
    assert len({ia_local.janela(n) for n in range(24, 36)}) == 1  # o começo do pedido não muda a cada fala


def test_arrumar_a_saida_do_modelo():
    casos = [
        ("I'm here.", "“Estou aqui.”", "Estou aqui."),
        ('"I\'m here."', "“Estou aqui.”", '"Estou aqui."'),
        ("Wait...", "**Espera…**", "Espera..."),
        ("Punish me!", "Puna-me!", "Me puna!"),
        ("PLEASE, PUNISH ME!", "POR FAVOR, PUNA-ME!", "POR FAVOR, ME PUNA!"),
        ("Two lines", "Duas\nlinhas", "Duas linhas"),
        ("Miss Stalker gave me tea.", 'A "senhorita" me deu chá.', "A senhorita me deu chá."),  # aspas inventadas
        ("She said 'hi' to me.", 'Ela me disse "oi".', 'Ela me disse "oi".'),
    ]
    for original, saida, certo in casos:
        assert ia_local.arrumar(original, saida) == certo


def test_escolher_a_placa_de_video():
    lista = """Available devices:
  Vulkan0: Intel(R) UHD Graphics (3983 MiB, 3585 MiB free)
  Vulkan1: NVIDIA GeForce GTX 1650 (4149 MiB, {} MiB free)
"""
    assert ia_local.escolher_placa(lista.format(3558)) == "Vulkan1"
    assert ia_local.escolher_placa(lista.format(900)) is None  # ocupada por outro programa: processador
    assert ia_local.escolher_placa("") is None


def test_download_continua_de_onde_parou_e_e_conferido(tmp_path, monkeypatch):
    conteudo = bytes(range(256)) * 50
    pedidos = []

    def site(pedido):
        faixa = pedido.headers.get("range")
        pedidos.append(faixa)
        inicio = int(faixa.removeprefix("bytes=").rstrip("-")) if faixa else 0
        return httpx.Response(206 if faixa else 200, content=conteudo[inicio:])

    cliente = httpx.Client(transport=httpx.MockTransport(site))
    monkeypatch.setattr(httpx, "stream", lambda *a, follow_redirects=True, timeout=0, **k: cliente.stream(*a, **k))
    destino = tmp_path / "modelo.gguf"
    parte = tmp_path / "modelo.gguf.parte"
    parte.write_bytes(conteudo[:1000])
    certo = hashlib.sha256(conteudo).hexdigest()
    ia_local._baixar_arquivo("https://site.falso/m", destino, certo, lambda _m: None)
    assert destino.read_bytes() == conteudo and pedidos == ["bytes=1000-"] and not parte.exists()

    # Arquivo diferente do esperado: não entra no lugar, e a próxima tentativa começa do zero.
    destino.unlink()
    with pytest.raises(ValueError):
        ia_local._baixar_arquivo("https://site.falso/m", destino, "0" * 64, lambda _m: None)
    assert not destino.exists() and not parte.exists()


def test_o_pedido_sempre_cabe_no_que_o_modelo_le():
    curtas = [(f"Line number {n}.", f"Fala número {n}.") for n in range(17)]
    assert ia_local.que_cabem("Hello.", curtas, 66) == curtas  # caso comum: cabem todas
    compridas = [("word " * 100, "palavra " * 100)] * 17
    cabem = ia_local.que_cabem("Hello.", compridas, 66)
    assert 0 < len(cabem) < 17
    recentes = [*compridas, ("The end.", "Fim.")]
    assert ia_local.que_cabem("Hello.", recentes, 66)[-1] == ("The end.", "Fim.")  # ficam as mais recentes
    assert ia_local.que_cabem("word " * 5000, curtas, 1200) == []


def test_fala_recusada_nao_derruba_o_tradutor(monkeypatch):
    ia = ia_local.TradutorIA()
    recusa = httpx.Response(400, text="exceeds the context", request=httpx.Request("POST", "http://falso"))

    def pedir(_pedido):
        raise httpx.HTTPStatusError("400", request=recusa.request, response=recusa)

    monkeypatch.setattr(ia, "_pedir", pedir)
    monkeypatch.setattr(ia, "carregar", lambda: pytest.fail("não precisa ligar de novo"))
    assert ia.traduzir("Good morning.") == ""


def test_religa_uma_vez_se_o_programa_cair(monkeypatch):
    ia = ia_local.TradutorIA()
    chamadas = []

    def pedir(_pedido):
        chamadas.append("pedir")
        if chamadas.count("pedir") == 1:
            raise httpx.ReadError("caiu")
        return "Bom dia."

    monkeypatch.setattr(ia, "_pedir", pedir)
    monkeypatch.setattr(ia, "carregar", lambda: chamadas.append("ligar"))
    assert ia.traduzir("Good morning.") == "Bom dia."
    assert chamadas == ["pedir", "ligar", "pedir"]


def test_palavra_cortada_no_fim_da_linha():
    casos = {
        "THE NEIGHBOR- HOOD": "THE NEIGHBORHOOD",
        "I'M DISAP-\nPOINTED.": "I'M DISAPPOINTED.",
        "MAYUMI- CHAN!": "MAYUMI-CHAN!",
        "TO- TODAY": "TO- TODAY",  # gagueira
        "WAIT- WHAT?": "WAIT- WHAT?",  # fala interrompida
        "BUT- THAT": "BUT- THAT",
        "WELL-TRAINED": "WELL-TRAINED",
    }
    for lido, certo in casos.items():
        assert corrigir_texto_lido(lido, "en") == certo


def test_palavras_inventadas():
    assert conferencia.palavras_inventadas("To be hugging you", "AGARRER VOCÊ") == ["AGARRER"]
    assert conferencia.palavras_inventadas("Mayumi, nooo!", "Mayumi, nãooooo! Desajeitadamente") == []

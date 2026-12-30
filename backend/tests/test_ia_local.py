"""I.A. de tradução do computador (llama.cpp), sempre simulada: nenhum teste baixa ou liga o modelo."""

import hashlib
import math
import re

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Bloco, Termo
from app.pipeline import conferencia, ia_local
from app.pipeline import traducao as motor
from app.pipeline.correcao_ocr import corrigir_texto_lido
from app.pipeline.importacao import ErroImportacao
from app.services import configuracoes, tempo
from app.services.traducao import _GlossarioDaIA
from tests.falsos import IAFalsa
from tests.test_traducao import _bloco, _esperar, capitulo, sem_credencial_no_computador  # noqa: F401 — fixtures


@pytest.fixture
def usar(monkeypatch, capitulo):  # noqa: F811
    with SessionLocal() as db:
        db.add(Termo(obra_id=capitulo["obra_id"], original="Mina", traducao="Mina", origem="usuaria"))
        db.commit()

    return lambda ia: monkeypatch.setattr(ia_local, "tradutor_ia", ia)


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
    usar(ia)
    [bairro, som] = _mais_textos(capitulo, "THE NEIGHBOR- HOOD IS QUIET TODAY.", "CLICK")
    ola, _vazio, fome, tchau = capitulo["blocos"][:4]
    tarefa, blocos = _traduzir(capitulo)
    assert "Traduzi 4 textos com o tradutor gratuito" in tarefa["etapa"]
    assert blocos[ola] == ("OLÁ, MINA!", ia_local.MARCA)  # voltou para caixa alta
    assert blocos[fome][0].upper() == "ESTOU COM FOME."
    assert blocos[bairro] == ("O BAIRRO ESTÁ QUIETO HOJE.", ia_local.MARCA)  # a palavra cortada foi juntada
    assert blocos[som] == ("CLIC", ia_local.MARCA)  # som: lista pronta, sem ir para o modelo
    assert blocos[tchau][0] == "TCHAUZINHO"  # corrigida à mão: não muda

    assert not ia.ligada  # desligou no fim, para liberar a memória
    # O grupo inteiro foi num pedido só; como a resposta não veio com uma linha por fala, cada uma foi
    # sozinha, com as do grupo que já estavam prontas como contexto. A corrigida à mão só ajuda a entender.
    assert [textos for textos, _ in ia.grupos] == [
        ("Hello, Mina!", "The neighborhood is quiet today.", "I'm hungry.", "Bye")
    ]
    contextos = {texto: antes for texto, antes, _ in ia.pedidos}
    assert "Bye" not in contextos
    assert contextos["Hello, Mina!"] == []
    assert contextos["I'm hungry."] == [
        ("Hello, Mina!\nThe neighborhood is quiet today.", "Olá, Mina!\nO bairro está quieto hoje.")
    ]


def test_falas_seguidas_vao_juntas(capitulo, usar, monkeypatch):
    """A frase que continua no balão seguinte é traduzida inteira. Só o que sai com problema é refeito."""
    guerra = ("Because of the war,", "My father was troubled by the refugees,", "He never slept again.")
    ia = IAFalsa({
        guerra: ["Por causa da guerra,", "Meu pai ficou aflito com os refugiados,", "Que?"],
        guerra[2]: ["Ele nunca mais dormiu."],
    })
    usar(ia)
    monkeypatch.setattr("app.services.traducao.FALAS_POR_GRUPO", 1)  # as outras entram porque a frase continua
    with SessionLocal() as db:  # só as três falas novas estão pendentes
        for b in capitulo["blocos"]:
            db.get(Bloco, b).motor_traducao, db.get(Bloco, b).traducao = ia_local.MARCA, "Já traduzida."
        db.commit()
    a, b, c = _mais_textos(capitulo, *(t.upper() for t in guerra))
    _tarefa, blocos = _traduzir(capitulo)
    assert [blocos[i][0] for i in (a, b, c)] == ["POR CAUSA DA GUERRA,", "MEU PAI FICOU AFLITO COM OS REFUGIADOS,", "ELE NUNCA MAIS DORMIU."]
    assert [textos for textos, _ in ia.grupos] == [guerra]  # o grupo já traduzido não foi de novo…
    assert ia.grupos[0][1][0][1].startswith("Já traduzida.")  # …mas foi como contexto
    assert [(t, antes[-1]) for t, antes, _ in ia.pedidos] == [
        (guerra[2], ("\n".join(guerra[:2]), "Por causa da guerra,\nMeu pai ficou aflito com os refugiados,"))
    ]


def test_pedaco_de_palavra_combina_com_a_fala_do_lado(capitulo, usar):
    """"TH-" e, no balão seguinte, "THIS IS BAD": o pedaço sai da tradução da palavra inteira. Sem ela, o que a I.A.
    completou por conta própria volta a ser o pedaço."""
    usar(IAFalsa({"Th-": ["Isso é..."], "This is bad.": ["Isso é ruim."], "Ka-": ["Karina!"], "Asa-": ["Asa-"]}))
    pedaco, _inteira, solto, nome = _mais_textos(capitulo, "TH-", "THIS IS BAD.", "KA-", "ASA-")
    blocos = _traduzir(capitulo)[1]
    assert [blocos[i][0] for i in (pedaco, solto, nome)] == ["IS-", "KA-", "ASA-"]


def test_o_grupo_nao_acaba_no_meio_de_uma_frase(monkeypatch):
    from app.services import traducao

    monkeypatch.setattr(traducao, "FALAS_POR_GRUPO", 2)
    glossario = _GlossarioDaIA([])
    textos = ["Come here.", "If you do that,", "I will be sad.", "CLICK", "Really now?", "x" * 700, "And then."]
    falas = [traducao._preparar_fala(n, t, glossario, "en") for n, t in enumerate(textos)]
    assert [[f.id for f in g] for g in traducao._em_grupos(falas)] == [[0, 1, 2], [4], [5], [6]]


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
def test_se_a_ia_nao_rodar_a_mensagem_e_clara_e_o_que_ja_fez_fica(capitulo, usar, monkeypatch, problema):
    ia = IAFalsa({"Hello, Mina!": ["Olá, Mina!"]}, **problema)
    usar(ia)
    monkeypatch.setattr("app.services.traducao.FALAS_POR_GRUPO", 1)
    ola, _vazio, fome, _tchau = capitulo["blocos"]
    with TestClient(app) as client:
        tarefa = _esperar(client, client.post(
            f"/api/capitulos/{capitulo['capitulo_id']}/traduzir", json={"motor": "local"}).json()["tarefa_id"])
    assert tarefa["estado"] == "erro" and "tradutor gratuito" in tarefa["erro"]
    with SessionLocal() as db:
        assert db.get(Bloco, ola).traducao == ("OLÁ, MINA!" if "falha_em" in problema else None)
        assert db.get(Bloco, fome).traducao is None
    assert not ia.ligada and not ia.trava.locked()


def test_fala_que_a_ia_nao_consegue_vai_frase_por_frase(capitulo, usar):
    comprida = "I'm hungry. Let's eat now!"
    usar(IAFalsa({comprida: [""], "I'm hungry.": ["Estou com fome."], "Let's eat now!": ["Vamos comer agora!"], "Bye now.": [""]}))
    [bloco, sem_jeito] = _mais_textos(capitulo, comprida, "Bye now.")
    with SessionLocal() as db:  # já tinha a tradução do tradutor antigo
        db.get(Bloco, sem_jeito).traducao = "Tchau agora."
        db.commit()
    tarefa, blocos = _traduzir(capitulo)
    assert blocos[bloco][0] == "Estou com fome. Vamos comer agora!"
    # Nem assim: fica a tradução que já existia, e o app não tenta de novo toda vez que abre.
    assert blocos[sem_jeito] == ("Tchau agora.", ia_local.MARCA) and not tarefa.get("aviso")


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
    _termos(capitulo, ("Haewon", "Haewon", "auto"), ("Reaper", "Ceifador", "usuaria"))
    [stalker, inspire] = _mais_textos(capitulo, "YOU'RE SUCH A STALKER, HAE- WON!", "Inhale, my reaper.")
    _tarefa, blocos = _traduzir(capitulo)
    # O nome cortado foi juntado, "stalker" fica como o Brasil usa e o termo dela entra.
    assert blocos[stalker][0] == "VOCÊ É MESMO UM STALKER, HAEWON!"
    assert blocos[inspire][0] == "Inspire, meu Ceifador."


def test_termo_da_usuaria_vale_mais_que_a_lista_pronta(capitulo, usar):
    ia = IAFalsa({"You're my perseguidora.": ["Você é minha perseguidora."]})
    usar(ia)
    _termos(capitulo, ("Stalker", "perseguidora", "usuaria"))
    [bloco] = _mais_textos(capitulo, "You're my stalker.")
    assert _traduzir(capitulo)[1][bloco][0] == "Você é minha perseguidora."


def test_stalker_traduzido_volta(capitulo, usar):
    usar(IAFalsa({
        "Now, Miss Stalker": ["Agora, Srta. Perseguidora"], "I really am a Stalker.": ["Eu sou mesmo um Perseguidor."],
        "He was chasing me.": ["Ele era meu perseguidor."],
    }))
    ids = _mais_textos(capitulo, "Now, Miss Stalker", "I really am a stalker.", "He was chasing me.")
    blocos = _traduzir(capitulo)[1]
    assert [blocos[i][0] for i in ids] == ["Agora, Srta. Stalker", "Eu sou mesmo um stalker.", "Ele era meu perseguidor."]


def test_maiuscula_que_so_servia_para_a_ia():
    glossario = _GlossarioDaIA([motor.TermoGlossario("Mina", "Mina", "")])
    assert glossario.arrumar("YOU BECAME A STALKER, MINA.", "Você virou um Stalker, Mina.") == "Você virou um stalker, Mina."
    assert glossario.arrumar("Now, Miss Stalker", "Agora, Srta. Stalker") == "Agora, Srta. Stalker"  # nome
    assert glossario.arrumar("This stalker is clumsy", "Esse Stalker é desastrado") == "Esse stalker é desastrado"


def test_o_corretor_de_leitura_nao_quebra_nomes_do_glossario(capitulo, usar):
    assert corrigir_texto_lido("HAEWON AND THE TRISTANOS", "en") == "HAEWON AND THE TRISTANOS"  # nem "TRI STA NOS"
    assert corrigir_texto_lido("ANDREAL!", "en") == "AND REAL!"  # sem o glossário, não dá para saber
    assert corrigir_texto_lido("ANDREAL, HAE- WON!", "en", {"andreal", "haewon"}) == "ANDREAL, HAEWON!"
    ia = IAFalsa()
    usar(ia)
    _termos(capitulo, ("Haewon", "Haewon", "auto"))
    _mais_textos(capitulo, "I LIKE HAEWON A LOT.")
    _traduzir(capitulo)
    assert "I like Haewon a lot." in ia.recebidos


def test_tempo_estimado_do_tradutor(monkeypatch):
    configuracoes._gravar({"tempos": {"traducao_local": 9.0, "traducao_ia": 9.0}})  # medidas de tradutores antigos
    tempo._guardado = None
    chave = tempo._chave("traducao", "local")
    assert tempo.taxas()[chave] == tempo.REFERENCIA[chave] and tempo._chave("traducao", "claude") == "traducao_claude"
    relogio = [0.0]
    monkeypatch.setattr(tempo.time, "monotonic", lambda: relogio[0])

    def traduzir():
        relogio[0] += tempo.INICIO[chave] + 50.0

    media = tempo.REFERENCIA[chave] * 0.7 + 0.5 * 0.3
    for baixado, medida in ((False, None), (True, media)):  # a vez em que baixa o modelo não conta como velocidade
        monkeypatch.setattr(ia_local, "esta_baixado", lambda b=baixado: b)
        tempo.medir("traducao", "local", lambda: {"traducao": 100}, traduzir)
        assert configuracoes.tempos_medidos().get(chave) == (medida and pytest.approx(medida))
    monkeypatch.undo()
    configuracoes._gravar({})
    tempo._guardado = None


def test_janela_do_contexto():
    tamanhos = [n - ia_local.janela(n) for n in range(100)]
    assert tamanhos[: ia_local.PASSO] == list(range(ia_local.PASSO))  # no começo, tudo o que já foi dito
    assert min(tamanhos[ia_local.PASSO :]) == ia_local.GRUPOS_ANTES
    assert max(tamanhos) == ia_local.GRUPOS_ANTES + ia_local.PASSO - 1
    # O começo do pedido não muda a cada grupo.
    assert len({ia_local.janela(n) for n in range(4 * ia_local.PASSO, 5 * ia_local.PASSO)}) == 1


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


def test_escolher_a_placa_de_video(monkeypatch):
    lista = """Available devices:
  Vulkan0: Intel(R) UHD Graphics (3983 MiB, 3585 MiB free)
  Vulkan1: NVIDIA GeForce GTX 1650 (4149 MiB, {} MiB free)
"""
    assert ia_local.escolher_placa(lista.format(3558)) == ("Vulkan1", 3558, True)
    assert ia_local.escolher_placa("  Vulkan0: AMD Radeon RX 6600 (8176 MiB, 7900 MiB free)") == ("Vulkan0", 7900, False)
    assert ia_local.escolher_placa("  Vulkan0: Intel(R) UHD Graphics (3983 MiB, 3585 MiB free)") == (None, 0, False)
    # Na NVIDIA, vale a memória que ela diz estar livre, contando os outros programas.
    respostas = {"--list-devices": lista.format(3558), "--query-gpu=memory.free": "2100\n"}
    monkeypatch.setattr(ia_local, "_rodar", lambda *comando: respostas[comando[1]])
    assert ia_local._placa_de_video() == ("Vulkan1", 2100)
    respostas["--query-gpu=memory.free"] = ""  # sem o nvidia-smi
    assert ia_local._placa_de_video() == ("Vulkan1", 3558)


def test_o_que_nao_cabe_na_placa_vai_no_processador():
    assert ia_local.camadas_que_cabem(3935) == ia_local.camadas_que_cabem(8000) == ia_local.CAMADAS
    assert ia_local.camadas_que_cabem(2931) == 24  # medido: 24 camadas chegam a 2931 MiB
    assert ia_local.camadas_que_cabem(900) == 0  # quase toda ocupada (um jogo): só o processador


class _ProgramaFalso(ia_local.TradutorIA):
    """`aguenta` = com quantas camadas na placa ele liga e com quantas responde sem faltar memória."""

    def __init__(self, liga=99, responde=99):
        super().__init__()
        self.liga, self.responde, self.ligadas = liga, responde, []

    def _ligar(self, placa, camadas):
        self.ligadas.append((placa, camadas))
        return camadas <= self.liga

    def _pedir(self, pedido):
        if self._camadas > self.responde:
            sem_memoria = httpx.Response(500, text="ErrorOutOfDeviceMemory", request=httpx.Request("POST", "http://falso"))
            raise httpx.HTTPStatusError("500", request=sem_memoria.request, response=sem_memoria)
        return "Bom dia."


def test_falta_de_memoria_na_placa(monkeypatch, tmp_path):
    monkeypatch.setattr(ia_local, "MODELOS_DIR", tmp_path)
    monkeypatch.setattr(ia_local, "_placa_de_video", lambda: ("Vulkan1", 3935))
    ia = _ProgramaFalso()
    ia.carregar()
    assert ia.traduzir("Good morning.") == "Bom dia." and ia.ligadas == [("Vulkan1", 33)]
    # Faltou no meio de um pedido: volta com menos camadas na placa, e a fala não se perde.
    ia = _ProgramaFalso(responde=25)
    ia.carregar()
    assert ia.traduzir("Good morning.") == "Bom dia." and ia.ligadas == [("Vulkan1", n) for n in (33, 28, 23)]
    # Faltou ao ligar, até só caber no processador.
    ia = _ProgramaFalso(liga=0)
    ia.carregar()
    assert ia.ligadas[-1] == ("Vulkan1", 0) and ia.traduzir("Good morning.") == "Bom dia."
    ia = _ProgramaFalso(liga=-1)
    with pytest.raises(ErroImportacao, match="Não consegui ligar"):
        ia.carregar()
    ia = _ProgramaFalso(responde=-1)
    ia.carregar()
    with pytest.raises(ErroImportacao, match="parou de responder"):
        ia.traduzir("Good morning.")


def test_os_modelos_antigos_saem_do_disco_quando_o_novo_liga(monkeypatch, tmp_path):
    monkeypatch.setattr(ia_local, "MODELOS_DIR", tmp_path)
    monkeypatch.setattr(ia_local, "_placa_de_video", lambda: (None, 0))
    for nome in (*ia_local.MODELOS_ANTIGOS, "hy-mt3-7b", "lama-manga-onnx-dynamic"):
        (tmp_path / nome / "dentro").mkdir(parents=True)
    with pytest.raises(ErroImportacao):
        _ProgramaFalso(liga=-1).carregar()
    assert len(list(tmp_path.iterdir())) == 4  # o novo não ligou: não se apaga nada
    _ProgramaFalso().carregar()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["hy-mt3-7b", "lama-manga-onnx-dynamic"]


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

    # A conexão cai no meio: tenta de novo sozinho, de onde parou.
    destino.unlink()
    parte.write_bytes(conteudo[:500])
    pedidos.clear()
    caiu = []

    def cair_uma_vez(*a, **k):
        if not caiu:
            caiu.append(1)
            raise httpx.ReadTimeout("travou")
        k.pop("follow_redirects"), k.pop("timeout")
        return cliente.stream(*a, **k)

    monkeypatch.setattr(ia_local, "ESPERA_DO_DOWNLOAD", 0.0)
    monkeypatch.setattr(httpx, "stream", cair_uma_vez)
    ia_local._baixar_arquivo("https://site.falso/m", destino, certo, lambda _m: None)
    assert destino.read_bytes() == conteudo and pedidos == ["bytes=500-"]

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
    assert sum(ia_local.tamanho_estimado(t) for par in cabem for t in par) < ia_local.CONTEXTO
    recentes = [*compridas, ("The end.", "Fim.")]
    assert ia_local.que_cabem("Hello.", recentes, 66)[-1] == ("The end.", "Fim.")  # ficam as mais recentes
    assert ia_local.que_cabem("word " * 5000, curtas, 1200) == []


def test_fala_recusada_nao_derruba_o_tradutor(monkeypatch):
    ia = ia_local.TradutorIA()
    recusa = httpx.Response(400, text="exceeds the context", request=httpx.Request("POST", "http://falso"))

    def pedir(_pedido):
        raise httpx.HTTPStatusError("400", request=recusa.request, response=recusa)

    monkeypatch.setattr(ia, "_pedir", pedir)
    monkeypatch.setattr(ia, "_religar", lambda: pytest.fail("não precisa ligar de novo"))
    assert ia.traduzir("Good morning.") == ""


def test_religa_se_o_programa_cair(monkeypatch):
    ia = ia_local.TradutorIA()
    chamadas = []

    def pedir(_pedido):
        chamadas.append("pedir")
        if chamadas.count("pedir") == 1:
            raise httpx.ReadError("caiu")
        return "Bom dia."

    monkeypatch.setattr(ia, "_pedir", pedir)
    monkeypatch.setattr(ia, "_religar", lambda: chamadas.append("ligar"))
    assert ia.traduzir("Good morning.") == "Bom dia."
    assert chamadas == ["pedir", "ligar", "pedir"]


def test_religado_no_meio_do_capitulo_continua_sabendo_quem_e_quem(monkeypatch):
    ia = ia_local.TradutorIA()
    ia.apresentacao = ("Asahina is a man.", "O Asahina é um homem.")
    pedidos = []

    def pedir(pedido):
        pedidos.append([m["content"] for m in pedido["messages"]])
        if len(pedidos) == 1:
            raise httpx.ReadError("caiu")
        return "Bom dia."

    monkeypatch.setattr(ia, "_pedir", pedir)
    monkeypatch.setattr(ia, "_ligar_ate_conseguir", lambda _maximo: None)
    ia.traduzir("Good morning.")
    ia.traduzir("Good night.")
    assert [p[1] for p in pedidos] == ["O Asahina é um homem."] * 3


class _ModeloDeBrinquedo(ia_local.TradutorIA):
    """Só conhece as `linhas` (cada uma com a sua chance) e escreve pedaço por pedaço, sempre pelo mais provável. Como no
    modelo de verdade, o espaço vem grudado na palavra seguinte, o ponto final no fim da linha, e uma letra com acento pode
    ficar partida entre dois pedaços."""

    def __init__(self, linhas):
        super().__init__()
        self.linhas = {self._partir(f"{linha}\n"): chance for linha, chance in linhas.items()}
        self.pedidos, self.vistas = [], []

    @staticmethod
    def _partir(linha):
        pedacos = [p.encode() for p in re.findall(r" ?\w+|[^\w\s]+\n?|\n", linha)]
        return tuple(m for p in pedacos for m in ((p[: len(p) // 2], p[len(p) // 2 :]) if len(p) > 3 else (p,)))

    def _enviar(self, rota, pedido):
        if rota == "/apply-template":
            self.pedidos.append([m["content"] for m in pedido["messages"]])
            return {"prompt": "<pedido>"}
        if rota == "/tokenize":
            self.pedidos.append(pedido["content"])
            return {"tokens": [0]}
        escrito, pedacos = tuple(n.to_bytes(9, "big").lstrip(b"\0") for n in pedido["prompt"][1:]), []
        comeco = len(escrito)
        while not escrito or b"\n" not in escrito[-1]:
            chances = {}
            for linha, chance in self.linhas.items():
                if linha[: len(escrito)] == escrito:
                    chances[linha[len(escrito)]] = chances.get(linha[len(escrito)], 0) + chance
            total = sum(chances.values())
            opcoes = [
                {"id": int.from_bytes(o, "big"), "token": o.decode(errors="replace"), "bytes": list(o), "logprob": math.log(c / total)}
                for o, c in sorted(chances.items(), key=lambda x: -x[1])
            ]
            pedacos.append(opcoes[0] | {"top_logprobs": opcoes})
            escrito += (bytes(opcoes[0]["bytes"]),)
        self.vistas.append(b"".join(escrito).decode().strip())
        texto = b"".join(escrito[comeco:]).decode(errors="replace").split("\n")[0]
        return {"content": texto} | ({"completion_probabilities": pedacos[:-1]} if pedacos[1:] else {})

    def outro_jeito(self, *servem, trecho=(0, 99), perda=9.0):
        return self.de_outro_jeito(["Thanks."], [], [], lambda f: None if f in servem else trecho, perda)


def test_o_outro_jeito_mais_provavel():
    chances = {"Obrigado.": 0.90, "Muito obrigado.": 0.05, "Agradeço.": 0.03, "Valeu.": 0.02}
    ia = _ModeloDeBrinquedo(chances)
    assert ia.outro_jeito("Agradeço.", "Valeu.") == "Agradeço."
    assert ia.vistas == ["Obrigado.", "Muito obrigado.", "Agradeço."]  # nada mais podia ser melhor
    assert _ModeloDeBrinquedo(chances).outro_jeito("Valeu.") == "Valeu."
    assert _ModeloDeBrinquedo(chances).outro_jeito("Obrigado.") == "Obrigado."
    assert _ModeloDeBrinquedo(chances).outro_jeito("Grato.") is None
    # 0,03 é 30 vezes menos que 0,90 (logaritmo: 3,4).
    assert _ModeloDeBrinquedo(chances).outro_jeito("Agradeço.", perda=3.5) == "Agradeço."
    assert _ModeloDeBrinquedo(chances).outro_jeito("Agradeço.", perda=3.3) is None


def test_o_primeiro_que_serve_nem_sempre_e_o_mais_provavel():
    # O começo "Que…" é provável, mas se divide em muitos finais.
    finais = {f"Que {p}.": 0.05 for p in ("cansaço", "canseira", "sono", "dia", "preguiça", "moleza", "aperto")}
    ia = _ModeloDeBrinquedo({"Estou cansado.": 0.4, "Cansei.": 0.25} | finais)
    assert ia.outro_jeito("Cansei.", *finais) == "Cansei."
    assert ia.vistas[1].startswith("Que ")


def test_so_troca_no_trecho_que_interessa():
    chances = {"É um prazer. Estou honrado.": 0.5, "Foi um prazer. É uma honra.": 0.3, "É um prazer. É uma honra.": 0.2}
    servem = ("Foi um prazer. É uma honra.", "É um prazer. É uma honra.")
    assert _ModeloDeBrinquedo(chances).outro_jeito(*servem) == servem[0]
    assert _ModeloDeBrinquedo(chances).outro_jeito(*servem, trecho=(13, 99)) == servem[1]
    assert _ModeloDeBrinquedo(chances).outro_jeito(*servem, trecho=(0, 0)) is None


def test_a_frase_pode_acabar_na_palavra_trocada():
    ia = _ModeloDeBrinquedo({"Se eu estivesse sozinho.": 0.9, "Se eu estivesse só.": 0.1})
    assert ia.outro_jeito("Se eu estivesse só.") == "Se eu estivesse só."


def test_frase_cortada_no_meio_nao_e_outro_jeito():
    ia = _ModeloDeBrinquedo({"Estou cansado.": 0.5, "Estou.": 0.3, "Que sono.": 0.2})
    assert ia.outro_jeito("Estou.", "Que sono.") == "Que sono." and ia.vistas == ["Estou cansado.", "Que sono."]


def test_a_mesma_frase_em_minusculas_nao_e_outro_jeito():
    ia = _ModeloDeBrinquedo({"estou cansado.": 0.5, "Estou cansado.": 0.3, "Que sono.": 0.2})
    assert ia.outro_jeito("Que sono.") == "Que sono." and ia.vistas == ["estou cansado.", "Que sono."]


def test_a_procura_tem_limite(monkeypatch):
    monkeypatch.setattr(ia_local, "JEITOS", 5)
    ia = _ModeloDeBrinquedo({"Obrigado.": 0.5} | {f"{letra}brigado.": 0.03 for letra in "BCDEFGHIJKLMNPQ"} | {"Valeu.": 0.01})
    assert ia.outro_jeito("Valeu.") is None and len(ia.vistas) == 5


def test_o_outro_jeito_continua_as_falas_do_grupo(monkeypatch):
    ia = _ModeloDeBrinquedo({"Obrigado.": 0.9, "Agradeço.": 0.1})
    ia.apresentacao = ("Mina is a woman.", "A Mina é uma mulher.")
    pedido = (["Hi.", "Thanks.", "Bye."], ["Oi."], [("Wait.", "Espere.")])
    assert ia.de_outro_jeito(*pedido, lambda f: None if f == "Agradeço." else (0, 1), 9.0) == "Agradeço."
    conversa, comeco = ia.pedidos
    assert conversa[1:4:2] == ["A Mina é uma mulher.", "Espere."] and conversa[-1].endswith("\n\nHi.\nThanks.\nBye.")
    assert comeco == "<pedido>Oi.\n"  # o que já foi traduzido no grupo: ele escreve a linha seguinte
    # O programa caiu no meio: liga de novo e começa a procura outra vez. Recusou: fica como estava.
    enviar, faltam = ia._enviar, [httpx.ReadError("caiu")]
    monkeypatch.setattr(ia, "_enviar", lambda *a: enviar(*a) if not faltam or a[0] != "/completion" else _levantar(faltam.pop()))
    monkeypatch.setattr(ia, "_religar", lambda: None)
    assert ia.de_outro_jeito(*pedido, lambda f: None if f == "Agradeço." else (0, 1), 9.0) == "Agradeço." and not faltam
    recusa = httpx.Response(400, text="exceeds the context", request=httpx.Request("POST", "http://falso"))
    faltam.append(httpx.HTTPStatusError("400", request=recusa.request, response=recusa))
    assert ia.de_outro_jeito(*pedido, lambda _f: (0, 1), 9.0) is None


def _levantar(erro):
    raise erro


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


def test_o_eu_lido_como_numero_e_outras_letras_trocadas():
    casos = {
        "1 APPRECIATE YOUR CONCERN.": "I APPRECIATE YOUR CONCERN.",
        "SUDDENLY, 1 REALIZE THAT.": "SUDDENLY, I REALIZE THAT.",
        "WHAT AM 1 THINKING?": "WHAT AM I THINKING?",
        "I AM 1 YEAR OLDER.": "I AM 1 YEAR OLDER.",
        "1 SHEEP, 2 SHEEP...": "1 SHEEP, 2 SHEEP...",
        "1 HOUR LATER": "1 HOUR LATER",
        "1, TOWARDS HIM...": "I, TOWARDS HIM...",
        "1, 2, 3!": "1, 2, 3!",
        "CHHH! THIS IS TOO MUCHHH!": "OHHH! THIS IS TOO MUCHHH!",
    }
    for lido, certo in casos.items():
        assert corrigir_texto_lido(lido, "en") == certo


def test_som_ilegivel_fica_como_esta():
    assert conferencia.sem_sentido("hiy", "oiy")
    assert not conferencia.sem_sentido("Cbserve", "Observe")  # leitura errada, mas o tradutor entendeu
    assert not conferencia.sem_sentido("Nooooo!", "Nãooooo!")


def test_palavras_inventadas():
    assert conferencia.palavras_inventadas("To be hugging you", "AGARRER VOCÊ") == ["AGARRER"]
    assert conferencia.palavras_inventadas("Mayumi, nooo!", "Mayumi, nãooooo! Desajeitadamente") == []

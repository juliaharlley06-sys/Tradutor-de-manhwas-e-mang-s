"""Testes do botão único "Processar capítulo" (ler → traduzir → limpar → colocar a tradução)."""

import io
import threading
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.pipeline import ia_local, ocr
from app.pipeline import limpeza as motor_limpeza
from app.pipeline.importacao import ErroImportacao
from app.pipeline.ocr import BlocoDetectado, Linha
from app.services import configuracoes, tarefas
from tests.falsos import IAFalsa


def _png(n=0):
    """Página branca. `n` muda um ponto no canto: página igual a outra do capítulo é tirada dele."""
    buffer = io.BytesIO()
    imagem = Image.new("RGB", (300, 400), "white")
    imagem.putpixel((299, 399), (n, n, n))
    imagem.save(buffer, format="PNG")
    return buffer.getvalue()


class LeitorFalso:
    def __init__(self):
        self.trava = ocr.leitor.trava
        self.paginas_lidas = 0

    def preparar(self, idioma):
        pass

    def ler_pagina(self, caminho, idioma):
        self.paginas_lidas += 1
        caixa = [[20, 20], [200, 20], [200, 50], [20, 50]]
        return [BlocoDetectado(20, 20, 181, 31, "HELLO, MY FRIEND!", 0.97, False, [Linha("HELLO, MY FRIEND!", 0.97, caixa)])]


def _tradutor():
    return IAFalsa({"Hello, my friend!": ["Olá, meu amigo!"]})


class ReconstrutorFalso:
    def __init__(self):
        self.trava = threading.Lock()

    def baixar(self, ao_avisar):
        pass

    def carregar(self):
        pass

    def descarregar(self):
        pass

    def reconstruir(self, recorte, mascara):
        return recorte


@pytest.fixture
def falsos(monkeypatch):
    leitor = LeitorFalso()
    monkeypatch.setattr("app.services.leitura.leitor", leitor)
    monkeypatch.setattr(ia_local, "tradutor_ia", _tradutor())
    monkeypatch.setattr(motor_limpeza, "reconstrutor", ReconstrutorFalso())
    monkeypatch.setattr(configuracoes, "credencial_do_computador", lambda: False)
    configuracoes._gravar({})
    yield leitor
    configuracoes._gravar({})


def _esperar(client, tarefa_id):
    for _ in range(300):
        tarefa = client.get(f"/api/tarefas/{tarefa_id}").json()
        if tarefa["estado"] != "em_andamento":
            return tarefa
        time.sleep(0.02)
    raise AssertionError("a tarefa não terminou")


def _capitulo(client, idioma=None):
    obra = client.post("/api/obras", json={"titulo": "Tudo de uma vez", "idioma_original": idioma}).json()
    cap = client.post(
        f"/api/obras/{obra['id']}/capitulos",
        files=[("arquivos", (f"{n}.png", _png(n), "image/png")) for n in (1, 2)],
    ).json()
    return obra, cap


def test_processar_faz_tudo_numa_tarefa_so(falsos):
    with TestClient(app) as client:
        obra, cap = _capitulo(client)
        # Sem idioma: pede o idioma.
        resposta = client.post(f"/api/capitulos/{cap['id']}/processar", json={})
        assert resposta.status_code == 422 and "idioma" in resposta.json()["detail"]
        # Claude pedido sem chave: avisa antes de começar.
        resposta = client.post(f"/api/capitulos/{cap['id']}/processar", json={"idioma": "en", "motor": "claude"})
        assert resposta.status_code == 422 and "chave" in resposta.json()["detail"]

        tarefa_id = client.post(f"/api/capitulos/{cap['id']}/processar", json={}).json()["tarefa_id"]
        passos_vistos = set()
        for _ in range(300):
            tarefa = client.get(f"/api/tarefas/{tarefa_id}").json()
            if tarefa["passo"]:
                passos_vistos.add((tarefa["passo"], tarefa["nome_passo"]))
            if tarefa["estado"] != "em_andamento":
                break
            time.sleep(0.005)
        assert tarefa["estado"] == "concluida", tarefa
        assert tarefa["total_passos"] == 4
        assert tarefa["etapa"] == "Pronto! O capítulo foi processado."
        assert tarefa["resultados"] == [
            "Encontrei 2 textos em 2 páginas.",
            "Traduzi 2 textos com o tradutor gratuito do computador. Custo: grátis.",
            "Apaguei 2 textos em 2 páginas. O original continua guardado.",
            "Coloquei a tradução de 2 textos em 2 páginas.",
        ]
        assert passos_vistos <= {
            (1, "Ler o texto"), (2, "Traduzir"), (3, "Limpar as páginas"), (4, "Colocar a tradução")
        }

        detalhe = client.get(f"/api/capitulos/{cap['id']}").json()
        assert (detalhe["paginas_lidas"], detalhe["blocos_traduzidos"], detalhe["paginas_limpas"]) == (2, 2, 2)
        assert detalhe["paginas_prontas"] == 2
        pagina = detalhe["paginas"][0]
        assert pagina["insercao"] == "feita" and "versao=traduzida" in pagina["imagem_traduzida_url"]
        assert client.get(pagina["imagem_traduzida_url"]).headers["content-type"] == "image/png"
        assert all(b["traducao"] == "OLÁ, MEU AMIGO!" for p in detalhe["paginas"] for b in p["blocos"])
        assert client.get(f"/api/obras/{obra['id']}").json()["idioma_original"] == "en"

        # De novo: nada para refazer, cada passo diz que já estava feito.
        tarefa = _esperar(client, client.post(f"/api/capitulos/{cap['id']}/processar", json={}).json()["tarefa_id"])
        assert tarefa["estado"] == "concluida"
        assert "já foi lido" in tarefa["resultados"][0] and "já estão" in tarefa["resultados"][2]
        assert "já está em todas" in tarefa["resultados"][3]
        assert falsos.paginas_lidas == 2


def test_capitulo_ocupado_recusa_outra_tarefa(falsos):
    with TestClient(app) as client:
        _obra, cap = _capitulo(client, "en")
        trava = threading.Event()
        tarefas.iniciar(lambda _tid: trava.wait(5), capitulo_id=cap["id"])
        try:
            for rota, corpo in (("processar", {}), ("traduzir", {}), ("limpar", {}), ("ler-texto", {})):
                resposta = client.post(f"/api/capitulos/{cap['id']}/{rota}", json=corpo)
                assert resposta.status_code == 409, rota
                assert "já está sendo processado" in resposta.json()["detail"]
        finally:
            trava.set()
        time.sleep(0.1)
        assert not tarefas.capitulo_ocupado(cap["id"])


def test_etapa_sozinha_tambem_espera_a_vez(falsos):
    """"Traduzir" no menu do capítulo, com a fila trabalhando: dois modelos grandes juntos não cabem na memória."""
    from app.services import processamento

    with TestClient(app) as client:
        _obra, cap = _capitulo(client, "en")
        capitulo = f"capitulos/{cap['id']}"
        pagina = f"paginas/{client.get(f'/api/{capitulo}').json()['paginas'][0]['id']}"
        for rota in (f"{capitulo}/ler-texto", f"{capitulo}/traduzir", f"{capitulo}/limpar", f"{capitulo}/colocar-traducao",
                     f"{pagina}/limpar", f"{pagina}/colocar-traducao"):
            with processamento.minha_vez():
                tarefa_id = client.post(f"/api/{rota}", json={}).json()["tarefa_id"]
                limite = time.time() + 5
                while "Esperando a vez" not in tarefas.obter(tarefa_id)["etapa"] and time.time() < limite:
                    time.sleep(0.01)
                assert "Esperando a vez" in tarefas.obter(tarefa_id)["etapa"], rota
            assert _esperar(client, tarefa_id)["estado"] == "concluida", rota


def test_erro_no_meio_para_e_continua_depois(falsos, monkeypatch):
    def quebrar(*_args, **_kwargs):
        from app.pipeline.importacao import ErroImportacao

        raise ErroImportacao("Sem internet.")

    monkeypatch.setattr(IAFalsa, "traduzir", quebrar)
    with TestClient(app) as client:
        _obra, cap = _capitulo(client, "en")
        tarefa = _esperar(client, client.post(f"/api/capitulos/{cap['id']}/processar", json={}).json()["tarefa_id"])
        assert (tarefa["estado"], tarefa["erro"], tarefa["passo"]) == ("erro", "Sem internet.", 2)
        assert client.get(f"/api/capitulos/{cap['id']}").json()["paginas_lidas"] == 2  # o passo 1 ficou feito

        monkeypatch.undo()  # "a internet voltou"
        monkeypatch.setattr("app.services.leitura.leitor", falsos)
        monkeypatch.setattr(ia_local, "tradutor_ia", _tradutor())
        monkeypatch.setattr(motor_limpeza, "reconstrutor", ReconstrutorFalso())
        monkeypatch.setattr(configuracoes, "credencial_do_computador", lambda: False)
        tarefa = _esperar(client, client.post(f"/api/capitulos/{cap['id']}/processar", json={}).json()["tarefa_id"])
        assert tarefa["estado"] == "concluida"
        assert falsos.paginas_lidas == 2  # não leu de novo


def test_colocar_traducao_sozinha_e_quando_fica_desatualizada(falsos):
    with TestClient(app) as client:
        _obra, cap = _capitulo(client, "en")

        def rodar(rota, corpo=None):
            return _esperar(client, client.post(rota, json=corpo if corpo is not None else {}).json()["tarefa_id"])

        colocar = f"/api/capitulos/{cap['id']}/colocar-traducao"
        assert "Leia o texto" in rodar(colocar)["erro"]
        rodar(f"/api/capitulos/{cap['id']}/ler-texto")
        assert "Traduza o capítulo" in rodar(colocar)["erro"]
        rodar(f"/api/capitulos/{cap['id']}/traduzir", {"motor": "local"})
        assert "Limpe as páginas" in rodar(colocar)["erro"]
        rodar(f"/api/capitulos/{cap['id']}/limpar")
        tarefa = rodar(colocar)
        assert tarefa["etapa"] == "Pronto! Coloquei a tradução de 2 textos em 2 páginas.", tarefa

        detalhe = client.get(f"/api/capitulos/{cap['id']}").json()
        assert detalhe["paginas_prontas"] == 2
        pagina = detalhe["paginas"][0]
        bloco = pagina["blocos"][0]
        assert not bloco["marca_dagua"]

        # Corrigir a tradução deixa a página desatualizada; a outra continua pronta.
        client.patch(f"/api/blocos/{bloco['id']}", json={"traducao": "OI, TUDO BEM?"})
        detalhe = client.get(f"/api/capitulos/{cap['id']}").json()
        assert [p["insercao"] for p in detalhe["paginas"]] == ["desatualizada", "feita"]
        assert detalhe["paginas_prontas"] == 1

        # Refazer só aquela página.
        tarefa = rodar(f"/api/paginas/{pagina['id']}/colocar-traducao")
        assert tarefa["etapa"] == "Pronto! Coloquei a tradução de 1 texto em 1 página."
        assert client.get(f"/api/capitulos/{cap['id']}").json()["paginas_prontas"] == 2

        # Limpar de novo também desatualiza (o fundo mudou).
        rodar(f"/api/paginas/{pagina['id']}/limpar")
        assert client.get(f"/api/capitulos/{cap['id']}").json()["paginas"][0]["insercao"] == "desatualizada"

        # Marcar "manter no desenho": o texto sai da página pronta (e ela fica desatualizada).
        rodar(colocar)
        client.patch(f"/api/blocos/{bloco['id']}", json={"apagar": "nao"})
        assert client.get(f"/api/capitulos/{cap['id']}").json()["paginas"][0]["insercao"] == "desatualizada"
        assert client.get(f"/api/paginas/{pagina['id']}/imagem?versao=traduzida").status_code == 200


def test_uma_etapa_por_vez_e_o_que_ela_pede_passa_na_frente(monkeypatch):
    """A fila está no meio da leitura de um capítulo quando ela manda processar outro."""
    from app.services import processamento

    feitas, juntas, na_etapa = [], [], threading.Lock()
    lendo, pode_seguir = threading.Event(), threading.Event()

    def etapa(nome):
        def fazer(tarefa_id, capitulo_id, *args, **kwargs):
            if not na_etapa.acquire(blocking=False):
                juntas.append((capitulo_id, nome))
                return
            try:
                if capitulo_id == 901 and nome == "ler":
                    lendo.set()
                    assert pode_seguir.wait(10)
                feitas.append((capitulo_id, nome))
                if capitulo_id == 902 and nome == "limpar":
                    raise ErroImportacao("uma etapa que falha também passa a vez")
                tarefas.atualizar(tarefa_id, estado="concluida", etapa="Pronto!")
            finally:
                na_etapa.release()

        return fazer

    for funcao, nome in (("ler_capitulo", "ler"), ("traduzir_capitulo", "traduzir"), ("limpar_capitulo", "limpar"),
                         ("colocar_traducao", "colocar")):
        monkeypatch.setattr(processamento, funcao, etapa(nome))

    da_fila = tarefas.iniciar(lambda tid: processamento.processar_capitulo(tid, 901, "en", "local"))
    assert lendo.wait(10)
    dela = tarefas.iniciar(lambda tid: processamento.processar_na_frente(tid, 902, "en", "local"))
    limite = time.time() + 10
    while "Esperando a vez" not in tarefas.obter(dela)["etapa"] and time.time() < limite:
        time.sleep(0.01)
    assert "Esperando a vez" in tarefas.obter(dela)["etapa"]
    pode_seguir.set()
    while "em_andamento" in {tarefas.obter(t)["estado"] for t in (da_fila, dela)} and time.time() < limite:
        time.sleep(0.01)
    assert not juntas
    assert feitas == [(901, "ler"), (902, "ler"), (902, "traduzir"), (902, "limpar"),
                      (901, "traduzir"), (901, "limpar"), (901, "colocar")]
    assert tarefas.obter(da_fila)["estado"] == "concluida" and tarefas.obter(dela)["estado"] == "erro"


def test_ajustes_ao_abrir_nao_rodam_junto_com_um_capitulo_nem_param_no_primeiro_erro(monkeypatch):
    """Ela manda processar um capítulo logo que o app abre. Os ajustes mexem nos mesmos textos: ao mesmo tempo, um
    apagava o que o outro ia mudar, e os ajustes seguintes (e a fila) ficavam para outro dia."""
    from app.services import fila, manutencao, processamento, propaganda

    feitos, na_fila, retomou = [], [], threading.Event()
    ajustando, pode_seguir = threading.Event(), threading.Event()

    def ajuste(nome, falhas=0, devolve=()):
        def fazer():
            feitos.append(nome)
            if nome == "creditos":
                ajustando.set()
                assert pode_seguir.wait(10)
            if feitos.count(nome) <= falhas:
                raise RuntimeError(nome)
            return list(devolve)

        return fazer

    monkeypatch.delenv("TRADUTOR_SEM_AJUSTES")
    monkeypatch.setattr(propaganda, "rever_todas_as_obras", ajuste("repetidas"))
    monkeypatch.setattr(manutencao, "rever_creditos", ajuste("creditos", devolve=[3]))
    monkeypatch.setattr(manutencao, "rever_glossario_automatico", ajuste("glossario", falhas=5))
    monkeypatch.setattr(manutencao, "rever_textos_lidos", ajuste("textos", falhas=1, devolve=[4]))
    monkeypatch.setattr(manutencao, "rever_traducoes_antigas", ajuste("portugues"))
    monkeypatch.setattr(manutencao, "rever_insercao_antiga", ajuste("insercao", devolve=[5]))
    monkeypatch.setattr(manutencao, "capitulos_a_refazer", ajuste("refazer", devolve=[9, 8]))
    monkeypatch.setattr(fila, "adicionar", lambda ids, sem_pressa=False: na_fila.append((ids, sem_pressa)))
    monkeypatch.setattr(fila, "retomar", retomou.set)
    monkeypatch.setattr(processamento, "ler_capitulo", lambda *a, **k: feitos.append("ler"))
    for funcao in ("traduzir_capitulo", "limpar_capitulo", "colocar_traducao"):
        monkeypatch.setattr(processamento, funcao, lambda *a, **k: None)

    threading.Thread(target=manutencao.ajustes_em_segundo_plano, daemon=True).start()
    assert ajustando.wait(10)
    dela = tarefas.iniciar(lambda tid: processamento.processar_na_frente(tid, 903, "en", "local"))
    limite = time.time() + 10
    while "Esperando a vez" not in tarefas.obter(dela)["etapa"] and time.time() < limite:
        time.sleep(0.01)
    assert "Esperando a vez" in tarefas.obter(dela)["etapa"]
    pode_seguir.set()
    assert retomou.wait(10)
    while tarefas.obter(dela)["estado"] == "em_andamento" and time.time() < limite:
        time.sleep(0.01)
    assert feitos == ["repetidas", "creditos", "glossario", "glossario", "textos", "textos", "portugues", "insercao",
                      "refazer", "ler"]
    assert na_fila == [([9, 8, 3, 4, 5], True)]
    assert tarefas.obter(dela)["estado"] == "concluida"

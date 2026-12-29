import io
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.main import app
from app.pipeline import ocr
from app.pipeline.ocr import BlocoDetectado, Linha, agrupar_em_blocos, faixas_de_leitura, remover_repetidas


def _linha(texto, x0, y0, x1, y1, confianca=0.99):
    return Linha(texto, confianca, [[x0, y0], [x1, y0], [x1, y1], [x0, y1]])


# ---------- Agrupamento e ordem ----------

def test_linhas_do_mesmo_balao_viram_um_bloco_e_efeito_sonoro_fica_separado():
    linhas = [
        _linha("오늘 정말 좋은 날이야.", 240, 340, 660, 385),
        _linha("안녕하세요!", 340, 280, 560, 325),
        _linha("SFX!", 590, 800, 740, 880),  # letra bem maior e longe
    ]
    blocos = agrupar_em_blocos(linhas, "ko")
    assert [b.texto for b in blocos] == ["안녕하세요! 오늘 정말 좋은 날이야.", "SFX!"]
    assert (blocos[0].x, blocos[0].y) == (240, 280)
    assert not blocos[0].vertical


def test_japones_vertical_le_colunas_da_direita_para_a_esquerda_sem_espaco():
    linhas = [
        _linha("待って！", 410, 188, 450, 380),
        _linha("どこへ行くの", 467, 188, 507, 460),
    ]
    [bloco] = agrupar_em_blocos(linhas, "ja")
    assert bloco.vertical
    assert bloco.texto == "どこへ行くの待って！"


def test_ordem_de_leitura_manga_direita_para_esquerda_e_manhwa_esquerda_para_direita():
    esquerda = _linha("A", 50, 100, 200, 140)
    direita = _linha("B", 600, 110, 750, 150)
    baixo = _linha("C", 300, 600, 450, 640)
    assert [b.texto for b in agrupar_em_blocos([baixo, esquerda, direita], "ja")] == ["B", "A", "C"]
    assert [b.texto for b in agrupar_em_blocos([baixo, esquerda, direita], "ko")] == ["A", "B", "C"]


def test_paginas_altas_sao_lidas_em_faixas_sobrepostas():
    assert faixas_de_leitura(800, 1200) == [(0, 1200)]
    faixas = faixas_de_leitura(720, 6000)
    assert faixas[0][0] == 0 and faixas[-1][1] == 6000
    for (topo_a, base_a), (topo_b, _) in zip(faixas, faixas[1:]):
        assert topo_b < base_a  # há sobreposição entre faixas vizinhas


def test_linha_repetida_na_sobreposicao_fica_uma_vez_so():
    inteira = _linha("Olá de novo", 100, 1500, 400, 1540)
    cortada = _linha("Olá de", 100, 1510, 300, 1540)
    outra = _linha("Outra fala", 100, 1700, 400, 1740)
    assert remover_repetidas([cortada, inteira, outra]) == [inteira, outra]


# ---------- Rotas (com um leitor falso, sem modelos) ----------

def _png(largura, altura):
    buffer = io.BytesIO()
    Image.new("RGB", (largura, altura), "white").save(buffer, format="PNG")
    return buffer.getvalue()


class LeitorFalso:
    def __init__(self):
        self.trava = ocr.leitor.trava
        self.paginas_lidas = 0

    def preparar(self, idioma):
        pass

    def ler_pagina(self, caminho, idioma):
        self.paginas_lidas += 1
        return [
            BlocoDetectado(10, 10, 100, 40, f"fala {self.paginas_lidas}", 0.95, False, [_linha("x", 10, 10, 110, 50)]),
            BlocoDetectado(10, 200, 100, 40, "outra", 0.7, False, []),
        ]

    def ler_regiao(self, caminho, idioma, x, y, largura, altura):
        return BlocoDetectado(x, y, largura, altura, "lido na área", 0.9, False, [])


@pytest.fixture
def leitor_falso(monkeypatch):
    falso = LeitorFalso()
    monkeypatch.setattr("app.services.leitura.leitor", falso)
    monkeypatch.setattr("app.api.textos.leitor", falso)
    return falso


def _esperar(client, tarefa_id):
    for _ in range(200):
        tarefa = client.get(f"/api/tarefas/{tarefa_id}").json()
        if tarefa["estado"] != "em_andamento":
            return tarefa
        time.sleep(0.02)
    raise AssertionError("a tarefa não terminou")


def test_ler_texto_do_capitulo_e_revisar(leitor_falso):
    with TestClient(app) as client:
        obra = client.post("/api/obras", json={"titulo": "OCR"}).json()
        assert obra["idioma_original"] is None
        capitulo = client.post(
            f"/api/obras/{obra['id']}/capitulos",
            files=[("arquivos", (f"{n}.png", _png(300, 400 + n), "image/png")) for n in (1, 2)],
        ).json()
        assert (capitulo["paginas_lidas"], capitulo["total_blocos"]) == (0, 0)

        # Sem idioma escolhido: pede para escolher.
        sem_idioma = client.post(f"/api/capitulos/{capitulo['id']}/ler-texto", json={})
        assert sem_idioma.status_code == 422

        # Com idioma: lê as duas páginas e guarda o idioma na obra.
        tarefa = client.post(f"/api/capitulos/{capitulo['id']}/ler-texto", json={"idioma": "ko"}).json()
        final = _esperar(client, tarefa["tarefa_id"])
        assert final["estado"] == "concluida", final
        assert "4 textos em 2 páginas" in final["etapa"]
        assert client.get(f"/api/obras/{obra['id']}").json()["idioma_original"] == "ko"

        detalhe = client.get(f"/api/capitulos/{capitulo['id']}").json()
        assert (detalhe["paginas_lidas"], detalhe["total_blocos"]) == (2, 4)
        pagina = detalhe["paginas"][0]
        assert pagina["ocr_feito"] is True
        assert [b["ordem"] for b in pagina["blocos"]] == [1, 2]
        assert pagina["blocos"][0]["texto_original"] == "fala 1"

        # Ler de novo sem "refazer" não relê páginas já lidas.
        tarefa = client.post(f"/api/capitulos/{capitulo['id']}/ler-texto", json={}).json()
        assert "já foi lido" in _esperar(client, tarefa["tarefa_id"])["etapa"]
        assert leitor_falso.paginas_lidas == 2

        # Corrigir o texto de um bloco.
        bloco_id = pagina["blocos"][0]["id"]
        corrigido = client.patch(f"/api/blocos/{bloco_id}", json={"texto_original": "  fala certa  "}).json()
        assert (corrigido["texto_original"], corrigido["editado"]) == ("fala certa", True)
        assert client.patch(f"/api/blocos/{bloco_id}", json={"x": 290}).status_code == 422  # passa da borda

        # Adicionar uma área que o OCR deixou passar (entra na ordem certa: no meio).
        novo = client.post(
            f"/api/paginas/{pagina['id']}/blocos", json={"x": 10, "y": 100, "largura": 120, "altura": 50}
        )
        assert novo.status_code == 201, novo.text
        assert (novo.json()["texto_original"], novo.json()["ordem"]) == ("lido na área", 2)
        assert client.post(
            f"/api/paginas/{pagina['id']}/blocos", json={"x": 250, "y": 0, "largura": 100, "altura": 50}
        ).status_code == 422

        # Apagar um bloco renumera os outros.
        client.delete(f"/api/blocos/{bloco_id}")
        blocos = client.get(f"/api/capitulos/{capitulo['id']}").json()["paginas"][0]["blocos"]
        assert [(b["ordem"], b["texto_original"]) for b in blocos] == [(1, "lido na área"), (2, "outra")]

        # Trocar o idioma da obra pela edição da obra.
        assert client.patch(f"/api/obras/{obra['id']}", json={"idioma_original": "ja"}).json()["idioma_original"] == "ja"
        assert client.patch(f"/api/obras/{obra['id']}", json={"idioma_original": "xx"}).status_code == 422


# ---------- OCR de verdade (baixa os modelos na primeira vez) ----------

def test_ocr_real_em_balao_coreano(tmp_path):
    imagem = Image.new("RGB", (900, 700), (250, 248, 245))
    desenho = ImageDraw.Draw(imagem)
    desenho.ellipse((150, 120, 750, 560), fill="white", outline="black", width=4)
    try:
        fonte = ImageFont.truetype("C:/Windows/Fonts/malgun.ttf", 40)
    except OSError:
        pytest.skip("fonte coreana não disponível")
    for y, texto in ((280, "안녕하세요!"), (340, "오늘 정말 좋은 날이야.")):
        largura = desenho.textlength(texto, font=fonte)
        desenho.text(((900 - largura) / 2, y), texto, font=fonte, fill="black")
    caminho = tmp_path / "balao.png"
    imagem.save(caminho)

    leitor = ocr.LeitorDeTexto()
    try:
        leitor.preparar("ko")
    except Exception as erro:  # sem internet na primeira vez
        pytest.skip(f"modelos indisponíveis: {erro}")
    blocos = leitor.ler_pagina(caminho, "ko")
    assert len(blocos) == 1
    assert blocos[0].texto.replace(" ", "") == "안녕하세요!오늘정말좋은날이야."

import io
import time
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.main import app
from app.pipeline import ocr
from app.pipeline.ocr import (
    BlocoDetectado,
    Linha,
    agrupar_em_blocos,
    ampliacao,
    faixas_de_leitura,
    juntar_leituras,
    pode_ter_perdido_linhas,
    remover_repetidas,
)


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


# ---------- Texto inclinado e palavras em pé ----------

def test_linhas_inclinadas_nao_passam_por_repetidas():
    # Tira real: o retângulo em volta da segunda linha cobre quase toda a primeira, e metade da fala sumia.
    primeira = Linha("You're a disgrace to", 0.97, [[60, 200], [420, 80], [432, 116], [72, 236]])
    segunda = Linha("the royal family!", 0.97, [[90, 238], [400, 134], [412, 170], [102, 274]])
    outra_faixa = Linha("the royal family", 0.95, [[92, 240], [398, 136], [410, 172], [104, 276]])
    assert remover_repetidas([primeira, outra_faixa, segunda]) == [primeira, segunda]
    # Só vale a pena ler de novo a tira que tem linhas assim.
    assert pode_ter_perdido_linhas(primeira)
    assert not pode_ter_perdido_linhas(_linha("GIVE IT BACK!", 60, 200, 420, 236))
    assert not pode_ter_perdido_linhas(Linha("?!", 0.9, primeira.caixa))


class MotorFalso:
    """No lugar do RapidOCR: acha uma caixa e lê `de_cima`; num recorte já pronto, lê `de_baixo`."""

    def __init__(self, caixa, de_cima, de_baixo):
        self.caixa, self.de_cima, self.de_baixo, self.recortes = caixa, de_cima, de_baixo, []

    def __call__(self, imagem, use_det):
        if not use_det:
            self.recortes.append(imagem)
        texto, confianca = self.de_cima if use_det else self.de_baixo
        return SimpleNamespace(boxes=np.array([self.caixa]) if use_det else None, txts=(texto,), scores=(confianca,))


def test_palavra_escrita_de_baixo_para_cima(monkeypatch):
    deitada = Image.new("RGB", (120, 40), "white")
    ImageDraw.Draw(deitada).text((8, 4), "slurp", font=ImageFont.load_default(28), fill="black")
    pagina = Image.new("RGB", (300, 400), "white")
    pagina.paste(deitada.transpose(Image.Transpose.ROTATE_90), (100, 200))  # sobe a página
    em_pe = [[100, 200], [140, 200], [140, 320], [100, 320]]

    def ler(de_cima, de_baixo, idioma="en"):
        leitor, motor = ocr.LeitorDeTexto(), MotorFalso(em_pe, de_cima, de_baixo)
        monkeypatch.setattr(leitor, "_obter_motor", lambda idioma: motor)
        return leitor._ler_linhas(pagina, idioma, (0, 1000)), motor.recortes

    [linha], [recorte] = ler(("dnjus", 0.71), ("slurp", 0.97))
    assert (linha.texto, linha.direcao) == ("slurp", -90) and (linha.x0, linha.y0) == (100, 1200)
    diferenca = [np.abs(np.asarray(i.convert("L"), int) - np.asarray(deitada.convert("L"), int)).mean() for i in (recorte, recorte.rotate(180))]
    assert diferenca[0] < 15 and diferenca[1] > 30  # o recorte veio deitado, e não de cabeça para baixo
    [linha], _ = ler(("SLURP", 0.95), ("dHNTS", 0.6))  # de cima para baixo mesmo
    assert (linha.texto, linha.direcao) == ("SLURP", 90)
    assert ler(("SLURP", 0.99), ("x", 1.0))[1] == []  # já lida bem: nem tenta
    assert ler(("ドキドキ", 0.8), ("x", 1.0), "ja")[1] == []  # coluna de letras direitas
    assert ler(("rabisco", 0.3), ("x", 0.4))[0] == []


def test_ordem_das_palavras_em_pe():
    def em_pe(texto, x, sobe):
        caixa = [[x, 100], [x + 30, 100], [x + 30, 220], [x, 220]]
        return Linha(texto, 0.98, caixa[2:] + caixa[:2] if sobe else caixa)

    [subindo] = agrupar_em_blocos([em_pe("two", 134, True), em_pe("one", 100, True)], "en")
    [descendo] = agrupar_em_blocos([em_pe("two", 100, False), em_pe("one", 134, False)], "en")
    assert subindo.texto == descendo.texto == "one two"


def test_a_leitura_ampliada_diz_o_sentido_da_palavra():
    normal = _linha("dnjus", 100, 200, 140, 320, 0.7)
    certa = Linha("slurp", 0.97, [[141, 321], [99, 321], [99, 199], [141, 199]])
    [linha] = juntar_leituras([normal], [certa], "en")
    assert (linha.texto, linha.direcao) == ("slurp", -90) and (linha.x0, linha.y1) == (100, 320)


# ---------- Leitura dupla (página de mangá, letra miúda) ----------

def test_a_pagina_ampliada_completa_a_leitura():
    # Num balão de verdade, com letra miúda, o leitor pulou a segunda linha e leu torto a terceira.
    normal = [
        _linha("I WAS TRANSFERRED", 126, 190, 252, 210), _linha("RELATI0NS DEPAR", 129, 216, 250, 239, 0.8),
        _linha("HURRAAAH!", 260, 1200, 560, 1330, 0.95),
    ]
    ampliada = [
        _linha("I WAS TRANSFERRED", 127, 192, 252, 208), _linha("FROM THE PUBLIC", 135, 204, 246, 222),
        _linha("RELATIONS DEPART-", 129, 218, 250, 236), _linha("HURRA", 262, 1210, 430, 1330),  # o som grande saiu cortado
        _linha("wwwwwwwwwwwwwwyw", 0, 20, 400, 40, 0.79),  # um ziguezague do desenho
    ]
    for leituras in ((normal, ampliada), (ampliada, normal)):
        textos = [b.texto for b in agrupar_em_blocos(juntar_leituras(*leituras, "en"), "en") if "w" not in b.texto]
        assert textos == ["I WAS TRANSFERRED FROM THE PUBLIC RELATIONS DEPART-", "HURRAAAH!"]
    assert not any("w" in l.texto for l in juntar_leituras(normal, ampliada, "en"))


def test_duas_linhas_lidas_como_uma_saem():
    certas = [
        _linha("IT'S SAID THAT", 58, 1339, 148, 1358), _linha("THE SALES DE-", 58, 1353, 147, 1373),
        _linha("PARTMENT IS", 60, 1366, 145, 1387),
    ]
    torta = _linha("T'S", 54, 1336, 89, 1376, 0.68)
    assert juntar_leituras([torta], certas, "en") == juntar_leituras(certas, [torta], "en") == certas
    assert juntar_leituras([torta, certas[0]], certas, "en") == certas


def test_a_caixa_e_a_da_leitura_normal():
    # Na página ampliada a caixa de "happening!!" saiu bem mais alta, e o balão se dividia em dois.
    normal = [_linha("That is n0t", 497, 1312, 657, 1357, 0.95), _linha("happenin9!!", 495, 1351, 656, 1407, 0.9)]
    ampliada = [_linha("That is not", 496, 1312, 658, 1358), _linha("happening!!", 489, 1340, 664, 1415)]
    [balao] = agrupar_em_blocos(juntar_leituras(normal, ampliada, "en"), "en")
    assert balao.texto == "That is not happening!!"
    # A não ser que a normal só tenha pegado um pedaço da linha.
    [linha] = juntar_leituras([_linha("THE SALES", 60, 10, 145, 30)], [_linha("THE SALES DEPARTMENT", 60, 10, 240, 30)], "en")
    assert (linha.texto, linha.x1) == ("THE SALES DEPARTMENT", 240)


def test_duas_linhas_grudadas_sao_relidas_de_perto(monkeypatch):
    # Página real: a caixa de "EVERYONE" tinha a altura de duas linhas, e "IN THE DE-" sumia da fala.
    grossa, embaixo = _linha("EVERYONE", 110, 343, 207, 401, 0.66), _linha("PARTMENT", 117, 383, 201, 410)
    de_perto = [_linha("EVERYONE", 40, 40, 236, 90), _linha("IN THE DE-", 44, 84, 230, 128), _linha("PARTMENT", 54, 122, 222, 172)]
    motor, vistos = ocr.LeitorDeTexto(), []
    monkeypatch.setattr(motor, "_ler_linhas", lambda imagem, idioma: vistos.append(imagem.size) or de_perto)
    pagina = Image.new("RGB", (800, 1200))
    novas = motor._separar_grudadas(pagina, grossa, [grossa, embaixo], "en")
    assert vistos == [(2 * 137, 2 * 98)]
    [balao] = agrupar_em_blocos([*novas, embaixo], "en")
    assert balao.texto == "EVERYONE IN THE DE- PARTMENT"
    assert motor._separar_grudadas(pagina, embaixo, [grossa, embaixo], "en") == [embaixo] and len(vistos) == 1
    de_perto[1:] = []  # de perto também só se lê uma linha: é um som desenhado
    assert motor._separar_grudadas(pagina, grossa, [grossa, embaixo], "en") == [grossa]


def test_quanto_ampliar():
    assert ampliacao([_linha("LETRA MIÚDA", 0, 0, 100, 24)]) == 2.0
    assert ampliacao([_linha("LETRA COMUM", 0, 0, 100, 40)]) == 1.4
    assert ampliacao([_linha("LETRA GRANDE", 0, 0, 200, 52), _linha("a", 0, 90, 9, 99)]) == 1.0
    assert ampliacao([]) == 1.0


def test_uma_linha_mal_lida_nao_faz_do_balao_um_desenho():
    [balao] = agrupar_em_blocos([_linha("YOu", 0, 0, 40, 20, 0.62), _linha("DON'T HAVE TO WORRY.", 0, 22, 200, 42)], "en")
    assert balao.confianca > 0.9
    [rabisco] = agrupar_em_blocos([_linha("iutipe", 0, 0, 60, 20, 0.62), _linha("opio te Knni", 0, 22, 100, 42, 0.8)], "en")
    assert rabisco.confianca == 0.62


def test_caixas_vizinhas_quase_encostadas():
    esquerda = [("EVERY", 90, 724, 140), ("THREE", 90, 743, 139), ("STEPS YOU", 71, 755, 160), ("IS A HAND-", 73, 791, 155),
                ("SOME MAN!", 72, 808, 155)]
    direita = [("I REALIZED WHEN", 160, 676, 284), ("I TRANSFERRED", 163, 693, 282), ("THAT AMONG THE", 162, 709, 285),
               ("MOST HANDSOME", 161, 725, 285), ("GROUP OF MEN,", 163, 741, 282), ("OFFICE WORKERS", 161, 759, 283)]
    atravessou = _linha("TAKE THERE ARE MY FAVORITE.", 72, 773, 287, 796)
    linhas = [_linha(t, x0, y0, x1, y0 + 23) for t, x0, y0, x1 in (*esquerda, *direita)]
    assert {b.texto for b in agrupar_em_blocos([*linhas, atravessou], "en")} == {
        "EVERY THREE STEPS YOU TAKE THERE IS A HAND- SOME MAN!",
        "I REALIZED WHEN I TRANSFERRED THAT AMONG THE MOST HANDSOME GROUP OF MEN, OFFICE WORKERS ARE MY FAVORITE.",
    }
    # "A POPULAR GAME" passa 8 pontos para o lado do outro balão: a linha é inteira do balão dela.
    esquerda = [("IF I", 190, 141, 226), ("REJECTED", 177, 163, 237), ("THEM,", 186, 182, 226), ("THEY'D", 184, 202, 229),
                ("CURSE ME", 176, 221, 238)]
    direita = [("CLASS, CONFESS-", 236, 89, 358), ("ING AND FLIRTING", 237, 113, 359), ("WITH ME BECAME", 237, 140, 358),
               ("A POPULAR GAME", 230, 163, 359), ("WHEN I WAS A", 245, 190, 351), ("STUDENT.", 262, 214, 331)]
    linhas = [_linha(t, x0, y0, x1, y0 + 23) for t, x0, y0, x1 in (*esquerda, *direita)]
    assert {b.texto for b in agrupar_em_blocos(linhas, "en")} == {
        "IF I REJECTED THEM, THEY'D CURSE ME",
        "CLASS, CONFESS- ING AND FLIRTING WITH ME BECAME A POPULAR GAME WHEN I WAS A STUDENT.",
    }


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

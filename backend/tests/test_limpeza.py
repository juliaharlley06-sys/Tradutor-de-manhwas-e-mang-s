"""Testes da limpeza das páginas (apagar o texto original)."""

import io
import json
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Bloco, Pagina
from app.pipeline import limpeza as motor
from app.pipeline.insercao import FONTES

MODELO_REAL = Path(__file__).resolve().parents[2] / "data" / "modelos" / "lama-manga-onnx-dynamic"


def _caixa(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _pagina_de_teste() -> Image.Image:
    """Página 400×600: balão branco com texto em cima, e embaixo texto sobre um fundo com listras."""
    imagem = Image.new("RGB", (400, 600), (235, 225, 210))
    desenho = ImageDraw.Draw(imagem)
    desenho.ellipse((40, 30, 360, 250), fill="white", outline="black", width=4)
    desenho.rectangle((130, 110, 270, 130), fill="black")  # "linha de texto" 1
    desenho.rectangle((150, 145, 250, 165), fill="black")  # "linha de texto" 2
    for x in range(0, 400, 12):  # listras (fundo que não é liso)
        desenho.rectangle((x, 380, x + 5, 600), fill=(90, 120, 200))
    desenho.rectangle((120, 470, 280, 500), fill="white")  # texto sobre o desenho
    desenho.rectangle((10, 300, 30, 320), fill=(200, 0, 0))  # "desenho" lido por engano
    return imagem


AREA_BALAO = motor.AreaDeTexto(130, 110, 141, 56, [_caixa(130, 110, 270, 130), _caixa(150, 145, 250, 165)])
AREA_LISTRAS = motor.AreaDeTexto(120, 470, 161, 31, [_caixa(120, 470, 280, 500)])


class ReconstrutorFalso:
    """Faz o papel do LaMa com o inpaint simples do OpenCV (rápido e sem download)."""

    def __init__(self):
        self.trava = threading.Lock()
        self.chamadas = 0
        self.carregado = False

    def baixar(self, ao_avisar):
        ao_avisar("Baixando o modelo de limpeza…")

    def carregar(self):
        self.carregado = True

    def descarregar(self):
        self.carregado = False

    def reconstruir(self, recorte, mascara):
        self.chamadas += 1
        return cv2.inpaint(recorte, mascara, 5, cv2.INPAINT_TELEA)


@pytest.fixture
def reconstrutor_falso(monkeypatch):
    falso = ReconstrutorFalso()
    monkeypatch.setattr(motor, "reconstrutor", falso)
    return falso


# ---------- Regras ----------

@pytest.mark.parametrize(
    ("texto", "confianca", "editado", "esperado"),
    [
        ("B-BUT WHY...!?!", 0.81, False, False),
        ("...", 0.95, False, False),  # balão de silêncio é fala
        ("え？", 0.9, False, False),
        ("NO.", 0.9, False, False),
        ("公", 0.8, False, True),
        ("ju", 0.9, False, True),
        ("AV", 0.9, False, True),
        ("000", 0.95, False, True),
        ("**** * * *", 0.9, False, True),
        ("HELLO THERE", 0.5, False, True),  # confiança baixa
        ("公", 0.5, True, False),  # a usuária confirmou: é texto
    ],
)
def test_parece_desenho(texto, confianca, editado, esperado):
    assert motor.parece_desenho(texto, confianca, editado) is esperado


def test_escolha_da_usuaria_vale_mais_que_o_automatico():
    assert motor.sera_apagado(None, "公", 0.8, False) is False
    assert motor.sera_apagado(True, "公", 0.8, False) is True
    assert motor.sera_apagado(False, "HELLO", 0.99, False) is False


# ---------- Motor ----------

def test_limpar_pagina_balao_liso_e_texto_sobre_desenho(tmp_path, reconstrutor_falso):
    caminho = tmp_path / "pagina.png"
    _pagina_de_teste().save(caminho)
    original = np.array(Image.open(caminho).convert("RGB"))

    resultado = motor.limpar_pagina(caminho, [AREA_BALAO, AREA_LISTRAS])
    limpo = np.array(resultado.imagem)
    assert (resultado.lisas, resultado.reconstruidas) == (1, 1)
    assert reconstrutor_falso.chamadas == 1  # só o texto sobre o desenho precisou do "LaMa"

    # O balão ficou branco onde estava o texto, e o contorno do balão continua lá.
    assert limpo[105:170, 125:275].min() >= 245
    assert (limpo[30:34, 190:210] < 60).any()
    # O texto branco sobre as listras sumiu (não sobra uma faixa branca inteira).
    assert (limpo[475:495, 125:275] < 200).any(axis=2).mean() > 0.3
    # Longe do texto, nada mudou (o "desenho" vermelho e o resto da página).
    np.testing.assert_array_equal(limpo[300:321, 10:31], original[300:321, 10:31])
    np.testing.assert_array_equal(limpo[260:370], original[260:370])
    # O arquivo original não foi tocado.
    np.testing.assert_array_equal(np.array(Image.open(caminho).convert("RGB")), original)


def _reticula(tamanho: tuple[int, int]) -> Image.Image:
    fundo = Image.new("L", tamanho, 200)
    for y in range(0, tamanho[1], 6):
        for x in range(y % 12 // 2, tamanho[0], 6):
            fundo.paste(90, (x, y, x + 3, y + 3))
    return fundo.convert("RGB")


def _escrever(imagem: Image.Image, texto: str, x: int, y: int, **estilo) -> motor.AreaDeTexto:
    """Escreve o texto e devolve a área que o OCR leria (a caixa justa da linha)."""
    fonte = ImageFont.truetype(str(FONTES["normal"]), 30)
    desenho = ImageDraw.Draw(imagem)
    x0, y0, x1, y1 = map(int, desenho.textbbox((x, y), texto, font=fonte))
    desenho.text((x, y), texto, font=fonte, fill=(0, 0, 0), **estilo)
    return motor.AreaDeTexto(x0, y0, x1 - x0, y1 - y0, [_caixa(x0, y0, x1, y1)])


def test_balao_pequeno_continua_inteiro(tmp_path, reconstrutor_falso):
    """O texto quase enche o balão: só as letras somem, e a borda fica igual (antes o balão era reconstruído)."""
    vazia = _reticula((300, 200))
    ImageDraw.Draw(vazia).rounded_rectangle((92, 70, 212, 122), 14, fill=(255, 255, 255), outline=(0, 0, 0), width=3)
    cheia = vazia.copy()
    area = _escrever(cheia, "COUGH", 102, 78)
    cheia.save(tmp_path / "p.png")
    resultado = motor.limpar_pagina(tmp_path / "p.png", [area])
    assert (resultado.lisas, resultado.reconstruidas) == (1, 0)
    assert np.abs(np.asarray(resultado.imagem).astype(int) - np.asarray(vazia).astype(int)).max() <= 4


def test_texto_em_cima_do_desenho_continua_sendo_reconstruido(tmp_path, reconstrutor_falso):
    reticula = _reticula((300, 200))
    com_contorno = Image.new("RGB", (300, 200), (255, 255, 255))
    for x in range(0, 300, 9):  # fios de cabelo
        ImageDraw.Draw(com_contorno).line((x, 0, x + 40, 200), fill=(20, 20, 20), width=3)
    grosso = {"stroke_width": 4, "stroke_fill": (255, 255, 255)}  # o contorno branco emendado parece um balão
    for pagina, estilo in (
        (reticula, {}), (com_contorno, {"stroke_width": 3, "stroke_fill": (255, 255, 255)}), (_reticula((300, 200)), grosso)
    ):
        area = _escrever(pagina, "SLIDE", 100, 80, **estilo)
        pagina.save(tmp_path / "p.png")
        assert motor.limpar_pagina(tmp_path / "p.png", [area]).reconstruidas == 1


def _balao_justo(texto: str) -> tuple[Image.Image, Image.Image, motor.AreaDeTexto]:
    """(vazia, com o texto, área): balão alto e branco em cima da retícula, com o texto encostado nas duas bordas."""
    area = _escrever(Image.new("RGB", (300, 420)), texto, 100, 190)
    vazia = _reticula((300, 420))
    lados = (area.x - 3, 40, area.x + area.largura + 1, 380)
    ImageDraw.Draw(vazia).rounded_rectangle(lados, 20, fill=(255, 255, 255), outline=(0, 0, 0), width=4)
    cheia = vazia.copy()
    return vazia, cheia, _escrever(cheia, texto, 100, 190)


@pytest.mark.parametrize(("texto", "resto"), [("TREAT", 12), ("TOGO", 45)])  # o miolo do "O" também some
def test_letra_encostada_na_borda_do_balao(tmp_path, reconstrutor_falso, texto, resto):
    """O reconstrutor via a borda e o desenho dos dois lados, e continuava o desenho por dentro do balão branco."""
    vazia, cheia, area = _balao_justo(texto)
    cheia.save(tmp_path / "p.png")
    resultado = motor.limpar_pagina(tmp_path / "p.png", [area])
    assert (resultado.lisas, resultado.reconstruidas) == (1, 0)
    diferenca = np.abs(np.asarray(resultado.imagem).astype(int) - np.asarray(vazia).astype(int)).max(axis=2)
    assert (diferenca > 40).sum() <= resto  # só o encontro da letra com a borda (as letras têm mais de 600 pontos)


def test_palavra_do_lado_de_fora_do_balao_nao_fica_na_pagina(tmp_path, reconstrutor_falso):
    """Um som lido junto com a fala: apagar só as letras de dentro do balão o deixaria em inglês."""
    _, cheia, fala = _balao_justo("TREATMENT")
    linhas = [*fala.linhas, *_escrever(cheia, "HA", 40, fala.y + 62).linhas]
    for y in (fala.y + 34, fala.y - 50):
        linhas += _escrever(cheia, "TREATED", fala.x + 14, y).linhas
    xs, ys = np.array(linhas).reshape(-1, 2).T
    area = motor.AreaDeTexto(int(xs.min()), int(ys.min()), int(np.ptp(xs)), int(np.ptp(ys)), linhas)
    cheia.save(tmp_path / "p.png")
    assert motor.limpar_pagina(tmp_path / "p.png", [area]).reconstruidas == 1


@pytest.mark.parametrize("desenho", ["traço atrás", "traço ao lado", "pontinhos"])
def test_desenho_junto_do_texto_continua_sendo_reconstruido(tmp_path, reconstrutor_falso, desenho):
    """Papel fechado também pode ser desenho (uma roupa): o traço que passa atrás do texto não pode ser cortado."""
    _, cheia, area = _balao_justo("TREAT")
    x0, y0, pe = area.x, area.y, area.y + area.altura
    traco = ImageDraw.Draw(cheia)
    if desenho == "traço atrás":
        traco.line((x0 + 20, y0 - 80, x0 + 60, pe + 80), fill=(0, 0, 0), width=2)
    elif desenho == "traço ao lado":
        traco.line((x0 + 15, pe + 9, x0 + 75, pe + 9), fill=(0, 0, 0), width=2)
    else:
        for x in range(x0 + 8, x0 + area.largura - 10, 7):
            for y in (y0 - 9, pe + 7):
                traco.rectangle((x, y, x + 2, y + 2), fill=(0, 0, 0))
    cheia.save(tmp_path / "p.png")
    assert motor.limpar_pagina(tmp_path / "p.png", [area]).reconstruidas == 1


def test_rabisco_ao_lado_do_som_apagado_fica_inteiro(tmp_path, reconstrutor_falso):
    """A máscara de um som em cima do desenho tem folga, e comia o rabisco logo abaixo, que continua na página."""
    pagina = _reticula((300, 200))
    som = _escrever(pagina, "CRUNCH", 90, 60)
    x0, y0, x1, y1 = 100, som.y + som.altura + 3, 150, som.y + som.altura + 15
    ImageDraw.Draw(pagina).arc((x0, y0, x1, y1), 180, 360, fill=(40, 40, 40), width=2)
    pagina.save(tmp_path / "p.png")
    rabisco = motor.AreaDeTexto(x0, y0, x1 - x0, y1 - y0, [_caixa(x0, y0, x1, y1)])

    def mudou(area: motor.AreaDeTexto, **opcoes) -> bool:
        limpa = np.asarray(motor.limpar_pagina(tmp_path / "p.png", [som], **opcoes).imagem)
        onde = np.s_[area.y : area.y + area.altura, area.x : area.x + area.largura]
        return bool((limpa[onde] != np.asarray(pagina)[onde]).any())

    assert mudou(rabisco) and not mudou(rabisco, ficam=[rabisco])
    assert mudou(som, ficam=[rabisco])


def test_fundo_com_degrade_vira_degrade_sem_mancha():
    xs = np.linspace(180, 240, 200, dtype=np.float32)
    fundo = np.repeat(np.repeat(xs[None, :, None], 120, axis=0), 3, axis=2).astype(np.uint8)
    com_texto = fundo.copy()
    com_texto[50:70, 60:140] = 0
    mascara = np.zeros((120, 200), np.uint8)
    mascara[45:75, 55:145] = 255
    assert motor.cor_do_fundo_liso(com_texto, mascara) is not None
    novo = motor.preencher_fundo_liso(com_texto, mascara)
    assert np.abs(novo.astype(int) - fundo.astype(int)).max() <= 2


def test_reconstruir_espelha_a_mascara_junto_com_a_imagem():
    """Perto da borda da página, a área completada (múltiplo de 8) não pode mostrar texto ao modelo."""
    recebido = {}

    class SessaoFalsa:
        def run(self, _saidas, entradas):
            recebido.update(entradas)
            return [entradas["image"]]

    reconstrutor = motor.Reconstrutor()
    reconstrutor._sessao = SessaoFalsa()
    recorte = np.full((30, 45, 3), 255, np.uint8)
    mascara = np.zeros((30, 45), np.uint8)
    mascara[:, 40:] = 255  # texto encostado na borda direita
    saida = reconstrutor.reconstruir(recorte, mascara)
    assert saida.shape == recorte.shape
    assert recebido["image"].shape == (1, 3, 32, 48)
    assert recebido["mask"][0, 0, :, 45:].min() == 1  # a parte espelhada também é "buraco"


@pytest.mark.skipif(not (MODELO_REAL / motor.ARQUIVO).exists(), reason="modelo de limpeza não baixado")
def test_lama_de_verdade(tmp_path, monkeypatch):
    monkeypatch.setattr(motor, "PASTA", MODELO_REAL)
    reconstrutor = motor.Reconstrutor()
    monkeypatch.setattr(motor, "reconstrutor", reconstrutor)
    reconstrutor.carregar()
    caminho = tmp_path / "pagina.png"
    _pagina_de_teste().save(caminho)
    limpo = np.array(motor.limpar_pagina(caminho, [AREA_LISTRAS]).imagem)
    # A faixa branca virou listras de novo: tem azul no meio dela.
    regiao = limpo[475:495, 125:275].astype(int)
    assert ((regiao[..., 2] - regiao[..., 0]) > 60).mean() > 0.2


# ---------- Fluxo pela API ----------

def _esperar(client, tarefa_id):
    for _ in range(300):
        tarefa = client.get(f"/api/tarefas/{tarefa_id}").json()
        if tarefa["estado"] != "em_andamento":
            return tarefa
        time.sleep(0.02)
    raise AssertionError("a tarefa não terminou")


def test_limpar_capitulo_pela_api(reconstrutor_falso):
    buffer = io.BytesIO()
    _pagina_de_teste().save(buffer, format="PNG")
    with TestClient(app) as client:
        obra = client.post("/api/obras", json={"titulo": "Limpeza", "idioma_original": "en"}).json()
        cap = client.post(
            f"/api/obras/{obra['id']}/capitulos",
            files=[("arquivos", (f"{n}.png", buffer.getvalue(), "image/png")) for n in (1, 2)],
        ).json()
        p1, p2 = client.get(f"/api/capitulos/{cap['id']}").json()["paginas"]

        # Sem texto lido, não há o que limpar.
        tarefa = _esperar(client, client.post(f"/api/capitulos/{cap['id']}/limpar", json={}).json()["tarefa_id"])
        assert (tarefa["estado"], tarefa["erro"]) == ("erro", "Leia o texto do capítulo antes de limpar.")

        with SessionLocal() as db:
            linhas = json.dumps([{"texto": "x", "confianca": 1, "caixa": c} for c in AREA_BALAO.linhas])
            db.add(Bloco(pagina_id=p1["id"], ordem=1, x=130, y=110, largura=141, altura=56,
                         texto_original="HELLO THERE!", confianca=0.98, linhas_json=linhas))
            ruido = Bloco(pagina_id=p1["id"], ordem=2, x=10, y=300, largura=21, altura=21,
                          texto_original="公", confianca=0.8)
            db.add(ruido)
            for pid in (p1["id"], p2["id"]):  # p2: lida, mas sem nenhum texto
                db.get(Pagina, pid).ocr_feito_em = datetime.now()
            db.commit()
            ruido_id = ruido.id

        pagina = client.get(f"/api/capitulos/{cap['id']}").json()["paginas"][0]
        assert pagina["limpeza"] == "nao_feita" and pagina["imagem_limpa_url"] is None
        blocos = {b["texto_original"]: b for b in pagina["blocos"]}
        assert blocos["公"]["parece_desenho"] is True and blocos["公"]["sera_apagado"] is False
        assert blocos["HELLO THERE!"]["sera_apagado"] is True
        assert client.get(f"/api/paginas/{p1['id']}/imagem?versao=limpa").status_code == 404

        tarefa = _esperar(client, client.post(f"/api/capitulos/{cap['id']}/limpar", json={}).json()["tarefa_id"])
        assert tarefa["estado"] == "concluida", tarefa
        assert "Apaguei 1 texto em 2 páginas" in tarefa["etapa"]
        assert reconstrutor_falso.carregado is False  # liberou a memória

        detalhe = client.get(f"/api/capitulos/{cap['id']}").json()
        assert detalhe["paginas_limpas"] == 2
        pagina, pagina2 = detalhe["paginas"]
        assert pagina["limpeza"] == "feita" and "versao=limpa" in pagina["imagem_limpa_url"]

        limpa = np.array(Image.open(io.BytesIO(client.get(pagina["imagem_limpa_url"]).content)).convert("RGB"))
        assert limpa[105:170, 125:275].min() >= 245  # texto apagado
        assert tuple(limpa[310, 20]) == (200, 0, 0)  # o "desenho" ficou
        # O original continua igual, byte a byte.
        assert client.get(pagina["imagem_url"]).content == buffer.getvalue()
        # Página sem texto: a versão limpa é o próprio original.
        assert client.get(pagina2["imagem_limpa_url"]).content == buffer.getvalue()

        # Sem refazer, não limpa de novo.
        tarefa = _esperar(client, client.post(f"/api/capitulos/{cap['id']}/limpar", json={}).json()["tarefa_id"])
        assert "já estão limpas" in tarefa["etapa"]

        # Mandar apagar o "desenho" deixa a limpeza da página desatualizada…
        bloco = client.patch(f"/api/blocos/{ruido_id}", json={"apagar": "sim"}).json()
        assert (bloco["apagar"], bloco["sera_apagado"]) == (True, True)
        detalhe = client.get(f"/api/capitulos/{cap['id']}").json()
        assert detalhe["paginas"][0]["limpeza"] == "desatualizada" and detalhe["paginas_limpas"] == 1
        # …e limpar só aquela página resolve.
        tarefa = _esperar(client, client.post(f"/api/paginas/{p1['id']}/limpar").json()["tarefa_id"])
        assert tarefa["estado"] == "concluida"
        pagina = client.get(f"/api/capitulos/{cap['id']}").json()["paginas"][0]
        assert pagina["limpeza"] == "feita"
        limpa = np.array(Image.open(io.BytesIO(client.get(pagina["imagem_limpa_url"]).content)).convert("RGB"))
        assert tuple(limpa[310, 20]) != (200, 0, 0)

        # Corrigir só a tradução não desatualiza a limpeza.
        client.patch(f"/api/blocos/{ruido_id}", json={"traducao": "Público"})
        assert client.get(f"/api/capitulos/{cap['id']}").json()["paginas"][0]["limpeza"] == "feita"
        assert client.patch(f"/api/blocos/{ruido_id}", json={"apagar": "talvez"}).status_code == 422


def test_pagina_que_muda_de_lugar_leva_as_imagens_dela(reconstrutor_falso):
    """A limpa se chama como a original: pelo lugar, uma página gravaria por cima da limpa de outra."""
    with TestClient(app) as client:
        obra = client.post("/api/obras", json={"titulo": "Trocadas", "idioma_original": "en"}).json()
        arquivos = []
        for n, cor in enumerate(((250, 240, 200), (200, 240, 250)), 1):
            buffer = io.BytesIO()
            Image.new("RGB", (400, 300), cor).save(buffer, format="PNG")
            arquivos.append(("arquivos", (f"{n}.png", buffer.getvalue(), "image/png")))
        cap = client.post(f"/api/obras/{obra['id']}/capitulos", files=arquivos).json()["id"]
        p1, p2 = (p["id"] for p in client.get(f"/api/capitulos/{cap}").json()["paginas"])

        def limpar(pagina_id):
            with SessionLocal() as db:
                db.add(Bloco(pagina_id=pagina_id, ordem=1, x=50, y=50, largura=100, altura=30,
                             texto_original="HELLO THERE!", confianca=0.98))
                db.get(Pagina, pagina_id).ocr_feito_em = datetime.now()
                db.commit()
            assert _esperar(client, client.post(f"/api/paginas/{pagina_id}/limpar").json()["tarefa_id"])["estado"] == "concluida"

        limpar(p1)
        assert client.put(f"/api/capitulos/{cap}/paginas", json={"pagina_ids": [p2, p1]}).status_code == 200
        limpar(p2)
        paginas = client.get(f"/api/capitulos/{cap}").json()["paginas"]
        cores = [Image.open(io.BytesIO(client.get(p["imagem_limpa_url"]).content)).getpixel((390, 290)) for p in paginas]
        assert [p["id"] for p in paginas] == [p2, p1] and cores == [(200, 240, 250), (250, 240, 200)]


def _tira_com_anuncio(tmp_path):
    """Tira branca: quadro da história (y 20–380), espaço branco, painel de anúncio (y 420–700)."""
    rng = np.random.default_rng(1)
    pixels = np.full((760, 300, 3), 255, np.uint8)
    pixels[20:380] = rng.integers(60, 200, (360, 300, 3), dtype=np.uint8)
    pixels[420:700] = rng.integers(0, 60, (280, 300, 3), dtype=np.uint8)
    caminho = tmp_path / "tira.png"
    Image.fromarray(pixels).save(caminho)
    return caminho, pixels


def test_painel_de_anuncio_some_inteiro(tmp_path):
    from app.pipeline.limpeza import AreaDeTexto, limpar_pagina

    caminho, original = _tira_com_anuncio(tmp_path)
    anuncio = AreaDeTexto(40, 500, 200, 40, marca_dagua=True)
    resultado = limpar_pagina(caminho, [anuncio], usar_lama=False, anuncios=[anuncio])
    novo = np.array(resultado.imagem)
    assert resultado.paineis == 1
    assert (novo[420:700] == 255).all()  # o painel virou fundo branco
    assert (novo[20:380] == original[20:380]).all()  # a história não mudou


def test_painel_com_texto_da_historia_nao_some(tmp_path):
    from app.pipeline.limpeza import AreaDeTexto, limpar_pagina

    caminho, original = _tira_com_anuncio(tmp_path)
    anuncio = AreaDeTexto(40, 500, 200, 40, marca_dagua=True)
    resultado = limpar_pagina(caminho, [anuncio], usar_lama=False, anuncios=[anuncio], protegidas=[(600, 640)])
    novo = np.array(resultado.imagem)
    assert resultado.paineis == 0
    assert (novo[650:700] == original[650:700]).all()  # só o texto do anúncio foi apagado

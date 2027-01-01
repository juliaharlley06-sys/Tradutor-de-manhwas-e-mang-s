"""A ordem das páginas de um capítulo (pipeline/ordem_paginas.py e services/ordem_paginas.py) e as imagens das pontas que não
são da história (propaganda.tirar_as_das_pontas). Tudo com imagens e nomes inventados."""

import io
import json
import zipfile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Bloco, Capitulo, Pagina
from app.pipeline import ordem_paginas as ordem
from app.pipeline.importacao import PaginaExtraida, extrair_paginas, ordem_natural
from app.services import apagados, manutencao, ordem_paginas, propaganda
from app.services.configuracoes import marcar_versao_feita


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _chegam(nomes: list[str], salvas: list[str] = (), iguais: dict[str, str] | None = None, formas: dict | None = None):
    """Os arquivos chegam ao app (na ordem natural dos nomes). Devolve os nomes na ordem das páginas e o que se sabe."""
    arquivos = []
    for nome in sorted(nomes, key=ordem_natural):
        largura, altura = (formas or {}).get(nome, (700, 1000))
        arquivos.append(PaginaExtraida((iguais or {}).get(nome, nome).encode(), ".png", largura, altura, nome))
    paginas, sabe = ordem.ao_chegar(arquivos, salvas)
    return [p.nome for p in paginas], sabe


# ---------- Os nomes dos arquivos ----------

@pytest.mark.parametrize(
    "modelo",
    ["{}.jpg", "{:03}.jpg", "Cap 12 - {:02}.png", "12-{}.webp", "pasta/ch12_{:03}_final.jpg", "{}-9f8a3c.png", "pagina {} de 30.png"],
)
def test_numeros_nos_nomes(modelo):
    nomes = [modelo.format(n) for n in range(1, 13)]
    assert _chegam(nomes) == (nomes, {"estado": "certa"})
    sem_duas = [n for i, n in enumerate(nomes) if i not in (4, 7)]
    assert _chegam(sem_duas) == (sem_duas, {"estado": "duvida", "motivo": "faltam", "quantas": 2})


def test_o_numero_vale_mais_que_a_ordem_alfabetica():
    comecos = ["f3a", "0b7", "c41", "99e", "a10", "7dd", "e5c", "1f2"]
    nomes = [f"{comeco}-{n:02}.jpg" for n, comeco in enumerate(comecos, 1)]
    assert sorted(nomes, key=ordem_natural) != nomes
    assert _chegam(nomes) == (nomes, {"estado": "certa"})


def test_nomes_sem_numero_de_pagina():
    acaso = ["9f8a3c2e.png", "01b7d9aa.png", "c4417e0f.png", "77aa12bd.png", "e0e1c2d3.png"]
    assert _chegam(acaso) == (sorted(acaso, key=ordem_natural), {"estado": "duvida", "motivo": "nomes"})
    assert _chegam(["abertura.png", "fim.png", "meio.png"])[1] is None  # nada diz se está certa
    datas = [f"Captura 2031-02-0{d} {h}{m}.png" for d, h, m in ((1, 10, 15), (1, 12, 40), (2, "09", 11), (3, 22, 58))]
    assert _chegam(datas) == (datas, None)
    assert _chegam(["1.png"])[1] is None


def test_a_sem_numero_e_a_primeira():
    nomes = ["imagem.jpg", "imagem (1).jpg", "imagem (2).jpg", "imagem (3).jpg", "imagem (10).jpg"]
    assert _chegam(nomes)[0] == nomes
    nomes = ["capa.jpg", "01.jpg", "02.jpg", "03.jpg", "04.jpg", "sobre o grupo.jpg"]
    assert _chegam(nomes) == (nomes, {"estado": "certa"})
    assert _chegam(["01.jpg", "02.jpg", "03.jpg", "recapa.jpg"])[0][-1] == "recapa.jpg"


def test_pagina_dupla_conta_por_duas():
    nomes = ["01.jpg", "02.jpg", "03-04.jpg", "05.jpg", "06.jpg", "07.jpg"]
    assert _chegam(nomes, formas={"03-04.jpg": (1400, 1000)}) == (nomes, {"estado": "certa"})


def test_pagina_solta_vai_para_o_buraco():
    nomes = [f"{n}-a.png" for n in range(1, 11) if n != 4]
    certa = [*nomes[:3], "xk.png", *nomes[3:]]
    assert _chegam([*nomes, "xk.png"]) == (certa, {"estado": "certa"})
    # Uma imagem de outra forma (a faixa do site) não é a que falta.
    resposta = _chegam([*nomes, "xk.png"], formas={"xk.png": (700, 120)})
    assert resposta == ([*nomes, "xk.png"], {"estado": "duvida", "motivo": "faltam", "quantas": 1})
    # Duas soltas em dois buracos: qual é qual?
    sem_duas = [n for n in nomes if n != "8-a.png"]
    resposta = _chegam([*sem_duas, "xk.png", "xy.png"])
    assert resposta == ([*sem_duas, "xk.png", "xy.png"], {"estado": "duvida", "motivo": "soltas", "quantas": 2})


def test_capitulo_que_veio_duas_vezes():
    """Os números estão só na primeira cópia; a segunda vem com nomes ao acaso, e com uma página que só há nela."""
    primeira = [f"{n}.png" for n in range(1, 13) if n != 6]
    segunda = [f"s{letra}{n % 7}.png" for n, letra in enumerate("kdpaywbuqez")]
    iguais = dict(zip(segunda, reversed(primeira), strict=True))
    nomes, sabe = _chegam([*primeira, *segunda, "sx9.png"], iguais=iguais)
    assert sabe == {"estado": "certa"}
    sem_as_copias = list(dict.fromkeys(iguais.get(n, n) for n in nomes))
    assert sem_as_copias == [*primeira[:5], "sx9.png", *primeira[5:]]

    # Numerados todos em seguida, os nomes não dizem de onde são as que só vieram na segunda.
    todos = [f"{n:02}.png" for n in range(1, 26)]
    iguais = {f"{n:02}.png": f"{(n * 5) % 12 + 1:02}.png" for n in range(13, 26) if n not in (15, 20)}
    assert _chegam(todos, iguais=iguais) == (todos, {"estado": "duvida", "motivo": "soltas", "quantas": 2})
    assert _chegam(todos, iguais=iguais, formas={"15.png": (90, 90), "20.png": (700, 90)})[1] == {"estado": "certa"}


def test_a_pagina_salva_do_site_diz_a_ordem():
    acaso = ["9f8a3c2e.png", "01b7d9aa.png", "c4 417e0f.png", "77aa12bd.png", "logo.png"]
    html = """<img class="marca" src="./X_files/logo.png"><div>
        <img src="./X_files/c4%20417e0f.png?v=2"><img data-src="https://exemplo.test/b" src="./X_files/01b7d9aa.png">
        <img src="./X_files/77aa12bd.png"><img src="./X_files/9f8a3c2e.png"><img src="./X_files/77aa12bd.png"></div>"""
    certa = ["logo.png", "c4 417e0f.png", "01b7d9aa.png", "77aa12bd.png", "9f8a3c2e.png"]
    assert _chegam(acaso, [html]) == (certa, {"estado": "certa"})
    assert _chegam(acaso, ["<p>uma propaganda</p>", html])[0] == certa
    assert _chegam(acaso, ['<img src="logo.png">'])[1] == {"estado": "duvida", "motivo": "nomes"}


# ---------- O número impresso em cada página ----------

def _linha(texto: str, meio: float, confianca: float = 0.95, altura: int = 1000) -> dict:
    y = meio * altura
    return {"texto": texto, "confianca": confianca, "caixa": [[40, y - 10], [90, y - 10], [90, y + 10], [40, y + 10]]}


def test_numero_impresso():
    assert ordem.numero_impresso([_linha("Nem pensar!", 0.5), _linha("TÍTULO DA OBRA 29", 0.96)], 1000) == 29
    assert ordem.numero_impresso([_linha("- 7 -", 0.02)], 1000) == 7
    assert ordem.numero_impresso([_linha("12", 0.95), _linha("13", 0.95)], 1000) == 12  # página dupla
    assert ordem.numero_impresso([_linha("12", 0.95), _linha("31", 0.95)], 1000) is None
    for fala in (_linha("29", 0.5), _linha("29", 0.96, confianca=0.4), _linha("A29", 0.96), _linha("Sim", 0.96)):
        assert ordem.numero_impresso([fala], 1000) is None


def test_pelos_numeros():
    def certa(numeros, papel=None):
        return ordem.pelos_numeros(numeros, papel or [1] * len(numeros))

    _ = None
    em_ordem = [_, 20, 21, _, 23, 24, 25, _, _, 28]
    assert certa(em_ordem) == list(range(10))
    assert certa([20, 21, 22, _, _, 25]) is None  # poucos números: pode ser coincidência
    assert certa([3, 90, 91, 250, 260, 300, 400, 412]) is None  # não são números de página
    # A 22 veio no fim.
    assert certa([20, 21, 23, 24, 25, 26, 27, 22]) == [0, 1, 7, 2, 3, 4, 5, 6]
    # As sem número vão junto com as vizinhas.
    assert certa([20, 21, _, 24, 25, 26, 27, 28, 23]) == [0, 1, 2, 8, 3, 4, 5, 6, 7]
    # Duas trocadas entre si.
    assert certa([20, 27, 22, 23, 24, 25, 26, 21, 28, 29]) == [0, 7, 2, 3, 4, 5, 6, 1, 8, 9]
    # Mal lida ("22" virou "27"), e no lugar certo: o número não manda a página embora.
    assert certa([20, 21, 27, 23, 24, 25, 26, 28, 29, 30]) == list(range(10))
    # O lugar do número já está ocupado: não prova nada.
    assert certa([20, 21, 22, 23, 24, 25, 26, 22]) is None
    # A página dupla vale por duas.
    assert certa([20, 21, 23, 24, 25, 26, 27], [1, 2, 1, 1, 1, 1, 1]) == list(range(7))


# ---------- O desenho cortado nas tiras ----------

def _tiras(cortes: list[bool], semente: int = 1) -> list[tuple[np.ndarray, np.ndarray]]:
    """A primeira e a última linha de cada tira. `cortes`: depois de cada uma, o desenho continua na seguinte?"""
    sorteio = np.random.default_rng(semente)
    branco = np.full((256, 3), 250.0)
    desenho = lambda: np.clip(np.cumsum(sorteio.normal(0, 14, (256, 3)), axis=0) + 128, 0, 255)  # noqa: E731
    tiras, comeco = [], branco
    for corta in [*cortes, False]:
        fim = desenho() if corta else branco
        tiras.append((comeco, fim))
        comeco = fim + sorteio.normal(0, 2, (256, 3)) if corta else branco
    return tiras


def test_pelas_emendas():
    tiras = _tiras([True, True, False, True, True, True, False, True, True, False])
    hoje = list(range(len(tiras)))
    assert ordem.pelas_emendas(tiras) == hoje
    assert ordem.pelas_emendas(_tiras([False, True, False, True, False])) is None  # pouco desenho cortado

    fora = [0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 4]  # a quinta tira foi para o fim
    arrumada = ordem.pelas_emendas([tiras[i] for i in fora])
    assert [fora[i] for i in arrumada] == hoje
    assert ordem.pelas_emendas([tiras[i] for i in reversed(hoje)]) == []  # sem saber qual parte está no lugar


def test_quantas_mudaram():
    assert ordem.quantas_mudaram([0, 1, 2, 3]) == 0
    assert ordem.quantas_mudaram([0, 3, 1, 2]) == 1
    assert ordem.quantas_mudaram([0, 3, 1, 4, 2]) == 2


# ---------- No app ----------

def _arte(numero: int, largura: int = 350, altura: int = 500, cor=None) -> bytes:
    """Uma página de mangá em preto e branco, com um risco diferente em cada uma (ou uma imagem colorida)."""
    imagem = Image.new("RGB", (largura, altura), cor or "white")
    imagem.paste((20, 20, 20), (10, 10 + 7 * numero, largura // 2, 40 + 7 * numero))
    arquivo = io.BytesIO()
    imagem.save(arquivo, "PNG")
    return arquivo.getvalue()


def _obra(client, titulo: str) -> int:
    return client.post("/api/obras", json={"titulo": titulo, "idioma_original": "en"}).json()["id"]


def _importar(client, obra: int, arquivos: dict[str, bytes], numero: float = 1):
    return client.post(
        f"/api/obras/{obra}/capitulos",
        data={"numero": numero},
        files=[("arquivos", (nome, dados, "application/octet-stream")) for nome, dados in arquivos.items()],
    )


def _capitulo(client, titulo: str, arquivos: dict[str, bytes]) -> int:
    resposta = _importar(client, _obra(client, titulo), arquivos)
    assert resposta.status_code == 201, resposta.text
    return resposta.json()["id"]


def _detalhe(client, capitulo: int) -> dict:
    return client.get(f"/api/capitulos/{capitulo}").json()


def _nomes(capitulo: int) -> list[str]:
    with SessionLocal() as db:
        return [p.nome_original for p in db.get(Capitulo, capitulo).paginas if not p.propaganda]


def _escrever_numeros(capitulo: int, numeros: dict[str, int]) -> None:
    with SessionLocal() as db:
        for pagina in db.get(Capitulo, capitulo).paginas:
            if (numero := numeros.get(pagina.nome_original)) is not None:
                linhas = json.dumps([_linha(str(numero), 0.96, altura=pagina.altura)])
                db.add(Bloco(pagina_id=pagina.id, ordem=1, x=1, y=1, largura=9, altura=9, texto_original=str(numero), linhas_json=linhas))
        db.commit()


def test_o_app_guarda_os_nomes_e_o_que_sabe(client):
    capitulo = _capitulo(client, "Nomes", {f"cap/{n}.png": _arte(n) for n in (10, 2, 1, 3, 4, 5, 6, 7, 8, 9)})
    assert _nomes(capitulo) == [f"cap/{n}.png" for n in range(1, 11)]
    assert _detalhe(client, capitulo)["ordem"] == {"estado": "certa", "motivo": None, "quantas": 0}


def test_pagina_salva_dentro_do_zip():
    acaso = ["9f8a3c2e", "01b7d9aa", "c4417e0f"]
    arquivo = io.BytesIO()
    with zipfile.ZipFile(arquivo, "w") as zip_:
        zip_.writestr("X.html", "".join(f'<img src="X_files/{n}.png">' for n in reversed(acaso)))
        for i, nome in enumerate(acaso):
            zip_.writestr(f"X_files/{nome}.png", _arte(i))
    arquivo.seek(0)
    extraido = extrair_paginas([("x.zip", arquivo)])
    assert [p.nome for p in extraido.paginas] == [f"X_files/{n}.png" for n in reversed(acaso)]


def test_arruma_pelos_numeros_impressos(client):
    nomes = ["abre", "casa", "dia", "entre", "fala", "gato", "hora", "ilha"]  # em ordem alfabética, mas a 2ª era a última
    capitulo = _capitulo(client, "Números", {f"{n}.png": _arte(i) for i, n in enumerate(nomes)})
    assert _detalhe(client, capitulo)["ordem"] is None
    _escrever_numeros(capitulo, {f"{n}.png": 40 + i for i, n in enumerate(["abre", *nomes[2:], "casa"])})
    ordem_paginas.conferir(capitulo)
    assert _nomes(capitulo) == [f"{n}.png" for n in ["abre", *nomes[2:], "casa"]]
    assert _detalhe(client, capitulo)["ordem"] == {"estado": "arrumada", "motivo": None, "quantas": 1}
    ordem_paginas.conferir(capitulo)  # de novo: já está certa, e continua dizendo que arrumou
    assert _detalhe(client, capitulo)["ordem"]["estado"] == "arrumada"


def test_arruma_as_tiras_pelo_desenho(client, monkeypatch):
    nomes = [f"{letra}.png" for letra in "abcdefghij"]
    certa = [*nomes[:3], nomes[-1], *nomes[3:-1]]
    capitulo = _capitulo(client, "Tiras", {n: _arte(i, 300, 400, cor=(240, 90, 160)) for i, n in enumerate(nomes)})
    linhas = dict(zip(certa, _tiras([True] * 9), strict=True))
    with SessionLocal() as db:
        de_cada = {p.arquivo.rsplit("/", 1)[-1]: linhas[p.nome_original] for p in db.get(Capitulo, capitulo).paginas}
    monkeypatch.setattr(ordem_paginas, "pontas", lambda caminho: de_cada[caminho.name])
    ordem_paginas.conferir(capitulo, olhar_o_desenho=False)
    assert _nomes(capitulo) == nomes
    ordem_paginas.conferir(capitulo)
    assert _nomes(capitulo) == certa
    monkeypatch.setattr(ordem_paginas, "pontas", lambda caminho: de_cada[f"{11 - int(caminho.stem):04}.png"])
    ordem_paginas.conferir(capitulo)
    assert _detalhe(client, capitulo)["ordem"] == {"estado": "duvida", "motivo": "embaralhadas", "quantas": 0}


def test_pontas_de_uma_imagem(tmp_path):
    imagem = Image.new("RGB", (512, 30), "white")
    imagem.paste((255, 0, 0), (0, 0, 512, 1))
    imagem.paste((0, 0, 255), (0, 29, 512, 30))
    imagem.save(tmp_path / "tira.png")
    primeira, ultima = ordem.pontas(tmp_path / "tira.png")
    assert primeira.shape == ultima.shape == (256, 3)
    assert primeira[100].tolist() == [255, 0, 0] and ultima[100].tolist() == [0, 0, 255]


def test_a_ordem_que_ela_pos_nao_muda_mais(client):
    nomes = ["abre", "casa", "dia", "entre", "fala", "gato", "hora", "ilha"]
    capitulo = _capitulo(client, "Dela", {f"{n}.png": _arte(i) for i, n in enumerate(nomes)})
    ids = [p["id"] for p in _detalhe(client, capitulo)["paginas"]]
    dela = [ids[-1], *ids[:-1]]
    resposta = client.put(f"/api/capitulos/{capitulo}/paginas", json={"pagina_ids": dela})
    assert resposta.json()["ordem"]["estado"] == "dela"
    _escrever_numeros(capitulo, {f"{n}.png": 40 + i for i, n in enumerate(nomes)})
    ordem_paginas.conferir(capitulo)
    assert [p["id"] for p in _detalhe(client, capitulo)["paginas"]] == dela
    ordem_paginas.conferir(999_999)  # apagado no meio: nada a fazer


def test_em_duvida_o_capitulo_novo_entra_no_lugar(client):
    obra = _obra(client, "Com falta")
    completo = {f"{n}.png": _arte(n) for n in range(1, 9)}
    com_falta = {n: dados for n, dados in completo.items() if n != "4.png"}
    velho = _importar(client, obra, com_falta).json()["id"]
    client.patch(f"/api/capitulos/{velho}", json={"titulo": "O começo"})
    falta_uma = {"estado": "duvida", "motivo": "faltam", "quantas": 1}
    assert _detalhe(client, velho)["ordem"] == falta_uma
    da_obra = client.get(f"/api/obras/{obra}").json()
    assert da_obra["capitulos"][0]["ordem"] == falta_uma
    assert da_obra["leitura"]["em_duvida"] == [{"id": velho, "numero": 1, "ordem": falta_uma}]
    plano = client.post(f"/api/obras/{obra}/capitulos/planejar-lote", json={"nomes": ["Cap 1"]}).json()
    assert [c["repetido"] for c in plano] == [False]

    novo = _importar(client, obra, completo).json()
    assert client.get(f"/api/capitulos/{velho}").status_code == 404
    assert [(c["id"], c["numero"], c["titulo"]) for c in client.get(f"/api/obras/{obra}").json()["capitulos"]] == [
        (novo["id"], 1, "O começo")
    ]
    assert _detalhe(client, novo["id"])["ordem"]["estado"] == "certa"
    assert client.get(f"/api/obras/{obra}").json()["leitura"]["em_duvida"] == []
    assert any(velho in [c[0] for c in item.capitulos] for item in apagados.listar())  # guardado por um tempo
    assert _importar(client, obra, completo).status_code == 409  # este não está em dúvida


def test_veio_igual_de_novo(client):
    """A numeração do próprio site pula um número: depois de ela trazer de novo, o app não pergunta mais."""
    obra = _obra(client, "Pula um número")
    arquivos = {f"{n}.png": _arte(n) for n in (1, 2, 3, 5, 6, 7)}
    _importar(client, obra, arquivos)
    de_novo = _importar(client, obra, arquivos)
    assert de_novo.status_code == 201
    assert _detalhe(client, de_novo.json()["id"])["ordem"]["estado"] == "igual"
    assert client.get(f"/api/obras/{obra}").json()["leitura"]["em_duvida"] == []
    assert _importar(client, obra, arquivos).status_code == 409


# ---------- As imagens das pontas ----------

def _so_as_da_historia(client, titulo: str, pontas: dict[str, bytes], antes: dict[str, bytes] | None = None) -> list[str]:
    historia = {f"{n:02}.png": _arte(n) for n in range(10, 30)}
    capitulo = _capitulo(client, titulo, {**(antes or {}), **historia, **pontas})
    tiradas = propaganda.tirar_as_das_pontas(capitulo)
    assert tiradas == len(pontas) + len(antes or {}) + len(historia) - len(_nomes(capitulo))
    assert propaganda.tirar_as_das_pontas(capitulo) == 0
    return [n for n in _nomes(capitulo) if n not in historia]


ROSA, AZUL = (250, 90, 150), (60, 110, 240)


def _com_pouca_cor(numero: int, largura: int, altura: int) -> bytes:
    imagem = Image.open(io.BytesIO(_arte(numero, largura, altura)))
    imagem.paste(ROSA, (0, 0, largura, altura // 10))
    arquivo = io.BytesIO()
    imagem.save(arquivo, "PNG")
    return arquivo.getvalue()


def test_tira_as_imagens_estranhas_do_fim(client):
    capas = {f"{n}.png": _arte(n, 180, 255, cor) for n, cor in ((30, ROSA), (31, AZUL), (32, ROSA))}
    assert _so_as_da_historia(client, "Capas de outras", capas) == []
    quase_sem_cor = {"30.png": _com_pouca_cor(30, 180, 255), "31.png": _arte(31, 180, 255, AZUL)}
    assert _so_as_da_historia(client, "Uma capa quase sem cor", quase_sem_cor) == []
    desenhos = {"30.png": _arte(30, 350, 240, ROSA), "31.png": _arte(31, 350, 500, AZUL)}  # a última tem a forma das páginas
    assert _so_as_da_historia(client, "Desenhos da equipe", desenhos) == []
    piadas = {"30.png": _arte(30, 350, 380), "31.png": _arte(31, 350, 180)}  # em preto e branco
    assert _so_as_da_historia(client, "Piadas da equipe", piadas) == []
    faixas = {"05.png": _arte(1, 300, 60, ROSA)}, {"30.png": _arte(30, 300, 60)}
    assert _so_as_da_historia(client, "Faixas do site", faixas[1], faixas[0]) == []


def test_o_que_pode_ser_da_historia_fica(client):
    assert _so_as_da_historia(client, "Uma colorida", {"30.png": _arte(30, cor=ROSA)}) == ["30.png"]
    assert _so_as_da_historia(client, "Uma menor", {"30.png": _arte(30, 350, 380)}) == ["30.png"]
    assert _so_as_da_historia(client, "Uma com um adesivo", {"30.png": _com_pouca_cor(30, 280, 400)}) == ["30.png"]
    assert _so_as_da_historia(client, "Dupla", {"30.png": _arte(30, 700, 500), "31.png": _arte(31, 700, 500, ROSA)}) == [
        "30.png",
        "31.png",
    ]
    abertura = {"01.png": _arte(1, cor=ROSA), "02.png": _arte(2, 700, 500, AZUL)}
    assert _so_as_da_historia(client, "Abertura colorida", {}, abertura) == ["01.png", "02.png"]
    # Depois de uma página comum, o resto do capítulo não é olhado.
    meio = {"30.png": _arte(30, 200, 200, ROSA), "31.png": _arte(31)}
    assert _so_as_da_historia(client, "No meio", meio) == ["30.png", "31.png"]
    muitas = {f"{n}.png": _arte(n, 200, 200, ROSA) for n in range(30, 42)}
    assert len(_so_as_da_historia(client, "Muitas", muitas)) == 12


def test_manhwa_e_pagina_que_ela_mexeu_ficam(client):
    colorido = {f"{n}.png": _arte(n, cor=AZUL) for n in range(1, 9)}
    capitulo = _capitulo(client, "Colorido", {**colorido, "9.png": _arte(9, 200, 200, ROSA)})
    assert propaganda.tirar_as_das_pontas(capitulo) == 0

    capitulo = _capitulo(client, "Mexida", {**{f"{n}.png": _arte(n) for n in range(1, 9)}, "9.png": _arte(9, 200, 200, ROSA)})
    with SessionLocal() as db:
        ultima = db.get(Capitulo, capitulo).paginas[-1]
        db.add(Bloco(pagina_id=ultima.id, ordem=1, x=1, y=1, largura=9, altura=9, texto_original="Oi", editado=True))
        db.commit()
    assert propaganda.tirar_as_das_pontas(capitulo) == 0


def test_uma_vez_nos_capitulos_antigos(client):
    """Um capítulo de antes desta versão: veio duas vezes, a segunda embaralhada, com uma página que só há nela, e com piadas
    da equipe no fim da primeira."""
    historia = [_arte(n) for n in range(1, 11)]
    piadas = [_arte(30, 350, 380), _arte(31, 350, 180)]
    solta = _arte(40)
    segunda = [historia[i] for i in (3, 8, 1)] + [solta] + [historia[i] for i in (9, 0, 5, 7, 2)]
    vieram = [*historia, *piadas, *segunda]
    capitulo = _capitulo(client, "Antigo", {f"{n:02}.png": dados for n, dados in enumerate(vieram, 1)})
    with SessionLocal() as db:
        antigo = db.get(Capitulo, capitulo)
        propaganda.marcar_propaganda(antigo.obra_id)
        antigo.ordem_json = None
        for pagina in antigo.paginas:
            pagina.ocr_feito_em = antigo.criado_em
        db.commit()
    marcar_versao_feita("paginas", 0)
    manutencao.rever_paginas()
    assert _nomes(capitulo) == [*(f"{n:02}.png" for n in range(1, 11)), "16.png"]  # as piadas saíram; a solta, não
    assert _detalhe(client, capitulo)["ordem"] == {"estado": "duvida", "motivo": "soltas", "quantas": 1}
    with SessionLocal() as db:
        db.get(Capitulo, capitulo).ordem_json = None
        db.commit()
    manutencao.rever_paginas()  # já foi feita
    assert _detalhe(client, capitulo)["ordem"] is None

    ids = [p["id"] for p in _detalhe(client, capitulo)["paginas"]]
    client.put(f"/api/capitulos/{capitulo}/paginas", json={"pagina_ids": [*ids[:4], ids[-1], *ids[4:-1]]})
    with SessionLocal() as db:
        assert ordem_paginas.soltas(db.get(Capitulo, capitulo)) == []
        assert all(isinstance(p, Pagina) for p in db.get(Capitulo, capitulo).paginas)

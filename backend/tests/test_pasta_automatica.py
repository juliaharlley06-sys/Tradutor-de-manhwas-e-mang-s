"""A pasta automática: o capítulo salvo na pasta da obra entra sozinho."""

import os
import shutil
import threading
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.arquivos import NOME_DE_ANTES, NOME_DO_APP
from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Capitulo, Obra
from app.services import configuracoes, pasta_automatica
from app.services.pasta_automatica import JA_NO_APP, QUIETA, QUIETO
from tests.test_biblioteca import _png
from tests.test_copias import limpo  # noqa: F401  (cada teste começa com a biblioteca vazia)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def pasta_vazia():
    # Nunca a pasta de verdade, nos Documentos dela: os testes apagam o que está dentro.
    assert pasta_automatica.raiz().is_relative_to(DATA_DIR)
    shutil.rmtree(pasta_automatica.raiz(), ignore_errors=True)
    for guardado in (pasta_automatica._mudou_em, pasta_automatica._problemas, pasta_automatica._recentes):
        guardado.clear()
    configuracoes.escolher_opcao("pasta_automatica", True)


def _obra(client, titulo="A obra", idioma="en") -> tuple[int, Path]:
    obra_id = client.post("/api/obras", json={"titulo": titulo, "idioma_original": idioma}).json()["id"]
    pasta_automatica.olhar(0)
    with SessionLocal() as db:
        return obra_id, pasta_automatica.raiz() / db.get(Obra, obra_id).pasta_nome


def _cbz(caminho: Path, paginas=2, cor=1) -> Path:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(caminho, "w") as zip_:
        for i in range(paginas):
            zip_.writestr(f"{i + 1}.png", _png(300 + i, 400, (cor, 2, 3)))
    return caminho


def _imagens(pasta: Path, quantas=2) -> Path:
    pasta.mkdir(parents=True)
    for i in range(quantas):
        (pasta / f"{i + 1}.png").write_bytes(_png(300 + i, 400, (9, len(pasta.name), 3)))
    return pasta


def _esperar(quanto=QUIETO) -> None:
    pasta_automatica.olhar(100)
    pasta_automatica.olhar(100 + quanto)


def _capitulos(obra_id) -> dict[float, int]:
    """Número → quantas páginas."""
    with SessionLocal() as db:
        return {c.numero: len(c.paginas) for c in db.scalars(select(Capitulo).where(Capitulo.obra_id == obra_id).order_by(Capitulo.numero))}


def _nomes(pasta: Path) -> list[str]:
    return sorted(p.relative_to(pasta).as_posix() for p in pasta.rglob("*") if p.is_file())


# ---------- As pastas ----------

def test_cada_obra_tem_a_sua_pasta(client):
    titulo = "O vizinho: quem é?/" + "palavra " * 12
    nomes = [_obra(client, t)[1].name for t in ("Uma obra", titulo, "uma OBRA")]
    assert nomes == ["Uma obra", "O vizinho quem é palavra palavra palavra palavra palavra", "uma OBRA (2)"]
    assert all((pasta_automatica.raiz() / n).is_dir() for n in nomes)


def test_mudar_o_nome_da_obra_muda_o_da_pasta(client):
    obra_id, pasta = _obra(client)
    (pasta / "anotacoes.txt").write_text("dela")
    client.patch(f"/api/obras/{obra_id}", json={"titulo": "Outro nome"})
    pasta_automatica.olhar(0)
    assert not pasta.exists()
    assert _nomes(pasta.with_name("Outro nome")) == ["anotacoes.txt"]


def test_abrir_a_pasta(client, monkeypatch):
    abertas = []
    monkeypatch.setattr(os, "startfile", abertas.append)
    obra_id, pasta = _obra(client)
    pasta.rmdir()
    assert client.post(f"/api/obras/{obra_id}/abrir-pasta").status_code == 204
    assert abertas == [pasta] and pasta.is_dir()
    assert client.post("/api/obras/999/abrir-pasta").status_code == 404


def test_abrir_a_pasta_nao_espera_uma_importacao(client, monkeypatch):
    monkeypatch.setattr(os, "startfile", lambda _pasta: None)
    obra_id, _pasta = _obra(client)
    importando, acabou = threading.Event(), threading.Event()

    def importar():
        with pasta_automatica._trava:
            importando.set()
            acabou.wait(10)

    threading.Thread(target=importar).start()
    importando.wait(10)
    try:
        inicio = time.monotonic()
        assert client.post(f"/api/obras/{obra_id}/abrir-pasta").status_code == 204
        assert time.monotonic() - inicio < 5
    finally:
        acabou.set()


def test_apagar_a_obra_so_tira_a_pasta_vazia(client):
    (uma, vazia), (outra, com_arquivo) = _obra(client, "Uma"), _obra(client, "Outra")
    (com_arquivo / "x.cbz").write_bytes(b"dela")
    for obra_id in (uma, outra):
        client.delete(f"/api/obras/{obra_id}")
    assert not vazia.exists() and _nomes(com_arquivo) == ["x.cbz"]


# ---------- O que chega ----------

def test_um_arquivo_entra_sozinho(client):
    obra_id, pasta = _obra(client)
    original = _cbz(pasta / "Glass Flower - Chapter 12.5.cbz").read_bytes()
    antes = client.get("/api/pasta-automatica").json()["entraram"]
    pasta_automatica.olhar(100)
    pasta_automatica.olhar(100 + QUIETO - 1)
    assert _capitulos(obra_id) == {}  # pode ser que ainda esteja chegando
    pasta_automatica.olhar(100 + QUIETO)
    assert _capitulos(obra_id) == {12.5: 2}
    assert _nomes(pasta) == [f"{JA_NO_APP}/Glass Flower - Chapter 12.5.cbz"]
    assert (pasta / JA_NO_APP / "Glass Flower - Chapter 12.5.cbz").read_bytes() == original
    with SessionLocal() as db:
        assert db.scalar(select(Capitulo)).fila_ordem is not None  # o resto é com a fila

    estado = client.get("/api/pasta-automatica").json()
    assert (estado["entraram"], estado["pasta"]) == (antes + 1, str(pasta_automatica.raiz()))
    recente = estado["recentes"][0]
    assert (recente["estado"], recente["numero"], recente["obra_titulo"]) == ("entrou", 12.5, "A obra")
    _esperar()
    assert _capitulos(obra_id) == {12.5: 2}


def test_desligada_nao_mexe_em_nada(client):
    obra_id, pasta = _obra(client)
    _cbz(pasta / "1.cbz")
    assert client.patch("/api/configuracoes", json={"pasta_automatica": False}).json()["pasta_automatica"] is False
    _esperar()
    assert _capitulos(obra_id) == {} and _nomes(pasta) == ["1.cbz"]


def test_arquivo_ainda_crescendo_ou_aberto_espera(client):
    obra_id, pasta = _obra(client)
    arquivo = _cbz(pasta / "1.cbz")
    pasta_automatica.olhar(100)
    _cbz(arquivo, paginas=3)
    pasta_automatica.olhar(100 + QUIETO)
    assert _capitulos(obra_id) == {}
    with arquivo.open("rb"):  # o Windows ainda o está copiando
        pasta_automatica.olhar(100 + 3 * QUIETO)
        assert _capitulos(obra_id) == {}
    pasta_automatica.olhar(100 + 3 * QUIETO)
    assert _capitulos(obra_id) == {1: 3}


def test_varios_entram_em_ordem_quando_todos_chegaram(client):
    obra_id, pasta = _obra(client)
    _cbz(pasta / "parte b.cbz", 1, 5)
    pasta_automatica.olhar(100)
    _cbz(pasta / "parte a.zip", 2, 6)
    pasta_automatica.olhar(100 + QUIETO)
    assert _capitulos(obra_id) == {}  # o "b" está pronto, mas o "a" vem antes dele
    _cbz(pasta / "Cap 7.cbz", 3, 7)
    _esperar(QUIETO * 9)
    assert _capitulos(obra_id) == {7: 3, 8: 2, 9: 1}


def test_pasta_de_imagens_espera_mais(client):
    obra_id, pasta = _obra(client)
    _imagens(pasta / "Cap 3")
    (pasta / "Cap 3" / "fontes").mkdir()
    pasta_automatica.olhar(100)
    pasta_automatica.olhar(100 + QUIETO)
    assert _capitulos(obra_id) == {}
    pasta_automatica.olhar(100 + QUIETA)
    assert _capitulos(obra_id) == {3: 2}
    assert _nomes(pasta) == [f"{JA_NO_APP}/Cap 3/1.png", f"{JA_NO_APP}/Cap 3/2.png"]


@pytest.mark.parametrize("fim", ["_files", "_arquivos"])
def test_pagina_inteira_salva_do_site(client, fim):
    """O navegador dá às imagens nomes que não dizem a ordem: ela está na página salva ao lado."""
    obra_id, pasta = _obra(client)
    nomes = ["9f8a3c2e.png", "01b7d9aa.png", "c4417e0f.png", "77aa12bd.png"]
    (pasta / f"Cap 3{fim}").mkdir()
    for i, nome in enumerate(nomes):
        (pasta / f"Cap 3{fim}" / nome).write_bytes(_png(300, 400, (i, 5, 3)))
    (pasta / "Cap 3.html").write_text("".join(f'<img src="./Cap%203{fim}/{n}">' for n in nomes), "utf-8")
    _esperar(QUIETA)
    with SessionLocal() as db:
        capitulo = db.scalar(select(Capitulo).where(Capitulo.obra_id == obra_id))
        assert [Path(p.nome_original).name for p in capitulo.paginas] == nomes
        assert capitulo.numero == 3
    assert _nomes(pasta) == sorted(f"{JA_NO_APP}/Cap 3{resto}" for resto in [".html", *(f"{fim}/{n}" for n in nomes)])


def test_pasta_com_varios_capitulos_dentro(client):
    obra_id, pasta = _obra(client)
    _imagens(pasta / "Do 20 ao 30" / "Cap 21")
    _cbz(pasta / "Do 20 ao 30" / "Cap 22.cbz", 3)
    _esperar(QUIETA)
    assert _capitulos(obra_id) == {21: 2, 22: 3}
    assert sorted(p.name for p in pasta.iterdir()) == [JA_NO_APP]


def test_o_que_nao_e_capitulo_fica_onde_esta(client):
    obra_id, pasta = _obra(client)
    for nome in ("1.png", "baixando.cbz.crdownload", "lista.txt", ".oculto.cbz"):
        (pasta / nome).write_bytes(_png(300, 400))
    antes = _nomes(pasta)
    _esperar(QUIETA)
    assert _capitulos(obra_id) == {} and _nomes(pasta) == antes
    assert client.get("/api/pasta-automatica").json()["problemas"] == []


def test_imagens_soltas_avisam_ate_ela_arrumar(client):
    obra_id, pasta = _obra(client)
    for i in range(3):
        (pasta / f"{i}.png").write_bytes(_png(300 + i, 400))
    _cbz(pasta / "Cap 2.cbz")
    _esperar()
    assert _capitulos(obra_id) == {2: 2}
    problema = client.get("/api/pasta-automatica").json()["problemas"]
    assert [(p["nome"], p["obra_id"]) for p in problema] == [("A obra", obra_id)] and "soltas" in problema[0]["mensagem"]

    (pasta / "Cap 3").mkdir()
    for i in range(3):
        (pasta / f"{i}.png").rename(pasta / "Cap 3" / f"{i}.png")
    _esperar(QUIETA)
    assert _capitulos(obra_id) == {2: 2, 3: 3}
    assert client.get("/api/pasta-automatica").json()["problemas"] == []


def test_arquivo_que_o_app_nao_abre_avisa(client):
    obra_id, pasta = _obra(client)
    (pasta / "Cap 1.cbr").write_bytes(b"Rar!")
    _esperar()
    assert _capitulos(obra_id) == {} and _nomes(pasta) == ["Cap 1.cbr"]
    assert "CBZ, ZIP ou PDF" in client.get("/api/pasta-automatica").json()["problemas"][0]["mensagem"]


def test_arquivo_vazio_espera_mais(client):
    """O Firefox cria o arquivo vazio e só põe o capítulo nele quando acaba de baixar."""
    obra_id, pasta = _obra(client)
    (pasta / "Cap 1.cbz").touch()
    _esperar(QUIETA - 1)
    assert client.get("/api/pasta-automatica").json()["problemas"] == []
    _cbz(pasta / "Cap 1.cbz")
    _esperar(QUIETA + QUIETO)
    assert _capitulos(obra_id) == {1: 2}


def test_capitulo_que_ja_esta_no_app(client):
    obra_id, pasta = _obra(client)
    for paginas in (2, 3):
        _cbz(pasta / "Cap 4.cbz", paginas)
        _esperar()
    assert _capitulos(obra_id) == {4: 2}
    assert _nomes(pasta) == [f"{JA_NO_APP}/Cap 4 (2).cbz", f"{JA_NO_APP}/Cap 4.cbz"]
    assert [r["estado"] for r in client.get("/api/pasta-automatica").json()["recentes"]] == ["repetido", "entrou"]


def test_arquivo_estragado_avisa_e_entra_quando_ela_troca(client):
    obra_id, pasta = _obra(client)
    (pasta / "Cap 5.cbz").write_bytes(b"pela metade")
    _cbz(pasta / "Cap 6.cbz")
    _esperar()
    assert _capitulos(obra_id) == {6: 2}
    problema = client.get("/api/pasta-automatica").json()["problemas"]
    assert [(p["nome"], p["obra_id"]) for p in problema] == [("Cap 5.cbz", obra_id)] and "incompleto" in problema[0]["mensagem"]
    _esperar()
    assert len(client.get("/api/pasta-automatica").json()["recentes"]) == 2  # não fica tentando

    _cbz(pasta / "Cap 5.cbz", 4)
    _esperar(5 * QUIETO)
    assert _capitulos(obra_id) == {5: 4, 6: 2}
    assert client.get("/api/pasta-automatica").json()["problemas"] == []


def test_um_erro_inesperado_num_capitulo_nao_para_os_outros(client, monkeypatch):
    obra_id, pasta = _obra(client)
    _cbz(pasta / "Cap 1.cbz")
    _cbz(pasta / "Cap 2.cbz")
    de_verdade = pasta_automatica.salvar_capitulo
    monkeypatch.setattr(
        pasta_automatica, "salvar_capitulo",
        lambda db, obra, numero, *resto: de_verdade(db, obra, numero, *resto) if numero == 2 else 1 / 0,
    )
    _esperar()
    assert _capitulos(obra_id) == {2: 2}
    assert [p["nome"] for p in client.get("/api/pasta-automatica").json()["problemas"]] == ["Cap 1.cbz"]


def test_problema_some_quando_ela_tira_o_arquivo(client):
    _obra_id, pasta = _obra(client)
    (pasta / "Cap 5.cbz").write_bytes(b"pela metade")
    _esperar()
    (pasta / "Cap 5.cbz").unlink()
    _esperar()
    assert client.get("/api/pasta-automatica").json()["problemas"] == []


def test_se_o_original_nao_sai_do_lugar_o_capitulo_nao_entra_duas_vezes(client, monkeypatch):
    obra_id, pasta = _obra(client)
    _cbz(pasta / "sem numero.cbz")
    monkeypatch.setattr(pasta_automatica.shutil, "move", lambda *_: (_ for _ in ()).throw(PermissionError()))
    _esperar()
    _esperar()
    assert _capitulos(obra_id) == {1: 2}
    assert client.get("/api/pasta-automatica").json()["problemas"] == []


def test_idioma_de_costume_para_a_obra_que_nao_tem(client):
    for titulo in ("Uma", "Outra"):
        _obra(client, titulo, "ko")
    _obra(client, "Mais uma", "ja")
    obra_id, pasta = _obra(client, "Sem idioma", None)
    _cbz(pasta / "1.cbz")
    _esperar()
    assert client.get(f"/api/obras/{obra_id}").json()["idioma_original"] == "ko"


def test_aprende_o_site_de_onde_veio_o_arquivo(client):
    obra_id, pasta = _obra(client)
    arquivo = _cbz(pasta / "Cap 1.cbz")
    marca = "[ZoneTransfer]\nZoneId=3\nReferrerUrl=https://site.com/series/a-obra/chapter-1\nHostUrl=https://cdn.site.com/1.cbz\n"
    with open(f"{arquivo}:Zone.Identifier", "w", encoding="utf-8") as zona:
        zona.write(marca)
    _esperar()
    assert client.get(f"/api/obras/{obra_id}").json()["leitura"]["site_url"] == "https://site.com/series/a-obra"

    client.patch(f"/api/obras/{obra_id}", json={"site_url": "https://outro.com/a-obra"})
    arquivo = _cbz(pasta / "Cap 2.cbz")
    with open(f"{arquivo}:Zone.Identifier", "w", encoding="utf-8") as zona:
        zona.write(marca)
    _esperar(5 * QUIETO)
    assert client.get(f"/api/obras/{obra_id}").json()["leitura"]["site_nome"] == "outro.com"  # vale o que ela escreveu


def test_ocupado_enquanto_importa(client, monkeypatch):
    _obra_id, pasta = _obra(client)
    _cbz(pasta / "1.cbz")
    visto = []
    de_verdade = pasta_automatica.extrair_paginas
    monkeypatch.setattr(
        pasta_automatica, "extrair_paginas", lambda a: visto.append(client.get("/api/ocupado").json()) or de_verdade(a)
    )
    _esperar()
    assert visto == [{"trabalhando": True}] and client.get("/api/ocupado").json() == {"trabalhando": False}

def test_a_pasta_com_o_nome_de_antes_do_app_muda_sozinha(client):
    obra_id, pasta = _obra(client)
    nova, antiga = DATA_DIR / NOME_DO_APP, DATA_DIR / NOME_DE_ANTES
    assert pasta.parent == nova
    nova.rename(antiga)
    capitulo = _cbz(antiga / pasta.name / "Capítulo 3.cbz")
    with capitulo.open("rb"):  # aberto: o Windows não deixa mudar o nome, e ela continua servindo
        _esperar()
        assert pasta_automatica.raiz() == antiga and not nova.exists()
    _esperar()
    assert pasta_automatica.raiz() == nova and not antiga.exists()
    assert _capitulos(obra_id) == {3: 2}
    assert _nomes(pasta) == [f"{JA_NO_APP}/Capítulo 3.cbz"]

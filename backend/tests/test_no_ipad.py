"""Os capítulos prontos vão sozinhos para o iPad, pelo iCloud Drive (services/no_ipad.py). O iCloud daqui é de mentira."""

import io
import json
import shutil
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.core import icloud
from app.core.arquivos import NOME_DE_ANTES, NOME_DO_APP
from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Capitulo, NoIpad, Obra, Pagina
from app.services import configuracoes, fila, no_ipad, tarefas
from tests.test_biblioteca import _png
from tests.test_copias import _capitulo, limpo  # noqa: F401  (cada teste começa com a biblioteca vazia)
from tests.test_lista import ONTEM, _baixar, _leitura, _li, _no_diario, _obra, diario_vazio  # noqa: F401

ICLOUD = DATA_DIR / "iCloudDrive"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def icloud_vazio(monkeypatch):
    # Nunca o iCloud de verdade: os testes apagam o que está dentro.
    assert ICLOUD.is_relative_to(DATA_DIR) and DATA_DIR != Path.home()
    shutil.rmtree(ICLOUD, ignore_errors=True)
    ICLOUD.mkdir(parents=True)
    with SessionLocal() as db:
        db.query(NoIpad).delete()
        db.commit()
    configuracoes.escolher_opcao("no_ipad", True)
    configuracoes.escolher_ipad(formato="cbz", espaco=1_000_000_000)
    no_ipad._acordar.clear()
    monkeypatch.setattr(icloud, "subiu", lambda _arquivo: True)
    no_ipad.ver_o_icloud()


def _la() -> list[str]:
    """O que está no iPad."""
    return sorted(f.relative_to(ICLOUD / NOME_DO_APP).as_posix() for f in ICLOUD.rglob("*") if f.is_file())


def _numeros_e_mudancas() -> tuple[list[float], int]:
    return _numeros(), no_ipad.estado()["mudancas"]


def _numeros() -> list[float]:
    with SessionLocal() as db:
        ids = select(NoIpad.capitulo_id)
        return sorted(db.scalars(select(Capitulo.numero).where(Capitulo.id.in_(ids))))


def _mudar(numero: float, **campos) -> None:
    with SessionLocal() as db:
        capitulo = db.scalar(select(Capitulo).where(Capitulo.numero == numero))
        for nome, valor in campos.items():
            setattr(capitulo, nome, valor)
        db.commit()


def _marcas(client, obra_id: int) -> list[bool]:
    return [c["no_ipad"] for c in client.get(f"/api/obras/{obra_id}").json()["capitulos"]]


def _grupos(client, obra_id: int) -> dict[str, int]:
    """Quantos capítulos estão com ela, a caminho ou esperando ela baixar."""
    leitura = _leitura(client, obra_id)
    return {nome: leitura[nome]["quantos"] for nome in ("com_ela", "a_caminho", "para_baixar") if leitura[nome]}


def _pagina(numero: float, **campos) -> None:
    with SessionLocal() as db:
        pagina = db.scalar(select(Pagina).join(Capitulo).where(Capitulo.numero == numero))
        for nome, valor in campos.items():
            setattr(pagina, nome, valor)
        db.commit()


# ---------- O que vai ----------

def test_os_prontos_vao_e_ficam_com_ela(client):
    obra_id = _obra(client, 11, 12.5, titulo="O farol: volta?")
    _mudar(12.5, titulo="A carta")
    no_ipad.arrumar()
    assert _la() == ["O farol volta/Capítulo 11.cbz", "O farol volta/Capítulo 12.5 - A carta.cbz"]
    assert _grupos(client, obra_id) == {"a_caminho": 2} and _marcas(client, obra_id) == [False, False]
    mudancas = client.get("/api/no-ipad").json()["mudancas"]
    no_ipad.ver_o_icloud()  # já mandou
    assert _grupos(client, obra_id) == {"com_ela": 2} and _marcas(client, obra_id) == [True, True]
    leitura = _leitura(client, obra_id)
    assert leitura["no_ipad"] and leitura["vao_sozinhos"]
    assert client.get("/api/no-ipad").json()["mudancas"] == mudancas + 1  # a tela olha de novo
    assert _no_diario() == []  # ela não fez nada
    with zipfile.ZipFile(ICLOUD / NOME_DO_APP / _la()[0]) as cbz:
        assert "ComicInfo.xml" in cbz.namelist()

    estado = client.get("/api/no-ipad").json()
    assert (estado["capitulos"], estado["sem_espaco"], estado["mandando"], estado["problema"]) == (2, 0, None, None)
    assert estado["ocupado"] == sum(f.stat().st_size for f in ICLOUD.rglob("*.cbz"))
    antes = {f: f.stat().st_mtime_ns for f in ICLOUD.rglob("*.cbz")}
    no_ipad.arrumar()
    assert {f: f.stat().st_mtime_ns for f in ICLOUD.rglob("*.cbz")} == antes  # nada é feito de novo à toa


def test_os_que_ja_vieram_em_portugues_vao_como_vieram(client):
    configuracoes.escolher_ipad(formato="pdf")
    vermelha, verde, azul = (200, 30, 30), (30, 200, 30), (30, 30, 200)
    paginas = [("arquivos", (f"{n}.png", _png(300, 400, cor), "image/png")) for n, cor in enumerate((vermelha, verde, azul))]
    obra_id = client.post("/api/obras", json={"titulo": "Em português"}).json()["id"]
    capitulo = client.post(f"/api/obras/{obra_id}/capitulos", files=paginas, data={"numero": "1", "em_portugues": "true"}).json()
    no_ipad.arrumar()
    assert _la() == [], "falta tirar os anúncios"
    fila.remover(capitulo["id"])  # ela não quis esperar
    no_ipad.arrumar()
    assert _la() == ["Em português/Capítulo 1.pdf"]
    with pymupdf.open(ICLOUD / NOME_DO_APP / _la()[0]) as pdf:
        cores = [pagina.get_pixmap().pixel(50, 50) for pagina in pdf]
    assert [cor.index(max(cor)) for cor in cores] == [0, 1, 2]


def test_sem_icloud_desligado_ou_sem_saber_o_formato_nada_vai(client):
    _obra(client, 1)
    configuracoes.escolher_ipad(formato=None)
    no_ipad.arrumar()
    assert client.get("/api/no-ipad").json()["formato"] is None
    assert client.patch("/api/no-ipad", json={"formato": "pdf"}).json()["formato"] == "pdf"
    client.patch("/api/configuracoes", json={"no_ipad": False})
    no_ipad.arrumar()
    assert _la() == []
    shutil.rmtree(ICLOUD)
    client.patch("/api/configuracoes", json={"no_ipad": True})
    no_ipad.arrumar()
    assert not ICLOUD.exists() and client.get("/api/no-ipad").json()["pasta"] is None
    assert client.post("/api/no-ipad/abrir-pasta").status_code == 404


def test_um_que_nao_pode_ir_segura_os_seguintes(client):
    _obra(client, 1, 2, 3, 4)
    _pagina(3, insercao_feita_em=None)
    no_ipad.arrumar()
    assert _numeros() == [1, 2]
    _pagina(3, insercao_feita_em=datetime.now())
    _mudar(3, ordem_json=json.dumps({"estado": "duvida", "motivo": "soltas", "quantas": 2}))
    no_ipad.arrumar()
    assert _numeros() == [1, 2]
    _mudar(3, ordem_json=json.dumps({"estado": "duvida", "motivo": "faltam", "quantas": 1}), fila_ordem=1)
    no_ipad.arrumar()
    assert _numeros() == [1, 2]  # ainda está na fila
    _mudar(3, fila_ordem=None)
    no_ipad.arrumar()
    assert _numeros() == [1, 2, 3, 4]


def test_um_que_falta_no_app_segura_os_seguintes(client):
    obra_id = _obra(client, 1, 2, 4, 5)
    no_ipad.arrumar()
    assert _numeros() == [1, 2]
    _capitulo(client, obra_id, 3)
    no_ipad.arrumar()
    assert _numeros() == [1, 2, 3, 4, 5]
    _capitulo(client, obra_id, 7)
    no_ipad.arrumar()
    assert _numeros() == [1, 2, 3, 4, 5]
    _li(client, obra_id, 6)  # em outro lugar
    no_ipad.arrumar()
    assert _numeros() == [7]


def test_um_com_pagina_sumida_do_disco_nao_vai_pela_metade(client):
    _obra(client, 1, 2, 3)
    with SessionLocal() as db:
        pagina = db.scalar(select(Pagina).join(Capitulo).where(Capitulo.numero == 2))
        arquivo = DATA_DIR / (pagina.arquivo_traduzido or pagina.arquivo)
    guardado = arquivo.rename(arquivo.with_suffix(".fora"))
    no_ipad.arrumar()
    assert _numeros() == [1]
    guardado.rename(arquivo)
    no_ipad.arrumar()
    assert _numeros() == [1, 2, 3]


def test_um_que_muda_enquanto_os_outros_vao_espera(client, monkeypatch):
    _obra(client, 1, 2, 3)
    montar = no_ipad.exportacao.montar

    def monta_e_poe_o_2_na_fila(*args, **opcoes):
        monkeypatch.setattr(no_ipad.exportacao, "montar", montar)
        _mudar(2, fila_ordem=1)
        return montar(*args, **opcoes)

    monkeypatch.setattr(no_ipad.exportacao, "montar", monta_e_poe_o_2_na_fila)
    no_ipad.arrumar()
    assert _numeros() == [1] and no_ipad._acordar.is_set()
    no_ipad.arrumar()
    assert _numeros() == [1] and not no_ipad._acordar.is_set()
    _mudar(2, fila_ordem=None)
    no_ipad.arrumar()
    assert _numeros() == [1, 2, 3]


def test_o_que_outra_tarefa_esta_mudando_espera(client):
    _obra(client, 1)
    with SessionLocal() as db:
        capitulo_id = db.scalar(select(Capitulo.id))
    tarefa = tarefas.criar(capitulo_id)
    no_ipad.arrumar()
    assert _la() == []
    tarefas.executar(tarefa, lambda _tid: None, capitulo_id)
    no_ipad.arrumar()
    assert len(_la()) == 1


def test_so_os_que_ela_ainda_nao_leu_nem_baixou(client):
    obra_id = _obra(client, 1, 2, 3, 4)
    _li(client, obra_id, 1)
    _baixar(client, obra_id, 2)
    no_ipad.arrumar()
    assert _numeros() == [3, 4]
    parada = _obra(client, 50, titulo="Parada", situacao="tempo")
    no_ipad.arrumar()
    assert _numeros() == [3, 4] and _leitura(client, parada)["com_ela"] is None


def test_os_proximos_de_cada_obra_ate_encher(client):
    for titulo, numeros in (("A", (1, 2, 3)), ("B", (31, 32, 33)), ("C", (71,))):
        _obra(client, *numeros, titulo=titulo)
    no_ipad.arrumar()
    pesam = {f.parent.name: f.stat().st_size for f in ICLOUD.rglob("*.cbz")}
    shutil.rmtree(ICLOUD / NOME_DO_APP)
    client.patch("/api/configuracoes", json={"no_ipad": True})  # o que sumiu volta
    configuracoes.escolher_ipad(espaco=2 * pesam["A"] + 2 * pesam["B"] + pesam["C"] - 1)  # falta um pouco para o segundo de B
    no_ipad.arrumar()
    assert _numeros() == [1, 2, 31, 71]
    assert client.get("/api/no-ipad").json()["sem_espaco"] == 3

    with SessionLocal() as db:
        obra_id = db.scalar(select(Obra.id).where(Obra.titulo == "A"))
    _li(client, obra_id, 1)  # abriu espaço
    no_ipad.arrumar()
    assert _numeros() == [2, 3, 31, 71]
    assert client.patch("/api/no-ipad", json={"espaco": 5_000_000_000}).status_code == 200
    no_ipad.arrumar()
    assert _numeros() == [2, 3, 31, 32, 33, 71] and client.get("/api/no-ipad").json()["sem_espaco"] == 0


def _caber_so_o_que_ja_esta_la(mais: int = 0) -> None:
    configuracoes.escolher_ipad(espaco=sum(f.stat().st_size for f in ICLOUD.rglob("*") if f.is_file()) + mais)


def test_o_que_ela_vai_ler_antes_toma_o_lugar_dos_mais_distantes(client):
    _obra(client, 1, 2, 3, 4, 5, titulo="A")
    no_ipad.arrumar()
    _caber_so_o_que_ja_esta_la(mais=50)
    _obra(client, 71, 72, titulo="B")
    no_ipad.arrumar()
    assert _numeros() == [1, 2, 3, 71, 72]
    antes = {f: f.stat().st_mtime_ns for f in ICLOUD.rglob("*.cbz")}
    no_ipad.arrumar()
    assert {f: f.stat().st_mtime_ns for f in ICLOUD.rglob("*.cbz")} == antes  # não ficam trocando de lugar
    assert client.get("/api/no-ipad").json()["sem_espaco"] == 2  # o 4 e o 5, que voltam quando ela abrir espaço

    with SessionLocal() as db:
        obra_id = db.scalar(select(Obra.id).where(Obra.titulo == "A"))
    _li(client, obra_id, 2)
    no_ipad.arrumar()
    assert _numeros() == [3, 4, 5, 71, 72]


def test_se_nem_tirando_os_mais_distantes_cabe_nenhum_sai(client, monkeypatch):
    _obra(client, 1, 2, 3, titulo="A")
    no_ipad.arrumar()
    _caber_so_o_que_ja_esta_la()
    _obra(client, 71, titulo="B")
    montar = no_ipad.exportacao.montar
    vezes = []

    def enorme(*args, **opcoes):
        vezes.append(1)
        return montar(*args, **opcoes) * 4

    monkeypatch.setattr(no_ipad.exportacao, "montar", enorme)
    for _ in range(2):
        no_ipad.arrumar()
        assert _numeros() == [1, 2, 3] and client.get("/api/no-ipad").json()["sem_espaco"] == 1
    assert len(vezes) == 1  # o app lembra quanto ele pesa: não o monta a cada olhada


def test_os_das_obras_em_pausa_saem_primeiro(client):
    parada = _obra(client, 1, 2, titulo="A")
    _obra(client, 31, 32, 33, titulo="B")
    no_ipad.arrumar()
    client.patch(f"/api/obras/{parada}", json={"situacao": "tempo"})
    no_ipad.arrumar()
    assert _numeros() == [1, 2, 31, 32, 33]  # enquanto há espaço, ficam
    _caber_so_o_que_ja_esta_la(mais=50)
    _obra(client, 71, titulo="C")
    no_ipad.arrumar()
    assert _numeros() == [1, 31, 32, 33, 71]


def test_com_menos_espaco_os_mais_distantes_saem(client):
    _obra(client, 1, 2, 3, 4)
    no_ipad.arrumar()
    pesa = sum(f.stat().st_size for f in ICLOUD.rglob("*.cbz"))
    with open(ICLOUD / NOME_DO_APP / "A obra" / "Capítulo 4.cbz", "ab") as arquivo:
        arquivo.write(b"uma anotacao dela")  # este agora é dela: fica
    configuracoes.escolher_ipad(espaco=pesa * 4 // 5)
    no_ipad.arrumar()
    assert _la() == ["A obra/Capítulo 1.cbz", "A obra/Capítulo 2.cbz", "A obra/Capítulo 4.cbz"]


def test_disco_quase_cheio(client, monkeypatch):
    _obra(client, 1)
    monkeypatch.setattr(no_ipad, "DISCO_QUASE_CHEIO", 10**18)
    no_ipad.arrumar()
    assert _la() == [] and "quase cheio" in client.get("/api/no-ipad").json()["problema"]


# ---------- O que sai e o que muda ----------

def test_o_que_ela_leu_sai_e_volta_se_ela_errou(client):
    obra_id = _obra(client, 1, 2, 3)
    no_ipad.arrumar()
    (ICLOUD / NOME_DO_APP / "A obra" / "dela.pdf").write_bytes(b"uma coisa dela")
    _li(client, obra_id, 3)
    no_ipad.arrumar()
    assert _la() == ["A obra/dela.pdf"]
    _li(client, obra_id, 1)
    no_ipad.arrumar()
    assert _numeros() == [2, 3]
    _li(client, obra_id, 3)
    (ICLOUD / NOME_DO_APP / "A obra" / "dela.pdf").unlink()
    no_ipad.arrumar()
    assert not (ICLOUD / NOME_DO_APP / "A obra").exists()


def test_o_arquivo_que_ela_mudou_nao_e_do_app(client):
    obra_id = _obra(client, 1, 2)
    no_ipad.arrumar()
    for nome in _la():
        with open(ICLOUD / NOME_DO_APP / nome, "ab") as arquivo:
            arquivo.write(b"uma anotacao dela")
    _pagina(2, insercao_feita_em=datetime.now() + timedelta(hours=1))
    _li(client, obra_id, 1)
    no_ipad.arrumar()
    assert len(_la()) == 2
    assert all((ICLOUD / NOME_DO_APP / nome).read_bytes().endswith(b"dela") for nome in _la())


def test_o_que_ela_apaga_no_ipad_so_volta_se_ela_ligar_de_novo(client):
    obra_id = _obra(client, 1, 2)
    no_ipad.arrumar()
    no_ipad.ver_o_icloud()
    (ICLOUD / NOME_DO_APP / _la()[0]).unlink()
    no_ipad.arrumar()
    assert _la() == ["A obra/Capítulo 2.cbz"]
    assert _marcas(client, obra_id) == [False, True]
    assert _grupos(client, obra_id) == {"com_ela": 2}  # ela pode ter lido: o Mochi pergunta
    for ligado in (False, True):
        client.patch("/api/configuracoes", json={"no_ipad": ligado})
        no_ipad.arrumar()
    assert len(_la()) == 2


def test_feito_de_novo_ou_noutro_formato_vai_no_lugar(client):
    _obra(client, 1)
    no_ipad.arrumar()
    with SessionLocal() as db:
        antes = db.scalar(select(NoIpad.versao))
    _pagina(1, insercao_feita_em=datetime.now() + timedelta(hours=1))
    no_ipad.arrumar()
    with SessionLocal() as db:
        assert db.scalar(select(NoIpad.versao)) != antes
    configuracoes.escolher_ipad(formato="pdf")
    no_ipad.arrumar()
    assert _la() == ["A obra/Capítulo 1.pdf"]
    with pymupdf.open(ICLOUD / NOME_DO_APP / _la()[0]) as pdf:
        assert len(pdf) == 2


def test_noutro_formato_os_antigos_saem_ja_e_todos_vao_de_novo_na_ordem(client, monkeypatch):
    """O iPad dela não abre CBZ: os que já tinham chegado não contam como com ela, e até os que ela apagou voltam."""
    obra_id = _obra(client, *range(1, 7))
    no_ipad.arrumar()
    no_ipad.ver_o_icloud()
    (ICLOUD / NOME_DO_APP / "A obra" / "Capítulo 2.cbz").unlink()
    no_ipad.arrumar()
    assert _grupos(client, obra_id) == {"com_ela": 6}
    monkeypatch.setattr(icloud, "subiu", lambda _arquivo: False)
    client.patch("/api/no-ipad", json={"formato": "pdf"})
    no_ipad.arrumar()
    assert _la() == [f"A obra/Capítulo {n}.pdf" for n in (1, 2, 3)]
    assert _grupos(client, obra_id) == {"a_caminho": 6}


def test_so_os_pdf_de_paginas_desiguais_mudam_com_a_regra_das_larguras(client, monkeypatch):
    _obra(client, 1, 2)
    with SessionLocal() as db:
        db.query(Pagina).update({Pagina.largura: 80, Pagina.altura: 120})
        db.commit()
    _pagina(2, largura=90)
    configuracoes.escolher_ipad(formato="pdf")
    regra = no_ipad.REGRA_DAS_LARGURAS
    monkeypatch.setattr(no_ipad, "REGRA_DAS_LARGURAS", no_ipad.REGRA)
    no_ipad.arrumar()

    def versoes() -> list[str]:
        with SessionLocal() as db:
            return list(db.scalars(select(NoIpad.versao).join(Capitulo).order_by(Capitulo.numero)))

    antes = versoes()
    monkeypatch.setattr(no_ipad, "REGRA_DAS_LARGURAS", regra)
    no_ipad.arrumar()
    assert [a == b for a, b in zip(antes, versoes(), strict=True)] == [True, False]


def test_o_nome_muda_junto(client):
    obra_id = _obra(client, 1, 2)
    no_ipad.arrumar()
    with SessionLocal() as db:
        um, dois = db.scalars(select(Capitulo.id).order_by(Capitulo.numero))
    client.patch(f"/api/obras/{obra_id}", json={"titulo": "Outro nome"})
    client.patch(f"/api/capitulos/{um}", json={"titulo": "O começo"})
    no_ipad.arrumar()
    assert _la() == ["Outro nome/Capítulo 1 - O começo.cbz", "Outro nome/Capítulo 2.cbz"]
    assert [p.name for p in (ICLOUD / NOME_DO_APP).iterdir()] == ["Outro nome"]
    with SessionLocal() as db:  # troca um com o outro
        db.get(Capitulo, um).numero, db.get(Capitulo, um).titulo = 2, None
        db.get(Capitulo, dois).numero = 1
        db.commit()
    no_ipad.arrumar()
    no_ipad.arrumar()
    with SessionLocal() as db:
        assert dict(db.execute(select(NoIpad.capitulo_id, NoIpad.arquivo)).all()) == {
            um: "Outro nome/Capítulo 2.cbz",
            dois: "Outro nome/Capítulo 1.cbz",
        }


def test_um_com_o_mesmo_nome_que_ela_pos_la_fica(client):
    obra_id = _obra(client, 1)
    (ICLOUD / NOME_DO_APP / "A obra").mkdir(parents=True)
    (ICLOUD / NOME_DO_APP / "A obra" / "Capítulo 1.cbz").write_bytes(b"dela")
    no_ipad.arrumar()
    assert _grupos(client, obra_id) == {"com_ela": 1}
    _li(client, obra_id, 1)
    no_ipad.arrumar()
    assert (ICLOUD / NOME_DO_APP / "A obra" / "Capítulo 1.cbz").read_bytes() == b"dela"


def test_o_que_sai_do_app_continua_no_ipad(client):
    """Ela pode tirar do computador para abrir espaço, e ainda não ter lido."""
    obra_id = _obra(client, 1, 2)
    no_ipad.arrumar()
    no_ipad.ver_o_icloud()
    with SessionLocal() as db:
        um, dois = db.scalars(select(Capitulo.id).order_by(Capitulo.numero))
    client.delete(f"/api/capitulos/{dois}")
    assert _leitura(client, obra_id)["lido_ate"] is None  # o 1 ainda está com ela
    no_ipad.arrumar()
    assert len(_la()) == 2

    # Ela traz outro no lugar: o novo vai por cima do que o app tinha posto.
    _capitulo(client, obra_id, 2)
    no_ipad.arrumar()
    with SessionLocal() as db:
        la = db.scalar(select(NoIpad).where(NoIpad.capitulo_id.is_not(None), NoIpad.capitulo_id != um))
        assert (la.arquivo, la.capitulo_id == dois) == ("A obra/Capítulo 2.cbz", False)
    # Se ela já o apagou no iPad, também vai.
    with SessionLocal() as db:
        novo = la.capitulo_id
    client.delete(f"/api/capitulos/{novo}")
    (ICLOUD / NOME_DO_APP / "A obra" / "Capítulo 2.cbz").unlink()
    _capitulo(client, obra_id, 2)
    no_ipad.arrumar()
    assert len(_la()) == 2


def test_um_que_falha_e_tentado_de_novo(client, monkeypatch):
    _obra(client, 1)
    por_no_lugar = no_ipad.por_no_lugar

    def aberto(*_):
        raise PermissionError("o iCloud está com ele aberto")

    monkeypatch.setattr(no_ipad, "por_no_lugar", aberto)
    with pytest.raises(PermissionError):
        no_ipad.arrumar()
    assert "iCloud" in client.get("/api/no-ipad").json()["problema"] and client.get("/api/no-ipad").json()["mandando"] is None
    monkeypatch.setattr(no_ipad, "por_no_lugar", por_no_lugar)
    no_ipad.arrumar()
    assert len(_la()) == 1 and client.get("/api/no-ipad").json()["problema"] is None


def test_apagado_enquanto_ia(client, monkeypatch):
    _obra(client, 1)
    montar = no_ipad.exportacao.montar

    def apaga_e_monta(*args, **opcoes):
        with SessionLocal() as db:
            db.delete(db.scalar(select(Capitulo)))
            db.commit()
        return montar(*args, **opcoes)

    monkeypatch.setattr(no_ipad.exportacao, "montar", apaga_e_monta)
    no_ipad.arrumar()
    assert _la() == []


# ---------- O iCloud está mandando? ----------

@pytest.fixture
def relogio(monkeypatch):
    """Anda só quando o teste manda."""
    horas = {"agora": no_ipad._olhou_em}
    monkeypatch.setattr(no_ipad, "monotonic", lambda: horas["agora"])

    def passar(segundos: float) -> None:
        for _ in range(round(segundos / no_ipad.INTERVALO)):
            horas["agora"] += no_ipad.INTERVALO
            no_ipad.ver_o_icloud()

    passar.dormir = lambda segundos: horas.update(agora=horas["agora"] + segundos)
    return passar


def _problema(client) -> str | None:
    return client.get("/api/no-ipad").json()["problema"]


def test_quando_o_icloud_para_o_app_avisa(client, monkeypatch, relogio):
    _obra(client, 1, 2, 3)
    no_ipad.arrumar()
    subiram: set[str] = set()
    monkeypatch.setattr(icloud, "subiu", lambda arquivo: arquivo.name in subiram)
    assert client.get("/api/no-ipad").json()["subindo"] == 3
    relogio(no_ipad.PARADO - 60)
    assert _problema(client) is None
    subiram.add("Capítulo 1.cbz")  # devagar, mas anda
    relogio(no_ipad.PARADO)
    assert client.get("/api/no-ipad").json()["subindo"] == 2 and _problema(client) is None
    relogio.dormir(8 * 3600)  # o computador ficou desligado: não conta
    relogio(30)
    assert "parou de mandar" in _problema(client)
    subiram.update(("Capítulo 2.cbz", "Capítulo 3.cbz"))  # ela pôs a senha
    relogio(30)
    assert client.get("/api/no-ipad").json()["subindo"] == 0 and _problema(client) is None
    relogio(no_ipad.PARADO * 2)
    assert _problema(client) is None  # parado porque não falta nada


def test_so_esta_com_ela_o_que_o_icloud_ja_mandou(client, monkeypatch, relogio):
    obra_id = _obra(client, 1, 2, 3)
    subiram = {"Capítulo 1.cbz"}
    monkeypatch.setattr(icloud, "subiu", lambda arquivo: arquivo.name in subiram)
    no_ipad.arrumar()
    relogio(30)
    assert _grupos(client, obra_id) == {"com_ela": 1, "a_caminho": 2} and _marcas(client, obra_id) == [True, False, False]
    assert _leitura(client, obra_id)["vao_sozinhos"] is True
    mudancas = client.get("/api/no-ipad").json()["mudancas"]
    relogio(no_ipad.PARADO)  # ele parou: enquanto não volta, ela pode baixar os outros
    assert _grupos(client, obra_id) == {"com_ela": 1, "para_baixar": 2}
    assert _leitura(client, obra_id)["vao_sozinhos"] is False
    assert client.get("/api/no-ipad").json()["mudancas"] == mudancas + 1
    _baixar(client, obra_id, 2)
    no_ipad.arrumar()
    assert _grupos(client, obra_id) == {"com_ela": 2, "para_baixar": 1} and _numeros() == [1, 2, 3]
    subiram.update(("Capítulo 2.cbz", "Capítulo 3.cbz"))  # voltou
    relogio(30)
    assert _grupos(client, obra_id) == {"com_ela": 3} and _leitura(client, obra_id)["vao_sozinhos"] is True


def test_o_que_some_antes_de_chegar_ela_pode_baixar(client, monkeypatch):
    obra_id = _obra(client, 1, 2)
    monkeypatch.setattr(icloud, "subiu", lambda _arquivo: False)
    no_ipad.arrumar()
    (ICLOUD / NOME_DO_APP / "A obra" / "Capítulo 1.cbz").unlink()
    no_ipad.arrumar()
    no_ipad.ver_o_icloud()
    assert _la() == ["A obra/Capítulo 2.cbz"] and _grupos(client, obra_id) == {"a_caminho": 1, "para_baixar": 1}
    shutil.rmtree(ICLOUD)  # ela tirou o iCloud do computador
    no_ipad.ver_o_icloud()
    assert _grupos(client, obra_id) == {"para_baixar": 2}


def test_vao_poucos_de_cada_vez_na_ordem(client, monkeypatch):
    """Com muitos na pasta, o iCloud os manda fora de ordem: ela veria o 5 no iPad antes do 1."""
    subiram: set[str] = set()
    monkeypatch.setattr(icloud, "subiu", lambda arquivo: arquivo.name in subiram)
    obra_id = _obra(client, 1, 2, 3, 4, 5, 6)

    def olhar() -> tuple[int, int, int]:
        no_ipad.arrumar()
        no_ipad.ver_o_icloud()
        estado = client.get("/api/no-ipad").json()
        return estado["capitulos"], estado["subindo"], estado["na_vez"]

    assert olhar() == (3, 3, 3) and _numeros() == [1, 2, 3]
    assert _grupos(client, obra_id) == {"a_caminho": 6}
    mudancas = client.get("/api/no-ipad").json()["mudancas"]
    assert olhar() == (3, 3, 3) and client.get("/api/no-ipad").json()["mudancas"] == mudancas  # nada mudou
    subiram.add("Capítulo 1.cbz")
    assert olhar() == (4, 3, 2) and _numeros() == [1, 2, 3, 4]
    assert _grupos(client, obra_id) == {"com_ela": 1, "a_caminho": 5}
    subiram.update(f"Capítulo {n}.cbz" for n in (2, 3, 4))
    assert olhar() == (6, 2, 0)
    configuracoes.escolher_opcao("no_ipad", False)  # os que já estão na pasta ainda chegam
    assert olhar() == (6, 2, 0) and _grupos(client, obra_id) == {"com_ela": 4, "a_caminho": 2}


def test_os_que_esperam_a_vez_sao_para_baixar_se_ela_desliga(client, monkeypatch):
    monkeypatch.setattr(icloud, "subiu", lambda _arquivo: False)
    obra_id = _obra(client, 1, 2, 3, 4, 5)
    no_ipad.arrumar()
    assert _grupos(client, obra_id) == {"a_caminho": 5}
    client.patch("/api/configuracoes", json={"no_ipad": False})
    no_ipad.arrumar()
    assert _grupos(client, obra_id) == {"a_caminho": 3, "para_baixar": 2}


def test_os_que_a_versao_de_antes_pos_todos_juntos_vao_de_novo_na_ordem(client, monkeypatch):
    obra_id = _obra(client, *range(1, 9))
    no_ipad.arrumar()
    for numero in range(1, 9):
        _mudar(numero, baixado_em=datetime.now())
    monkeypatch.setattr(icloud, "subiu", lambda arquivo: arquivo.name == "Capítulo 5.cbz")
    tirar = no_ipad._tirar

    def um_esta_aberto(raiz, la):
        if "7" in la.arquivo:
            raise PermissionError("o iCloud está com ele aberto")
        tirar(raiz, la)

    monkeypatch.setattr(no_ipad, "_tirar", um_esta_aberto)
    configuracoes.marcar_versao_feita("poucos_por_vez", 0)
    no_ipad.rever_os_de_antes()
    assert _numeros() == [5, 7] and _la() == ["A obra/Capítulo 5.cbz", "A obra/Capítulo 7.cbz"]
    no_ipad.arrumar()
    assert _numeros() == [1, 2, 5, 7]
    assert _grupos(client, obra_id) == {"com_ela": 1, "a_caminho": 7}
    no_ipad.rever_os_de_antes()  # só da primeira vez
    assert _numeros() == [1, 2, 5, 7]


def test_desligado_os_proximos_nao_vao_sozinhos(client):
    obra_id = _obra(client, 1)
    no_ipad.arrumar()
    no_ipad.ver_o_icloud()
    configuracoes.escolher_opcao("no_ipad", False)
    leitura = _leitura(client, obra_id)
    assert (leitura["no_ipad"], leitura["vao_sozinhos"]) == (True, False)


def test_o_computador_dormindo_nao_conta_como_parado(client, monkeypatch, relogio):
    _obra(client, 1)
    no_ipad.arrumar()
    monkeypatch.setattr(icloud, "subiu", lambda _arquivo: False)
    relogio(30)
    relogio.dormir(8 * 3600)
    relogio(30)
    assert _problema(client) is None


def test_a_marca_do_icloud_num_arquivo_de_fora(tmp_path, monkeypatch):
    monkeypatch.undo()
    (tmp_path / "um.cbz").write_bytes(b"um arquivo qualquer")
    assert icloud.subiu(tmp_path / "um.cbz") is False
    assert icloud.subiu(tmp_path) is False
    assert icloud.subiu(tmp_path / "nao existe.cbz") is False


# ---------- A lista de leitura ----------

def test_os_que_o_app_mandou_nao_contam_como_lidos(client):
    """Ela baixa o 4 por conta própria: os que o app pôs no iPad ontem, ela pode nem ter aberto."""
    obra_id = _obra(client, 1, 2, 3)
    no_ipad.arrumar()
    with SessionLocal() as db:
        for capitulo in db.scalars(select(Capitulo)):
            capitulo.baixado_em = datetime(ONTEM.year, ONTEM.month, ONTEM.day, 20)
        db.commit()
    assert _leitura(client, obra_id)["perguntar"] is True
    _capitulo(client, obra_id, 4)
    _baixar(client, obra_id, 4)
    assert _leitura(client, obra_id)["lido_ate"] is None


# ---------- O peso ----------

def test_as_paginas_vao_em_jpeg_so_se_ficam_menores(tmp_path):
    import numpy as np

    from app.services.exportacao import CapituloParaExportar, PaginaParaExportar, montar

    desenho = np.random.default_rng(1).normal(128, 40, (60, 40, 3)).clip(0, 255).astype("uint8")
    Image.fromarray(desenho).resize((400, 600), Image.Resampling.BICUBIC).save(tmp_path / "desenho.png")
    Image.new("RGB", (400, 600), "white").save(tmp_path / "branca.png")
    Image.new("RGBA", (40, 60), (255, 0, 0, 0)).save(tmp_path / "transparente.png")
    Image.new("RGB", (40, 60), "red").save(tmp_path / "original.webp")
    nomes = ["desenho.png", "branca.png", "transparente.png", "original.webp"]
    capitulo = CapituloParaExportar("A obra", 1, None, [PaginaParaExportar(tmp_path / n, 400, 600) for n in nomes], 0)
    with zipfile.ZipFile(io.BytesIO(montar(capitulo, "cbz", leve=True))) as cbz:
        assert [n for n in cbz.namelist() if n != "ComicInfo.xml"] == ["001.jpg", "002.png", "003.png", "004.webp"]
        with Image.open(cbz.open("001.jpg")) as leve, Image.open(tmp_path / "desenho.png") as inteira:
            assert np.abs(np.asarray(leve).astype(int) - np.asarray(inteira)).mean() < 2
    with zipfile.ZipFile(io.BytesIO(montar(capitulo, "cbz"))) as cbz:
        assert cbz.read("001.png") == (tmp_path / "desenho.png").read_bytes()
    with pymupdf.open(stream=montar(capitulo, "pdf", leve=True)) as pdf:
        assert [pdf.extract_image(folha.get_images()[0][0])["ext"] for folha in pdf] == ["jpeg", "png", "png", "jpeg"]

def test_a_pasta_com_o_nome_de_antes_do_app_muda_sozinha(client):
    _obra(client, 1, 2)
    no_ipad.arrumar()
    antes, la = _numeros_e_mudancas(), _la()
    (ICLOUD / NOME_DO_APP).rename(ICLOUD / NOME_DE_ANTES)
    with open(ICLOUD / NOME_DE_ANTES / la[0], "rb"):  # aberto: o Windows não deixa mudar o nome, e ela continua servindo
        no_ipad.arrumar()
        assert no_ipad.pasta() == ICLOUD / NOME_DE_ANTES
        assert _numeros_e_mudancas() == antes
    no_ipad.arrumar()
    assert [p.name for p in ICLOUD.iterdir()] == [NOME_DO_APP]
    assert (_numeros_e_mudancas(), _la()) == (antes, la)  # nenhum foi de novo

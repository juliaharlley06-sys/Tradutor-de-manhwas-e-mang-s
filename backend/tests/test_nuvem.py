"""Site na internet: ligar na conta do Cloudflare e enviar sozinho os capítulos prontos.

Tudo com um Cloudflare falso (httpx.MockTransport) e um armazenamento falso: nada sai do computador.
"""

import io
import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import DATA_DIR
from app.core.db import Base, SessionLocal, engine, migrar
from app.main import app
from app.models.tabelas import Capitulo, Obra
from app.services import configuracoes, nuvem

CONTA = "0123456789abcdef0123456789abcdef"
TOKEN = "token-de-teste-com-mais-de-vinte-letras"


class CloudflareFalso:
    def __init__(self, com_protecao=False, r2_ativo=True):
        self.com_protecao = com_protecao
        self.r2_ativo = r2_ativo
        self.balde = False
        self.porteiros: list[dict] = []
        self.endereco_ligado = False

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        caminho = pedido.url.path.removeprefix("/client/v4")
        assert pedido.headers["authorization"] == f"Bearer {TOKEN}"
        ok = lambda resultado: httpx.Response(200, json={"success": True, "errors": [], "result": resultado})  # noqa: E731
        if caminho == "/user/tokens/verify":
            return ok({"id": "id-do-token", "status": "active"})
        if caminho == f"/accounts/{CONTA}/r2/buckets/tradutor-manhwas":
            if not self.r2_ativo:
                return httpx.Response(403, json={"success": False, "errors": [{"code": 10042, "message": "Please enable R2"}]})
            return ok({"name": "tradutor-manhwas"}) if self.balde else httpx.Response(404, json={"success": False})
        if caminho == f"/accounts/{CONTA}/r2/buckets" and pedido.method == "POST":
            assert json.loads(pedido.content) == {"name": "tradutor-manhwas"}
            self.balde = True
            return ok({})
        if caminho == f"/accounts/{CONTA}/workers/subdomain":
            return ok({"subdomain": "julia"})
        if caminho == f"/accounts/{CONTA}/workers/scripts/tradutor-manhwas" and pedido.method == "PUT":
            corpo = pedido.content.decode("utf-8", "replace")
            inicio = corpo.index('{"main_module"')
            metadados = json.JSONDecoder().raw_decode(corpo[inicio:])[0]
            assert "export default" in corpo  # o código do porteiro foi junto
            self.porteiros.append(metadados)
            return ok({})
        if caminho == f"/accounts/{CONTA}/workers/scripts/tradutor-manhwas/subdomain":
            self.endereco_ligado = json.loads(pedido.content)["enabled"]
            return ok({})
        if caminho == f"/accounts/{CONTA}/access/organizations":
            return ok({"auth_domain": "julia.cloudflareaccess.com"})
        if caminho == f"/accounts/{CONTA}/access/apps":
            apps = [{"domain": "outro.julia.workers.dev", "aud": "nao-e-esse"}]
            if self.com_protecao:
                apps.append({"domain": "tradutor-manhwas.julia.workers.dev", "aud": "aud-certo"})
            return ok(apps)
        raise AssertionError(f"pedido inesperado: {pedido.method} {caminho}")


class ArmazemFalso:
    def __init__(self):
        self.objetos: dict[str, tuple[bytes, str]] = {}
        self.envios = 0

    def enviar(self, chave, dados, tipo):
        self.objetos[chave] = (dados, tipo)
        self.envios += 1

    def apagar(self, chaves):
        for chave in chaves:
            self.objetos.pop(chave, None)

    def json(self, chave):
        return json.loads(self.objetos[chave][0])


@pytest.fixture
def limpo(tmp_path, monkeypatch):
    interface = tmp_path / "dist"
    (interface / "assets").mkdir(parents=True)
    (interface / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (interface / "assets" / "app-123.js").write_text("console.log(1)", encoding="utf-8")
    monkeypatch.setattr(nuvem, "INTERFACE", interface)
    configuracoes._gravar({})
    shutil.rmtree(DATA_DIR / "nuvem", ignore_errors=True)
    nuvem._situacao.update(estado="desligado", mensagem="")
    Base.metadata.create_all(engine)
    migrar()
    with SessionLocal() as db:  # cada teste começa com a biblioteca vazia
        for obra in db.query(Obra).all():
            db.delete(obra)
        db.commit()
    yield interface
    configuracoes._gravar({})
    shutil.rmtree(DATA_DIR / "nuvem", ignore_errors=True)


def _imagem(cor, tamanho=(60, 90)):
    buffer = io.BytesIO()
    Image.new("RGB", tamanho, cor).save(buffer, format="PNG")
    return buffer.getvalue()


def _obra_com_capitulos(client, titulo, numeros):
    obra_id = client.post("/api/obras", json={"titulo": titulo, "idioma_original": "en"}).json()["id"]
    ids = []
    for numero in numeros:
        arquivos = [("arquivos", (f"{i}.png", _imagem((10 * i, 50, 90)), "image/png")) for i in (1, 2)]
        resposta = client.post(f"/api/obras/{obra_id}/capitulos", files=arquivos, data={"numero": str(numero)})
        ids.append(resposta.json()["id"])
    return obra_id, ids


def _deixar_pronto(capitulo_id, cor=(0, 200, 0)):
    with SessionLocal() as db:
        capitulo = db.get(Capitulo, capitulo_id)
        pasta = DATA_DIR / "obras" / "teste-nuvem"
        pasta.mkdir(parents=True, exist_ok=True)
        agora = datetime.now()
        for pagina in capitulo.paginas:
            traduzida = pasta / f"{pagina.id}-{cor[0]}-traduzida.png"
            traduzida.write_bytes(_imagem(cor))
            pagina.limpeza_feita_em = agora
            pagina.insercao_feita_em = agora
            pagina.arquivo_traduzido = str(traduzida.relative_to(DATA_DIR))
            pagina.insercao_desatualizada = False
        db.commit()


def _ligar(cloudflare=None):
    return nuvem.ligar(CONTA, TOKEN, transport=httpx.MockTransport(cloudflare or CloudflareFalso()))


def test_ligar_cria_o_balde_o_porteiro_e_o_endereco(limpo):
    cf = CloudflareFalso()
    situacao = nuvem.ligar(CONTA.upper(), f"  {TOKEN} ", transport=httpx.MockTransport(cf))
    assert cf.balde and cf.endereco_ligado
    assert situacao["url"] == "https://tradutor-manhwas.julia.workers.dev"
    assert situacao["ligada"] and not situacao["protecao_ligada"]
    assert situacao["token_final"] == TOKEN[-4:] and TOKEN not in json.dumps(situacao)
    variaveis = {b["name"]: b for b in cf.porteiros[-1]["bindings"]}
    assert variaveis["BALDE"] == {"type": "r2_bucket", "name": "BALDE", "bucket_name": "tradutor-manhwas"}
    assert variaveis["EQUIPE"]["text"] == "" and variaveis["AUD"]["text"] == ""  # trancado até ligar a proteção

    # Ela liga a proteção no painel: o app descobre e manda o porteiro de novo, uma vez só.
    cf.com_protecao = True
    nuvem.conferir_protecao(transport=httpx.MockTransport(cf))
    variaveis = {b["name"]: b for b in cf.porteiros[-1]["bindings"]}
    assert variaveis["EQUIPE"]["text"] == "julia.cloudflareaccess.com" and variaveis["AUD"]["text"] == "aud-certo"
    assert nuvem.situacao()["protecao_ligada"]
    enviados = len(cf.porteiros)
    nuvem.conferir_protecao(transport=httpx.MockTransport(cf))
    assert len(cf.porteiros) == enviados


def test_erros_viram_mensagens_claras(limpo):
    with pytest.raises(nuvem.ErroNaNuvem, match="32 letras"):
        nuvem.ligar("123", TOKEN)
    with pytest.raises(nuvem.ErroNaNuvem, match="R2"):
        _ligar(CloudflareFalso(r2_ativo=False))
    assert not nuvem.ligada()
    with TestClient(app) as client:
        resposta = client.put("/api/nuvem", json={"conta": "abc", "token": TOKEN})
        assert resposta.status_code == 400 and "32 letras" in resposta.json()["detail"]
        assert client.get("/api/modo").json() == {"nuvem": False}
        assert client.get("/api/nuvem").json()["estado"] == "desligado"


def test_envia_so_os_capitulos_prontos_e_so_o_que_mudou(limpo):
    armazem = ArmazemFalso()
    with TestClient(app) as client:
        obra_id, (pronto, pela_metade) = _obra_com_capitulos(client, "Obra na nuvem", [1, 2])
        _deixar_pronto(pronto)
        _ligar()
        nuvem.sincronizar(armazem)

    obras = armazem.json("dados/obras.json")
    assert [(o["id"], o["titulo"], o["total_capitulos"]) for o in obras] == [(obra_id, "Obra na nuvem", 1)]
    obra = armazem.json(f"dados/obra-{obra_id}.json")
    assert [c["id"] for c in obra["capitulos"]] == [pronto]
    assert "paginas" not in obra["capitulos"][0]
    capitulo = armazem.json(f"dados/capitulo-{pronto}.json")
    assert capitulo["obra_titulo"] == "Obra na nuvem" and len(capitulo["paginas"]) == 2
    url = capitulo["paginas"][0]["imagem_traduzida_url"]
    assert url.startswith("/img/p") and url.endswith(".webp")
    dados, tipo = armazem.objetos[url.removeprefix("/")]
    assert tipo == "image/webp"
    with Image.open(io.BytesIO(dados)) as imagem:  # a versão com a tradução, sem trocar o tamanho
        assert imagem.size == (60, 90) and imagem.convert("RGB").getpixel((30, 45))[1] > 180
    assert f"dados/capitulo-{pela_metade}.json" not in armazem.objetos
    assert armazem.objetos["site/index.html"] == (b"<html>app</html>", "text/html; charset=utf-8")
    assert armazem.objetos["site/assets/app-123.js"][1] == "application/javascript"
    assert nuvem.situacao()["capitulos_no_site"] == 1 and nuvem.situacao()["estado"] == "em_dia"

    # Nada mudou: nada é enviado de novo.
    envios = armazem.envios
    nuvem.sincronizar(armazem)
    assert armazem.envios == envios

    # O segundo fica pronto: entra, e os dois se ligam (anterior/próximo).
    _deixar_pronto(pela_metade)
    nuvem.sincronizar(armazem)
    assert armazem.json(f"dados/capitulo-{pronto}.json")["proximo_capitulo_id"] == pela_metade
    assert armazem.json(f"dados/capitulo-{pela_metade}.json")["capitulo_anterior_id"] == pronto
    assert armazem.json("dados/obras.json")[0]["total_capitulos"] == 2


def test_capitulo_desatualizado_fica_com_a_versao_antiga_e_apagado_sai(limpo):
    armazem = ArmazemFalso()
    with TestClient(app) as client:
        obra_id, (primeiro, segundo) = _obra_com_capitulos(client, "Obra que muda", [1, 2])
        _deixar_pronto(primeiro)
        _deixar_pronto(segundo)
        _ligar()
        nuvem.sincronizar(armazem)
        imagens_antigas = {c for c in armazem.objetos if c.startswith("img/")}

        # Regra nova: o primeiro volta a ficar desatualizado e muda de número. Continua no site,
        # com as páginas antigas e o número novo.
        with SessionLocal() as db:
            capitulo = db.get(Capitulo, primeiro)
            capitulo.paginas[0].insercao_desatualizada = True
            capitulo.numero = 1.5
            db.commit()
        nuvem.sincronizar(armazem)
        detalhe = armazem.json(f"dados/capitulo-{primeiro}.json")
        assert detalhe["numero"] == 1.5 and imagens_antigas <= set(armazem.objetos)

        # Fica pronto de novo com páginas novas: as imagens antigas dele saem do site.
        _deixar_pronto(primeiro, cor=(200, 0, 0))
        nuvem.sincronizar(armazem)
        novas = {p["imagem_url"].removeprefix("/") for p in armazem.json(f"dados/capitulo-{primeiro}.json")["paginas"]}
        assert novas <= set(armazem.objetos) and not (novas & imagens_antigas)
        assert len([c for c in armazem.objetos if c.startswith("img/")]) == 4

        # Apagado na biblioteca: sai do site (dados e imagens).
        assert client.delete(f"/api/capitulos/{segundo}").status_code == 204
        nuvem.sincronizar(armazem)
        assert f"dados/capitulo-{segundo}.json" not in armazem.objetos
        assert len([c for c in armazem.objetos if c.startswith("img/")]) == 2
        assert armazem.json(f"dados/obra-{obra_id}.json")["total_capitulos"] == 1

        # Obra apagada: some da lista.
        assert client.delete(f"/api/obras/{obra_id}").status_code == 204
        nuvem.sincronizar(armazem)
        assert armazem.json("dados/obras.json") == []
        assert not [c for c in armazem.objetos if c.startswith(("img/", "dados/obra-", "dados/capitulo-"))]


def test_desligar_apagando_tudo(limpo):
    armazem = ArmazemFalso()
    with TestClient(app) as client:
        _, (capitulo,) = _obra_com_capitulos(client, "Obra para apagar", [1])
        _deixar_pronto(capitulo)
        _ligar()
        nuvem.sincronizar(armazem)
        assert armazem.objetos
        nuvem.desligar(apagar_tudo=True, armazem=armazem)
    assert armazem.objetos == {} and not nuvem.ligada()
    assert "nuvem" not in configuracoes._ler()


def test_pagina_muito_alta_vai_em_jpeg(tmp_path):
    caminho = tmp_path / "tira.png"
    Image.new("RGB", (200, 17000), (240, 240, 240)).save(caminho)
    dados, tipo = nuvem.imagem_leve(caminho)
    assert tipo == "image/jpeg"
    with Image.open(io.BytesIO(dados)) as imagem:
        assert imagem.size == (200, 17000)


def test_porteiro_no_node():
    """Os testes do porteiro (JavaScript) rodam no Node, se ele estiver instalado."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node não instalado")
    teste = Path(__file__).with_name("nuvem_worker.test.mjs")
    resultado = subprocess.run([node, "--test", str(teste)], capture_output=True, text=True, timeout=120)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr

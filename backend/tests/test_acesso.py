"""Acesso pelo iPad com PIN: o computador entra direto; outro aparelho só com o PIN."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import acesso, configuracoes

IPAD = {"X-Forwarded-For": "192.168.0.50"}  # como o Vite encaminha um pedido do iPad
TAILSCALE = {"X-Forwarded-For": "100.101.102.103"}


@pytest.fixture
def client():
    configuracoes._gravar({})
    acesso._erros.clear()
    with TestClient(app) as c:
        yield c
    configuracoes._gravar({})
    acesso._erros.clear()


def test_computador_entra_sem_pin(client):
    assert client.get("/api/obras").status_code == 200
    situacao = client.get("/api/acesso").json()
    assert situacao["do_computador"] and situacao["liberado"] and "enderecos" in situacao
    # "127.0.0.1" no X-Forwarded-For (o Vite no próprio computador) também é o computador
    assert client.get("/api/obras", headers={"X-Forwarded-For": "127.0.0.1"}).status_code == 200


def test_ipad_sem_pin_definido_nao_entra(client):
    resposta = client.get("/api/obras", headers=IPAD)
    assert resposta.status_code == 401 and resposta.json()["codigo"] == "pin"
    situacao = client.get("/api/acesso", headers=IPAD).json()
    assert not situacao["liberado"] and not situacao["pin_definido"] and "enderecos" not in situacao
    assert client.post("/api/acesso/entrar", json={"pin": "1234"}, headers=IPAD).status_code == 403
    assert client.get("/api/health", headers=IPAD).status_code == 200  # livre


def test_ipad_entra_com_o_pin_e_fica_lembrado(client):
    assert client.put("/api/acesso/pin", json={"pin": "2468"}).status_code == 204
    assert "pin_hash" in configuracoes._ler()["acesso"] and "2468" not in str(configuracoes._ler())

    assert client.post("/api/acesso/entrar", json={"pin": "1111"}, headers=IPAD).status_code == 401
    certo = client.post("/api/acesso/entrar", json={"pin": "2468"}, headers=IPAD)
    assert certo.status_code == 200 and acesso.COOKIE in certo.cookies
    assert client.get("/api/obras", headers=IPAD).status_code == 200  # o cookie ficou
    assert client.get("/api/acesso", headers=IPAD).json()["liberado"]

    # O iPad não troca o PIN; o computador troca, e o iPad precisa digitar de novo.
    assert client.put("/api/acesso/pin", json={"pin": "9999"}, headers=IPAD).status_code == 403
    assert client.put("/api/acesso/pin", json={"pin": "1357"}).status_code == 204
    assert client.get("/api/obras", headers=IPAD).status_code == 401


def test_endereco_inventado_no_inicio_nao_engana(client):
    """Quem pede pode pôr "127.0.0.1" no X-Forwarded-For; vale o último (posto pelo Vite)."""
    enganando = {"X-Forwarded-For": "127.0.0.1, 100.101.102.103"}
    assert client.get("/api/obras", headers=enganando).status_code == 401


def test_muitos_erros_fazem_esperar(client):
    client.put("/api/acesso/pin", json={"pin": "2468"})
    for _ in range(acesso.TENTATIVAS - 1):
        assert client.post("/api/acesso/entrar", json={"pin": "0000"}, headers=TAILSCALE).status_code == 401
    assert client.post("/api/acesso/entrar", json={"pin": "0000"}, headers=TAILSCALE).status_code == 429
    # Nem o certo entra durante a espera.
    assert client.post("/api/acesso/entrar", json={"pin": "2468"}, headers=TAILSCALE).status_code == 429
    # Outro aparelho não é afetado.
    assert client.post("/api/acesso/entrar", json={"pin": "2468"}, headers=IPAD).status_code == 200


def test_pin_so_com_numeros(client):
    assert client.put("/api/acesso/pin", json={"pin": "12"}).status_code == 422
    assert client.put("/api/acesso/pin", json={"pin": "abcd"}).status_code == 422


def test_endereco_seguro_do_tailscale_pede_pin(client):
    """Pelo `tailscale serve` o pedido chega de 127.0.0.1 no Vite: não pode passar pelo computador."""
    pelo_servidor_seguro = [
        {"X-Forwarded-For": "100.101.102.103, 127.0.0.1", "Host": "meu-pc.tailnet.ts.net"},
        {"X-Forwarded-For": "127.0.0.1", "Host": "meu-pc.tailnet.ts.net"},
        {"X-Forwarded-For": "127.0.0.1", "Host": "localhost:5173", "Tailscale-User-Login": "alguem@exemplo.com"},
    ]
    for cabecalhos in pelo_servidor_seguro:
        assert client.get("/api/obras", headers=cabecalhos).status_code == 401, cabecalhos
    # O computador abrindo por localhost continua livre.
    assert client.get("/api/obras", headers={"X-Forwarded-For": "::1", "Host": "localhost:5173"}).status_code == 200
    assert client.get("/api/obras", headers={"X-Forwarded-For": "127.0.0.1", "Host": "[::1]:5173"}).status_code == 200

"""Acesso de outros aparelhos (iPad, celular) com PIN.

O app roda no computador da usuária. Para usar no iPad (no Wi-Fi de casa ou de qualquer lugar pelo
Tailscale), a interface aceita conexões de outros aparelhos, e o backend exige um PIN para elas:

- **No próprio computador** não pede PIN. O backend só escuta em 127.0.0.1; os outros aparelhos
  chegam pelo Vite (`frontend/vite.config.ts`, `xfwd`), que acrescenta o endereço de quem pediu
  no fim do `X-Forwarded-For`. Vale o **último** endereço da lista (o que o Vite pôs; o resto
  pode ter sido inventado por quem pediu).
- **De outro aparelho:** precisa do PIN uma vez; depois fica um cookie (1 ano). Trocar o PIN
  desliga todos os aparelhos. Sem PIN definido, outros aparelhos não entram.
- PIN guardado só como hash (PBKDF2) em `data/configuracoes.json`; 5 erros seguidos fazem esperar.
"""

import hashlib
import hmac
import ipaddress
import secrets
import socket
import threading
import time

from app.services import configuracoes

COOKIE = "tradutor_acesso"
DURACAO_DO_COOKIE = 365 * 24 * 3600
TENTATIVAS = 5  # erros seguidos antes de esperar
ESPERA = 60  # segundos de espera depois de errar demais
_ITERACOES = 200_000

_trava = threading.Lock()
_erros: dict[str, tuple[int, float]] = {}  # endereço → (erros seguidos, até quando esperar)


def _hash(pin: str, sal: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), sal, _ITERACOES).hex()


def pin_definido() -> bool:
    return bool(configuracoes._ler().get("acesso", {}).get("pin_hash"))


def definir_pin(pin: str) -> None:
    """Guarda o PIN novo (só o hash). Todos os aparelhos precisam digitar de novo."""
    sal = secrets.token_bytes(16)
    with configuracoes._trava:
        dados = configuracoes._ler()
        dados["acesso"] = {"pin_hash": _hash(pin, sal), "sal": sal.hex(), "segredo": secrets.token_hex(32)}
        configuracoes._gravar(dados)


def remover_pin() -> None:
    with configuracoes._trava:
        dados = configuracoes._ler()
        dados.pop("acesso", None)
        configuracoes._gravar(dados)


def _token() -> str | None:
    acesso = configuracoes._ler().get("acesso", {})
    if not acesso.get("segredo") or not acesso.get("pin_hash"):
        return None
    return hmac.new(bytes.fromhex(acesso["segredo"]), acesso["pin_hash"].encode(), hashlib.sha256).hexdigest()


def cookie_valido(valor: str | None) -> bool:
    token = _token()
    return bool(valor and token and hmac.compare_digest(valor, token))


def conferir_pin(pin: str, endereco: str) -> tuple[bool, int]:
    """(certo, segundos para esperar). Depois de errar demais, nem confere até passar a espera."""
    agora = time.monotonic()
    with _trava:
        erros, ate = _erros.get(endereco, (0, 0.0))
        if ate > agora:
            return False, int(ate - agora) + 1
    acesso = configuracoes._ler().get("acesso", {})
    certo = bool(acesso.get("pin_hash")) and hmac.compare_digest(
        _hash(pin, bytes.fromhex(acesso.get("sal", ""))), acesso["pin_hash"]
    )
    with _trava:
        if certo:
            _erros.pop(endereco, None)
            return True, 0
        erros += 1
        if erros >= TENTATIVAS:
            _erros[endereco] = (0, agora + ESPERA)
            return False, ESPERA
        _erros[endereco] = (erros, 0.0)
        return False, 0


def token_do_cookie() -> str | None:
    return _token()


def endereco_de_quem_pediu(cliente: str | None, encaminhado: str | None) -> str:
    """O aparelho que fez o pedido (para contar os erros de PIN): no X-Forwarded-For, o último
    endereço que não é deste computador (o Vite e o `tailscale serve` acrescentam no fim)."""
    cliente = cliente or ""
    if encaminhado and _local(cliente):
        for parte in reversed(encaminhado.split(",")):
            if not _local(parte.strip()):
                return parte.strip()
    return cliente


def _local(endereco: str) -> bool:
    try:
        ip = ipaddress.ip_address(endereco.removeprefix("::ffff:"))
    except ValueError:
        return endereco in ("localhost", "testclient")  # "testclient" = cliente de teste do FastAPI
    return ip.is_loopback


# Nome com que o navegador abriu a interface no próprio computador ("testserver" = testes).
NOMES_DESTE_COMPUTADOR = {"localhost", "127.0.0.1", "[::1]", "testserver"}


def _nome_do_host(host: str) -> str:
    host = host.strip().lower()
    if host.startswith("["):  # [::1]:5173
        return host.split("]")[0] + "]"
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def e_do_computador(cliente: str | None, cabecalhos) -> bool:
    """O pedido veio do próprio computador (não pede PIN)?

    Pelo endereço seguro do Tailscale (`tailscale serve` → Vite → backend) todos os pedidos chegam
    de 127.0.0.1, então também conta o nome usado no navegador (localhost) e a ausência dos
    cabeçalhos que o Tailscale põe (`Tailscale-User-Login`…).
    """
    if any(nome.lower().startswith("tailscale-") for nome in cabecalhos.keys()):
        return False
    if not _local(cliente or ""):
        return False
    encaminhado = cabecalhos.get("x-forwarded-for")
    if not encaminhado:
        return True  # direto no backend, que só escuta neste computador
    if not all(_local(parte.strip()) for parte in encaminhado.split(",")):
        return False
    return _nome_do_host(cabecalhos.get("host") or "") in NOMES_DESTE_COMPUTADOR


def enderecos_na_rede() -> list[dict[str, str]]:
    """Endereços para abrir o app em outro aparelho: o da rede de casa e o do Tailscale (100.x)."""
    ips: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    resultado = []
    for ip in sorted(ips):
        endereco = ipaddress.ip_address(ip)
        if endereco.is_loopback or endereco.is_link_local:
            continue
        tailscale = endereco in ipaddress.ip_network("100.64.0.0/10")
        if tailscale or endereco.is_private:
            resultado.append({"tipo": "tailscale" if tailscale else "casa", "url": f"http://{ip}:5173"})
    return sorted(resultado, key=lambda e: e["tipo"] != "casa")

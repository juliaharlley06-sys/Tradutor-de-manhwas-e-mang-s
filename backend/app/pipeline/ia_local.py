"""Tradutor gratuito principal: uma I.A. de tradução que roda no computador, na placa de vídeo.

Usa o Hy-MT2 1.8B (Tencent, maio/2026, licença Apache 2.0) no llama.cpp (llama-server, versão Vulkan:
31 MB, serve para NVIDIA/AMD). Diferente do NLLB (`traducao_local`, que ficou de reserva), ele recebe as
falas anteriores do capítulo e segue instruções ("português do Brasil"). Escolhido num teste com 105 falas
reais contra um gabarito: 62,7 (NLLB 56,8; TranslateGemma 4B 59,6 e seis vezes mais lento). Usa ~2,2 GB da
placa de vídeo e leva ~0,4 s por fala numa GTX 1650.

O contexto vai como uma conversa (fala → tradução já feita). O modelo pequeno se confunde com o contexto
escrito dentro do pedido: ele traduz as falas anteriores junto.
"""

import atexit
import hashlib
import json
import logging
import os
import re
import secrets
import socket
import subprocess
import sys
import time
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path

import httpx

from app.core.config import DATA_DIR, MODELOS_DIR
from app.pipeline.importacao import ErroImportacao

TAMANHO_DOWNLOAD = "2 GB"
PASTA = MODELOS_DIR / "hy-mt2-1.8b"

# Versões fixas, conferidas pelo SHA-256 depois de baixar.
VERSAO_MOTOR = "b13759"
MOTOR_URL = (
    f"https://github.com/ggml-org/llama.cpp/releases/download/{VERSAO_MOTOR}/"
    f"llama-{VERSAO_MOTOR}-bin-win-vulkan-x64.zip"
)
MOTOR_SHA256 = "fd87831806e9cfb0287c46d0d923fd31fc040abbc57b0e3c72177a800963d8b8"
MOTOR = PASTA / f"motor-{VERSAO_MOTOR}" / "llama-server.exe"
MODELO_URL = (
    "https://huggingface.co/tencent/Hy-MT2-1.8B-GGUF/resolve/"
    "6c541cd9ceb0f6ae60efb2c29fb597a498203db1/Hy-MT2-1.8B-Q8_0.gguf"
)
MODELO_SHA256 = "5c3fe0b1408a5ceb0143184ef247b11b579c525f4b02b060e6c851bb76fef1a4"
MODELO = PASTA / "Hy-MT2-1.8B-Q8_0.gguf"

PEDIDO = (
    "Translate the following text into Brazilian Portuguese. Note that you should only output the "
    "translated result without any additional explanation:\n\n{}"
)
# Quantas falas anteriores vão junto: de FALAS_ANTES a FALAS_ANTES + PASSO - 1. A janela anda de PASSO em
# PASSO para o começo do pedido ficar igual entre uma fala e outra (o servidor reaproveita o que já leu).
FALAS_ANTES = 6
PASSO = 12
CONTEXTO = 4096  # tokens
MEMORIA_DE_VIDEO = 2500  # MiB livres para rodar na placa de vídeo
_PLACA_DEDICADA = re.compile(r"nvidia|geforce|\brtx\b|\bgtx\b|radeon\s+rx|\barc\b", re.IGNORECASE)

registro = logging.getLogger(__name__)


def ligada() -> bool:
    """Só no Windows (o motor baixado é o do Windows). Os testes desligam, para não baixar 2 GB."""
    return sys.platform == "win32" and not os.environ.get("TRADUTOR_SEM_IA_LOCAL")


def esta_baixado() -> bool:
    return MOTOR.exists() and MODELO.exists()


def tamanho_estimado(texto: str) -> int:
    """Quantos tokens um texto ocupa na conversa, com folga (o pedido em volta dele incluído)."""
    return len(texto.encode()) // 2 + 45


def que_cabem(texto: str, antes: Sequence[tuple[str, str]], resposta: int) -> list[tuple[str, str]]:
    """As falas anteriores mais recentes que cabem junto com o texto e a resposta. Pedido maior que o
    CONTEXTO é recusado pelo programa."""
    livre = CONTEXTO - resposta - tamanho_estimado(texto)
    cabem = 0
    for original, traducao in reversed(antes):
        livre -= tamanho_estimado(original) + tamanho_estimado(traducao)
        if livre < 0:
            break
        cabem += 1
    return list(antes[len(antes) - cabem :])


def janela(posicao: int) -> int:
    """Onde começa o contexto da fala número `posicao` (contando do zero)."""
    return max(0, posicao // PASSO * PASSO - FALAS_ANTES)


_ASPAS = str.maketrans({"“": '"', "”": '"', "«": '"', "»": '"', "‘": "'", "’": "'"})
_TEM_ASPAS = re.compile(r"""["“”«»「」『』]|(?<!\w)['‘]""")
# "Puna-me!", "Deixe-me ver" → "Me puna!", "Me deixe ver": o modelo escreve formal, e fala de mangá não.
_ENCLISE_ME = re.compile(r"(?<![-\w])([^\W\d_]{3,})-(me)\b(?!-)", re.IGNORECASE)


def _me_antes(m: re.Match) -> str:
    verbo, me = m.groups()
    if verbo.isupper():
        return f"{me.upper()} {verbo}"
    return f"Me {verbo.lower()}" if verbo[0].isupper() else f"me {verbo}"


def arrumar(original: str, saida: str) -> str:
    """Tira os enfeites que o modelo põe em volta da tradução e a deixa no jeito das falas do app."""
    saida = " ".join(saida.translate(_ASPAS).replace("…", "...").split())
    if "*" not in original:
        saida = saida.replace("*", "")
    if not _TEM_ASPAS.search(original):
        saida = saida.replace('"', "")
    return _ENCLISE_ME.sub(_me_antes, saida).strip()


# ---------- Download ----------

def _sha256(arquivo: Path) -> str:
    conta = hashlib.sha256()
    with arquivo.open("rb") as f:
        while pedaco := f.read(1 << 20):
            conta.update(pedaco)
    return conta.hexdigest()


def _baixar_arquivo(url: str, destino: Path, sha256: str, ao_avisar: Callable[[str], None]) -> None:
    """Baixa para `<destino>.parte` (continua de onde parou), confere e só então põe no lugar."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    parte = destino.with_name(destino.name + ".parte")
    ja_tem = parte.stat().st_size if parte.exists() else 0
    cabecalho = {"Range": f"bytes={ja_tem}-"} if ja_tem else {}
    with httpx.stream("GET", url, headers=cabecalho, follow_redirects=True, timeout=60) as resposta:
        if resposta.status_code != 416:  # 416 = já estava inteiro
            resposta.raise_for_status()
            continua = resposta.status_code == 206
            feito = ja_tem if continua else 0
            total = feito + int(resposta.headers.get("content-length", 0))
            avisado = -1
            with parte.open("ab" if continua else "wb") as f:
                for pedaco in resposta.iter_bytes(1 << 20):
                    f.write(pedaco)
                    feito += len(pedaco)
                    porcento = 100 * feito // total if total else 0
                    if porcento != avisado:
                        avisado = porcento
                        ao_avisar(
                            f"Baixando o tradutor gratuito (só na primeira vez, cerca de {TAMANHO_DOWNLOAD})… "
                            f"{porcento}%"
                        )
    if _sha256(parte) != sha256:
        parte.unlink()  # veio estragado: a próxima tentativa começa do zero
        raise ValueError(f"{destino.name} veio diferente do esperado")
    parte.replace(destino)


# ---------- Programa que roda o modelo ----------

def _placa_de_video() -> str | None:
    """Nome ("Vulkan1") da placa de vídeo dedicada com memória livre, ou None (roda no processador).

    A placa escolhida vai no comando: sem isso, o llama.cpp divide o modelo com a placa integrada, lenta."""
    try:
        saida = subprocess.run(
            [str(MOTOR), "--list-devices"], capture_output=True, text=True, errors="replace", timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return escolher_placa(saida.stdout + saida.stderr)


def escolher_placa(lista: str) -> str | None:
    for m in re.finditer(r"^\s*(\w+):\s+(.+?)\s+\(\d+ MiB, (\d+) MiB free\)", lista, re.MULTILINE):
        if _PLACA_DEDICADA.search(m.group(2)) and int(m.group(3)) >= MEMORIA_DE_VIDEO:
            return m.group(1)
    return None


def _prender_ao_app(processo: subprocess.Popen):
    """Windows: o programa do modelo fecha junto com o app, mesmo se o app cair (senão ele ficaria
    escondido, segurando a memória da placa). Devolve o "job", que precisa ficar vivo."""
    try:
        import ctypes
        from ctypes import wintypes

        class Basico(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class Estendido(ctypes.Structure):
            _fields_ = [
                ("Basico", Basico), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        job = k.CreateJobObjectW(None, None)
        limites = Estendido()
        limites.Basico.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k.SetInformationJobObject(job, 9, ctypes.byref(limites), ctypes.sizeof(limites))
        k.AssignProcessToJobObject(job, wintypes.HANDLE(int(processo._handle)))
        return job
    except Exception:  # noqa: BLE001 — é só uma garantia a mais; `descarregar` fecha o programa
        registro.exception("Não consegui prender o tradutor ao app")
        return None


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


_FALHAS = (httpx.HTTPError, json.JSONDecodeError, KeyError, IndexError, TypeError)


class TradutorIA:
    def __init__(self) -> None:
        self._processo: subprocess.Popen | None = None
        self._job = None
        self._cliente: httpx.Client | None = None

    def baixar(self, ao_avisar: Callable[[str], None] = lambda _m: None) -> None:
        if esta_baixado():
            return
        try:
            if not MOTOR.exists():
                pacote = PASTA / "motor.zip"
                _baixar_arquivo(MOTOR_URL, pacote, MOTOR_SHA256, lambda _m: None)
                with zipfile.ZipFile(pacote) as z:
                    z.extractall(MOTOR.parent)
                pacote.unlink()
            if not MODELO.exists():
                _baixar_arquivo(MODELO_URL, MODELO, MODELO_SHA256, ao_avisar)
        except Exception as erro:  # noqa: BLE001
            raise ErroImportacao(
                "Não consegui baixar o tradutor gratuito. Confira a internet e tente de novo "
                "(o download continua de onde parou)."
            ) from erro

    def carregar(self) -> None:
        """Liga o modelo na placa de vídeo; se não der, no processador (mais lento)."""
        if self._processo is not None and self._processo.poll() is None:
            return
        placa = _placa_de_video()
        for onde in dict.fromkeys([placa, None]):
            if self._ligar(onde):
                return
            self.descarregar()
        raise ErroImportacao("Não consegui ligar o tradutor gratuito neste computador.")

    def _ligar(self, placa: str | None) -> bool:
        porta, senha = _porta_livre(), secrets.token_hex(16)
        comando = [
            str(MOTOR), "-m", str(MODELO), "--host", "127.0.0.1", "--port", str(porta),
            "-c", str(CONTEXTO), "-np", "1", "--jinja", "--offline",
            "-cram", "0",  # sem guardar pedidos antigos na memória do computador (o padrão são 8 GB)
            "--device", placa or "none", "-ngl", "99" if placa else "0",
        ]
        pasta_logs = DATA_DIR / "logs"
        pasta_logs.mkdir(parents=True, exist_ok=True)
        with (pasta_logs / "ia-local.log").open("w", encoding="utf-8") as saida:
            try:
                # A senha vai pelo ambiente, para não aparecer na lista de programas abertos.
                self._processo = subprocess.Popen(
                    comando, stdout=saida, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                    env={**os.environ, "LLAMA_API_KEY": senha},
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError:
                registro.exception("O tradutor gratuito não abriu")
                return False
        self._job = _prender_ao_app(self._processo)
        # trust_env=False: um proxy do sistema não pode ficar no meio de uma conversa local.
        self._cliente = httpx.Client(
            base_url=f"http://127.0.0.1:{porta}", headers={"Authorization": f"Bearer {senha}"}, timeout=120,
            trust_env=False,
        )
        limite = time.monotonic() + 120
        while time.monotonic() < limite and self._processo.poll() is None:
            try:
                if self._cliente.get("/health", timeout=3).status_code == 200:
                    return True
            except httpx.HTTPError:
                pass
            time.sleep(0.3)
        return False

    def descarregar(self) -> None:
        """Fecha o programa e libera a memória da placa de vídeo."""
        if self._cliente is not None:
            self._cliente.close()
        if self._processo is not None and self._processo.poll() is None:
            self._processo.terminate()
            try:
                self._processo.wait(10)
            except subprocess.TimeoutExpired:
                self._processo.kill()
        if self._job:
            import ctypes
            from ctypes import wintypes

            ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(self._job))
        self._processo = self._job = self._cliente = None

    def traduzir(self, texto: str, antes: Sequence[tuple[str, str]] = (), tentativa: int = 0) -> str:
        """Traduz uma fala já preparada ("" = ele não conseguiu com esta). `antes` = falas anteriores e suas
        traduções. A tentativa 0 é a mais provável; as outras sorteiam (sempre igual para a mesma
        tentativa) para dar opções."""
        resposta_maxima = min(1200, 60 + len(texto))
        conversa = []
        for original, traducao in que_cabem(texto, antes, resposta_maxima):
            conversa.append({"role": "user", "content": PEDIDO.format(original)})
            conversa.append({"role": "assistant", "content": traducao})
        conversa.append({"role": "user", "content": PEDIDO.format(texto)})
        pedido = {"messages": conversa, "max_tokens": resposta_maxima, "cache_prompt": True}
        # Valores que a Tencent recomenda para sortear; sem sorteio na primeira tentativa.
        pedido["temperature"] = 0
        if tentativa:
            pedido |= {"temperature": 0.7, "top_p": 0.6, "top_k": 20, "seed": tentativa}
        try:
            return arrumar(texto, self._pedir(pedido))
        except httpx.HTTPStatusError as erro:
            if erro.response.status_code < 500:  # recusou esta fala; o programa continua bem
                registro.warning("O tradutor gratuito recusou uma fala: %s", erro.response.text[:300])
                return ""
            registro.exception("O tradutor gratuito falhou; ligando de novo")
        except _FALHAS:
            registro.exception("O tradutor gratuito parou; ligando de novo")
        self.descarregar()
        self.carregar()
        try:
            return arrumar(texto, self._pedir(pedido))
        except _FALHAS as erro:
            raise ErroImportacao("O tradutor gratuito parou de responder.") from erro

    def _pedir(self, pedido: dict) -> str:
        resposta = self._cliente.post("/v1/chat/completions", json=pedido)
        resposta.raise_for_status()
        return resposta.json()["choices"][0]["message"]["content"] or ""


tradutor_ia = TradutorIA()
atexit.register(tradutor_ia.descarregar)

"""Tradutor gratuito: uma I.A. de tradução que roda no computador, na placa de vídeo.

Usa o Hy-MT3 7B (Tencent, novembro/2026, licença Apache 2.0) no llama.cpp (llama-server, versão Vulkan: 31 MB,
serve para NVIDIA e AMD). Ele traduz falas seguidas de uma vez, lê as anteriores do capítulo e segue instruções
("português do Brasil"). Foi o melhor de um teste com 203 falas reais contra dois gabaritos (nota chrF, no
gabarito usado para ajustar e no que ficou de fora): 71 e 71; Hy-MT2 1.8B, o de antes, 65 e 65; NLLB 57 e 60.

O modelo inteiro ocupa quase toda uma placa de 4 GB. O que não couber na memória livre vai no processador, e se
ela faltar no meio do trabalho o programa é ligado de novo com menos partes na placa.

O contexto vai como uma conversa (falas → tradução já feita). Escrito dentro do pedido, ele era traduzido junto.
"""

import atexit
import hashlib
import heapq
import json
import logging
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

import httpx

from app.core.config import DATA_DIR, MODELOS_DIR
from app.pipeline.importacao import ErroImportacao

MARCA = "ia2"  # quem traduziu (Bloco.motor_traducao). Muda quando entra um modelo melhor: o app refaz o antigo.
IDIOMAS = ("en", "ja", "ko", "zh")
TAMANHO_DOWNLOAD = "3,6 GB"
PASTA = MODELOS_DIR / "hy-mt3-7b"
MODELOS_ANTIGOS = ("nllb-200-distilled-1.3B-ct2-int8", "hy-mt2-1.8b")  # trocados por este: são apagados do disco

# Versões fixas, conferidas pelo SHA-256 depois de baixar.
VERSAO_MOTOR = "b13759"
MOTOR_URL = (
    f"https://github.com/ggml-org/llama.cpp/releases/download/{VERSAO_MOTOR}/"
    f"llama-{VERSAO_MOTOR}-bin-win-vulkan-x64.zip"
)
MOTOR_SHA256 = "fd87831806e9cfb0287c46d0d923fd31fc040abbc57b0e3c72177a800963d8b8"
MOTOR = PASTA / f"motor-{VERSAO_MOTOR}" / "llama-server.exe"
MODELO_URL = (
    "https://huggingface.co/mradermacher/Hy-MT3-7B-i1-GGUF/resolve/"
    "9426810141f5ab1052a4e623bb12f4f30879c83d/Hy-MT3-7B.i1-IQ3_M.gguf"
)
MODELO_SHA256 = "fdef0cb75a04ee90eda37a732dd6b5f625da90df7fcd7ba5257c73662f7a44ab"
MODELO = PASTA / "Hy-MT3-7B-IQ3_M.gguf"

PEDIDO = (
    "Translate the following text into Brazilian Portuguese. Note that you should only output the "
    "translated result without any additional explanation:\n\n{}"
)
# Quantos grupos de falas anteriores vão junto: de GRUPOS_ANTES a GRUPOS_ANTES + PASSO - 1. A janela anda de
# PASSO em PASSO para o começo do pedido ficar igual entre um grupo e outro (o servidor reaproveita o que já leu).
GRUPOS_ANTES = 2
PASSO = 3
CONTEXTO = 2560  # tokens (com 4096, um pedido comprido deixava a placa de 4 GB sem memória)

# O modelo tem 33 camadas. Cada uma roda na placa de vídeo ou, se ela não tiver espaço, no processador.
CAMADAS = 33
MINIMO_DE_CAMADAS = 6  # menos que isso na placa não compensa
MEMORIA_TODA = 3750  # MiB da placa com o modelo inteiro e um pedido comprido
MEMORIA_POR_CAMADA = 100
MENOS_CAMADAS = 5  # quantas saem da placa cada vez que falta memória nela
RELIGADAS = 4  # vezes que o programa é ligado de novo por causa de um mesmo pedido

# Outro jeito de dizer a mesma fala (`de_outro_jeito`): quantas traduções são vistas, no máximo (~1 s cada uma), e quantas
# palavras possíveis em cada lugar.
JEITOS = 16
PALAVRAS_POR_LUGAR = 8
_PLACA_DEDICADA = re.compile(r"nvidia|geforce|\brtx\b|\bgtx\b|radeon\s+rx|\barc\b", re.IGNORECASE)

registro = logging.getLogger(__name__)
_T = TypeVar("_T")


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


def camadas_que_cabem(memoria_livre: int) -> int:
    """Quantas camadas vão na placa de vídeo (0 = tudo no processador)."""
    falta = max(0, MEMORIA_TODA - memoria_livre)
    return _na_placa(CAMADAS - -(-falta // MEMORIA_POR_CAMADA))


def _na_placa(camadas: int) -> int:
    return camadas if camadas >= MINIMO_DE_CAMADAS else 0


def janela(posicao: int) -> int:
    """Onde começa o contexto do grupo número `posicao` (contando do zero)."""
    return max(0, posicao // PASSO * PASSO - GRUPOS_ANTES)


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


TENTATIVAS_DE_DOWNLOAD = 6
ESPERA_DO_DOWNLOAD = 5.0  # segundos antes de tentar de novo (dobra a cada vez)


def _baixar_arquivo(url: str, destino: Path, sha256: str, ao_avisar: Callable[[str], None]) -> None:
    """Baixa e confere. Conexão que cai ou trava no meio (30 s sem nada chegar) é tentada de novo sozinha,
    de onde parou."""
    for tentativa in range(TENTATIVAS_DE_DOWNLOAD):
        try:
            return _baixar_de_uma_vez(url, destino, sha256, ao_avisar)
        except (httpx.HTTPError, ValueError):
            if tentativa == TENTATIVAS_DE_DOWNLOAD - 1:
                raise
            registro.warning("O download de %s parou; tentando de novo", destino.name)
            time.sleep(ESPERA_DO_DOWNLOAD * 2**tentativa)


def _baixar_de_uma_vez(url: str, destino: Path, sha256: str, ao_avisar: Callable[[str], None]) -> None:
    """Baixa para `<destino>.parte` (continua de onde parou), confere e só então põe no lugar."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    parte = destino.with_name(destino.name + ".parte")
    ja_tem = parte.stat().st_size if parte.exists() else 0
    cabecalho = {"Range": f"bytes={ja_tem}-"} if ja_tem else {}
    with httpx.stream("GET", url, headers=cabecalho, follow_redirects=True, timeout=30) as resposta:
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

def _rodar(*comando: str) -> str:
    try:
        saida = subprocess.run(
            comando, capture_output=True, text=True, errors="replace", timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return saida.stdout + saida.stderr


def _placa_de_video() -> tuple[str | None, int]:
    """Nome ("Vulkan1") e memória livre (MiB) da placa de vídeo dedicada; (None, 0) se não houver.

    A placa escolhida vai no comando: sem isso, o llama.cpp divide o modelo com a placa integrada, lenta."""
    placa, livre, e_nvidia = escolher_placa(_rodar(str(MOTOR), "--list-devices"))
    if e_nvidia:
        # O número do llama.cpp não conta o que os outros programas estão usando; o da NVIDIA, sim.
        medida = _rodar("nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits").split()
        if medida and medida[0].isdigit():
            livre = int(medida[0])
    return placa, livre


def escolher_placa(lista: str) -> tuple[str | None, int, bool]:
    """(nome, memória livre em MiB, é da NVIDIA?) da primeira placa dedicada da lista do llama.cpp."""
    for m in re.finditer(r"^\s*(\w+):\s+(.+?)\s+\(\d+ MiB, (\d+) MiB free\)", lista, re.MULTILINE):
        if _PLACA_DEDICADA.search(m.group(2)):
            return m.group(1), int(m.group(3)), "nvidia" in m.group(2).lower()
    return None, 0, False


def apagar_modelos_antigos() -> None:
    """Os modelos dos tradutores anteriores ocupavam mais de 3 GB do disco à toa."""
    for nome in MODELOS_ANTIGOS:
        if (MODELOS_DIR / nome).is_dir():
            shutil.rmtree(MODELOS_DIR / nome, ignore_errors=True)
            registro.info("Apaguei o modelo antigo %s", nome)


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


@dataclass(order=True)
class _Caminho:
    """Um começo de tradução que o modelo ainda não terminou. O mais provável (de menor `custo`) sai primeiro da fila."""

    custo: float  # soma dos logaritmos da probabilidade de cada pedaço de palavra, com o sinal trocado
    pedacos: tuple[int, ...]
    escrito: bytes = field(compare=False)

    def mais(self, pedaco: dict) -> "_Caminho":
        return _Caminho(self.custo - pedaco["logprob"], (*self.pedacos, pedaco["id"]), self.escrito + bytes(pedaco["bytes"]))

    @property
    def comeco(self) -> str:
        """Sem diferença de maiúsculas: "Estou" e "estou" dão na mesma frase."""
        return self.escrito.decode(errors="replace").casefold()


class TradutorIA:
    def __init__(self) -> None:
        self.trava = threading.Lock()  # uma tradução por vez
        self._processo: subprocess.Popen | None = None
        self._job = None
        self._cliente: httpx.Client | None = None
        self._camadas = CAMADAS  # quantas estão na placa de vídeo
        # Os personagens do capítulo, antes das falas em todo pedido. Continua se o programa for religado no meio.
        self.apresentacao: tuple[str, str] | None = None

    def baixar(self, ao_avisar: Callable[[str], None] = lambda _m: None) -> None:
        if esta_baixado():
            return
        if sys.platform != "win32" or os.environ.get("TRADUTOR_SEM_IA_LOCAL"):  # os testes não baixam nada
            raise ErroImportacao("O tradutor gratuito só funciona no Windows.")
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
        """Liga o modelo com o que couber na placa de vídeo; o resto vai no processador, mais lento."""
        if self._processo is not None and self._processo.poll() is None:
            return
        self._ligar_ate_conseguir(CAMADAS)
        apagar_modelos_antigos()

    def _ligar_ate_conseguir(self, maximo: int) -> None:
        placa, livre = _placa_de_video()
        camadas = min(maximo, camadas_que_cabem(livre)) if placa else 0
        while not self._ligar(placa, camadas):
            self.descarregar()
            if not camadas:
                raise ErroImportacao("Não consegui ligar o tradutor gratuito neste computador.")
            camadas = _na_placa(camadas - MENOS_CAMADAS)
        self._camadas = camadas

    def _religar(self) -> None:
        """Depois de uma falha. A mais comum é faltar memória na placa: volta com menos camadas nela."""
        self.descarregar()
        self._ligar_ate_conseguir(_na_placa(self._camadas - MENOS_CAMADAS))

    def _ligar(self, placa: str | None, camadas: int) -> bool:
        porta, senha = _porta_livre(), secrets.token_hex(16)
        comando = [
            str(MOTOR), "-m", str(MODELO), "--host", "127.0.0.1", "--port", str(porta),
            "-c", str(CONTEXTO), "-np", "1", "--jinja", "--skip-chat-parsing", "--offline",
            # Na placa: sem deixar uma cópia do modelo na memória do computador (3,2 GB). No processador ela é
            # necessária, mas como arquivo, que o Windows solta se outro programa precisar.
            "--load-mode", "none" if camadas else "mmap",
            "-cram", "0",  # sem guardar pedidos antigos na memória do computador (o padrão são 8 GB)
            "-ctk", "q8_0", "-ctv", "q8_0", "-fa", "on", "-ub", "256",  # para caber na placa de 4 GB
            "--device", placa if camadas else "none", "-ngl", str(camadas),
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
            base_url=f"http://127.0.0.1:{porta}", headers={"Authorization": f"Bearer {senha}"}, timeout=600,
            trust_env=False,
        )
        limite = time.monotonic() + 180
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

    def traduzir_juntas(self, textos: Sequence[str], antes: Sequence[tuple[str, str]] = ()) -> list[str]:
        """Traduz falas seguidas num pedido só, uma por linha: o modelo vê também o que vem depois (metade
        das falas compridas continua no balão seguinte). [] = as linhas não bateram."""
        linhas = [linha for linha in self._traduzir("\n".join(textos), antes, 0).split("\n") if linha.strip()]
        if len(linhas) != len(textos):
            return []
        return [arrumar(texto, linha) for texto, linha in zip(textos, linhas)]

    def traduzir(self, texto: str, antes: Sequence[tuple[str, str]] = (), tentativa: int = 0) -> str:
        """Traduz uma fala já preparada ("" = ele não conseguiu com esta). `antes` = falas anteriores e suas
        traduções. A tentativa 0 é a mais provável; as outras sorteiam (sempre igual para a mesma
        tentativa) para dar opções."""
        return arrumar(texto, self._traduzir(texto, antes, tentativa))

    def de_outro_jeito(
        self, textos: Sequence[str], feitas: Sequence[str], antes: Sequence[tuple[str, str]],
        onde_trocar: Callable[[str], tuple[int, int] | None], perda: float,
    ) -> str | None:
        """Outra tradução para uma fala: a mais provável, para o próprio modelo, que serve. `textos` são as falas do
        grupo e `feitas` as traduções das primeiras: a fala é a que vem logo depois delas. `onde_trocar(tradução)` = None
        se ela serve; senão, de que letra até que letra outras palavras podem resolver. `perda` = quanto ela pode ser
        menos provável que a primeira (logaritmo natural). None = não achou."""
        return self._insistir(lambda: self._procurar(textos, feitas, antes, onde_trocar, perda), None)

    def _procurar(self, textos, feitas, antes, onde_trocar, perda) -> str | None:
        conversa, resposta_maxima = self._conversa("\n".join(textos), antes)
        pedido = self._enviar("/apply-template", {"messages": conversa})["prompt"] + "".join(f"{t}\n" for t in feitas)
        inicio = self._enviar("/tokenize", {"content": pedido, "add_special": False, "parse_special": True})["tokens"]
        fila, limite, melhor = [_Caminho(0.0, (), b"")], None, None
        vistos: set[str] = set()
        for _ in range(JEITOS):
            # Nada do que falta ver pode ser mais provável que a que já serve.
            if not fila or (limite is not None and fila[0].custo >= limite):
                break
            caminho = heapq.heappop(fila)
            pedacos, resto = self._completar([*inicio, *caminho.pedacos], resposta_maxima)
            traducao = (caminho.escrito + resto).decode(errors="ignore")
            custo = caminho.custo - sum(p["logprob"] for p in pedacos)
            if limite is None:
                limite = custo + perda
            trecho = onde_trocar(traducao)
            if trecho is None:
                if custo < limite:
                    limite, melhor = custo, traducao
                continue
            # Os outros caminhos: em cada lugar do trecho, as outras palavras que o modelo achou prováveis (o espaço vem
            # junto da palavra seguinte).
            for pedaco in pedacos:
                lugar = len(caminho.escrito.decode(errors="ignore") + pedaco["token"]) - len(pedaco["token"].lstrip())
                seguinte = caminho.mais(pedaco)
                vistos.add(seguinte.comeco)
                if trecho[0] <= lugar < trecho[1]:
                    for opcao in pedaco["top_logprobs"]:
                        outro = caminho.mais(opcao)
                        acaba = not opcao["bytes"] or 10 in opcao["bytes"]  # 10 = fim da linha
                        if not acaba and outro.custo < limite and outro.comeco not in vistos:
                            vistos.add(outro.comeco)
                            heapq.heappush(fila, outro)
                caminho = seguinte
        return melhor

    def _completar(self, comeco: list[int], maximo: int) -> tuple[list[dict], bytes]:
        """Como o modelo termina a linha: os pedaços de palavra, cada um com as outras opções dele naquele lugar, e o
        texto. (O ponto final que vem junto do fim da linha fica fora dos pedaços.)"""
        resposta = self._enviar("/completion", {
            "prompt": comeco, "n_predict": maximo, "temperature": 0, "n_probs": PALAVRAS_POR_LUGAR, "cache_prompt": True,
            "stop": ["\n"],
        })
        pedacos = resposta.get("completion_probabilities", [])  # não vem quando a linha já tinha acabado
        escrito, inteiro = b"".join(bytes(p["bytes"]) for p in pedacos), resposta["content"].encode()
        return pedacos, inteiro if inteiro.startswith(escrito) else escrito

    def _conversa(self, texto: str, antes: Sequence[tuple[str, str]]) -> tuple[list[dict], int]:
        """O pedido, com as falas anteriores que cabem antes dele, e o tamanho máximo da resposta."""
        resposta_maxima = min(1200, 60 + len(texto))
        conversa = []
        apresentacao = [self.apresentacao] if self.apresentacao else []
        ocupa = sum(tamanho_estimado(t) for par in apresentacao for t in par)
        for original, traducao in [*apresentacao, *que_cabem(texto, antes, resposta_maxima + ocupa)]:
            conversa.append({"role": "user", "content": PEDIDO.format(original)})
            conversa.append({"role": "assistant", "content": traducao})
        conversa.append({"role": "user", "content": PEDIDO.format(texto)})
        return conversa, resposta_maxima

    def _traduzir(self, texto: str, antes: Sequence[tuple[str, str]], tentativa: int) -> str:
        conversa, resposta_maxima = self._conversa(texto, antes)
        pedido = {"messages": conversa, "max_tokens": resposta_maxima, "cache_prompt": True}
        # Valores que a Tencent recomenda para sortear; sem sorteio na primeira tentativa.
        pedido["temperature"] = 0
        if tentativa:
            pedido |= {"temperature": 0.7, "top_p": 0.6, "top_k": 20, "seed": tentativa}
        return self._insistir(lambda: self._pedir(pedido), "")

    def _insistir(self, fazer: Callable[[], _T], recusada: _T) -> _T:
        """Faz um pedido. Se o programa parar no meio, liga de novo e repete; `recusada` = ele não aceitou esta fala."""
        for religadas in range(RELIGADAS + 1):
            try:
                return fazer()
            except _FALHAS as erro:
                resposta = erro.response if isinstance(erro, httpx.HTTPStatusError) else None
                explicacao = resposta.text[:300] if resposta is not None else repr(erro)
                if resposta is not None and resposta.status_code < 500:  # recusou esta fala; o programa continua bem
                    registro.warning("O tradutor gratuito recusou uma fala: %s", explicacao)
                    return recusada
                if religadas == RELIGADAS:
                    raise ErroImportacao("O tradutor gratuito parou de responder.") from erro
                registro.warning("O tradutor gratuito parou (%s camadas na placa); ligando de novo: %s", self._camadas, explicacao)
                self._religar()
        raise AssertionError  # o laço sempre devolve ou levanta

    def _pedir(self, pedido: dict) -> str:
        return self._enviar("/v1/chat/completions", pedido)["choices"][0]["message"]["content"] or ""

    def _enviar(self, rota: str, pedido: dict) -> dict:
        resposta = self._cliente.post(rota, json=pedido)
        resposta.raise_for_status()
        return resposta.json()


tradutor_ia = TradutorIA()
atexit.register(tradutor_ia.descarregar)

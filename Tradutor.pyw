"""Abre o Tradutor sem janelas pretas (é o que o atalho da Área de Trabalho roda).

Roda com o `pythonw.exe` do backend (Python sem janela). Prepara as peças, liga o backend
(uvicorn, porta 8000) e a interface (Vite, porta 5173) escondidos e abre o navegador. O Mochi fica
na área de notificação, perto do relógio: clicar nele abre o app; o botão direito tem "Fechar o
Tradutor" (pergunta antes se um capítulo está sendo processado). Os registros do backend e da
interface ficam em `data/logs/`; erros aparecem numa caixa de mensagem.

`Abrir Tradutor.bat` continua existindo: faz o mesmo, com as janelas à vista (para consertos e
para a primeira vez, quando o ambiente do backend ainda não existe).

Nos testes: `TRADUTOR_PORTA_BACKEND`, `TRADUTOR_PORTA_INTERFACE`, `TRADUTOR_DATA_DIR` e
`TRADUTOR_SEM_NAVEGADOR=1` (não abre o navegador).
"""

import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
BACKEND = RAIZ / "backend"
FRONTEND = RAIZ / "frontend"
PYTHON = BACKEND / ".venv" / "Scripts" / "python.exe"
DADOS = Path(os.environ.get("TRADUTOR_DATA_DIR", RAIZ / "data"))
LOGS = DADOS / "logs"
ESTADO = DADOS / "lancador.json"  # o que já foi preparado e se o aviso do Mochi já apareceu
ICONE = RAIZ / "design" / "icone" / "tradutor.ico"
PORTA_BACKEND = int(os.environ.get("TRADUTOR_PORTA_BACKEND", "8000"))
PORTA_INTERFACE = int(os.environ.get("TRADUTOR_PORTA_INTERFACE", "5173"))
ENDERECO = f"http://localhost:{PORTA_INTERFACE}"
SEM_JANELA = subprocess.CREATE_NO_WINDOW
TITULO = "Tradutor de Manhwas"
ESPERA_PARA_LIGAR = 120  # segundos (a primeira vez do dia pode demorar)


class ErroAoAbrir(Exception):
    """Mensagem já pronta para a usuária."""


# ---------- Caixas de mensagem do Windows ----------

def mensagem(texto: str, pergunta: bool = False) -> bool:
    """Mostra uma caixa de mensagem. Com `pergunta`, devolve True se ela clicou em "Sim"."""
    estilo = 0x00040000 | (0x24 if pergunta else 0x30)  # sempre na frente; pergunta ou atenção
    return ctypes.windll.user32.MessageBoxW(None, texto, TITULO, estilo) == 6


# ---------- Preparar as peças (só quando mudaram) ----------

def _ler_estado() -> dict:
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _gravar_estado(**campos) -> None:
    estado = {**_ler_estado(), **campos}
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    ESTADO.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")


def _assinatura(*arquivos: Path) -> str:
    soma = hashlib.sha1()
    for arquivo in arquivos:
        soma.update(arquivo.read_bytes() if arquivo.is_file() else b"-")
    return soma.hexdigest()


def _rodar(comando: list[str], pasta: Path, registro: str) -> bool:
    LOGS.mkdir(parents=True, exist_ok=True)
    with open(LOGS / registro, "w", encoding="utf-8", errors="replace") as saida:
        resultado = subprocess.run(
            comando, cwd=pasta, stdout=saida, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            creationflags=SEM_JANELA,
        )
    return resultado.returncode == 0


def _npm() -> str:
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        raise ErroAoAbrir("Não achei o Node.js neste computador. Abra o Tradutor pelo arquivo "
                          "\"Abrir Tradutor.bat\" uma vez e mostre ao Claude o que aparecer.")
    return npm


def _node() -> str:
    node = shutil.which("node")
    if not node:
        _npm()  # mesma mensagem
    return node


def preparar() -> None:
    """Instala as peças do backend e da interface que mudaram desde a última vez."""
    estado = _ler_estado()
    pecas_backend = _assinatura(BACKEND / "requirements.txt")
    if estado.get("backend") != pecas_backend:
        comando = [str(PYTHON), "-m", "pip", "install", "-q", "--disable-pip-version-check",
                   "-r", "requirements.txt"]
        if not _rodar(comando, BACKEND, "preparar-backend.log"):
            raise ErroAoAbrir("Não deu para preparar as peças do app (backend). Confira a internet "
                              "e tente de novo. Os detalhes ficaram em data\\logs\\preparar-backend.log.")
        _gravar_estado(backend=pecas_backend)
    pecas_interface = _assinatura(FRONTEND / "package.json", FRONTEND / "package-lock.json")
    if estado.get("interface") != pecas_interface or not (FRONTEND / "node_modules" / "vite").is_dir():
        comando = [_npm(), "install", "--no-audit", "--no-fund", "--loglevel=error"]
        if not _rodar(comando, FRONTEND, "preparar-interface.log"):
            raise ErroAoAbrir("Não deu para preparar as peças do app (interface). Confira a internet "
                              "e tente de novo. Os detalhes ficaram em data\\logs\\preparar-interface.log.")
        _gravar_estado(interface=pecas_interface)


# ---------- Ligar e desligar ----------

def responde(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as resposta:
            return resposta.status == 200
    except OSError:
        return False


def backend_no_ar() -> bool:
    return responde(f"http://127.0.0.1:{PORTA_BACKEND}/api/health")


def interface_no_ar() -> bool:
    return responde(f"{ENDERECO}/")


def _registro(nome: str):
    LOGS.mkdir(parents=True, exist_ok=True)
    caminho = LOGS / f"{nome}.log"
    if caminho.exists():  # guarda o da vez anterior
        try:
            caminho.replace(LOGS / f"{nome}-anterior.log")
        except OSError:
            pass
    return open(caminho, "w", encoding="utf-8", errors="replace")


class Tradutor:
    """Os dois programas do app (backend e interface), ligados escondidos."""

    def __init__(self):
        self.processos: dict[str, subprocess.Popen] = {}
        self.trava = threading.Lock()
        self.fechando = False

    def _ligar(self, nome: str, comando: list[str], pasta: Path) -> None:
        ambiente = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
                    "TRADUTOR_PORTA_BACKEND": str(PORTA_BACKEND)}
        saida = _registro(nome)
        self.processos[nome] = subprocess.Popen(
            comando, cwd=pasta, stdout=saida, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            env=ambiente, creationflags=SEM_JANELA,
        )

    def garantir_ligado(self) -> None:
        """Liga o que estiver desligado e espera os dois responderem."""
        with self.trava:
            if not backend_no_ar():
                preparar()
                self._ligar("backend", [str(PYTHON), "-m", "uvicorn", "app.main:app",
                                        "--port", str(PORTA_BACKEND)], BACKEND)
            if not interface_no_ar():
                vite = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
                if not vite.is_file():
                    preparar()
                self._ligar("interface", [_node(), str(vite), "--port", str(PORTA_INTERFACE),
                                          "--strictPort"], FRONTEND)
            limite = time.monotonic() + ESPERA_PARA_LIGAR
            while time.monotonic() < limite:
                if backend_no_ar() and interface_no_ar():
                    return
                for nome, processo in self.processos.items():
                    if processo.poll() is not None:
                        raise ErroAoAbrir(
                            f"O app não conseguiu ligar (a parte \"{nome}\" parou). Os detalhes "
                            f"ficaram em data\\logs\\{nome}.log. Feche esta mensagem e mostre ao Claude."
                        )
                time.sleep(0.5)
            raise ErroAoAbrir("O app demorou demais para ligar. Tente abrir de novo; se continuar, "
                              "mostre ao Claude os arquivos de data\\logs.")

    def ligado(self) -> bool:
        return all(p.poll() is None for p in self.processos.values()) and bool(self.processos)

    def desligar(self) -> None:
        self.fechando = True
        for processo in self.processos.values():
            if processo.poll() is None:
                subprocess.run(["taskkill", "/PID", str(processo.pid), "/T", "/F"],
                               capture_output=True, creationflags=SEM_JANELA)
        self.processos.clear()


def trabalhando() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORTA_BACKEND}/api/ocupado", timeout=3) as r:
            return bool(json.load(r).get("trabalhando"))
    except (OSError, ValueError):
        return False


def abrir_navegador() -> None:
    if not os.environ.get("TRADUTOR_SEM_NAVEGADOR"):
        webbrowser.open(ENDERECO)


# ---------- O Mochi perto do relógio ----------

def main() -> None:
    # Um Mochi só: se o Tradutor já está aberto, só abre o navegador.
    ctypes.windll.kernel32.CreateMutexW(None, False, f"Local\\TradutorDeManhwas-{PORTA_INTERFACE}")
    if ctypes.windll.kernel32.GetLastError() == 183:  # já existe
        if backend_no_ar() and interface_no_ar():
            abrir_navegador()
        return

    tradutor = Tradutor()
    if backend_no_ar() and interface_no_ar():
        # Já aberto pelo "Abrir Tradutor.bat" (com as janelas): só abre o navegador.
        abrir_navegador()
        return

    try:
        import pystray
        from PIL import Image
    except ImportError:
        # Peças do Mochi ainda não instaladas (o atalho é novo): instala e segue.
        try:
            preparar()
            import pystray
            from PIL import Image
        except Exception:  # noqa: BLE001
            mensagem("Não deu para preparar o ícone do Tradutor. Abra pelo arquivo "
                     "\"Abrir Tradutor.bat\" e mostre ao Claude o que aparecer.")
            return

    def ligar_e_abrir(icone) -> None:
        icone.title = f"{TITULO}: abrindo…"
        try:
            tradutor.garantir_ligado()
        except ErroAoAbrir as erro:
            icone.title = f"{TITULO} (desligado)"
            mensagem(str(erro))
            return
        except Exception as erro:  # noqa: BLE001
            icone.title = f"{TITULO} (desligado)"
            mensagem(f"Aconteceu um erro ao abrir o Tradutor: {erro}\nMostre esta mensagem ao Claude.")
            return
        tradutor.fechando = False
        icone.title = TITULO
        abrir_navegador()
        if not _ler_estado().get("avisou_icone"):
            _gravar_estado(avisou_icone=True)
            try:
                icone.notify("O Tradutor fica aqui, perto do relógio. Para fechar, clique no Mochi "
                             "com o botão direito e escolha \"Fechar o Tradutor\".", TITULO)
            except Exception:  # noqa: BLE001
                pass

    def abrir(icone, _item=None) -> None:
        threading.Thread(target=ligar_e_abrir, args=(icone,), daemon=True).start()

    def fechar(icone, _item=None) -> None:
        if trabalhando() and not mensagem(
            "Um capítulo está sendo processado agora.\n\nSe fechar, ele para e continua de onde "
            "parou na próxima vez que você abrir o Tradutor.\n\nFechar mesmo assim?", pergunta=True
        ):
            return
        tradutor.desligar()
        icone.stop()

    def vigiar(icone) -> None:
        """Se o app parar sozinho, o Mochi avisa (clicar nele liga de novo)."""
        avisou = False
        while True:
            time.sleep(5)
            if tradutor.fechando or not tradutor.processos:
                continue
            if not tradutor.ligado() and not avisou:
                avisou = True
                icone.title = f"{TITULO} (parou: clique para ligar de novo)"
                try:
                    icone.notify("O Tradutor parou sozinho. Clique no Mochi para ligar de novo.", TITULO)
                except Exception:  # noqa: BLE001
                    pass
            elif tradutor.ligado():
                avisou = False

    def comecar(icone) -> None:
        icone.visible = True
        abrir(icone)
        threading.Thread(target=vigiar, args=(icone,), daemon=True).start()

    icone = pystray.Icon(
        "tradutor",
        Image.open(ICONE),
        TITULO,
        menu=pystray.Menu(
            pystray.MenuItem("Abrir o Tradutor", abrir, default=True),
            pystray.MenuItem("Fechar o Tradutor", fechar),
        ),
    )
    try:
        icone.run(setup=comecar)
    finally:
        tradutor.desligar()


if __name__ == "__main__":
    if sys.stdout is None:  # pythonw: sem console, os prints iriam para o nada (e podem dar erro)
        sys.stdout = sys.stderr = open(os.devnull, "w")
    main()

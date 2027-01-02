"""O Suwayomi: um programa de código aberto que procura obras nos sites e pega as páginas dos capítulos, com as extensões que
estão instaladas nele. O app só olha as fontes em português, que não precisam de tradução, e as em inglês, que ele traduz.

Ele mora em data/suwayomi, fora do git (quem põe é backend/instalar_suwayomi.py), e sem ele nada disto aparece no app. O
app o liga escondido quando precisa e o desliga quando passa um tempo sem usar, porque ele ocupa uns 400 MB de memória.

Ele atende qualquer página aberta no navegador (aceita pedidos vindos de todos os sites). Por isso só liga neste
computador, numa porta sorteada e com uma senha nova a cada vez.
"""

import atexit
import ctypes
import logging
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TypeVar

import httpx

from app.core.arquivos import por_no_lugar
from app.core.config import DATA_DIR
from app.core.programas import porta_livre, prender_ao_app, soltar

PASTA = DATA_DIR / "suwayomi"
JAVA = PASTA / "programa" / "jre" / "bin" / "java.exe"
PROGRAMA = PASTA / "programa" / "bin" / "Suwayomi-Server.jar"
DADOS = PASTA / "dados"
BANCO = DADOS / "database.mv.db"
COPIA_DO_BANCO = PASTA / "banco-bom.db"  # de quando ele fechou direito pela última vez
TEMPORARIOS = PASTA / "temporarios"

IDIOMAS = {"pt-br": "pt", "pt": "pt", "en": "en"}  # o que o Suwayomi chama cada um → como o app chama
PARADO = 180.0  # segundos sem uso até desligar
PARA_ABRIR = 90.0  # segundos; costuma levar 4
ENTRE_ATUALIZACOES = 6 * 3600.0  # segundos
VEZES_POR_PAGINA = 3

_AJUSTE = "-Dsuwayomi.tachidesk.config.server."
_USUARIO = "manga-lab"
_OPCOES = {
    "ip": "127.0.0.1",
    "authMode": "BASIC_AUTH",
    "authUsername": _USUARIO,
    "webUIEnabled": "false",
    "initialOpenInBrowserEnabled": "false",
    "systemTrayEnabled": "false",
    "kcefEnabled": "false",  # um navegador inteiro, de 200 MB
    "globalUpdateInterval": "0",  # não olha os sites sozinho
    "backupInterval": "0",
    "maxLogFiles": "3",
}
_POUCA_MEMORIA = (
    "-Xmx256m", "-Xms32m", "-Xss512k", "-XX:+UseSerialGC", "-XX:TieredStopAtLevel=1", "-XX:MinHeapFreeRatio=10",
    "-XX:MaxHeapFreeRatio=20",
)
# Manda um Ctrl+C para o console escondido do programa: é o jeito de ele fechar com tudo gravado.
_PEDIR_PARA_FECHAR = """
import ctypes, sys, time
k = ctypes.windll.kernel32
k.FreeConsole()
k.AttachConsole(int(sys.argv[1]))
k.SetConsoleCtrlHandler(None, True)
k.GenerateConsoleCtrlEvent(0, 0)
time.sleep(0.5)
"""

_log = logging.getLogger(__name__)
T = TypeVar("T")


class SuwayomiFora(Exception):
    """Não deu para procurar ou trazer. A mensagem é para ela."""


class NaoAdiantaInsistir(SuwayomiFora):
    """O programa não abre, ou o site não deixa entrar: os próximos pedidos dariam no mesmo."""


@dataclass(frozen=True)
class ObraLa:
    id: int
    titulo: str
    endereco: str  # dentro da fonte; é o mesmo nos dois idiomas
    fonte: str
    idioma: str  # dos capítulos: pt ou en


@dataclass(frozen=True)
class CapituloLa:
    id: int
    numero: float
    endereco: str
    grupo: str
    quando: int  # em que dia saiu, em milésimos de segundo
    idioma: str


def instalado() -> bool:
    return PROGRAMA.exists() and JAVA.exists()


# ---------- Ligar e desligar ----------

class _Programa:
    def __init__(self) -> None:
        self._trava = threading.RLock()
        self._processo: subprocess.Popen | None = None
        self._job: int | None = None
        self._cliente: httpx.Client | None = None  # só depois que ele responde
        self._usos = 0
        self._usado_em = 0.0

    @contextmanager
    def ligado(self) -> Iterator[httpx.Client]:
        with self._trava:
            if self._cliente is None or self._processo.poll() is not None:
                self._abrir()
            cliente = self._cliente
            self._usos += 1
        try:
            yield cliente
        finally:
            with self._trava:
                self._usos -= 1
                self._usado_em = time.monotonic()

    def _abrir(self) -> None:
        if not instalado():
            raise NaoAdiantaInsistir("O programa que busca os capítulos não está neste computador.")
        self._parar()
        if self._ligar() and (self._tem_extensao() or not COPIA_DO_BANCO.exists()):
            return
        self._parar()
        if COPIA_DO_BANCO.exists():  # o banco dele pode ter estragado se o computador desligou numa hora ruim
            shutil.copyfile(COPIA_DO_BANCO, BANCO)
            if self._ligar():
                return
        raise NaoAdiantaInsistir(
            "Não consegui abrir o programa que busca os capítulos. Feche e abra o Mangá Lab e tente de novo."
        )

    def _ligar(self) -> bool:
        porta, senha = porta_livre(), secrets.token_hex(16)
        opcoes = {**_OPCOES, "port": porta, "rootDir": DADOS}
        shutil.rmtree(TEMPORARIOS, ignore_errors=True)  # a cada vez, ele deixa uma pasta nova lá
        TEMPORARIOS.mkdir(parents=True)
        # Sem isto, ele herdaria do app a ordem de não ligar para o Ctrl+C, que é como ele fecha.
        ctypes.windll.kernel32.SetConsoleCtrlHandler(None, False)
        try:
            self._processo = subprocess.Popen(
                [
                    str(JAVA), *_POUCA_MEMORIA, f"-Djava.io.tmpdir={TEMPORARIOS}",
                    *(f"{_AJUSTE}{nome}={valor}" for nome, valor in opcoes.items()),
                    "--add-exports=java.desktop/sun.awt=ALL-UNNAMED", "-jar", str(PROGRAMA),
                ],
                cwd=PASTA, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                # A senha vai pelo ambiente, para não aparecer na lista de programas abertos.
                env={**os.environ, "JAVA_TOOL_OPTIONS": f"{_AJUSTE}authPassword={senha}"},
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError:
            _log.exception("O Suwayomi não abriu")
            return False
        self._job = prender_ao_app(self._processo)
        # trust_env=False: um proxy do sistema não pode ficar no meio de uma conversa local.
        cliente = httpx.Client(
            base_url=f"http://127.0.0.1:{porta}", auth=(_USUARIO, senha), timeout=120, trust_env=False
        )
        limite = time.monotonic() + PARA_ABRIR
        while time.monotonic() < limite and self._processo.poll() is None:
            try:
                if cliente.get("/api/v1/settings/about/", timeout=3).status_code == 200:
                    self._cliente, self._usado_em = cliente, time.monotonic()
                    threading.Thread(target=self._vigiar, args=(self._processo,), daemon=True).start()
                    return True
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
        cliente.close()
        self._parar()
        return False

    def _tem_extensao(self) -> bool:
        """Com o banco estragado, às vezes ele abre, mas vazio."""
        consulta = "{ extensions(condition: {isInstalled: true}) { totalCount } }"
        try:
            return self._cliente.post("/api/graphql", json={"query": consulta}).json()["data"]["extensions"]["totalCount"] > 0
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return False

    def _vigiar(self, processo: subprocess.Popen) -> None:
        while True:
            time.sleep(PARADO / 10)
            with self._trava:
                if self._processo is not processo:
                    return
                if not self._usos and time.monotonic() - self._usado_em > PARADO:
                    self.desligar()
                    return

    def _parar(self) -> bool:
        """Devolve se ele fechou sozinho, com tudo gravado."""
        processo, com_jeito = self._processo, False
        if self._cliente is not None:
            self._cliente.close()
        if processo is not None and processo.poll() is None:
            try:
                subprocess.run(
                    [sys.executable, "-I", "-c", _PEDIR_PARA_FECHAR, str(processo.pid)], timeout=10,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                processo.wait(15)
                com_jeito = True
            except (OSError, subprocess.TimeoutExpired):
                processo.kill()
                processo.wait(10)
        soltar(self._job)
        self._processo = self._job = self._cliente = None
        return com_jeito

    def desligar(self) -> None:
        with self._trava:
            inteiro = self._cliente is not None and self._tem_extensao()
            if self._parar() and inteiro:
                nova = COPIA_DO_BANCO.with_suffix(".nova")
                shutil.copyfile(BANCO, nova)
                por_no_lugar(nova, COPIA_DO_BANCO)


programa = _Programa()
atexit.register(programa.desligar)


# ---------- Conversar com ele ----------

def _explicar(erro: str) -> SuwayomiFora:
    erro = erro.strip().partition("\n")[0][:500]  # depois vem o caminho do erro dentro do programa
    _log.warning("O Suwayomi não conseguiu: %s", erro)
    if re.search(r"cloudflare|HTTP error (?:401|403|429)\b", erro, re.IGNORECASE):
        return NaoAdiantaInsistir("O site não está deixando o app entrar agora. Tente de novo mais tarde.")
    if re.search(r"UnknownHost|resolve host|unreachable", erro, re.IGNORECASE):
        return SuwayomiFora("Não consegui chegar ao site. Confira a internet e tente de novo.")
    return SuwayomiFora("O site não respondeu como o app esperava. Tente de novo daqui a pouco.")


def _pedir(metodo: str, rota: str, **opcoes) -> httpx.Response:
    with programa.ligado() as cliente:
        try:
            return cliente.request(metodo, rota, **opcoes)
        except httpx.HTTPError as erro:
            raise _explicar(repr(erro)) from erro


def _perguntar(consulta: str, **variaveis) -> dict:
    resposta = _pedir("POST", "/api/graphql", json={"query": consulta, "variables": variaveis})
    try:
        conteudo = resposta.json()
    except ValueError as erro:
        raise _explicar(f"{resposta.status_code} {resposta.text}") from erro
    if conteudo.get("errors"):
        raise _explicar(str(conteudo["errors"][0].get("message")))
    return conteudo["data"]


# ---------- As extensões ----------

def instalar_extensoes(pacotes: list[str]) -> list[str]:
    """Da lista que está no server.conf. Devolve as fontes que há agora: "Nome (pt)"."""
    with programa.ligado():
        achadas = _perguntar("mutation { fetchExtensions(input: {}) { extensions { pkgName isInstalled } } }")
        instaladas = {e["pkgName"]: e["isInstalled"] for e in achadas["fetchExtensions"]["extensions"]}
        if faltam := [pacote for pacote in pacotes if pacote not in instaladas]:
            raise SuwayomiFora(f"A lista de extensões não tem: {', '.join(faltam)}")
        for pacote in pacotes:
            if not instaladas[pacote]:
                _mudar_extensao(pacote, "install")
        return [f"{nome} ({idioma})" for _codigo, nome, idioma in _fontes()]


def _mudar_extensao(pacote: str, o_que: str) -> None:
    """`o_que`: install ou update."""
    _perguntar(
        "mutation ($id: String!) { updateExtension(input: {id: $id, patch: {%s: true}}) { extension { pkgName } } }" % o_que,
        id=pacote,
    )


_atualizou_em: float | None = None


def _atualizar_extensoes() -> bool:
    """Devolve se havia alguma versão nova."""
    global _atualizou_em
    agora = time.monotonic()
    if _atualizou_em is not None and agora - _atualizou_em < ENTRE_ATUALIZACOES:
        return False
    _atualizou_em = agora
    try:
        achado = _perguntar("mutation { fetchExtensions(input: {}) { extensions { pkgName isInstalled hasUpdate } } }")
        velhas = [e["pkgName"] for e in achado["fetchExtensions"]["extensions"] if e["isInstalled"] and e["hasUpdate"]]
        for pacote in velhas:
            _mudar_extensao(pacote, "update")
    except SuwayomiFora:
        return False
    return bool(velhas)


def _com_a_extensao_em_dia(pedir: Callable[[], T]) -> T:
    """Os sites mudam, e a extensão muda atrás: se veio um erro, ou nada, e ela tem uma versão nova, pede de novo com ela."""
    try:
        if resposta := pedir():
            return resposta
    except NaoAdiantaInsistir:
        raise
    except SuwayomiFora:
        if not _atualizar_extensoes():
            raise
        return pedir()
    return pedir() if _atualizar_extensoes() else resposta


# ---------- As obras e os capítulos ----------

def _fontes() -> list[tuple[str, str, str]]:
    """As que têm capítulos que servem para ela: o código, o nome e o idioma de cada uma."""
    fontes = _perguntar("{ sources { nodes { id name lang } } }")["sources"]["nodes"]
    return [(f["id"], f["name"], IDIOMAS[f["lang"].lower()]) for f in fontes if f["lang"].lower() in IDIOMAS]


def procurar(nome: str, idioma: str) -> list[ObraLa]:
    """As que têm capítulos neste idioma. Em cada fonte, a que mais parece com o nome vem primeiro."""
    def em(fonte: str) -> list[dict]:
        return _perguntar(
            """mutation ($fonte: LongString!, $nome: String) {
                fetchSourceManga(input: {source: $fonte, type: SEARCH, query: $nome, page: 1}) { mangas { id title url } }
            }""",
            fonte=fonte, nome=nome,
        )["fetchSourceManga"]["mangas"]

    with programa.ligado():
        return [
            ObraLa(m["id"], m["title"], m["url"], nome_da_fonte, idioma)
            for fonte, nome_da_fonte, idioma_dela in _fontes()
            if idioma_dela == idioma
            for m in _com_a_extensao_em_dia(lambda: em(fonte))
        ]


def capitulos(obra_id: int, endereco: str | None = None) -> tuple[ObraLa, list[CapituloLa]]:
    """A obra e os capítulos que há no site agora. `endereco`: o da obra, quando ela a escolheu."""
    def pegar() -> list[dict]:
        return _perguntar(
            """mutation ($id: Int!) {
                fetchMangaAndChapters(input: {id: $id, fetchManga: false, fetchChapters: true}) {
                    chapters { id url chapterNumber scanlator uploadDate }
                }
            }""",
            id=obra_id,
        )["fetchMangaAndChapters"]["chapters"]

    with programa.ligado():
        achadas = _perguntar(
            "query ($id: Int!) { mangas(condition: {id: $id}) { nodes { title url source { name lang } } } }", id=obra_id
        )["mangas"]["nodes"]
        fonte = achadas and achadas[0]["source"] or {"name": "", "lang": ""}
        idioma = IDIOMAS.get(fonte["lang"].lower())
        if idioma is None or endereco not in (None, achadas[0]["url"]):
            raise SuwayomiFora("Não achei mais esta obra. Procure de novo.")
        obra = ObraLa(obra_id, achadas[0]["title"], achadas[0]["url"], fonte["name"], idioma)
        return obra, [
            CapituloLa(c["id"], c["chapterNumber"], c["url"], c["scanlator"] or "", int(c["uploadDate"]), idioma)
            for c in _com_a_extensao_em_dia(pegar)
        ]


def paginas(capitulo: int, endereco: str) -> list[str]:
    """Onde pegar cada página do capítulo, na ordem."""
    achado = _com_a_extensao_em_dia(
        lambda: _perguntar(
            "mutation ($id: Int!) { fetchChapterPages(input: {chapterId: $id}) { pages chapter { url } } }", id=capitulo
        )["fetchChapterPages"]
    )
    if achado["chapter"]["url"] != endereco or not achado["pages"]:
        raise SuwayomiFora("Este capítulo mudou de lugar no site. Procure a obra de novo.")
    return achado["pages"]


def imagem(rota: str) -> bytes:
    """Uma página ou uma capa."""
    with programa.ligado():
        for vez in range(1, VEZES_POR_PAGINA + 1):
            resposta = _pedir("GET", rota)
            if resposta.status_code == 200 and resposta.content:
                return resposta.content
            erro = _explicar(f"{resposta.status_code} {resposta.text}")
            if vez == VEZES_POR_PAGINA or isinstance(erro, NaoAdiantaInsistir):
                raise erro
            time.sleep(2 * vez)


def capa(obra_id: int) -> bytes:
    return imagem(f"/api/v1/manga/{obra_id}/thumbnail")


def esquecer_paginas() -> None:
    """Ele guarda uma cópia de cada página que pega."""
    _perguntar("mutation { clearCachedImages(input: {cachedPages: true}) { cachedPages } }")

"""Site na internet só da usuária: os capítulos prontos vão sozinhos para lá.

A usuária quer ler em qualquer lugar (iPad, celular), com o computador desligado e sem exportar.
O site fica no Cloudflare, na conta dela:

- **Armazenamento (R2, balde `tradutor-manhwas`):** uma cópia leve de cada página pronta (WebP
  qualidade 90; JPEG se a página passa de 16.383 px), as capas, os dados de leitura em JSON e a
  própria interface (`frontend/dist`, o mesmo app em modo "só leitura").
- **Porteiro (Worker `tradutor-manhwas`, `app/assets/nuvem/worker.js`):** entrega tudo isso e
  confere o login do Cloudflare Access (código no e-mail). Sem a proteção ligada, não mostra nada.

A usuária cola nas Configurações o ID da conta e um token de API (guardados só em
`data/configuracoes.json` → `nuvem`; a API nunca devolve o token). O app cria o balde, envia o
porteiro e liga o endereço `https://tradutor-manhwas.<subdominio>.workers.dev`. A proteção
(Access) ela liga com um clique no painel; o app descobre sozinho a equipe e o app do Access e
manda de novo o porteiro com eles.

**Envio:** uma thread confere a cada minuto (e logo depois de processar um capítulo) o que mudou e
envia só a diferença, guardada em `data/nuvem/enviados.json`. Vai para o site o capítulo com todas
as páginas da história com a tradução colocada e em dia. Capítulo já publicado que volta a ficar
desatualizado (regra nova) continua no site com a versão antiga até ficar pronto de novo.
Capítulo/obra apagados saem do site. Os originais nunca mudam; a cópia leve é só para ler.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Obra, Pagina
from app.services import configuracoes
from app.services.capitulos import paginas_da_historia
from app.services.exportacao import arquivo_da_pagina

log = logging.getLogger(__name__)

API = "https://api.cloudflare.com/client/v4"
NOME = "tradutor-manhwas"  # do balde e do porteiro
WORKER = Path(__file__).resolve().parents[1] / "assets" / "nuvem" / "worker.js"
INTERFACE = Path(__file__).resolve().parents[3] / "frontend" / "dist"
INTERVALO = 60  # segundos entre as conferências
LADO_MAXIMO_WEBP = 16383
QUALIDADE = 90
DATA_DE_COMPATIBILIDADE = "2025-09-01"

TIPOS = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript",
    ".mjs": "application/javascript",
    ".css": "text/css",
    ".json": "application/json",
    ".webmanifest": "application/manifest+json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".ico": "image/x-icon",
    ".webp": "image/webp",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".txt": "text/plain; charset=utf-8",
}


class ErroNaNuvem(Exception):
    """Mensagem já pronta para a usuária."""


# ---------- Configuração ----------

def config() -> dict:
    return configuracoes._ler().get("nuvem") or {}


def _salvar_config(novos: dict | None) -> None:
    with configuracoes._trava:
        dados = configuracoes._ler()
        if novos is None:
            dados.pop("nuvem", None)
        else:
            dados["nuvem"] = {**(dados.get("nuvem") or {}), **novos}
        configuracoes._gravar(dados)


def ligada() -> bool:
    c = config()
    return bool(c.get("conta") and c.get("token") and c.get("url"))


# ---------- API do Cloudflare ----------

class Cloudflare:
    def __init__(self, conta: str, token: str, transport: httpx.BaseTransport | None = None):
        self.conta = conta
        self.cliente = httpx.Client(
            base_url=API, headers={"Authorization": f"Bearer {token}"}, timeout=60, transport=transport
        )

    def _pedir(self, metodo: str, caminho: str, aceitar_404: bool = False, **kwargs):
        try:
            resposta = self.cliente.request(metodo, caminho, **kwargs)
        except httpx.HTTPError as erro:
            raise ErroNaNuvem("Sem conexão com o Cloudflare. Confira a internet e tente de novo.") from erro
        if aceitar_404 and resposta.status_code == 404:
            return None
        try:
            corpo = resposta.json()
        except ValueError:
            corpo = {}
        if resposta.status_code >= 400 or corpo.get("success") is False:
            raise ErroNaNuvem(_erro_amigavel(resposta.status_code, corpo.get("errors") or []))
        return corpo.get("result")

    def id_do_token(self) -> str:
        """O id do token (a "chave de acesso" do armazenamento sai dele)."""
        try:
            resultado = self._pedir("GET", "/user/tokens/verify")
        except ErroNaNuvem:
            resultado = self._pedir("GET", f"/accounts/{self.conta}/tokens/verify")  # token da conta
        if not resultado or resultado.get("status") != "active":
            raise ErroNaNuvem("Esse token do Cloudflare não está ativo. Crie outro e cole de novo.")
        return resultado["id"]

    def garantir_balde(self, nome: str) -> None:
        if self._pedir("GET", f"/accounts/{self.conta}/r2/buckets/{nome}", aceitar_404=True) is None:
            self._pedir("POST", f"/accounts/{self.conta}/r2/buckets", json={"name": nome})

    def subdominio(self) -> str:
        resultado = self._pedir("GET", f"/accounts/{self.conta}/workers/subdomain", aceitar_404=True)
        if resultado and resultado.get("subdomain"):
            return resultado["subdomain"]
        novo = f"tradutor-{secrets.token_hex(3)}"
        resultado = self._pedir("PUT", f"/accounts/{self.conta}/workers/subdomain", json={"subdomain": novo})
        return (resultado or {}).get("subdomain") or novo

    def enviar_porteiro(self, nome: str, codigo: str, variaveis: dict[str, str], balde: str) -> None:
        metadados = {
            "main_module": "worker.js",
            "compatibility_date": DATA_DE_COMPATIBILIDADE,
            "bindings": [{"type": "r2_bucket", "name": "BALDE", "bucket_name": balde}]
            + [{"type": "plain_text", "name": k, "text": v} for k, v in variaveis.items()],
        }
        self._pedir(
            "PUT",
            f"/accounts/{self.conta}/workers/scripts/{nome}",
            files={
                "metadata": (None, json.dumps(metadados), "application/json"),
                "worker.js": ("worker.js", codigo.encode(), "application/javascript+module"),
            },
        )

    def ligar_endereco(self, nome: str) -> None:
        self._pedir(
            "POST", f"/accounts/{self.conta}/workers/scripts/{nome}/subdomain",
            json={"enabled": True, "previews_enabled": False},
        )

    def protecao(self, host: str) -> tuple[str | None, str | None]:
        """(equipe, aud) do Cloudflare Access que protege `host`; (None, None) se ainda não há."""
        try:
            org = self._pedir("GET", f"/accounts/{self.conta}/access/organizations", aceitar_404=True)
            apps = self._pedir("GET", f"/accounts/{self.conta}/access/apps", aceitar_404=True) or []
        except ErroNaNuvem:
            return None, None
        equipe = (org or {}).get("auth_domain")
        for app in apps:
            dominios = [app.get("domain") or ""] + list(app.get("self_hosted_domains") or [])
            dominios += [d.get("uri") or "" for d in app.get("destinations") or [] if isinstance(d, dict)]
            if any(d.split("/")[0].lower() == host.lower() for d in dominios) and app.get("aud"):
                return (equipe, app["aud"]) if equipe else (None, None)
        return None, None


def _erro_amigavel(status: int, erros: list[dict]) -> str:
    codigos = {e.get("code") for e in erros if isinstance(e, dict)}
    texto = " ".join(str(e.get("message", "")) for e in erros if isinstance(e, dict)).lower()
    if 10042 in codigos or "enable r2" in texto:
        return ("O armazenamento R2 ainda não foi ativado na sua conta do Cloudflare. "
                "No painel, abra R2 e clique em ativar (passo 2 do guia); depois tente de novo.")
    if status in (401, 403) or codigos & {1000, 9109, 10000}:
        return ("O Cloudflare não aceitou o token ou ele não tem todas as permissões. Confira o ID da "
                "conta e crie o token com as permissões do guia.")
    if status == 404:
        return "O Cloudflare não achou essa conta. Confira o ID da conta (32 letras e números)."
    return f"O Cloudflare recusou o pedido ({status}). Tente de novo em alguns minutos."


# ---------- Armazenamento (R2) ----------

class Armazem(Protocol):
    def enviar(self, chave: str, dados: bytes, tipo: str) -> None: ...
    def apagar(self, chaves: list[str]) -> None: ...


class ArmazemR2:
    """O balde R2 pela API compatível com S3. A chave de acesso sai do próprio token: id do token e
    SHA-256 do token (como o Cloudflare documenta)."""

    def __init__(self, conta: str, token: str, id_do_token: str, balde: str):
        import boto3
        from botocore.config import Config

        self.balde = balde
        self.s3 = boto3.client(
            "s3",
            endpoint_url=f"https://{conta}.r2.cloudflarestorage.com",
            aws_access_key_id=id_do_token,
            aws_secret_access_key=hashlib.sha256(token.encode()).hexdigest(),
            region_name="auto",
            config=Config(retries={"max_attempts": 5, "mode": "standard"}, connect_timeout=20, read_timeout=120),
        )

    def enviar(self, chave: str, dados: bytes, tipo: str) -> None:
        self.s3.put_object(Bucket=self.balde, Key=chave, Body=dados, ContentType=tipo)

    def apagar(self, chaves: list[str]) -> None:
        for i in range(0, len(chaves), 1000):
            self.s3.delete_objects(
                Bucket=self.balde, Delete={"Objects": [{"Key": c} for c in chaves[i:i + 1000]], "Quiet": True}
            )


def _armazem_real() -> Armazem:
    c = config()
    return ArmazemR2(c["conta"], c["token"], c["id_do_token"], c.get("balde", NOME))


# ---------- Ligar e desligar ----------

def ligar(conta: str, token: str, transport: httpx.BaseTransport | None = None) -> dict:
    """Prepara o site na conta da usuária: balde, porteiro e endereço. Pode ser chamado de novo."""
    conta, token = conta.strip().lower(), token.strip()
    if len(conta) != 32 or any(ch not in "0123456789abcdef" for ch in conta):
        raise ErroNaNuvem("O ID da conta tem 32 letras e números (aparece no painel do Cloudflare, à direita).")
    if len(token) < 20:
        raise ErroNaNuvem("Esse token parece incompleto. Copie de novo o token inteiro.")
    cf = Cloudflare(conta, token, transport)
    id_do_token = cf.id_do_token()
    cf.garantir_balde(NOME)
    sub = cf.subdominio()
    host = f"{NOME}.{sub}.workers.dev"
    equipe, aud = cf.protecao(host)
    _enviar_porteiro(cf, equipe, aud)
    cf.ligar_endereco(NOME)
    _salvar_config({
        "conta": conta, "token": token, "id_do_token": id_do_token, "balde": NOME,
        "url": f"https://{host}", "host": host, "equipe": equipe, "aud": aud,
        "porteiro": _assinatura_do_porteiro(equipe, aud),
    })
    _situacao.update(estado="esperando", mensagem="Site criado. Os capítulos prontos vão começar a subir.")
    avisar()
    return situacao()


def desligar(apagar_tudo: bool = False, armazem: Armazem | None = None) -> None:
    """Para de enviar e esquece o token. Com `apagar_tudo`, tira do site tudo o que foi enviado."""
    if apagar_tudo and ligada():
        with _trava_envio:
            enviados = _ler_enviados()
            (armazem or _armazem_real()).apagar(sorted(enviados["objetos"]))
            _gravar_enviados({"objetos": {}, "capitulos": {}})
    _salvar_config(None)
    _situacao.update(estado="desligado", mensagem="", feitos=0, total=0)


def _assinatura_do_porteiro(equipe: str | None, aud: str | None) -> str:
    return hashlib.sha1(WORKER.read_bytes() + f"|{equipe}|{aud}".encode()).hexdigest()


def _enviar_porteiro(cf: Cloudflare, equipe: str | None, aud: str | None) -> None:
    cf.enviar_porteiro(NOME, WORKER.read_text(encoding="utf-8"), {"EQUIPE": equipe or "", "AUD": aud or ""}, NOME)


def conferir_protecao(transport: httpx.BaseTransport | None = None) -> None:
    """Se a proteção foi ligada (ou o porteiro mudou de versão), manda o porteiro de novo."""
    c = config()
    cf = Cloudflare(c["conta"], c["token"], transport)
    equipe, aud = c.get("equipe"), c.get("aud")
    if not (equipe and aud):
        equipe, aud = cf.protecao(c["host"])
    if c.get("porteiro") != _assinatura_do_porteiro(equipe, aud):
        _enviar_porteiro(cf, equipe, aud)
        _salvar_config({"equipe": equipe, "aud": aud, "porteiro": _assinatura_do_porteiro(equipe, aud)})


# ---------- O que já foi enviado ----------

def _caminho_enviados() -> Path:
    return DATA_DIR / "nuvem" / "enviados.json"


def _ler_enviados() -> dict:
    try:
        dados = json.loads(_caminho_enviados().read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        dados = {}
    dados.setdefault("objetos", {})  # chave → {"a": assinatura, "b": bytes}
    dados.setdefault("capitulos", {})  # id → {"obra_id", "chaves", "detalhe"} (o que está no site)
    return dados


def _gravar_enviados(dados: dict) -> None:
    caminho = _caminho_enviados()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix(".tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    temporario.replace(caminho)


# ---------- Situação (para a tela) ----------

_situacao: dict = {"estado": "desligado", "mensagem": "", "feitos": 0, "total": 0, "ultimo_envio": None}


def situacao() -> dict:
    c = config()
    enviados = _ler_enviados() if ligada() else {"objetos": {}, "capitulos": {}}
    estado = _situacao["estado"] if ligada() else "desligado"
    return {
        "ligada": ligada(),
        "url": c.get("url"),
        "protecao_ligada": bool(c.get("equipe") and c.get("aud")),
        "token_final": (c.get("token") or "")[-4:] or None,
        "estado": estado,  # desligado | esperando | enviando | em_dia | erro
        "mensagem": _situacao["mensagem"],
        "feitos": _situacao["feitos"],
        "total": _situacao["total"],
        "capitulos_no_site": len(enviados["capitulos"]),
        "bytes_no_site": sum(o.get("b", 0) for o in enviados["objetos"].values()),
        "ultimo_envio": _situacao["ultimo_envio"],
        "interface_pronta": (INTERFACE / "index.html").is_file(),
    }


# ---------- Montar o que vai para o site ----------

def _assinatura_do_arquivo(relativo: str) -> str | None:
    try:
        info = (DATA_DIR / relativo).stat()
    except OSError:
        return None
    return hashlib.sha1(f"{relativo}|{info.st_mtime_ns}|{info.st_size}".encode()).hexdigest()[:12]


def imagem_leve(caminho: Path, lado_maximo: int | None = None) -> tuple[bytes, str]:
    """Cópia para ler: WebP qualidade 90 (JPEG se passa do limite do WebP). Nunca mexe no arquivo."""
    with Image.open(caminho) as imagem:
        imagem.load()
        if imagem.mode in ("RGBA", "LA") or (imagem.mode == "P" and "transparency" in imagem.info):
            fundo = Image.new("RGB", imagem.size, (255, 255, 255))
            fundo.paste(imagem.convert("RGBA"), mask=imagem.convert("RGBA").getchannel("A"))
            imagem = fundo
        else:
            imagem = imagem.convert("RGB")
        if lado_maximo and max(imagem.size) > lado_maximo:
            imagem.thumbnail((lado_maximo, lado_maximo), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        if max(imagem.size) <= LADO_MAXIMO_WEBP:
            imagem.save(buffer, format="WEBP", quality=QUALIDADE, method=4)
            return buffer.getvalue(), "image/webp"
        if max(imagem.size) > 65000:  # nem o JPEG aceita
            imagem.thumbnail((65000, 65000), Image.Resampling.LANCZOS)
        imagem.save(buffer, format="JPEG", quality=QUALIDADE, optimize=True, progressive=True)
        return buffer.getvalue(), "image/jpeg"


@dataclass
class Imagem:
    chave: str
    assinatura: str
    caminho: Path
    lado_maximo: int | None = None


def _imagem_da_pagina(pagina: Pagina) -> Imagem | None:
    relativo = arquivo_da_pagina(pagina)
    assinatura = _assinatura_do_arquivo(relativo)
    if assinatura is None:
        return None
    extensao = "webp" if max(pagina.largura, pagina.altura) <= LADO_MAXIMO_WEBP else "jpg"
    return Imagem(f"img/p{pagina.id}-{assinatura}.{extensao}", assinatura, DATA_DIR / relativo)


def _pronto(paginas: list[Pagina]) -> bool:
    return bool(paginas) and all(
        p.insercao_feita_em is not None and not p.insercao_desatualizada and not p.limpeza_desatualizada
        for p in paginas
    )


def _montar_capitulo(capitulo: Capitulo, paginas: list[Pagina]) -> tuple[dict, list[Imagem]] | None:
    """Os dados de leitura do capítulo (como `GET /api/capitulos/{id}`) e as imagens dele."""
    from app.api.biblioteca import _capitulo_resumo

    imagens: list[Imagem] = []
    paginas_out = []
    for pagina in paginas:
        imagem = _imagem_da_pagina(pagina)
        if imagem is None:
            return None  # arquivo sumiu: não publica pela metade
        imagens.append(imagem)
        url = "/" + imagem.chave
        paginas_out.append({
            "id": pagina.id, "ordem": pagina.ordem, "largura": pagina.largura, "altura": pagina.altura,
            "imagem_url": url, "ocr_feito": True, "imagem_limpa_url": url, "limpeza": "feita",
            "imagem_traduzida_url": url, "insercao": "feita", "blocos": [],
        })
    capa_url = paginas_out[0]["imagem_url"]
    if capitulo.capa_arquivo and (assinatura := _assinatura_do_arquivo(capitulo.capa_arquivo)):
        capa = Imagem(f"img/c{capitulo.id}-{assinatura}.webp", assinatura, DATA_DIR / capitulo.capa_arquivo)
        imagens.append(capa)
        capa_url = "/" + capa.chave
    resumo = _capitulo_resumo(capitulo).model_dump(mode="json")
    detalhe = {
        **resumo,
        "segundos_estimados": 0, "textos_para_conferir": 0, "capa_url": capa_url,
        "obra_id": capitulo.obra_id, "obra_titulo": capitulo.obra.titulo,
        "paginas": paginas_out, "paginas_propaganda": 0,
        "capitulo_anterior_id": None, "proximo_capitulo_id": None,
    }
    return detalhe, imagens


def _arquivos_da_interface() -> list[tuple[str, Path, str]]:
    """(chave, arquivo, assinatura) da interface montada (`npm run build`)."""
    if not (INTERFACE / "index.html").is_file():
        return []
    arquivos = []
    for caminho in sorted(INTERFACE.rglob("*")):
        if caminho.is_file():
            relativo = caminho.relative_to(INTERFACE).as_posix()
            arquivos.append((f"site/{relativo}", caminho, hashlib.sha1(caminho.read_bytes()).hexdigest()[:12]))
    return arquivos


def _resumo_da_obra(obra: Obra, publicados: list[dict]) -> dict:
    from app.api.biblioteca import obra_resumo

    resumo = obra_resumo(obra).model_dump(mode="json")
    resumo["total_capitulos"] = len(publicados)
    resumo["capa_url"] = publicados[0]["capa_url"] if publicados else None
    return resumo


# ---------- Enviar ----------

_trava_envio = threading.Lock()


def sincronizar(armazem: Armazem | None = None) -> None:
    """Envia o que mudou (capítulos prontos, capas, interface) e tira o que saiu."""
    if not ligada():
        return
    with _trava_envio:
        _sincronizar(armazem or _armazem_real())


def _sincronizar(armazem: Armazem) -> None:
    enviados = _ler_enviados()
    objetos: dict = enviados["objetos"]
    capitulos_no_site: dict = enviados["capitulos"]

    def enviar(chave: str, dados: bytes, tipo: str, assinatura: str) -> None:
        if objetos.get(chave, {}).get("a") == assinatura:
            return
        armazem.enviar(chave, dados, tipo)
        objetos[chave] = {"a": assinatura, "b": len(dados)}

    def enviar_json(chave: str, dados) -> None:
        corpo = json.dumps(dados, ensure_ascii=False, separators=(",", ":")).encode()
        enviar(chave, corpo, "application/json; charset=utf-8", hashlib.sha1(corpo).hexdigest()[:12])

    # 1. A interface (o mesmo app, em modo só leitura). O index.html por último.
    interface = _arquivos_da_interface()
    for chave, caminho, assinatura in sorted(interface, key=lambda a: a[0] == "site/index.html"):
        if objetos.get(chave, {}).get("a") != assinatura:
            enviar(chave, caminho.read_bytes(), TIPOS.get(caminho.suffix.lower(), "application/octet-stream"), assinatura)
    _gravar_enviados(enviados)

    # 2. O que está pronto na biblioteca.
    with SessionLocal() as db:
        obras = db.scalars(
            select(Obra).options(
                selectinload(Obra.capitulos).selectinload(Capitulo.paginas).selectinload(Pagina.blocos)
            )
        ).all()
        existentes = {c.id for o in obras for c in o.capitulos}
        para_enviar: list[tuple[Capitulo, dict, list[Imagem]]] = []
        for obra in obras:
            for capitulo in obra.capitulos:
                paginas = paginas_da_historia(capitulo)
                if not _pronto(paginas):
                    continue
                montado = _montar_capitulo(capitulo, paginas)
                if montado is None:
                    continue
                detalhe, imagens = montado
                atual = capitulos_no_site.get(str(capitulo.id))
                if atual and atual["chaves"] == [i.chave for i in imagens] and atual["detalhe"] == detalhe:
                    continue
                para_enviar.append((capitulo, detalhe, imagens))

        # Capítulos que estão no site e mudaram só de número/título (ou que voltaram a ficar
        # desatualizados): o site fica com as páginas antigas, com o nome novo.
        for capitulo_id, no_site in capitulos_no_site.items():
            capitulo = next((c for o in obras for c in o.capitulos if c.id == int(capitulo_id)), None)
            if capitulo is not None:
                no_site["detalhe"].update(
                    numero=capitulo.numero, titulo=capitulo.titulo, obra_titulo=capitulo.obra.titulo
                )
        obras_por_id = {o.id: o for o in obras}

        _situacao.update(estado="enviando" if para_enviar else _situacao["estado"], feitos=0, total=len(para_enviar))
        para_enviar.sort(key=lambda item: (item[0].obra_id, item[0].numero))
        for feitos, (capitulo, detalhe, imagens) in enumerate(para_enviar, start=1):
            _situacao.update(mensagem=f"Enviando {capitulo.obra.titulo}, capítulo {capitulo.numero:g}…")
            for imagem in imagens:
                if objetos.get(imagem.chave, {}).get("a") != imagem.assinatura:
                    dados, tipo = imagem_leve(imagem.caminho, imagem.lado_maximo)
                    enviar(imagem.chave, dados, tipo, imagem.assinatura)
            capitulos_no_site[str(capitulo.id)] = {
                "obra_id": capitulo.obra_id, "chaves": [i.chave for i in imagens], "detalhe": detalhe,
            }
            _situacao["feitos"] = feitos
            _publicar_indices(enviados, obras_por_id, existentes, enviar, enviar_json, armazem)

        _publicar_indices(enviados, obras_por_id, existentes, enviar, enviar_json, armazem)

    _situacao.update(estado="em_dia", mensagem="", ultimo_envio=time.strftime("%Y-%m-%dT%H:%M:%S"))


def _publicar_indices(enviados, obras_por_id, existentes, enviar, enviar_json, armazem) -> None:
    """Dados de leitura (lista de obras, obras, capítulos) e limpeza do que saiu do site."""
    objetos: dict = enviados["objetos"]
    capitulos_no_site: dict = enviados["capitulos"]
    for capitulo_id in [c for c in capitulos_no_site if int(c) not in existentes]:
        del capitulos_no_site[capitulo_id]  # apagado na biblioteca

    por_obra: dict[int, list[dict]] = {}
    for no_site in capitulos_no_site.values():
        if no_site["obra_id"] in obras_por_id:
            por_obra.setdefault(no_site["obra_id"], []).append(no_site["detalhe"])

    obras_out = []
    queridas = {chave for no_site in capitulos_no_site.values() for chave in no_site["chaves"]}
    queridas |= {c for c in objetos if c.startswith("site/")}
    for obra_id, detalhes in por_obra.items():
        detalhes.sort(key=lambda d: d["numero"])
        for i, detalhe in enumerate(detalhes):
            detalhe["capitulo_anterior_id"] = detalhes[i - 1]["id"] if i > 0 else None
            detalhe["proximo_capitulo_id"] = detalhes[i + 1]["id"] if i + 1 < len(detalhes) else None
            enviar_json(f"dados/capitulo-{detalhe['id']}.json", detalhe)
            queridas.add(f"dados/capitulo-{detalhe['id']}.json")
        obra = obras_por_id[obra_id]
        resumo = _resumo_da_obra(obra, detalhes)
        if obra.capa_arquivo and (assinatura := _assinatura_do_arquivo(obra.capa_arquivo)):
            chave = f"img/o{obra.id}-{assinatura}.webp"
            if objetos.get(chave, {}).get("a") != assinatura:
                dados, tipo = imagem_leve(DATA_DIR / obra.capa_arquivo, lado_maximo=900)
                enviar(chave, dados, tipo, assinatura)
            queridas.add(chave)
            resumo["capa_url"] = "/" + chave
        capitulos = [{k: v for k, v in d.items() if k not in _SO_NO_DETALHE} for d in detalhes]
        enviar_json(f"dados/obra-{obra_id}.json", {**resumo, "capitulos": capitulos})
        queridas.add(f"dados/obra-{obra_id}.json")
        obras_out.append(resumo)

    obras_out.sort(key=lambda o: (o["criado_em"], o["id"]), reverse=True)
    enviar_json("dados/obras.json", obras_out)
    queridas.add("dados/obras.json")

    sobrando = sorted(c for c in objetos if c not in queridas)
    if sobrando:
        armazem.apagar(sobrando)
        for chave in sobrando:
            objetos.pop(chave, None)
    _gravar_enviados(enviados)


_SO_NO_DETALHE = {"obra_id", "obra_titulo", "paginas", "paginas_propaganda", "capitulo_anterior_id", "proximo_capitulo_id"}


# ---------- Em segundo plano ----------

_acordar = threading.Event()
_iniciado = False


def avisar() -> None:
    """Confere logo (sem esperar o próximo minuto): um capítulo acabou de ficar pronto."""
    _acordar.set()


def iniciar() -> None:
    """Começa a thread que mantém o site em dia (uma por app). Desligada nos testes."""
    global _iniciado
    if _iniciado or os.environ.get("TRADUTOR_SEM_AJUSTES"):
        return
    _iniciado = True
    threading.Thread(target=_laco, daemon=True, name="nuvem").start()


def _laco() -> None:
    while True:
        _acordar.wait(INTERVALO)
        _acordar.clear()
        if not ligada():
            continue
        try:
            conferir_protecao()
            sincronizar()
        except ErroNaNuvem as erro:
            _situacao.update(estado="erro", mensagem=str(erro))
        except Exception as erro:  # noqa: BLE001 — a thread não pode morrer; tenta de novo depois
            log.exception("Falha ao enviar para o site")
            _situacao.update(estado="erro", mensagem=_mensagem_de_falha(erro))


def _mensagem_de_falha(erro: Exception) -> str:
    texto = str(erro)
    if "AccessDenied" in texto or "SignatureDoesNotMatch" in texto or "InvalidAccessKeyId" in texto:
        return ("O Cloudflare não deixou enviar os arquivos. Confira se o token tem a permissão "
                "\"Workers R2 Storage: Edit\" (guia) e cole de novo.")
    if "Could not connect" in texto or "EndpointConnectionError" in texto or "timed out" in texto.lower():
        return "Sem conexão com a internet agora. O app tenta de novo sozinho."
    return "Não deu para enviar agora. O app tenta de novo sozinho daqui a pouco."

"""Rotas do site na internet (ver services/nuvem.py). O app só abre no próprio computador."""

import threading

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel

from app.services import nuvem

router = APIRouter(prefix="/api")


class LigarNuvem(BaseModel):
    conta: str
    token: str


@router.get("/modo")
def modo():
    """No computador, o app completo; o site na internet responde `nuvem: true` (só leitura)."""
    return {"nuvem": False}


@router.get("/nuvem")
def situacao():
    return nuvem.situacao()


@router.put("/nuvem")
def ligar(dados: LigarNuvem):
    """Cria (ou refaz) o site na conta do Cloudflare da usuária e começa a enviar os capítulos."""
    try:
        return nuvem.ligar(dados.conta, dados.token)
    except nuvem.ErroNaNuvem as erro:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(erro)) from erro


@router.post("/nuvem/enviar", status_code=status.HTTP_202_ACCEPTED)
def enviar_agora():
    if not nuvem.ligada():
        raise HTTPException(status.HTTP_409_CONFLICT, "O site na internet ainda não foi ligado.")
    nuvem.avisar()
    return {"ok": True}


@router.delete("/nuvem", status_code=status.HTTP_204_NO_CONTENT)
def desligar(apagar_tudo: bool = False):
    """Para de enviar e esquece o token. `apagar_tudo=true` também tira as obras do site."""
    if apagar_tudo:
        # Pode demorar (muitos arquivos): numa thread, para a tela não ficar presa.
        threading.Thread(target=_desligar_apagando, daemon=True).start()
    else:
        nuvem.desligar()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _desligar_apagando() -> None:
    try:
        nuvem.desligar(apagar_tudo=True)
    except Exception:  # noqa: BLE001
        nuvem.desligar()

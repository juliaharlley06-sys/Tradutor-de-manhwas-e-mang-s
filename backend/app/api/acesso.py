"""Rotas do acesso por outros aparelhos (iPad) com PIN. Ver services/acesso.py."""

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.services import acesso

router = APIRouter(prefix="/api/acesso")


class PinIn(BaseModel):
    pin: str = Field(pattern=r"^\d{4,8}$")


def _do_computador(request: Request) -> bool:
    return acesso.e_do_computador(request.client.host if request.client else None,
                                  request.headers.get("x-forwarded-for"))


@router.get("")
def situacao(request: Request):
    """Se este aparelho já pode usar o app. No computador, também os endereços para o iPad."""
    computador = _do_computador(request)
    resposta = {
        "do_computador": computador,
        "pin_definido": acesso.pin_definido(),
        "liberado": computador or acesso.cookie_valido(request.cookies.get(acesso.COOKIE)),
    }
    if computador:
        resposta["enderecos"] = acesso.enderecos_na_rede()
    return resposta


@router.post("/entrar")
def entrar(dados: PinIn, request: Request, response: Response):
    """O iPad digita o PIN; certo, fica liberado por um ano (cookie)."""
    if not acesso.pin_definido():
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Defina um PIN nas Configurações, no computador, primeiro.")
    endereco = acesso.endereco_de_quem_pediu(request.client.host if request.client else None,
                                             request.headers.get("x-forwarded-for"))
    certo, esperar = acesso.conferir_pin(dados.pin, endereco)
    if not certo:
        if esperar:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                f"Muitas tentativas erradas. Espere {esperar} segundos e tente de novo.")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "PIN errado.")
    response.set_cookie(acesso.COOKIE, acesso.token_do_cookie() or "", max_age=acesso.DURACAO_DO_COOKIE,
                        httponly=True, samesite="lax", path="/")
    return {"liberado": True}


@router.put("/pin", status_code=status.HTTP_204_NO_CONTENT)
def definir_pin(dados: PinIn, request: Request):
    """Define ou troca o PIN (só no computador). Os aparelhos já liberados precisam digitar de novo."""
    if not _do_computador(request):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "O PIN só pode ser trocado no computador.")
    acesso.definir_pin(dados.pin)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/pin", status_code=status.HTTP_204_NO_CONTENT)
def remover_pin(request: Request):
    """Tira o PIN (só no computador): outros aparelhos deixam de entrar."""
    if not _do_computador(request):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "O PIN só pode ser trocado no computador.")
    acesso.remover_pin()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

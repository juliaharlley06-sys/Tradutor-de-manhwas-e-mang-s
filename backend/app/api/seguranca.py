"""Rotas das cópias de segurança e do que foi apagado."""

from fastapi import APIRouter, HTTPException, Response, status

from app.models import schemas
from app.services import apagados, configuracoes, copias, tarefas
from app.services.capitulos import NumeroRepetido
from app.services.processamento import so_uma_etapa

router = APIRouter(prefix="/api")


@router.get("/copias", response_model=schemas.CopiasOut)
def listar_copias():
    return schemas.CopiasOut(
        copias=[schemas.CopiaOut(nome=c.nome, quando=c.quando, obras=c.obras, capitulos=c.capitulos) for c in copias.listar()],
        recuperada=configuracoes.biblioteca_recuperada(),
    )


@router.post("/copias/{nome}/voltar", response_model=schemas.TarefaCriada)
def voltar_para_a_copia(nome: str):
    """Espera a etapa que está rodando terminar e troca a biblioteca pela da cópia (o que entrou depois dela fica)."""
    if nome not in {c.nome for c in copias.listar()}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Essa cópia não existe mais.")
    return schemas.TarefaCriada(
        tarefa_id=tarefas.iniciar(lambda tid: so_uma_etapa(tid, lambda t: copias.voltar(t, nome)))
    )


@router.delete("/copias/aviso", status_code=status.HTTP_204_NO_CONTENT)
def aviso_lido():
    """Ela leu que a biblioteca foi recuperada."""
    configuracoes.avisar_que_recuperou(None)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/apagados", response_model=list[schemas.ApagadoOut])
def listar_apagados():
    return [
        schemas.ApagadoOut(
            id=item.id,
            quando=item.quando,
            some_em=item.some_em,
            obra_id=item.obra_id,
            obra_titulo=item.obra_titulo,
            obra_inteira=item.obra_inteira,
            numeros=[numero for _id, numero, _titulo in item.capitulos],
            titulo=None if item.obra_inteira else item.capitulos[0][2],
            megabytes=round(item.bytes / 1_000_000),
        )
        for item in apagados.listar()
    ]


def _conferir(id_: str) -> None:
    if not apagados.existe(id_):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Isso não está mais entre os apagados.")


@router.post("/apagados/{id_}/devolver", response_model=schemas.Devolveu)
def devolver(id_: str):
    _conferir(id_)
    try:
        return schemas.Devolveu(obra_id=apagados.devolver(id_))
    except NumeroRepetido as erro:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"{erro} Mude o número dele (ou apague-o) para devolver este."
        ) from erro
    except apagados.SemImagens as erro:
        raise HTTPException(
            status.HTTP_410_GONE, "As imagens não estão mais no computador, então não dá para devolver."
        ) from erro


@router.delete("/apagados/{id_}", status_code=status.HTTP_204_NO_CONTENT)
def apagar_de_vez(id_: str):
    _conferir(id_)
    apagados.apagar_de_vez(id_)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

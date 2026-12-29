"""Rota do botão único "Processar capítulo" (ler o texto → traduzir → limpar → colocar a tradução)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.comum import iniciar_tarefa_do_capitulo
from app.api.traducao import SEM_CHAVE, acesso_claude, motor_padrao
from app.core.db import get_db
from app.models import schemas
from app.models.tabelas import Capitulo
from app.services.processamento import processar_na_frente

router = APIRouter(prefix="/api")


@router.post(
    "/capitulos/{capitulo_id}/processar",
    response_model=schemas.TarefaCriada,
    status_code=status.HTTP_202_ACCEPTED,
)
def processar(capitulo_id: int, dados: schemas.Processar, db: Session = Depends(get_db)):
    """Lê o texto, traduz, limpa e coloca a tradução nas páginas, numa tarefa só. Acompanhe por
    GET /api/tarefas/{id} (campos passo, total_passos e nome_passo). Cada etapa pula o que já está feito.

    `idioma` vazio usa o da obra (se vier, passa a ser o da obra). `motor` vazio usa o tradutor
    escolhido nas Configurações.
    """
    capitulo = db.get(Capitulo, capitulo_id)
    if capitulo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Capítulo não encontrado.")
    obra = capitulo.obra
    if dados.idioma:
        obra.idioma_original = dados.idioma
        db.commit()
    if not obra.idioma_original:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Escolha o idioma original da obra antes de processar."
        )
    configurada = acesso_claude()[0]
    motor = dados.motor or motor_padrao(configurada)
    if motor == "claude" and not configurada:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, SEM_CHAVE)
    idioma = obra.idioma_original
    return iniciar_tarefa_do_capitulo(
        lambda tid: processar_na_frente(tid, capitulo_id, idioma, motor), capitulo_id
    )

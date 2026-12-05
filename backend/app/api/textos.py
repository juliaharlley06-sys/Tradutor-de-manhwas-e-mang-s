"""Rotas do reconhecimento de texto (OCR) e da revisão dos textos encontrados."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.biblioteca import bloco_out
from app.api.comum import iniciar_tarefa_do_capitulo
from app.core.config import DATA_DIR
from app.core.db import get_db
from app.models import schemas
from app.models.tabelas import Bloco, Capitulo, Pagina
from app.pipeline.importacao import ErroImportacao
from app.pipeline.limpeza import sera_apagado
from app.pipeline.ocr import leitor
from app.services.capitulos import sites_do_capitulo
from app.services.leitura import (
    ler_capitulo,
    marcar_insercao_desatualizada,
    marcar_limpeza_desatualizada,
    novo_bloco,
    renumerar_blocos,
)

router = APIRouter(prefix="/api")

_SEM_IDIOMA = "Escolha o idioma original da obra antes de ler o texto."


@router.post(
    "/capitulos/{capitulo_id}/ler-texto",
    response_model=schemas.TarefaCriada,
    status_code=status.HTTP_202_ACCEPTED,
)
def ler_texto_do_capitulo(capitulo_id: int, dados: schemas.LerTexto, db: Session = Depends(get_db)):
    """Começa a ler o texto do capítulo. Acompanhe por GET /api/tarefas/{tarefa_id}.

    Se `idioma` vier preenchido, ele também passa a ser o idioma da obra.
    """
    capitulo = db.get(Capitulo, capitulo_id)
    if capitulo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Capítulo não encontrado.")
    obra = capitulo.obra
    if dados.idioma:
        obra.idioma_original = dados.idioma
        db.commit()
    idioma = obra.idioma_original
    if not idioma:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, _SEM_IDIOMA)

    return iniciar_tarefa_do_capitulo(lambda tid: ler_capitulo(tid, capitulo_id, idioma, dados.refazer), capitulo_id)


@router.post(
    "/paginas/{pagina_id}/blocos",
    response_model=schemas.BlocoOut,
    status_code=status.HTTP_201_CREATED,
)
def adicionar_area(pagina_id: int, area: schemas.AreaNova, db: Session = Depends(get_db)):
    """Lê o texto de uma área desenhada pela usuária e cria um bloco com ela.

    Se o OCR não conseguir ler, o bloco é criado com o texto vazio, para ser digitado.
    """
    pagina = db.get(Pagina, pagina_id)
    if pagina is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Página não encontrada.")
    if area.x + area.largura > pagina.largura or area.y + area.altura > pagina.altura:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "A área passa da borda da página.")
    idioma = pagina.capitulo.obra.idioma_original
    if not idioma:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, _SEM_IDIOMA)

    if not leitor.trava.acquire(timeout=5):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "O app está lendo o texto de outro capítulo agora. Tente de novo quando terminar.",
        )
    try:
        detectado = leitor.ler_regiao(
            DATA_DIR / pagina.arquivo, idioma, area.x, area.y, area.largura, area.altura
        )
    except ErroImportacao as erro:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(erro)) from erro
    finally:
        leitor.trava.release()

    bloco = novo_bloco(pagina.id, 0, detectado, editado=True)
    db.add(bloco)
    db.flush()
    renumerar_blocos(db, pagina.id, idioma)
    marcar_limpeza_desatualizada(pagina)
    db.commit()
    return bloco_out(bloco)


def _carregar_bloco(db: Session, bloco_id: int) -> Bloco:
    bloco = db.get(Bloco, bloco_id)
    if bloco is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Texto não encontrado.")
    return bloco


@router.patch("/blocos/{bloco_id}", response_model=schemas.BlocoOut)
def corrigir_bloco(bloco_id: int, dados: schemas.BlocoAtualizar, db: Session = Depends(get_db)):
    """Corrige o texto lido, a tradução, o retângulo e/ou se o texto é apagado na limpeza."""
    bloco = _carregar_bloco(db, bloco_id)
    pagina = bloco.pagina

    def decisao_de_apagar() -> bool:
        sites = sites_do_capitulo(pagina.capitulo)
        return sera_apagado(bloco.apagar, bloco.texto_original, bloco.confianca, bloco.editado, sites)

    apagava_antes = decisao_de_apagar()
    for campo in ("texto_original", "x", "y", "largura", "altura"):
        valor = getattr(dados, campo)
        if valor is not None:
            setattr(bloco, campo, valor.strip() if isinstance(valor, str) else valor)
    if bloco.x + bloco.largura > pagina.largura or bloco.y + bloco.altura > pagina.altura:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "A área passa da borda da página.")
    if dados.traducao is not None:
        if dados.traducao.strip() != (bloco.traducao or ""):
            marcar_insercao_desatualizada(pagina)
        bloco.traducao = dados.traducao.strip()
        bloco.traducao_editada = True
        # Quem corrigiu à mão já conferiu: os alertas da tradução automática não valem mais.
        bloco.alertas_json = "[]"
    if dados.conferido is not None:
        bloco.conferido = dados.conferido
    if any(getattr(dados, c) is not None for c in ("texto_original", "x", "y", "largura", "altura")):
        bloco.editado = True
    geometria = any(getattr(dados, c) is not None for c in ("x", "y", "largura", "altura"))
    if geometria:
        renumerar_blocos(db, pagina.id, pagina.capitulo.obra.idioma_original)
    if dados.apagar is not None:
        bloco.apagar = {"sim": True, "nao": False, "auto": None}[dados.apagar]
    if geometria or decisao_de_apagar() != apagava_antes:
        marcar_limpeza_desatualizada(pagina)
    db.commit()
    return bloco_out(bloco)


@router.delete("/blocos/{bloco_id}", status_code=status.HTTP_204_NO_CONTENT)
def apagar_bloco(bloco_id: int, db: Session = Depends(get_db)):
    bloco = _carregar_bloco(db, bloco_id)
    pagina = bloco.pagina
    db.delete(bloco)
    db.flush()
    renumerar_blocos(db, pagina.id, pagina.capitulo.obra.idioma_original)
    marcar_limpeza_desatualizada(pagina)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

"""Rotas da tradução com IA: chave de acesso do Claude, tradução de capítulos e glossário por obra."""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.comum import iniciar_tarefa_do_capitulo
from app.core.db import get_db
from app.models import schemas
from app.models.tabelas import Capitulo, Obra, Termo
from app.pipeline import ia_local
from app.pipeline import traducao as motor
from app.pipeline import traducao_local as local
from app.pipeline.importacao import ErroImportacao
from app.services import configuracoes
from app.services.traducao import traduzir_capitulo

router = APIRouter(prefix="/api")

SEM_CHAVE = (
    "Coloque a chave de acesso do Claude nas Configurações antes de traduzir, "
    "ou escolha o tradutor gratuito do computador."
)


# ---------- Configuração do acesso ao Claude ----------

def acesso_claude() -> tuple[bool, str | None, str | None]:
    """(configurado, origem, final da chave)."""
    chave = configuracoes.chave_salva()
    if chave:
        return True, "app", chave[-4:]
    if configuracoes.credencial_do_computador():
        return True, "computador", None
    return False, None, None


def motor_padrao(claude_configurado: bool) -> str:
    """O escolhido pela usuária; sem escolha, o Claude se houver chave, senão o gratuito."""
    return configuracoes.motor_salvo() or ("claude" if claude_configurado else "local")


def _configuracao() -> schemas.ConfiguracaoIA:
    configurada, origem, final = acesso_claude()
    gratuito = ia_local if ia_local.ligada() else local
    return schemas.ConfiguracaoIA(
        configurada=configurada,
        origem=origem,
        final_da_chave=final,
        modelo=motor.MODELO,
        motor=motor_padrao(configurada),
        local_baixado=gratuito.esta_baixado(),
        tamanho_local=gratuito.TAMANHO_DOWNLOAD,
    )


@router.get("/configuracoes/ia", response_model=schemas.ConfiguracaoIA)
def ver_configuracao():
    """Diz se há acesso ao Claude configurado. Nunca devolve a chave, só os 4 últimos caracteres."""
    return _configuracao()


@router.put("/configuracoes/ia", response_model=schemas.ConfiguracaoIA)
def salvar_chave(dados: schemas.SalvarChave):
    chave = dados.chave.strip()
    if not chave.startswith("sk-ant-"):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Isso não parece uma chave do Claude. A chave começa com sk-ant-.",
        )
    configuracoes.salvar_chave(chave)
    return _configuracao()


@router.delete("/configuracoes/ia", response_model=schemas.ConfiguracaoIA)
def remover_chave():
    configuracoes.remover_chave()
    return _configuracao()


@router.put("/configuracoes/ia/motor", response_model=schemas.ConfiguracaoIA)
def escolher_motor(dados: schemas.EscolherMotor):
    """Escolhe o tradutor usado por padrão: "claude" (pago) ou "local" (gratuito, no computador)."""
    configuracoes.salvar_motor(dados.motor)
    return _configuracao()


@router.post("/configuracoes/ia/testar", response_model=schemas.ResultadoTeste)
def testar_chave():
    """Confere se o Claude aceita a credencial, sem gastar créditos."""
    if not _configuracao().configurada:
        return schemas.ResultadoTeste(ok=False, mensagem=SEM_CHAVE)
    try:
        return schemas.ResultadoTeste(ok=True, mensagem=motor.testar_conexao())
    except ErroImportacao as erro:
        return schemas.ResultadoTeste(ok=False, mensagem=str(erro))


# ---------- Tradução ----------

@router.post(
    "/capitulos/{capitulo_id}/traduzir",
    response_model=schemas.TarefaCriada,
    status_code=status.HTTP_202_ACCEPTED,
)
def traduzir(capitulo_id: int, dados: schemas.Traduzir, db: Session = Depends(get_db)):
    """Começa a traduzir o capítulo. Acompanhe por GET /api/tarefas/{tarefa_id}.

    Usa o tradutor pedido em `motor` ou, sem ele, o escolhido nas Configurações.
    Textos com tradução corrigida à mão nunca são sobrescritos.
    """
    if db.get(Capitulo, capitulo_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Capítulo não encontrado.")
    configurada = acesso_claude()[0]
    qual_motor = dados.motor or motor_padrao(configurada)
    if qual_motor == "claude" and not configurada:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, SEM_CHAVE)
    return iniciar_tarefa_do_capitulo(
        lambda tid: traduzir_capitulo(tid, capitulo_id, dados.refazer, qual_motor, dados.blocos), capitulo_id
    )


# ---------- Glossário ----------

def _termo_out(termo: Termo) -> schemas.TermoOut:
    return schemas.TermoOut(
        id=termo.id, original=termo.original, traducao=termo.traducao,
        observacao=termo.observacao, origem=termo.origem, criado_em=termo.criado_em,
    )


def _carregar_obra(db: Session, obra_id: int) -> Obra:
    obra = db.get(Obra, obra_id)
    if obra is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Obra não encontrada.")
    return obra


def _carregar_termo(db: Session, termo_id: int) -> Termo:
    termo = db.get(Termo, termo_id)
    if termo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Termo não encontrado.")
    return termo


def _verificar_repetido(db: Session, obra_id: int, original: str, ignorar_id: int | None = None) -> None:
    consulta = select(Termo.id).where(Termo.obra_id == obra_id, func.lower(Termo.original) == original.lower())
    if ignorar_id is not None:
        consulta = consulta.where(Termo.id != ignorar_id)
    if db.scalar(consulta) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"“{original}” já está no glossário desta obra.")


@router.get("/glossarios", response_model=list[schemas.GlossarioDaObra])
def listar_glossarios(db: Session = Depends(get_db)):
    """Os glossários de todas as obras (a "biblioteca de termos"), obras em ordem alfabética."""
    from app.api.biblioteca import obra_resumo

    obras = db.scalars(
        select(Obra).options(
            selectinload(Obra.termos),
            selectinload(Obra.capitulos).selectinload(Capitulo.paginas),
        )
    ).all()
    return [
        schemas.GlossarioDaObra(
            obra=obra_resumo(obra),
            termos=[_termo_out(t) for t in sorted(obra.termos, key=lambda t: t.original.lower())],
            aprendidos_sozinho=sum(1 for t in obra.termos if t.origem in ("ia", "auto")),
        )
        for obra in sorted(obras, key=lambda o: o.titulo.lower())
    ]


@router.get("/obras/{obra_id}/glossario", response_model=list[schemas.TermoOut])
def listar_glossario(obra_id: int, db: Session = Depends(get_db)):
    obra = _carregar_obra(db, obra_id)
    return [_termo_out(t) for t in sorted(obra.termos, key=lambda t: t.original.lower())]


@router.post("/obras/{obra_id}/glossario", response_model=schemas.TermoOut, status_code=status.HTTP_201_CREATED)
def criar_termo(obra_id: int, dados: schemas.TermoCriar, db: Session = Depends(get_db)):
    _carregar_obra(db, obra_id)
    original = dados.original.strip()
    _verificar_repetido(db, obra_id, original)
    termo = Termo(
        obra_id=obra_id, original=original, traducao=dados.traducao.strip(),
        observacao=dados.observacao.strip(), origem="usuaria",
    )
    db.add(termo)
    db.commit()
    return _termo_out(termo)


@router.patch("/termos/{termo_id}", response_model=schemas.TermoOut)
def atualizar_termo(termo_id: int, dados: schemas.TermoAtualizar, db: Session = Depends(get_db)):
    termo = _carregar_termo(db, termo_id)
    if dados.original is not None:
        original = dados.original.strip()
        _verificar_repetido(db, termo.obra_id, original, ignorar_id=termo.id)
        termo.original = original
    if dados.traducao is not None:
        termo.traducao = dados.traducao.strip()
    if dados.observacao is not None:
        termo.observacao = dados.observacao.strip()
    termo.origem = "usuaria"  # revisado à mão
    db.commit()
    return _termo_out(termo)


@router.delete("/termos/{termo_id}", status_code=status.HTTP_204_NO_CONTENT)
def apagar_termo(termo_id: int, db: Session = Depends(get_db)):
    db.delete(_carregar_termo(db, termo_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

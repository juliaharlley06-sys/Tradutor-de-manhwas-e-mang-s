"""Tradução de capítulos inteiros, como tarefa em segundo plano.

Dois tradutores:
- "claude": Claude pela internet (melhor qualidade, pago, sugere termos para o glossário);
- "local": tradutor gratuito que roda no computador (pipeline/traducao_local.py).
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.db import SessionLocal
from app.core.texto import plural
from app.models.tabelas import Bloco, Capitulo, Pagina, Termo
from app.pipeline import traducao as motor
from app.pipeline import traducao_local as local
from app.pipeline.importacao import ErroImportacao
from app.services import tarefas
from app.services.leitura import marcar_insercao_desatualizada


@dataclass
class _Capitulo:
    obra_id: int
    titulo: str
    idioma: str
    glossario: list[motor.TermoGlossario]
    pendentes: list[motor.TextoParaTraduzir]
    total_textos: int
    paginas_lidas: int


def _carregar(capitulo_id: int, refazer: bool) -> _Capitulo:
    with SessionLocal() as db:
        capitulo = db.scalar(
            select(Capitulo)
            .where(Capitulo.id == capitulo_id)
            .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        )
        if capitulo is None:
            raise ErroImportacao("O capítulo não existe mais.")
        obra = capitulo.obra
        todos = [
            (pagina.ordem, bloco)
            for pagina in capitulo.paginas
            for bloco in pagina.blocos
            if bloco.texto_original.strip()
        ]
        return _Capitulo(
            obra_id=obra.id,
            titulo=obra.titulo,
            idioma=obra.idioma_original or "",
            glossario=[motor.TermoGlossario(t.original, t.traducao, t.observacao) for t in obra.termos],
            pendentes=[
                motor.TextoParaTraduzir(id=bloco.id, pagina=ordem, texto=bloco.texto_original.strip())
                for ordem, bloco in todos
                if not bloco.traducao_editada and (refazer or not bloco.traducao)
            ],
            total_textos=len(todos),
            paginas_lidas=sum(1 for p in capitulo.paginas if p.ocr_feito_em is not None),
        )


def _salvar_traducoes(capitulo_id: int, traducoes: dict[int, str]) -> int:
    """Grava as traduções (pulando as corrigidas à mão no meio do caminho). Devolve quantas gravou."""
    gravadas = 0
    with SessionLocal() as db:
        if db.get(Capitulo, capitulo_id) is None:
            raise ErroImportacao("O capítulo foi apagado durante a tradução.")
        for bloco in db.scalars(select(Bloco).where(Bloco.id.in_(traducoes))).all():
            if bloco.traducao_editada:
                continue
            if bloco.traducao != traducoes[bloco.id]:
                marcar_insercao_desatualizada(bloco.pagina)
            bloco.traducao = traducoes[bloco.id]
            gravadas += 1
        db.commit()
    return gravadas


def traduzir_capitulo(tarefa_id: str, capitulo_id: int, refazer: bool, qual_motor: str = "claude") -> None:
    dados = _carregar(capitulo_id, refazer)

    if dados.total_textos == 0:
        if dados.paginas_lidas == 0:
            raise ErroImportacao("Leia o texto do capítulo antes de traduzir.")
        tarefas.atualizar(
            tarefa_id, estado="concluida", etapa="Não encontrei textos para traduzir.", capitulo_id=capitulo_id
        )
        return
    if not dados.pendentes:
        tarefas.atualizar(
            tarefa_id,
            estado="concluida",
            etapa="Todos os textos deste capítulo já estão traduzidos.",
            capitulo_id=capitulo_id,
        )
        return

    if qual_motor == "local":
        etapa, traduzidos = _traduzir_local(tarefa_id, capitulo_id, dados)
    else:
        etapa, traduzidos = _traduzir_com_claude(tarefa_id, capitulo_id, dados)

    faltaram = len(dados.pendentes) - traduzidos
    aviso = None
    if faltaram:
        aviso = (
            f"{plural(faltaram, 'texto ficou', 'textos ficaram')} sem tradução. "
            "Clique em Traduzir de novo para completar."
        )
    tarefas.atualizar(
        tarefa_id,
        estado="concluida",
        etapa=etapa,
        feito=len(dados.pendentes),
        total=len(dados.pendentes),
        capitulo_id=capitulo_id,
        aviso=aviso,
    )


# ---------- Claude ----------

def _traduzir_com_claude(tarefa_id: str, capitulo_id: int, dados: _Capitulo) -> tuple[str, int]:
    glossario = list(dados.glossario)
    pendentes = dados.pendentes
    partes = motor.dividir_em_partes(pendentes, motor.TAMANHO_PARTE)
    uso_total = motor.Uso()
    traduzidos = 0
    termos_novos = 0
    contexto_anterior: list[tuple[str, str]] = []

    for numero, parte in enumerate(partes, start=1):
        tarefas.atualizar(
            tarefa_id,
            etapa=(
                f"Traduzindo com o Claude… (parte {numero} de {len(partes)})"
                if len(partes) > 1
                else "Traduzindo com o Claude…"
            ),
            feito=traduzidos,
            total=len(pendentes),
        )
        # O glossário é montado de novo a cada parte, já com os termos sugeridos nas anteriores.
        contexto_da_obra = motor.montar_contexto_da_obra(dados.titulo, dados.idioma, glossario)
        resposta, uso = motor.chamar_modelo(contexto_da_obra, motor.montar_pedido(parte, contexto_anterior))
        uso_total.somar(uso)
        resultado = motor.interpretar_resposta(resposta, {t.id for t in parte}, glossario)

        traduzidos += _salvar_traducoes(capitulo_id, resultado.traducoes)
        termos_novos += _salvar_termos(dados.obra_id, resultado.novos_termos)

        glossario.extend(resultado.novos_termos)
        contexto_anterior = [
            (t.texto, resultado.traducoes[t.id]) for t in parte if t.id in resultado.traducoes
        ][-motor.CONTEXTO_ANTERIOR :]

    etapa = f"Pronto! Traduzi {plural(traduzidos, 'texto', 'textos')}"
    if termos_novos:
        etapa += f" e adicionei {plural(termos_novos, 'termo', 'termos')} ao glossário"
    etapa += f". Custo estimado: US$ {uso_total.custo_dolares:.2f}."
    return etapa, traduzidos


def _salvar_termos(obra_id: int, novos: list[motor.TermoGlossario]) -> int:
    if not novos:
        return 0
    salvos = 0
    with SessionLocal() as db:
        existentes = {t.lower() for t in db.scalars(select(Termo.original).where(Termo.obra_id == obra_id)).all()}
        for termo in novos:
            if termo.original.lower() in existentes:
                continue
            db.add(
                Termo(
                    obra_id=obra_id,
                    original=termo.original,
                    traducao=termo.traducao,
                    observacao=termo.observacao,
                    origem="ia",
                )
            )
            existentes.add(termo.original.lower())
            salvos += 1
        db.commit()
    return salvos


# ---------- Tradutor gratuito do computador ----------

def _traduzir_local(tarefa_id: str, capitulo_id: int, dados: _Capitulo) -> tuple[str, int]:
    if dados.idioma not in local.CODIGOS:
        raise ErroImportacao("Escolha o idioma original da obra antes de traduzir.")
    trocas = [local.TermoTroca(t.original, t.traducao) for t in dados.glossario]
    tradutor = local.tradutor_local
    pendentes = dados.pendentes

    if not tradutor.trava.acquire(blocking=False):
        tarefas.atualizar(tarefa_id, etapa="Esperando outra tradução terminar…")
        tradutor.trava.acquire()
    try:
        tradutor.baixar(lambda mensagem: tarefas.atualizar(tarefa_id, etapa=mensagem))
        tarefas.atualizar(tarefa_id, etapa="Preparando o tradutor gratuito…")
        tradutor.carregar()

        traduzidos = 0
        for inicio in range(0, len(pendentes), local.LOTE):
            lote = pendentes[inicio : inicio + local.LOTE]
            tarefas.atualizar(
                tarefa_id,
                etapa=f"Traduzindo no computador… (texto {inicio + 1} de {len(pendentes)})",
                feito=inicio,
                total=len(pendentes),
            )
            traducoes = {t.id: t.texto for t in lote if local.deve_manter(t.texto)}
            a_traduzir = [t for t in lote if t.id not in traducoes]
            if a_traduzir:
                preparados = [local.preparar_texto(t.texto, trocas, dados.idioma) for t in a_traduzir]
                saidas = tradutor.traduzir([texto for texto, _ in preparados], dados.idioma)
                for texto, (_, caixa_alta), saida in zip(a_traduzir, preparados, saidas, strict=True):
                    if saida:
                        traducoes[texto.id] = saida.upper() if caixa_alta else saida
            traduzidos += _salvar_traducoes(capitulo_id, traducoes)
    finally:
        tradutor.descarregar()
        tradutor.trava.release()

    etapa = (
        f"Pronto! Traduzi {plural(traduzidos, 'texto', 'textos')} com o tradutor gratuito do "
        "computador. Custo: grátis. Revise com carinho: ele traduz cada balão sozinho."
    )
    return etapa, traduzidos

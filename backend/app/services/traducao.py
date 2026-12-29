"""Tradução de capítulos inteiros, como tarefa em segundo plano.

Dois tradutores:
- "claude": Claude pela internet (melhor qualidade, pago, sugere termos para o glossário);
- "local": gratuito, no computador: a I.A. de tradução (pipeline/ia_local.py), que lê as falas
  anteriores; se ela não puder rodar, o tradutor antigo (pipeline/traducao_local.py) faz o trabalho.

Toda tradução passa pela conferência (pipeline/conferencia.py), que guarda em cada texto os sinais
de que vale conferir ("ficou em inglês", "o sentido pode ter mudado"…), mostrados na revisão.
"""

import json
import logging
import re

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.db import SessionLocal
from app.core.texto import plural
from app.models.tabelas import Bloco, Capitulo, Pagina, Termo
from app.pipeline import conferencia, falas_curtas, glossario_auto, ia_local
from app.pipeline import traducao as motor
from app.pipeline import traducao_local as local
from app.pipeline.correcao_ocr import corrigir_texto_lido
from app.pipeline.dicionario import palavras, sem_acentos
from app.pipeline.importacao import ErroImportacao
from app.pipeline.limpeza import sera_apagado
from app.services import tarefas
from app.services.capitulos import precisa_traduzir, sites_do_capitulo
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
    # Todos os textos que a tradução automática pode mexer (para traduzir de novo com termos novos).
    revisaveis: list[motor.TextoParaTraduzir]
    # Textos lidos com segurança, que vão para a página (base para achar nomes e termos da obra).
    textos_confiaveis: list[str]
    # O capítulo inteiro em ordem de leitura: (id, texto lido, tradução que já existe), para o contexto.
    falas: list[tuple[int, str, str | None]]
    # Termos (em minúsculas) que o tradutor antigo traduziu sozinho: só ele os usa.
    termos_do_antigo: set[str]


def _carregar(capitulo_id: int, refazer: bool, so_blocos: list[int] | None = None) -> _Capitulo:
    with SessionLocal() as db:
        capitulo = db.scalar(
            select(Capitulo)
            .where(Capitulo.id == capitulo_id)
            .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        )
        if capitulo is None:
            raise ErroImportacao("O capítulo não existe mais.")
        obra = capitulo.obra
        escolhidos = set(so_blocos or [])
        sites = sites_do_capitulo(capitulo)
        dela = {t.traducao.lower() for t in obra.termos if t.origem != "auto"}
        # Marcas d'água, endereços de site e créditos não são traduzidos: são apagados da imagem.
        todos = [
            (pagina.ordem, bloco)
            for pagina in capitulo.paginas
            for bloco in pagina.blocos
            if precisa_traduzir(bloco.texto_original, sites)
        ]
        return _Capitulo(
            obra_id=obra.id,
            titulo=obra.titulo,
            idioma=obra.idioma_original or "",
            glossario=[motor.TermoGlossario(t.original, t.traducao, t.observacao) for t in obra.termos],
            pendentes=[
                motor.TextoParaTraduzir(id=bloco.id, pagina=ordem, texto=bloco.texto_original.strip())
                for ordem, bloco in todos
                if not bloco.traducao_editada
                and (bloco.id in escolhidos if so_blocos is not None else (refazer or not bloco.traducao))
            ],
            total_textos=len(todos),
            paginas_lidas=sum(1 for p in capitulo.paginas if p.ocr_feito_em is not None),
            revisaveis=[
                motor.TextoParaTraduzir(id=bloco.id, pagina=ordem, texto=bloco.texto_original.strip())
                for ordem, bloco in todos
                if not bloco.traducao_editada
            ],
            textos_confiaveis=[
                bloco.texto_original
                for _, bloco in todos
                if sera_apagado(bloco.apagar, bloco.texto_original, bloco.confianca, bloco.editado, sites)
                and not local.deve_manter(bloco.texto_original)
            ],
            falas=[(bloco.id, bloco.texto_original.strip(), bloco.traducao) for _, bloco in todos],
            termos_do_antigo={
                t.original.lower()
                for t in obra.termos
                if t.origem == "auto"
                and t.original.lower() != t.traducao.lower()
                and t.traducao.lower() not in dela  # "Grim Reaper" → "Ceifador", como o "Reaper" dela
            },
        )


def _corrigir(texto: str, idioma: str, trocas: list[local.TermoTroca]) -> str:
    """Conserta os erros de leitura e tira a gagueira, sem quebrar os nomes do glossário ("HAEWON")."""
    manter = {p.lower() for t in trocas for p in palavras(t.original)}
    return corrigir_texto_lido(falas_curtas.tirar_gagueira(texto), idioma, manter)


def _palavras_do_glossario(glossario: list[motor.TermoGlossario]) -> set[str]:
    """Palavras que a usuária escolheu para a tradução (não contam como "ficou em inglês")."""
    return {sem_acentos(p).lower() for termo in glossario for p in palavras(termo.traducao)}


def _salvar_traducoes(
    capitulo_id: int, traducoes: dict[int, str], alertas: dict[int, list[dict]] | None = None,
    motor: str = "local",
) -> int:
    """Grava as traduções e os alertas (pulando as corrigidas à mão no meio do caminho).

    Tradução que mudou volta a precisar de conferência. Devolve quantas gravou.
    """
    alertas = alertas or {}
    gravadas = 0
    with SessionLocal() as db:
        if db.get(Capitulo, capitulo_id) is None:
            raise ErroImportacao("O capítulo foi apagado durante a tradução.")
        for bloco in db.scalars(select(Bloco).where(Bloco.id.in_(traducoes))).all():
            if bloco.traducao_editada:
                continue
            if bloco.traducao != traducoes[bloco.id]:
                marcar_insercao_desatualizada(bloco.pagina)
                bloco.conferido = False
            bloco.traducao = traducoes[bloco.id]
            bloco.motor_traducao = motor
            bloco.alertas_json = json.dumps(alertas.get(bloco.id, []), ensure_ascii=False)
            gravadas += 1
        db.commit()
    return gravadas


def traduzir_capitulo(
    tarefa_id: str,
    capitulo_id: int,
    refazer: bool,
    qual_motor: str = "claude",
    so_blocos: list[int] | None = None,
) -> None:
    """Traduz o capítulo; com `so_blocos`, só esses textos (mesmo os já traduzidos)."""
    dados = _carregar(capitulo_id, refazer, so_blocos)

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

        glossario.extend(resultado.novos_termos)
        resultado.traducoes = _no_portugues_do_brasil(
            tarefa_id, parte, resultado.traducoes, contexto_da_obra, glossario, uso_total
        )
        do_glossario = _palavras_do_glossario(glossario)
        originais = {t.id: t.texto for t in parte}
        # Para o Claude, só os sinais simples (sem a tradução de volta, que custaria outra chamada).
        alertas = {
            i: conferencia.alertas_para_json(
                conferencia.alertas(originais[i], traducao, dados.idioma, glossario=do_glossario)
            )
            for i, traducao in resultado.traducoes.items()
            if i in originais
        }
        traduzidos += _salvar_traducoes(capitulo_id, resultado.traducoes, alertas, motor="claude")
        termos_novos += len(_salvar_termos(dados.obra_id, resultado.novos_termos))

        contexto_anterior = [
            (t.texto, resultado.traducoes[t.id]) for t in parte if t.id in resultado.traducoes
        ][-motor.CONTEXTO_ANTERIOR :]

    etapa = f"Pronto! Traduzi {plural(traduzidos, 'texto', 'textos')}"
    if termos_novos:
        etapa += f" e adicionei {plural(termos_novos, 'termo', 'termos')} ao glossário"
    etapa += f". Custo estimado: US$ {uso_total.custo_dolares:.2f}."
    return etapa, traduzidos


def _abrasileirar_do_claude(traducao: str, termos: list[str]) -> str:
    """Regras do Brasil no texto do Claude (só as que não estragam um sentido do Brasil). Se uma troca
    mexer num termo do glossário, fica o texto do Claude."""
    nova = local.abrasileirar(traducao, do_claude=True)
    if any(termo in traducao and termo not in nova for termo in termos):
        return traducao
    return nova


def _no_portugues_do_brasil(
    tarefa_id: str,
    parte: list[motor.TextoParaTraduzir],
    traducoes: dict[int, str],
    contexto_da_obra: str,
    glossario: list[motor.TermoGlossario],
    uso_total: motor.Uso,
) -> dict[int, str]:
    """Rede de segurança para o português do Brasil nas traduções do Claude:

    1. cada tradução passa pelas regras do Brasil (as mesmas do tradutor gratuito);
    2. o que o detector ainda marcar volta uma vez ao Claude, num pedido curto que diz o que soou de
       Portugal; a resposta fica se o detector não a marcar (senão fica a versão do passo 1).

    Marcas d'água e textos sem letras ficam como vieram. Se o pedido extra falhar, ficam as versões
    do passo 1 (a tradução já está feita; não vale perder a parte por isso). O custo do pedido extra
    entra em `uso_total`.
    """
    originais = {t.id: t.texto for t in parte}
    termos = [t.traducao for t in glossario if t.traducao.strip()]
    novas = dict(traducoes)
    marcadas: list[motor.TextoParaRevisar] = []
    for i, traducao in traducoes.items():
        if i not in originais or local.deve_manter(originais[i]):
            continue
        novas[i] = _abrasileirar_do_claude(traducao, termos)
        sinais = local.restos_de_portugal(novas[i])
        if sinais:
            marcadas.append(motor.TextoParaRevisar(i, originais[i], novas[i], sinais))
    if not marcadas:
        return novas

    tarefas.atualizar(tarefa_id, etapa="Conferindo o português do Brasil…")
    try:
        resposta, uso = motor.chamar_modelo(contexto_da_obra, motor.montar_pedido_de_revisao(marcadas))
    except ErroImportacao:
        return novas
    uso_total.somar(uso)
    revisadas = motor.interpretar_resposta(resposta, {t.id for t in marcadas}, glossario).traducoes
    for i, traducao in revisadas.items():
        revisada = _abrasileirar_do_claude(traducao, termos)
        if not local.restos_de_portugal(revisada):
            novas[i] = revisada
    return novas


def _salvar_termos(
    obra_id: int, novos: list[motor.TermoGlossario], origem: str = "ia"
) -> list[motor.TermoGlossario]:
    """Guarda os termos que ainda não estão no glossário da obra. Devolve os que entraram."""
    if not novos:
        return []
    salvos = []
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
                    origem=origem,
                )
            )
            existentes.add(termo.original.lower())
            salvos.append(termo)
        db.commit()
    return salvos


# ---------- Tradutor gratuito do computador ----------

MAXIMO_DE_TERMOS_TENTADOS = 15  # cada termo leva uns 2 s para traduzir e conferir


def _traduzir_local(tarefa_id: str, capitulo_id: int, dados: _Capitulo) -> tuple[str, int]:
    """Traduz com o tradutor gratuito. Nas obras em inglês, o glossário aprende sozinho:

    1. antes: nomes que se repetem no capítulo entram no glossário ("Carlo", "Luce");
    2. traduz todos os textos;
    3. depois: palavras que ficaram em inglês viram termos traduzidos e conferidos ("Grim Reaper"
       → "Ceifador"), e os textos com esses termos são traduzidos de novo.
    """
    if dados.idioma not in local.CODIGOS:
        raise ErroImportacao("Escolha o idioma original da obra antes de traduzir.")
    tradutor = local.tradutor_local
    pendentes = dados.pendentes
    aprendidos: list[motor.TermoGlossario] = []

    if dados.idioma == "en":
        ja_tem = {t.original.lower() for t in dados.glossario}
        nomes = glossario_auto.nomes_provaveis(dados.textos_confiaveis, ja_tem)
        novos = [
            motor.TermoGlossario(
                glossario_auto.forma_de_exibir(n), glossario_auto.forma_de_exibir(n), "Nome: fica igual."
            )
            for n in nomes
        ]
        aprendidos += _salvar_termos(dados.obra_id, novos, origem="auto")
        dados.glossario = dados.glossario + aprendidos

    if not tradutor.trava.acquire(blocking=False):
        tarefas.atualizar(tarefa_id, etapa="Esperando outra tradução terminar…")
        tradutor.trava.acquire()
    try:
        feitos = _traduzir_com_ia(tarefa_id, capitulo_id, dados)
        if len(feitos) == len(pendentes):
            return _etapa_local(len(feitos), aprendidos), len(feitos)
        # A I.A. não rodou, parou no meio ou não conseguiu com uma fala: o tradutor antigo faz o que falta.
        pendentes = [t for t in pendentes if t.id not in feitos]

        tradutor.baixar(lambda mensagem: tarefas.atualizar(tarefa_id, etapa=mensagem))
        tarefas.atualizar(tarefa_id, etapa="Preparando o tradutor gratuito…")
        tradutor.carregar()

        trocas = [local.TermoTroca(t.original, t.traducao) for t in dados.glossario]
        traduzidos = len(feitos)
        em_ingles: dict[str, int] = {}  # palavra que ficou em inglês → em quantos textos
        for inicio in range(0, len(pendentes), local.LOTE):
            lote = pendentes[inicio : inicio + local.LOTE]
            tarefas.atualizar(
                tarefa_id,
                etapa=f"Traduzindo no computador… (texto {inicio + 1} de {len(pendentes)})",
                feito=inicio,
                total=len(pendentes),
            )
            traducoes, alertas = _traduzir_lote_local(tradutor, lote, trocas, dados)
            traduzidos += _salvar_traducoes(capitulo_id, traducoes, alertas)
            for lista in alertas.values():
                for alerta in lista:
                    for palavra in alerta.get("palavras", []):
                        em_ingles[palavra.lower()] = em_ingles.get(palavra.lower(), 0) + 1

        if dados.idioma == "en" and em_ingles:
            tarefas.atualizar(tarefa_id, etapa="Aprendendo termos novos para o glossário da obra…")
            termos = _aprender_termos(tradutor, dados, em_ingles)
            aprendidos += termos
            if termos:
                dados.glossario = dados.glossario + termos
                trocas = [local.TermoTroca(t.original, t.traducao) for t in dados.glossario]
                com_termo = [
                    t
                    for t in dados.revisaveis
                    if any(glossario_auto.contem_termo(corrigir_texto_lido(t.texto, "en"), n.original) for n in termos)
                ]
                for inicio in range(0, len(com_termo), local.LOTE):
                    tarefas.atualizar(
                        tarefa_id,
                        etapa=(
                            "Traduzindo de novo com os termos aprendidos… "
                            f"(texto {inicio + 1} de {len(com_termo)})"
                        ),
                    )
                    traducoes, alertas = _traduzir_lote_local(
                        tradutor, com_termo[inicio : inicio + local.LOTE], trocas, dados
                    )
                    _salvar_traducoes(capitulo_id, traducoes, alertas)
    finally:
        tradutor.descarregar()
        tradutor.trava.release()
    return _etapa_local(traduzidos, aprendidos, len(pendentes) if ia_local.ligada() else 0), traduzidos


def _etapa_local(traduzidos: int, aprendidos: list[motor.TermoGlossario], pelo_reserva: int = 0) -> str:
    etapa = (
        f"Pronto! Traduzi {plural(traduzidos, 'texto', 'textos')} com o tradutor gratuito do "
        "computador. Custo: grátis."
    )
    if pelo_reserva:
        etapa += (
            f" O tradutor principal não conseguiu fazer {plural(pelo_reserva, 'texto', 'textos')}, "
            "então usei o de reserva."
        )
    if aprendidos:
        exemplos = ", ".join(
            f"{t.original} → {t.traducao}" if t.original != t.traducao else t.original for t in aprendidos[:4]
        )
        etapa += (
            f" Aprendi {plural(len(aprendidos), 'termo novo', 'termos novos')} para o glossário da obra "
            f"({exemplos}{'…' if len(aprendidos) > 4 else ''})."
        )
    return etapa


# ---- I.A. de tradução (ia_local) ----

OUTRAS_TENTATIVAS = 2  # quando a tradução sai com problema
# Palavras do inglês que o Brasil usa como estão. Traduzida, "stalker" ganhava gênero e mudava de uma
# fala para outra ("perseguidor", "senhorita espiã").
_FICAM_EM_INGLES = ("stalker", "stalkers")


class _GlossarioDaIA:
    """O glossário da obra do jeito que a I.A. obedece melhor (medido em falas reais):

    - o que fica igual (nomes, "stalker") vai com maiúscula, e ela o trata como nome em vez de traduzir
      (9 de 9 falas; com minúscula, 1 de 9);
    - os termos que o tradutor antigo traduziu sozinho ficam de fora: sem eles, ela acerta mais
      ("Inhale" tinha virado "inalador").
    """

    def __init__(self, termos: list[motor.TermoGlossario], do_antigo: set[str]) -> None:
        pares = [(t.original, t.traducao) for t in termos if t.original.lower() not in do_antigo]
        ja_tem = {original.lower() for original, _ in pares}
        pares += [(p, p) for p in _FICAM_EM_INGLES if p not in ja_tem]
        iguais = [t for o, t in pares if o.lower() == t.lower()]
        self.trocas = [local.TermoTroca(o, t[:1].upper() + t[1:] if t in iguais else t) for o, t in pares]
        # Numa tradução que já existe: devolve a maiúscula dos nomes ("olá, mina" → "olá, Mina").
        self.na_traducao = [local.TermoTroca(t.traducao, t.traducao) for t in self.trocas]
        self.palavras = {sem_acentos(p).lower() for _, t in pares for p in palavras(t)}
        minusculas = "|".join(re.escape(t[:1].upper() + t[1:]) for t in iguais if t.islower())
        self._minusculas = re.compile(rf"([^\W\d_]+,? )({minusculas})\b") if minusculas else None

    def arrumar(self, traducao: str) -> str:
        """Tira a maiúscula que só servia para a I.A. ("um Stalker" → "um stalker"; "Srta. Stalker" fica)."""
        if self._minusculas is None:
            return traducao
        return self._minusculas.sub(lambda m: m[1] + (m[2].lower() if m[1][0].islower() else m[2]), traducao)


def _traduzir_com_ia(tarefa_id: str, capitulo_id: int, dados: _Capitulo) -> set[int]:
    """Traduz os textos pendentes com a I.A. do computador, na ordem de leitura, cada fala com as
    anteriores como contexto. Devolve os ids que ela terminou: todos, ou menos se ela não pôde rodar
    (quem chama faz o resto com o tradutor antigo)."""
    if not ia_local.ligada():
        return set()
    ia = ia_local.tradutor_ia
    pendentes = {t.id for t in dados.pendentes}
    glossario = _GlossarioDaIA(dados.glossario, dados.termos_do_antigo)
    feitos: set[int] = set()
    traducoes: dict[int, str] = {}
    alertas: dict[int, list[dict]] = {}
    # Falas anteriores, sem CAIXA ALTA. Só frases: som desenhado não ajuda a entender a história.
    contexto: list[tuple[str, str]] = []

    def salvar() -> None:
        _salvar_traducoes(capitulo_id, traducoes, alertas, motor="ia")
        feitos.update(traducoes)
        traducoes.clear()
        alertas.clear()

    try:
        ia.baixar(lambda mensagem: tarefas.atualizar(tarefa_id, etapa=mensagem))
        tarefas.atualizar(tarefa_id, etapa="Preparando o tradutor gratuito…")
        ia.carregar()
        for i, texto, traducao in dados.falas:
            if i in pendentes:
                numero = len(feitos) + len(traducoes)
                if numero % local.LOTE == 0:
                    tarefas.atualizar(
                        tarefa_id,
                        etapa=f"Traduzindo no computador… (texto {numero + 1} de {len(pendentes)})",
                        feito=numero,
                        total=len(pendentes),
                    )
                antes = contexto[ia_local.janela(len(contexto)) :]
                traducao, achados = _traduzir_fala_com_ia(ia, texto, antes, glossario, dados.idioma)
                if traducao:
                    traducoes[i] = traducao
                    alertas[i] = conferencia.alertas_para_json(achados)
                if len(traducoes) >= local.LOTE:
                    salvar()
            if traducao and len(palavras(texto)) >= 2:
                corrigido = _corrigir(texto, dados.idioma, glossario.trocas)
                original, _ = local.preparar_texto(corrigido, glossario.trocas, dados.idioma)
                contexto.append((original, local.preparar_texto(traducao, glossario.na_traducao)[0]))
        salvar()
    except ErroImportacao:
        logging.getLogger(__name__).exception("A I.A. de tradução parou; o tradutor antigo continua")
        if traducoes:
            salvar()
    finally:
        ia.descarregar()
    return feitos


def _traduzir_fala_com_ia(
    ia: ia_local.TradutorIA,
    texto: str,
    antes: list[tuple[str, str]],
    glossario: _GlossarioDaIA,
    idioma: str,
) -> tuple[str | None, list[conferencia.Alerta]]:
    """Os mesmos cuidados do tradutor antigo (falas curtas prontas, erros de leitura, gagueira,
    glossário, CAIXA ALTA) e uma conferência: se a tradução sai com problema (pulou ou inventou um
    pedaço, ficou em outra língua, soa de Portugal, tem palavra que não existe), tenta de outros
    jeitos e fica com a melhor. None = ela não conseguiu com esta fala."""
    pronta = _sem_traduzir(texto, glossario.trocas, idioma)
    if pronta is not None:
        return pronta, []
    corrigido = _corrigir(texto, idioma, glossario.trocas)
    preparado, caixa_alta = local.preparar_texto(corrigido, glossario.trocas, idioma)

    melhor: tuple[float, str, list[conferencia.Alerta]] | None = None
    for tentativa in range(1 + OUTRAS_TENTATIVAS):
        # A última tentativa vai sem contexto: às vezes é ele que confunde.
        saida = ia.traduzir(preparado, antes if tentativa < OUTRAS_TENTATIVAS else [], tentativa)
        saida = local.abrasileirar(conferencia.devolver_nomes(preparado, saida, idioma), do_claude=True)
        saida = conferencia.sem_o_inventado(preparado, saida, idioma) or saida
        saida = conferencia.sem_ponto_inventado(preparado, conferencia.sem_parenteses_inventados(preparado, saida))
        achados = conferencia.alertas(preparado, saida, idioma, None, glossario.palavras)
        de_portugal = local.restos_de_portugal(saida)
        inventadas = conferencia.palavras_inventadas(preparado, saida)
        nota = conferencia.nota_da_opcao(preparado, saida, 0.0, idioma) - local.PESO_PORTUGAL * len(de_portugal)
        nota -= 0.3 * (len(achados) + len(inventadas)) + (5.0 if not saida else 0.0)
        if melhor is None or nota > melhor[0]:
            melhor = (nota, saida, achados)
        if saida and not achados and not de_portugal and not inventadas:
            break
    _nota, saida, achados = melhor
    if not saida:
        return None, []
    saida = falas_curtas.gaguejar(glossario.arrumar(saida), texto)
    return (saida.upper() if caixa_alta else saida), achados


def _aprender_termos(
    tradutor: local.TradutorLocal, dados: _Capitulo, em_ingles: dict[str, int]
) -> list[motor.TermoGlossario]:
    """Transforma as palavras que ficaram em inglês em termos do glossário (só os que passam na
    prova da tradução de volta). Devolve os que entraram no glossário."""
    ja_tem = {t.original.lower() for t in dados.glossario}
    textos = [corrigir_texto_lido(t, "en") for t in dados.textos_confiaveis]
    candidatas: dict[str, list[str]] = {}
    tentativas: list[str] = []
    # As palavras que mais aparecem primeiro.
    for palavra in sorted(em_ingles, key=lambda p: -em_ingles[p]):
        frases = [
            f
            for f in glossario_auto.frases_candidatas(palavra, textos)
            if f not in ja_tem and glossario_auto.termo_aceitavel(f, textos)
        ]
        candidatas[palavra] = frases
        for frase in frases:
            if frase not in tentativas and len(tentativas) < MAXIMO_DE_TERMOS_TENTADOS:
                tentativas.append(frase)
    traduzidas = tradutor.traduzir_termos([glossario_auto.forma_de_exibir(f) for f in tentativas], "en")

    novos: list[motor.TermoGlossario] = []
    cobertas: set[str] = set()
    for palavra, frases in candidatas.items():
        if palavra in cobertas:
            continue
        for frase in frases:
            traducao = traduzidas.get(glossario_auto.forma_de_exibir(frase))
            if traducao and glossario_auto.traducao_aceitavel(frase, traducao):
                novos.append(
                    motor.TermoGlossario(glossario_auto.forma_de_exibir(frase), traducao, "Aprendido sozinho.")
                )
                cobertas.update(frase.split())
                break
    return _salvar_termos(dados.obra_id, novos, origem="auto")


def _partes_da_fala(texto: str) -> list[str]:
    """Divide uma fala em frases ("HEY, DID YOU HEAR?!" → "HEY," + "DID YOU HEAR?!").

    Usado quando o tradutor pula um pedaço: traduzindo por partes, ele não pula.
    """
    frases = [f.strip() for f in re.findall(r"[^.!?…]+[.!?…]*", texto) if f.strip()]
    if len(frases) >= 2:
        return frases
    chamada = re.match(r"^(\W*[^\W\d_]+(?:[\s-]+[^\W\d_]+)?,)\s+(\S.*)$", texto.strip())
    if chamada:
        return [chamada.group(1), chamada.group(2)]
    return [texto]


def _sem_traduzir(texto: str, trocas: list[local.TermoTroca], idioma: str) -> str | None:
    """A resposta dos textos que não precisam do tradutor: marcas e textos sem letras ficam iguais;
    falas curtas e sons usam a lista pronta. None = vai para o tradutor."""
    if local.deve_manter(texto):
        return texto
    # A lista pronta só vale se o glossário não tiver nada a dizer sobre o texto.
    if local.aplicar_glossario(texto, trocas).lower() != texto.lower():
        return None
    pronta = falas_curtas.traducao_pronta(texto, idioma)
    if not pronta:
        return None
    return pronta.upper() if local.esta_em_caixa_alta(texto) else pronta


def _traduzir_textos(
    tradutor: local.TradutorLocal,
    textos: list[str],
    trocas: list[local.TermoTroca],
    idioma: str,
    do_glossario: set[str],
) -> list[tuple[str | None, list[conferencia.Alerta]]]:
    """(tradução, alertas) de cada texto, com os consertos de antes e depois:

    1. marcas d'água e textos sem letras ficam iguais;
    2. falas curtas conhecidas ("Hey.", "B-but...") usam a lista pronta (o tradutor inventa nelas);
    3. o resto: conserta erros de leitura ("ANDI" → "AND I"), tira a gagueira, aplica o glossário,
       traduz (escolhendo entre opções e conferindo pela tradução de volta) e devolve a gagueira e
       a caixa alta.
    """
    resultado: list[tuple[str | None, list[conferencia.Alerta]]] = [(None, [])] * len(textos)
    a_traduzir: list[tuple[int, str, bool]] = []
    for i, texto in enumerate(textos):
        pronta = _sem_traduzir(texto, trocas, idioma)
        if pronta is not None:
            resultado[i] = (pronta, [])
            continue
        preparado, caixa_alta = local.preparar_texto(_corrigir(texto, idioma, trocas), trocas, idioma)
        a_traduzir.append((i, preparado, caixa_alta))

    if a_traduzir:
        pares = tradutor.traduzir_e_conferir([preparado for _, preparado, _ in a_traduzir], idioma)
        for (i, preparado, caixa_alta), (saida, volta) in zip(a_traduzir, pares, strict=True):
            if not saida:
                continue
            saida = falas_curtas.gaguejar(saida, textos[i])
            saida = conferencia.sem_o_inventado(preparado, saida, idioma) or saida
            saida = conferencia.sem_ponto_inventado(preparado, conferencia.sem_parenteses_inventados(preparado, saida))
            final = saida.upper() if caixa_alta else saida
            resultado[i] = (final, conferencia.alertas(preparado, final, idioma, volta, do_glossario))
    return resultado


def _traduzir_lote_local(
    tradutor: local.TradutorLocal,
    lote: list[motor.TextoParaTraduzir],
    trocas: list[local.TermoTroca],
    dados: _Capitulo,
) -> tuple[dict[int, str], dict[int, list[dict]]]:
    """Traduz um lote. Se o tradutor pulou um pedaço de uma fala, traduz a fala por partes."""
    idioma = dados.idioma
    do_glossario = _palavras_do_glossario(dados.glossario)
    resultado = _traduzir_textos(tradutor, [t.texto for t in lote], trocas, idioma, do_glossario)

    pulados = []
    for k, (texto, (saida, achados)) in enumerate(zip(lote, resultado, strict=True)):
        partes = _partes_da_fala(texto.texto)
        if saida and len(partes) > 1 and any(a.tipo == "a_menos" for a in achados):
            pulados.append((k, partes))
    if pulados:
        todas = [p for _, partes in pulados for p in partes]
        traduzidas = iter(_traduzir_textos(tradutor, todas, trocas, idioma, do_glossario))
        for k, partes in pulados:
            pedacos = [next(traduzidas) for _ in partes]
            if any(saida is None for saida, _ in pedacos):
                continue
            junto = " ".join(saida for saida, _ in pedacos)
            original = corrigir_texto_lido(lote[k].texto, idioma)
            achados = conferencia.alertas(original, junto, idioma, None, do_glossario)
            achados += [a for _, lista in pedacos for a in lista if a.tipo == "sentido"]
            if not any(a.tipo == "a_menos" for a in achados):
                resultado[k] = (junto, achados)

    traducoes: dict[int, str] = {}
    alertas: dict[int, list[dict]] = {}
    for texto, (saida, achados) in zip(lote, resultado, strict=True):
        if saida:
            traducoes[texto.id] = saida
            alertas[texto.id] = conferencia.alertas_para_json(achados)
    return traducoes, alertas

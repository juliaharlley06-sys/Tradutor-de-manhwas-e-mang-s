"""Tradução de capítulos inteiros, como tarefa em segundo plano.

Dois tradutores:
- "claude": Claude pela internet (pago, sugere termos para o glossário);
- "local": gratuito, no computador (pipeline/ia_local.py). Traduz falas seguidas de uma vez, com as
  anteriores como contexto.

Toda tradução passa pela conferência (pipeline/conferencia.py): a que sai com problema ("ficou em inglês",
"pulou um pedaço") é refeita na hora, e o que sobrar fica anotado no texto.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.db import SessionLocal
from app.core.texto import plural
from app.models.tabelas import Bloco, Capitulo, Pagina, Termo
from app.pipeline import conferencia, falas_curtas, glossario_auto, ia_local, jeitos_prontos, portugues, preparo, quem_fala
from app.pipeline import traducao as motor
from app.pipeline.correcao_ocr import corrigir_texto_lido
from app.pipeline.dicionario import palavras, sem_acentos
from app.pipeline.importacao import ErroImportacao
from app.pipeline.limpeza import sera_apagado
from app.pipeline.marcas import sem_marca
from app.pipeline.personagens import Personagens
from app.services import tarefas
from app.services.capitulos import falta_traduzir, precisa_traduzir, sites_do_capitulo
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
    # Textos lidos com segurança, que vão para a página (base para achar nomes e termos da obra).
    textos_confiaveis: list[str]
    # O capítulo inteiro em ordem de leitura: (id, texto lido, tradução que já existe), para o contexto.
    falas: list[tuple[int, str, str | None]]


def _conhecer_personagens(personagens: Personagens, obra_id: int, capitulo_id: int) -> None:
    """O que se sabe dos personagens antes de traduzir: o original da obra inteira e o que os tradutores de hoje já
    fizeram nos outros capítulos."""
    with SessionLocal() as db:
        da_obra = select(Bloco.texto_original, Bloco.traducao).join(Pagina).join(Capitulo).where(Capitulo.obra_id == obra_id)
        de_hoje = Bloco.motor_traducao.in_(("claude", ia_local.MARCA)) | Bloco.traducao_editada.is_(True)
        personagens.ler(original for original, _ in db.execute(da_obra))
        personagens.anotar(
            (original, traducao)
            for original, traducao in db.execute(da_obra.where(Capitulo.id != capitulo_id, Bloco.traducao.is_not(None), de_hoje))
        )
    personagens.decidir()


def _carregar(capitulo_id: int, refazer: bool, qual_motor: str, so_blocos: list[int] | None = None) -> _Capitulo:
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
                motor.TextoParaTraduzir(id=bloco.id, pagina=ordem, texto=sem_marca(bloco.texto_original, sites).strip())
                for ordem, bloco in todos
                if not bloco.traducao_editada
                and (bloco.id in escolhidos if so_blocos is not None else (refazer or falta_traduzir(bloco, qual_motor)))
            ],
            total_textos=len(todos),
            paginas_lidas=sum(1 for p in capitulo.paginas if p.ocr_feito_em is not None),
            textos_confiaveis=[
                sem_marca(bloco.texto_original, sites)
                for _, bloco in todos
                if sera_apagado(bloco.apagar, bloco.texto_original, bloco.confianca, bloco.editado, sites)
                and not preparo.deve_manter(bloco.texto_original)
            ],
            falas=[(bloco.id, sem_marca(bloco.texto_original, sites).strip(), bloco.traducao) for _, bloco in todos],
        )


def _corrigir(texto: str, idioma: str, trocas: list[preparo.TermoTroca]) -> str:
    """Conserta os erros de leitura e tira a gagueira, sem quebrar os nomes do glossário ("HAEWON")."""
    manter = {p.lower() for t in trocas for p in palavras(t.original)}
    return corrigir_texto_lido(falas_curtas.tirar_gagueira(texto), idioma, manter)


def _palavras_do_glossario(glossario: list[motor.TermoGlossario]) -> set[str]:
    """Palavras que a usuária escolheu para a tradução (não contam como "ficou em inglês")."""
    return {sem_acentos(p).lower() for termo in glossario for p in palavras(termo.traducao)}


def _salvar_traducoes(
    capitulo_id: int, traducoes: dict[int, str], alertas: dict[int, list[dict]] | None = None,
    motor: str = ia_local.MARCA,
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
            traducao = conferencia.reticencias(traducoes[bloco.id])
            if bloco.traducao != traducao:
                marcar_insercao_desatualizada(bloco.pagina)
                bloco.conferido = False
            bloco.traducao = traducao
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
    dados = _carregar(capitulo_id, refazer, qual_motor, so_blocos)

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
    nova = portugues.abrasileirar(traducao)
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
        if i not in originais or preparo.deve_manter(originais[i]):
            continue
        novas[i] = _abrasileirar_do_claude(traducao, termos)
        sinais = portugues.restos_de_portugal(novas[i])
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
        if not portugues.restos_de_portugal(revisada):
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

def _traduzir_local(tarefa_id: str, capitulo_id: int, dados: _Capitulo) -> tuple[str, int]:
    """Traduz com a I.A. do computador. Nas obras em inglês, os nomes que se repetem no capítulo entram
    antes no glossário ("Carlo", "Luce"): assim ficam iguais em todos os capítulos."""
    if dados.idioma not in ia_local.IDIOMAS:
        raise ErroImportacao("Escolha o idioma original da obra antes de traduzir.")
    aprendidos: list[motor.TermoGlossario] = []
    if dados.idioma == "en":
        ja_tem = {t.original.lower() for t in dados.glossario}
        nomes = [glossario_auto.forma_de_exibir(n) for n in glossario_auto.nomes_provaveis(dados.textos_confiaveis, ja_tem)]
        novos = [motor.TermoGlossario(n, n, "Nome: fica igual.") for n in nomes]
        aprendidos = _salvar_termos(dados.obra_id, novos, origem="auto")
        dados.glossario = dados.glossario + aprendidos

    ia = ia_local.tradutor_ia
    if not ia.trava.acquire(blocking=False):
        tarefas.atualizar(tarefa_id, etapa="Esperando outra tradução terminar…")
        ia.trava.acquire()
    try:
        traduzidos = _traduzir_com_ia(tarefa_id, capitulo_id, dados, ia)
    finally:
        ia.descarregar()
        ia.trava.release()

    etapa = f"Pronto! Traduzi {plural(traduzidos, 'texto', 'textos')} com o tradutor gratuito do computador. Custo: grátis."
    if aprendidos:
        exemplos = ", ".join(t.original for t in aprendidos[:4]) + ("…" if len(aprendidos) > 4 else "")
        etapa += f" Aprendi {plural(len(aprendidos), 'nome novo', 'nomes novos')} para o glossário da obra ({exemplos})."
    return etapa, traduzidos


LOTE = 8  # grava a cada tantos textos
OUTRAS_TENTATIVAS = 2  # quando a tradução sai com problema
# Palavras do inglês que o Brasil usa como estão, e o que a I.A. às vezes põe no lugar. Traduzida, "stalker"
# ganhava gênero e mudava de uma fala para outra ("um perseguidor", "a Srta. Perseguidora").
_FICAM_EM_INGLES = {"stalker": re.compile(r"\b(?:perseguidor|assediador)(?:a|es|as)?\b", re.IGNORECASE)}


class _GlossarioDaIA:
    """O glossário da obra do jeito que a I.A. obedece melhor (medido em falas reais): o que fica igual
    (nomes, "stalker") vai com maiúscula, e ela o trata como nome em vez de traduzir (9 de 9 falas; com
    minúscula, 1 de 9)."""

    def __init__(self, termos: list[motor.TermoGlossario]) -> None:
        pares = [(t.original, t.traducao) for t in termos]
        self.personagens = Personagens((t.traducao, t.observacao) for t in termos if t.original.lower() == t.traducao.lower())
        ja_tem = {original.lower() for original, _ in pares}
        self._voltam = {p: r for p, r in _FICAM_EM_INGLES.items() if p not in ja_tem}
        pares += [(p + s, p + s) for p in self._voltam for s in ("", "s")]
        iguais = [t for o, t in pares if o.lower() == t.lower()]
        self.trocas = [preparo.TermoTroca(o, t[:1].upper() + t[1:] if t in iguais else t) for o, t in pares]
        # Numa tradução que já existe: devolve a maiúscula dos nomes ("olá, mina" → "olá, Mina").
        self.na_traducao = [preparo.TermoTroca(t.traducao, t.traducao) for t in self.trocas]
        self.palavras = {sem_acentos(p).lower() for _, t in pares for p in palavras(t)}
        minusculas = "|".join(re.escape(t[:1].upper() + t[1:]) for t in iguais if t.islower())
        self._minusculas = re.compile(rf"([^\W\d_]+,? )({minusculas})\b") if minusculas else None

    def devolver(self, original: str, traducao: str) -> str:
        """Põe de volta o que devia ter ficado em inglês ("um Perseguidor" → "um Stalker")."""
        for palavra, traduzida in self._voltam.items():
            if re.search(rf"\b{palavra}", original, re.IGNORECASE):
                traducao = traduzida.sub(lambda m, p=palavra: p.capitalize() + ("s" if m[0][-1] in "sS" else ""), traducao)
        return traducao

    def arrumar(self, original: str, traducao: str) -> str:
        """Tira a maiúscula que só servia para a I.A. ("um Stalker" → "um stalker"; "Srta. Stalker" fica)."""
        if self._minusculas is None:
            return traducao

        def trocar(m: re.Match) -> str:
            minuscula = m[1][0].islower() or re.search(rf"\b{m[2].lower()}\b", original)  # "This stalker" → "Esse stalker"
            return m[1] + (m[2].lower() if minuscula else m[2])

        return self._minusculas.sub(trocar, traducao)


@dataclass
class _Fala:
    """Uma fala do capítulo pronta para a I.A.: `preparado` já sem erros de leitura, com o glossário e sem
    CAIXA ALTA. `pronta` = resposta que não precisa dela (marcas, sons e falas curtas da lista)."""

    id: int
    texto: str
    preparado: str
    caixa_alta: bool
    pronta: str | None


def _preparar_fala(i: int, texto: str, glossario: _GlossarioDaIA, idioma: str) -> _Fala:
    corrigido = conferencia.reticencias(_corrigir(texto, idioma, glossario.trocas))
    preparado, caixa_alta = preparo.preparar_texto(corrigido, glossario.trocas, idioma)
    return _Fala(i, texto, preparado, caixa_alta, _sem_traduzir(texto, glossario.trocas, idioma))


def _traduzir_com_ia(tarefa_id: str, capitulo_id: int, dados: _Capitulo, ia: ia_local.TradutorIA) -> int:
    """Traduz os textos pendentes na ordem de leitura, em grupos de falas seguidas, com os grupos anteriores
    como contexto. Grava de pouco em pouco: se algo parar no meio, o que já foi feito fica. Devolve quantos
    traduziu."""
    pendentes = {t.id for t in dados.pendentes}
    glossario = _GlossarioDaIA(dados.glossario)
    gravadas: set[int] = set()
    prontas: dict[int, _Resposta] = {}  # traduzidas e ainda não gravadas
    contexto: list[tuple[str, str]] = []  # grupos anteriores: (originais, traduções), sem CAIXA ALTA

    def salvar() -> None:
        alertas = {i: conferencia.alertas_para_json(r.alertas) for i, r in prontas.items()}
        _salvar_traducoes(capitulo_id, {i: r.texto for i, r in prontas.items()}, alertas)
        gravadas.update(prontas)
        prontas.clear()

    ia.baixar(lambda mensagem: tarefas.atualizar(tarefa_id, etapa=mensagem))
    tarefas.atualizar(tarefa_id, etapa="Preparando o tradutor gratuito…")
    ia.carregar()
    falas = [_preparar_fala(i, texto, glossario, dados.idioma) for i, texto, _ in dados.falas]
    _conhecer_personagens(glossario.personagens, dados.obra_id, capitulo_id)
    ia.apresentacao = glossario.personagens.apresentacao(f.texto for f in falas)
    traducoes = {i: traducao for i, _, traducao in dados.falas}
    prontas.update({f.id: _Resposta(f.pronta, []) for f in falas if f.id in pendentes and f.pronta is not None})
    traducoes.update({i: r.texto for i, r in prontas.items()})
    try:
        for grupo in _em_grupos(falas):
            a_fazer = {f.id for f in grupo} & pendentes
            if a_fazer:
                numero = len(gravadas) + len(prontas)
                tarefas.atualizar(
                    tarefa_id,
                    etapa=f"Traduzindo no computador… (texto {numero + 1} de {len(pendentes)})",
                    feito=numero,
                    total=len(pendentes),
                )
                antes = contexto[ia_local.janela(len(contexto)) :]
                respostas = _traduzir_grupo(ia, grupo, a_fazer, antes, glossario, dados.idioma)
                respostas |= _sem_dizer_quem_fala(ia, grupo, respostas, traducoes, antes, glossario, dados.idioma)
                # Nem ela conseguiu: fica a tradução que já existia (senão o app tentaria toda vez que abre).
                respostas = {i: _Resposta(traducoes[i], []) for i in a_fazer if traducoes[i]} | respostas
                prontas.update(respostas)
                traducoes.update({i: r.texto for i, r in respostas.items()})
                if len(prontas) >= LOTE:
                    salvar()
            feitas = [f for f in grupo if traducoes[f.id]]
            if feitas:
                contexto.append(_como_contexto(feitas, [traducoes[f.id] for f in feitas], glossario))
        prontas.update(_terminar_pedacos(falas, pendentes, traducoes))
        prontas.update(_acertar_personagens(ia, falas, pendentes, traducoes, glossario, dados.idioma))
    finally:
        if prontas:
            salvar()
    return len(gravadas)


# Falas seguidas vão juntas num pedido só. Sozinha, a que continua no balão seguinte ("BECAUSE OF THE WAR,"
# + "MY FATHER WAS TROUBLED…") ficava sem sentido.
FALAS_POR_GRUPO = 10
LETRAS_POR_GRUPO = 600
_CONTINUA = re.compile(r"[\w,]$")


def _em_grupos(falas: list[_Fala]) -> list[list[_Fala]]:
    """As falas que vão para a I.A., em grupos na ordem de leitura. O grupo não acaba no meio de uma frase,
    se couber mais um pouco. (As que já têm resposta pronta ficam de fora.)"""
    grupos: list[list[_Fala]] = [[]]
    for fala in falas:
        if fala.pronta is not None:
            continue
        atual = grupos[-1]
        folga = 2 if atual and _CONTINUA.search(atual[-1].preparado) else 0
        letras = sum(len(f.preparado) for f in atual) + len(fala.preparado)
        if atual and (len(atual) >= FALAS_POR_GRUPO + folga or letras > LETRAS_POR_GRUPO):
            grupos.append([])
        grupos[-1].append(fala)
    return [g for g in grupos if g]


def _como_contexto(falas: list[_Fala], traducoes: list[str], glossario: _GlossarioDaIA) -> tuple[str, str]:
    """Falas já traduzidas do jeito que vão no pedido seguinte: uma por linha, sem CAIXA ALTA."""
    return (
        "\n".join(f.preparado for f in falas),
        "\n".join(preparo.preparar_texto(t, glossario.na_traducao)[0] for t in traducoes),
    )


@dataclass
class _Resposta:
    texto: str
    alertas: list[conferencia.Alerta]


def _traduzir_grupo(
    ia: ia_local.TradutorIA, grupo: list[_Fala], a_fazer: set[int], antes: list[tuple[str, str]],
    glossario: _GlossarioDaIA, idioma: str,
) -> dict[int, _Resposta]:
    """A tradução das falas `a_fazer` do grupo (sem as que ela não conseguiu). As que saem com problema são
    feitas de novo sozinhas, com as do grupo que deram certo antes delas como contexto."""
    juntas = ia.traduzir_juntas([f.preparado for f in grupo], antes) if len(grupo) > 1 else []
    primeiras = [_avaliar(f.preparado, saida, glossario, idioma) for f, saida in zip(grupo, juntas)] or [None] * len(grupo)
    respostas: dict[int, _Resposta] = {}
    feitas: list[_Fala] = []
    for fala, primeira in zip(grupo, primeiras):
        if fala.id not in a_fazer and primeira is None:
            continue
        if fala.id not in a_fazer or (primeira is not None and primeira.boa):
            resposta = _terminar(fala, primeira, glossario)
        else:
            ate_aqui = [_como_contexto(feitas, [respostas[f.id].texto for f in feitas], glossario)] if feitas else []
            resposta = _traduzir_fala(ia, fala, [*antes, *ate_aqui], glossario, idioma, primeira)
        if resposta is not None:
            respostas[fala.id] = resposta
            feitas.append(fala)
    return {i: r for i, r in respostas.items() if i in a_fazer}


# Numa linha antes da fala, no mesmo pedido. Em 46 falas que dependem de quem fala, a palavra saiu certa em 40; com a dica
# em separado, como fala anterior, em 21.
_SOU_MULHER = "I'm a woman."
# Quanto o outro jeito pode ser menos provável que o primeiro, para o tradutor (logaritmo natural). Além disso as frases
# saem estranhas ("eu tinha nervosismo"). "Obrigado" é tão mais comum que todo o resto que precisa de mais folga.
PERDA = 6.0
PERDA_DO_OBRIGADO = 10.0
# Na mesma medida: se o masculino era quase tão provável quanto o feminino que saiu, ele está em dúvida. Nos dois homens que
# saíram com "OBRIGADA" (24 capítulos), a diferença era de 0,4 e 0,5; em 17 das 19 mulheres, de 1,2 para cima.
DUVIDA = 1.0


def _sem_dizer_quem_fala(
    ia: ia_local.TradutorIA, grupo: list[_Fala], respostas: dict[int, _Resposta], traducoes: dict[int, str | None],
    antes: list[tuple[str, str]], glossario: _GlossarioDaIA, idioma: str,
) -> dict[int, _Resposta]:
    """"THANK YOU." não diz se quem fala é homem ou mulher, e o tradutor punha "OBRIGADO" até nas falas delas. Na dúvida,
    a fala fica de um jeito que serve para os dois ("AGRADEÇO"), se houver um que soe bem."""
    ditas = traducoes | {i: r.texto for i, r in respostas.items()}
    novas = {}
    for k, fala in enumerate(grupo):
        if fala.id in respostas and quem_fala.palavras_de_quem_fala(fala.texto, ditas[fala.id]):
            nova = _de_outro_jeito(ia, grupo, k, ditas, antes, glossario, idioma)
            if nova is not None:
                novas[fala.id], ditas[fala.id] = nova, nova.texto
    return novas


def _de_outro_jeito(
    ia: ia_local.TradutorIA, grupo: list[_Fala], k: int, ditas: dict[int, str | None], antes: list[tuple[str, str]],
    glossario: _GlossarioDaIA, idioma: str,
) -> _Resposta | None:
    """A fala número `k` do grupo sem dizer se quem fala é homem ou mulher: um jeito pronto ou, para as outras palavras, o
    que o tradutor achar. O feminino ele só põe com algum motivo (certo em 20 de 21): a fala fica assim, a menos que ele
    esteja em dúvida, e também se foi isso que saiu ao reler uma que não tem outro jeito. None = fica como está."""
    fala, de_antes = grupo[k], ditas[grupo[k].id]
    achadas = quem_fala.palavras_de_quem_fala(fala.texto, de_antes).values()
    if any(sem_acentos(p).lower() in glossario.palavras for p in achadas):  # a usuária escolheu essa palavra
        return None
    feitas = [f for f in grupo[:k] if ditas[f.id]]
    ate_aqui = _como_contexto(feitas, [ditas[f.id] for f in feitas], glossario)

    def procurar(onde_trocar: Callable[[str], tuple[int, int] | None], perda: float) -> str | None:
        prontas = ate_aqui[1].split("\n") if feitas else []
        return ia.de_outro_jeito([f.preparado for f in (*feitas, *grupo[k:])], prontas, antes, onde_trocar, perda)

    def onde_seria_homem(saida: str) -> tuple[int, int] | None:
        return None if quem_fala.no_masculino(fala.texto, saida) else quem_fala.onde_diz_quem_fala(fala.texto, saida)

    if quem_fala.so_no_feminino(fala.texto, de_antes):
        if procurar(onde_seria_homem, DUVIDA) is None:
            return None
        de_antes = quem_fala.dita_por_homem(fala.texto, de_antes)
    palavras = quem_fala.no_masculino(fala.texto, de_antes)
    if not palavras:
        return None

    def serve(nova: str) -> bool:
        return quem_fala.serve_para_os_dois(fala.texto, de_antes, nova)

    def boa(nova: str) -> bool:
        return quem_fala.bem_escrita(fala.texto, de_antes, nova)

    def conferida(saida: str) -> tuple[_Resposta, bool]:
        avaliada = _avaliar(fala.preparado, ia_local.arrumar(fala.preparado, saida), glossario, idioma)
        resposta = _terminar(fala, avaliada, glossario)
        return resposta, avaliada.boa and boa(resposta.texto)

    if palavras != {"obrigado"}:  # esta é sempre de quem fala
        juntas = ia.traduzir_juntas([_SOU_MULHER, fala.preparado], [*antes, ate_aqui] if feitas else antes)
        if juntas and not (palavras := quem_fala.dependem_de_quem_fala(fala.texto, de_antes, juntas[1])):
            # Ou a palavra não é de quem fala ("o treino era duro"), ou, dita por ela, já saiu de um jeito que serve.
            dela, sem_problema = conferida(juntas[1])
            return dela if sem_problema and serve(dela.texto) else None
    pronta = jeitos_prontos.jeito_pronto(fala.texto, falas_curtas.tirar_gagueira(de_antes))
    if pronta and serve(pronta) and boa(pronta):
        pronta = falas_curtas.gaguejar(pronta, fala.texto)
        return _Resposta(pronta, conferencia.alertas(fala.preparado, pronta, idioma, glossario.palavras))
    vistas: dict[str, tuple[_Resposta, bool]] = {}  # a primeira é a mais provável

    def onde_trocar(saida: str) -> tuple[int, int] | None:
        resposta, sem_problema = vistas[saida] = conferida(saida)
        return None if sem_problema and serve(resposta.texto) else quem_fala.onde_trocar(fala.texto, saida)

    saida = procurar(onde_trocar, PERDA_DO_OBRIGADO if palavras == {"obrigado"} else PERDA)
    if saida is not None:
        return vistas[saida][0]
    primeira, sem_problema = next(iter(vistas.values()), (None, False))
    return primeira if sem_problema and quem_fala.so_no_feminino(fala.texto, primeira.texto) else None


def _terminar_pedacos(
    falas: list[_Fala], pendentes: set[int], traducoes: dict[int, str | None]
) -> dict[int, _Resposta]:
    """Os pedaços de palavra sozinhos num balão ("TH-"): só no fim se sabe como ficou a palavra inteira, na fala
    ao lado. Sem ela, o que a I.A. completou por conta própria ("TO-" → "PODER...") volta a ser o pedaço."""
    respostas = {}
    for k, fala in enumerate(falas):
        if fala.id in pendentes and falas_curtas.pedaco_de_palavra(fala.texto):
            vizinhas = [(f.texto, traducoes[f.id] or "") for f in (*falas[k + 1 : k + 3], *falas[max(0, k - 1) : k])]
            atual = traducoes[fala.id] or ""
            texto = falas_curtas.terminar_pedaco(fala.texto, vizinhas) or (atual if "-" in atual else fala.texto)
            respostas[fala.id] = _Resposta(texto, [])
    return respostas


def _acertar_personagens(
    ia: ia_local.TradutorIA, falas: list[_Fala], pendentes: set[int], traducoes: dict[int, str | None],
    glossario: _GlossarioDaIA, idioma: str,
) -> dict[int, _Resposta]:
    """No fim do capítulo já se sabe quem é homem e quem é mulher: as falas que trataram um personagem do outro
    jeito são refeitas, agora com a apresentação dele."""
    personagens = glossario.personagens
    personagens.anotar((f.texto, traducoes[f.id] or "") for f in falas if f.id in pendentes)
    personagens.decidir()
    ia.apresentacao = personagens.apresentacao(f.texto for f in falas)
    respostas = {}
    for k, fala in enumerate(falas):
        if fala.id not in pendentes or fala.pronta is not None or not personagens.errado(fala.texto, traducoes[fala.id] or ""):
            continue
        vizinhas = [f for f in falas[max(0, k - FALAS_POR_GRUPO) : k] if traducoes[f.id]]
        antes = [_como_contexto(vizinhas, [traducoes[f.id] for f in vizinhas], glossario)] if vizinhas else []
        resposta = _traduzir_fala(ia, fala, antes, glossario, idioma)
        if resposta is not None:
            refeita = {fala.id: resposta}
            respostas |= refeita | _sem_dizer_quem_fala(ia, [fala], refeita, traducoes, antes, glossario, idioma)
            traducoes[fala.id] = respostas[fala.id].texto
    return respostas


@dataclass
class _Avaliada:
    texto: str
    nota: float
    alertas: list[conferencia.Alerta]
    boa: bool


def _avaliar(original: str, saida: str, glossario: _GlossarioDaIA, idioma: str) -> _Avaliada:
    """Conserta o que dá na saída da I.A. e dá uma nota: pulou ou inventou um pedaço, ficou em outra
    língua, soa de Portugal, tem palavra que não existe."""
    if idioma == "en" and conferencia.sem_sentido(original, saida):
        saida = original  # e na página fica o desenho
    saida = portugues.abrasileirar(conferencia.devolver_nomes(original, glossario.devolver(original, saida), idioma))
    saida = conferencia.sem_pe_da_letra(original, conferencia.tratamento_certo(original, saida))
    saida = conferencia.sem_hifen_inventado(original, saida)
    saida = conferencia.sem_o_inventado(original, saida, idioma) or saida
    saida = conferencia.sem_ponto_inventado(original, conferencia.sem_parenteses_inventados(original, saida))
    alertas = conferencia.alertas(original, saida, idioma, glossario.palavras)
    de_portugal = portugues.restos_de_portugal(saida)
    inventadas = conferencia.palavras_inventadas(original, saida)
    nota = conferencia.nota_da_opcao(original, saida, idioma) - portugues.PESO_PORTUGAL * len(de_portugal)
    errado = glossario.personagens.errado(original, saida)  # "a Asahina", e ele é homem
    nota -= 0.3 * (len(alertas) + len(inventadas) + errado) + (0.0 if saida else 5.0)
    return _Avaliada(saida, nota, alertas, bool(saida) and not (alertas or de_portugal or inventadas or errado))


def _terminar(fala: _Fala, avaliada: _Avaliada, glossario: _GlossarioDaIA) -> _Resposta:
    """Acerta o artigo dos personagens e devolve a gagueira e a CAIXA ALTA do original."""
    texto = glossario.personagens.acertar(fala.preparado, avaliada.texto)
    texto = falas_curtas.gaguejar(glossario.arrumar(fala.texto, texto), fala.texto)
    return _Resposta(texto.upper() if fala.caixa_alta else texto, avaliada.alertas)


def _traduzir_fala(
    ia: ia_local.TradutorIA, fala: _Fala, antes: list[tuple[str, str]], glossario: _GlossarioDaIA, idioma: str,
    melhor: _Avaliada | None = None,
) -> _Resposta | None:
    """Uma fala sozinha, com uma conferência: se a tradução sai com problema, tenta de outros jeitos e fica
    com a melhor (`melhor` = a que já saiu no grupo). None = ela não conseguiu com esta fala."""
    for tentativa in range(1 + OUTRAS_TENTATIVAS):
        # A última tentativa vai sem contexto: às vezes é ele que confunde.
        saida = ia.traduzir(fala.preparado, antes if tentativa < OUTRAS_TENTATIVAS else [], tentativa)
        avaliada = _avaliar(fala.preparado, saida, glossario, idioma)
        if melhor is None or avaliada.nota > melhor.nota:
            melhor = avaliada
        if avaliada.boa:
            break
    if not melhor.texto:
        melhor = _por_partes(ia, fala, glossario, idioma)
    return _terminar(fala, melhor, glossario) if melhor.texto else None


def _por_partes(ia: ia_local.TradutorIA, fala: _Fala, glossario: _GlossarioDaIA, idioma: str) -> _Avaliada:
    """Último recurso (fala comprida demais, ou que voltou vazia): frase por frase."""
    partes = [ia.traduzir(frase) for frase in conferencia.frases(fala.preparado)]
    return _avaliar(fala.preparado, " ".join(filter(None, partes)), glossario, idioma)


def _sem_traduzir(texto: str, trocas: list[preparo.TermoTroca], idioma: str) -> str | None:
    """A resposta dos textos que não precisam do tradutor: marcas e textos sem letras ficam iguais;
    falas curtas e sons usam a lista pronta. None = vai para o tradutor."""
    if preparo.deve_manter(texto):
        return texto
    # A lista pronta só vale se o glossário não tiver nada a dizer sobre o texto.
    if preparo.aplicar_glossario(texto, trocas).lower() != texto.lower():
        return None
    # "ASA-" numa obra com Asahina: é o nome.
    pedaco = (falas_curtas.pedaco_de_palavra(texto) or "").lower()
    if len(pedaco) >= 3 and any(t.original.lower() == t.traducao.lower() and t.original.lower().startswith(pedaco) for t in trocas):
        return texto
    pronta = falas_curtas.traducao_pronta(texto, idioma)
    if not pronta:
        return None
    return pronta.upper() if preparo.esta_em_caixa_alta(texto) else pronta

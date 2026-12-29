"""Ajustes feitos quando o app abre, para dados criados por versões anteriores."""

import logging
import os

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Pagina
from app.pipeline.limpeza import REGRA_LIMPEZA, sera_apagado
from app.pipeline.marcas import e_marca_dagua
from app.services.capitulos import sites_do_capitulo
from app.services.leitura import marcar_limpeza_desatualizada


# Sobe quando as regras de português do Brasil (traducao_local.abrasileirar) ou o corte do que o
# tradutor inventou (conferencia.sem_o_inventado) melhoram: as traduções antigas são revistas.
# 3 = muito mais regras + o que ainda soar de Portugal (traducao_local.restos_de_portugal) é
# traduzido de novo, escolhendo a opção mais brasileira.
# 4 = regras achadas lendo traduções reais ("acabámos", "até ao", "é suposto", "te escolher a você").
# 5 = leitura de todas as traduções reais: "à banheiro" → "ao banheiro" (artigo muda com a palavra),
# "demasiado", "se passa alguma coisa", "consigo" = "com você", "hipótese" = "chance", "altura" = "época",
# "me vai beijar" → "vai me beijar", "estar a segurá-la", "não toques", "saíste", "leste o jornal"…;
# o detector agora marca "a + infinitivo" no lugar do gerúndio ("os sentimentos a desaparecer") e
# verbo com "tu" que nenhuma troca pegou ("Treinas sempre…?"), que são traduzidos de novo.
# 6 = obras em inglês traduzidas pelo gratuito (dez/2026): "bem-vindo a casa", "tem cuidado", "boa a fazer",
# "deitar fora", "para aqui", "à espreita", "apanhar" = pegar, "controlo", acento de Portugal ("gémeo"),
# futuro/subjuntivo com "tu" ("serás", "possas", "se o engolires"), "te ver a sofrer" → "sofrendo",
# "não me consigo mexer", "isso é mau", "tipo" = cara, "ir ter com", "tenho fome" → "estou com fome"…;
# conserto: "está a par"/"a favor" viravam "está pando"/"favondo".
REGRA_PORTUGUES = 6


def rever_traducoes_antigas() -> list[int]:
    """Aplica as regras novas de português do Brasil e o corte do inventado nas traduções já feitas
    (nunca nas corrigidas à mão). O que ainda soar como português de Portugal fica sem tradução,
    para ser traduzido de novo pela fila (o tradutor escolhe a opção mais brasileira). As páginas
    que mudaram ficam com a tradução "desatualizada". Devolve os capítulos a pôr na fila."""
    import json

    from app.pipeline import conferencia
    from app.pipeline.correcao_ocr import corrigir_texto_lido
    from app.pipeline.traducao_local import abrasileirar, restos_de_portugal
    from app.services import configuracoes, tarefas
    from app.services.leitura import marcar_insercao_desatualizada

    if configuracoes.versao_feita("portugues") >= REGRA_PORTUGUES:
        return []
    refazer: set[int] = set()
    with SessionLocal() as db:
        capitulos = db.scalars(
            select(Capitulo).options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        ).all()
        for capitulo in capitulos:
            if tarefas.capitulo_ocupado(capitulo.id):
                return []  # tenta de novo na próxima vez que o app abrir
            idioma = capitulo.obra.idioma_original or "en"
            for pagina in capitulo.paginas:
                mudou = False
                for bloco in pagina.blocos:
                    if not bloco.traducao or bloco.traducao_editada:
                        continue
                    # As trocas feitas para o tradutor antigo estragariam o português do Claude e da I.A. do
                    # computador ("percebeu").
                    nova = abrasileirar(bloco.traducao, do_claude=bloco.motor_traducao in ("claude", "ia"))
                    alertas = json.loads(bloco.alertas_json or "[]")
                    if any(a.get("tipo") == "a_mais" for a in alertas):
                        original = corrigir_texto_lido(bloco.texto_original, idioma)
                        cortada = conferencia.sem_o_inventado(original, nova, idioma)
                        if cortada:
                            nova = cortada
                            alertas = [a for a in alertas if a.get("tipo") != "a_mais"]
                            bloco.alertas_json = json.dumps(alertas, ensure_ascii=False)
                    if restos_de_portugal(nova):
                        bloco.traducao = None  # traduzida de novo pela fila
                        bloco.alertas_json = "[]"
                        mudou = True
                        refazer.add(capitulo.id)
                    elif nova != bloco.traducao:
                        bloco.traducao = nova
                        mudou = True
                if mudou and pagina.insercao_feita_em is not None:
                    marcar_insercao_desatualizada(pagina)
                    refazer.add(capitulo.id)
        db.commit()
    configuracoes.marcar_versao_feita("portugues", REGRA_PORTUGUES)
    return sorted(refazer, key=lambda i: i)


# Sobe quando o jeito de escrever a tradução na página melhora (pipeline/insercao.py): as páginas
# já prontas são escritas de novo. 1 = estilo do original (cor, degradê, contorno, itálico, grossa).
REGRA_INSERCAO = 1


def rever_insercao_antiga() -> list[int]:
    """Páginas com a tradução escrita por uma versão anterior ficam "desatualizadas" (uma vez por
    `REGRA_INSERCAO`). Devolve os capítulos a pôr na fila, só para escrever a tradução de novo."""
    from app.services import configuracoes, tarefas
    from app.services.leitura import marcar_insercao_desatualizada

    if configuracoes.versao_feita("insercao") >= REGRA_INSERCAO:
        return []
    refazer: set[int] = set()
    with SessionLocal() as db:
        paginas = db.scalars(
            select(Pagina).where(Pagina.arquivo_traduzido.is_not(None), Pagina.propaganda.is_(False))
        ).all()
        for pagina in paginas:
            if tarefas.capitulo_ocupado(pagina.capitulo_id):
                return []  # tenta de novo na próxima vez que o app abrir
            marcar_insercao_desatualizada(pagina)
            refazer.add(pagina.capitulo_id)
        db.commit()
    configuracoes.marcar_versao_feita("insercao", REGRA_INSERCAO)
    return sorted(refazer)


# Sobe quando melhora o jeito de separar os textos lidos (ocr.separar_colunas) ou o que fica no
# desenho (marcas.de_outra_escrita) ou as listas prontas de falas curtas e sons (falas_curtas): os
# capítulos já lidos são revistos, sem ler de novo.
# 1 = balões encostados viram blocos separados; japonês numa obra em inglês fica no desenho; sons
# desenhados ("CLICK" → "CLIC", não "CLIQUE NELES.") e sem parênteses inventados ("Dash (Dash)").
REGRA_TEXTOS = 1


def rever_textos_lidos() -> list[int]:
    """Uma vez por `REGRA_TEXTOS`, nos textos que a usuária não mexeu:

    - balões encostados que a leitura juntou num bloco só (o texto saía misturado e a tradução
      atravessava a borda dos balões) viram um bloco por balão, usando as linhas já lidas
      (`linhas_json`). Os blocos novos ficam sem tradução; a área apagada é a mesma, então só a
      tradução da página é escrita de novo;
    - texto de outra escrita (japonês numa obra em inglês) perde a tradução, e a página é limpa de
      novo para ele voltar ao desenho;
    - nas traduções do gratuito: fala curta ou som com tradução pronta (`falas_curtas`) recebe a
      tradução da lista, e os parênteses que o tradutor inventou saem (e, nas páginas que vão ser
      escritas de novo, o ponto final que ele pôs onde o original não tinha).

    Devolve os capítulos a pôr na fila (traduzir os blocos novos e escrever de novo)."""
    import json

    from app.models.tabelas import Bloco
    from app.pipeline import traducao_local as local
    from app.pipeline.conferencia import sem_ponto_inventado
    from app.pipeline.limpeza import parece_desenho
    from app.pipeline.marcas import de_outra_escrita
    from app.pipeline.ocr import Linha, _montar_bloco, separar_colunas
    from app.services import configuracoes, tarefas
    from app.services.leitura import marcar_insercao_desatualizada, novo_bloco, renumerar_blocos

    if configuracoes.versao_feita("textos") >= REGRA_TEXTOS:
        return []
    refazer: set[int] = set()
    ocupado = False
    with SessionLocal() as db:
        capitulos = db.scalars(
            select(Capitulo).options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        ).all()
        for capitulo in capitulos:
            if tarefas.capitulo_ocupado(capitulo.id):
                ocupado = True  # esse fica para a próxima vez que o app abrir
                continue
            idioma = capitulo.obra.idioma_original or "en"
            sites = sites_do_capitulo(capitulo)
            trocas = [local.TermoTroca(t.original, t.traducao) for t in capitulo.obra.termos]
            for pagina in capitulo.paginas:
                separou = traduzida = False
                for bloco in list(pagina.blocos):
                    if bloco.editado or bloco.traducao_editada or bloco.apagar is not None:
                        continue  # a usuária mexeu: fica como ela deixou
                    if de_outra_escrita(bloco.texto_original, idioma):
                        if bloco.traducao:
                            bloco.traducao = None
                            bloco.alertas_json = "[]"
                        # Só se a regra antiga o apagava (a maioria era lida como desenho e ficava).
                        apagava = not parece_desenho(bloco.texto_original, bloco.confianca, False)
                        if apagava and pagina.limpeza_feita_em is not None:
                            marcar_limpeza_desatualizada(pagina)
                            refazer.add(capitulo.id)
                        continue
                    if bloco.traducao and bloco.motor_traducao != "claude":
                        nova = _traducao_consertada(bloco.texto_original, bloco.traducao, idioma, trocas)
                        if nova != bloco.traducao:
                            bloco.traducao = nova
                            bloco.alertas_json = "[]"
                            marcar_insercao_desatualizada(pagina)
                            if pagina.insercao_feita_em is not None:
                                refazer.add(capitulo.id)
                    if bloco.vertical or not bloco.linhas_json or e_marca_dagua(bloco.texto_original, sites):
                        continue
                    try:
                        linhas = [Linha(l["texto"], l["confianca"], l["caixa"]) for l in json.loads(bloco.linhas_json)]
                    except (ValueError, TypeError, KeyError):
                        continue
                    partes = separar_colunas(linhas)
                    if len(partes) < 2:
                        continue
                    for parte in partes:
                        db.add(novo_bloco(pagina.id, bloco.ordem, _montar_bloco(parte, idioma)))
                    traduzida = traduzida or bool(bloco.traducao)
                    db.delete(bloco)
                    separou = True
                if separou:
                    db.flush()
                    renumerar_blocos(db, pagina.id, idioma)
                    marcar_insercao_desatualizada(pagina)
                    if traduzida:  # capítulo ainda não traduzido: a fila o pega quando ela pedir
                        refazer.add(capitulo.id)
                if pagina.insercao_desatualizada:
                    # A página vai ser escrita de novo de qualquer jeito: sai o ponto final inventado.
                    for bloco in db.scalars(select(Bloco).where(Bloco.pagina_id == pagina.id)).all():
                        if bloco.traducao and not bloco.traducao_editada and bloco.motor_traducao != "claude":
                            bloco.traducao = sem_ponto_inventado(bloco.texto_original, bloco.traducao)
        db.commit()
    if not ocupado:
        configuracoes.marcar_versao_feita("textos", REGRA_TEXTOS)
    return sorted(refazer)


def _traducao_consertada(original: str, traducao: str, idioma: str, trocas: list) -> str:
    """A tradução do gratuito com os consertos de hoje que não precisam do tradutor: a lista pronta
    de falas curtas e sons (se o glossário não mexe no texto, como na hora de traduzir) e sem os
    parênteses inventados."""
    from app.pipeline import falas_curtas
    from app.pipeline import traducao_local as local
    from app.pipeline.conferencia import sem_parenteses_inventados

    if local.aplicar_glossario(original, trocas).lower() == original.lower():
        pronta = falas_curtas.traducao_pronta(original.strip(), idioma)
        if pronta:
            return pronta.upper() if local.esta_em_caixa_alta(original) else pronta
    return sem_parenteses_inventados(original, traducao)


def tirar_termos_automaticos_ruins() -> list[int]:
    """Termos que o glossário aprendeu sozinho com uma regra antiga e que a regra atual recusa
    (`glossario_auto.termo_automatico_ruim`: "Kind Of Timing" → "Tipo de Temporização", "Moving" →
    "Movendo", "Click" → "Clique em", "Yabai Soggy Loaf" → "Pão de Açúcar Yabai"): saem do
    glossário, e os textos traduzidos com eles (não corrigidos à mão) ficam sem tradução para serem
    traduzidos de novo. Termos da usuária nunca são mexidos. Devolve os capítulos a refazer."""
    from app.models.tabelas import Bloco, Termo
    from app.pipeline.glossario_auto import contem_termo, termo_automatico_ruim
    from app.services import tarefas
    from app.services.leitura import marcar_insercao_desatualizada

    refazer: set[int] = set()
    with SessionLocal() as db:
        textos_da_obra: dict[int, list[str]] = {}

        def textos(obra_id: int) -> list[str]:
            if obra_id not in textos_da_obra:
                textos_da_obra[obra_id] = list(
                    db.scalars(
                        select(Bloco.texto_original).join(Pagina).join(Capitulo).where(Capitulo.obra_id == obra_id)
                    ).all()
                )
            return textos_da_obra[obra_id]

        ruins = [
            t
            for t in db.scalars(select(Termo).where(Termo.origem == "auto")).all()
            if termo_automatico_ruim(t.original, t.traducao, textos(t.obra_id))
        ]
        for termo in ruins:
            blocos = db.scalars(
                select(Bloco).join(Pagina).join(Capitulo).where(Capitulo.obra_id == termo.obra_id)
            ).all()
            for bloco in blocos:
                if bloco.traducao and not bloco.traducao_editada and contem_termo(bloco.texto_original, termo.original):
                    capitulo_id = bloco.pagina.capitulo_id
                    if tarefas.capitulo_ocupado(capitulo_id):
                        continue
                    bloco.traducao = None
                    bloco.alertas_json = "[]"
                    marcar_insercao_desatualizada(bloco.pagina)
                    refazer.add(capitulo_id)
            db.delete(termo)
        db.commit()
    return sorted(refazer)


def ajustes_em_segundo_plano() -> None:
    """Ao abrir o app, sem atrasar a abertura: acha as páginas de propaganda repetidas, revê as
    traduções antigas e as páginas escritas com regras antigas (o que mudou entra na fila para
    colocar a tradução de novo) e continua a fila."""
    from app.services import fila, propaganda

    try:
        if os.environ.get("TRADUTOR_SEM_AJUSTES"):  # nos testes (eles chamam cada ajuste direto)
            return
        propaganda.rever_todas_as_obras()
        # Os termos ruins saem antes: com eles, a lista pronta de sons não valia ("Click" → "Clique em").
        refazer = set(
            tirar_termos_automaticos_ruins()
            + rever_textos_lidos()
            + rever_traducoes_antigas()
            + rever_insercao_antiga()
        )
        if refazer:
            fila.adicionar(sorted(refazer))
    except Exception:  # noqa: BLE001  (um ajuste que falhou não pode impedir a fila de continuar)
        logging.getLogger(__name__).exception("Falha nos ajustes ao abrir o app")
    finally:
        fila.retomar()


def rever_paginas_limpas_com_regra_antiga() -> int:
    """Páginas limpas antes das regras atuais: se a regra nova apaga algo que a antiga deixava
    (marcas d'água e créditos), a página fica "desatualizada", e o "Processar capítulo" a limpa
    de novo sozinho. Roda uma vez por página. Devolve quantas páginas foram marcadas."""
    marcadas = 0
    with SessionLocal() as db:
        antigas = db.scalars(
            select(Pagina).where(Pagina.regra_limpeza < REGRA_LIMPEZA).options(selectinload(Pagina.blocos))
        ).all()
        if not antigas:
            return 0
        sites_por_capitulo: dict[int, frozenset[str]] = {}
        for pagina in antigas:
            if pagina.limpeza_feita_em is not None:
                if pagina.capitulo_id not in sites_por_capitulo:
                    capitulo = db.scalar(
                        select(Capitulo)
                        .where(Capitulo.id == pagina.capitulo_id)
                        .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
                    )
                    sites_por_capitulo[pagina.capitulo_id] = sites_do_capitulo(capitulo)
                sites = sites_por_capitulo[pagina.capitulo_id]
                mudou = any(
                    b.apagar is None
                    and e_marca_dagua(b.texto_original, sites)
                    and sera_apagado(b.apagar, b.texto_original, b.confianca, b.editado, sites)
                    for b in pagina.blocos
                )
                if mudou and not pagina.limpeza_desatualizada:
                    marcar_limpeza_desatualizada(pagina)
                    marcadas += 1
            pagina.regra_limpeza = REGRA_LIMPEZA
        db.commit()
    return marcadas

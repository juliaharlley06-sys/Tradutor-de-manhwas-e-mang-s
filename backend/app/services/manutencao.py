"""Ajustes feitos quando o app abre, para dados criados por versões anteriores."""

import logging
import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Pagina
from app.pipeline.limpeza import REGRA_LIMPEZA, anuncios_apagados_como_hoje, sera_apagado
from app.pipeline.marcas import e_marca_dagua, sem_marca
from app.services.capitulos import paginas_da_historia, sites_do_capitulo
from app.services.leitura import marcar_limpeza_desatualizada


# Sobe quando as regras de português do Brasil (portugues.abrasileirar) ou o corte do que o
# tradutor inventou (conferencia.sem_o_inventado) melhoram: as traduções antigas são revistas.
# 3 = muito mais regras + o que ainda soar de Portugal (portugues.restos_de_portugal) é
# traduzido de novo, escolhendo a opção mais brasileira.
# 4 = regras achadas lendo traduções reais ("acabámos", "até ao", "é suposto", "te escolher a você").
# 5 = leitura de todas as traduções reais: "à banheiro" → "ao banheiro" (artigo muda com a palavra),
# "demasiado", "se passa alguma coisa", "consigo" = "com você", "hipótese" = "chance", "altura" = "época",
# "me vai beijar" → "vai me beijar", "estar a segurá-la", "não toques", "saíste", "leste o jornal"…;
# o detector agora marca "a + infinitivo" no lugar do gerúndio ("os sentimentos a desaparecer") e
# verbo com "tu" que nenhuma troca pegou ("Treinas sempre…?"), que são traduzidos de novo.
# 6 = obras em inglês traduzidas pelo app (dez/2026): "bem-vindo a casa", "tem cuidado", "boa a fazer",
# "deitar fora", "para aqui", "à espreita", "apanhar" = pegar, "controlo", acento de Portugal ("gémeo"),
# futuro/subjuntivo com "tu" ("serás", "possas", "se o engolires"), "te ver a sofrer" → "sofrendo",
# "não me consigo mexer", "isso é mau", "tipo" = cara, "ir ter com", "tenho fome" → "estou com fome"…;
# conserto: "está a par"/"a favor" viravam "está pando"/"favondo".
# 7 = as falas do tradutor de hoje que punham quem fala no masculino ("OBRIGADO") são refeitas: na dúvida, ele
# agora escolhe um jeito que serve para homem e para mulher (pipeline/quem_fala.py).
REGRA_PORTUGUES = 7


def rever_traducoes_antigas() -> list[int]:
    """Aplica as regras novas de português do Brasil e o corte do inventado nas traduções já feitas
    (nunca nas corrigidas à mão). O que ainda soar como português de Portugal fica sem tradução,
    para ser traduzido de novo pela fila (o tradutor escolhe a opção mais brasileira). As páginas
    que mudaram ficam com a tradução "desatualizada". Devolve os capítulos a pôr na fila."""
    import json

    from app.pipeline import conferencia, ia_local
    from app.pipeline.correcao_ocr import corrigir_texto_lido
    from app.pipeline.portugues import abrasileirar, restos_de_portugal
    from app.pipeline.quem_fala import no_masculino
    from app.services import configuracoes
    from app.services.leitura import marcar_insercao_desatualizada

    if configuracoes.versao_feita("portugues") >= REGRA_PORTUGUES:
        return []
    refazer: set[int] = set()
    with SessionLocal() as db:
        capitulos = db.scalars(
            select(Capitulo).options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        ).all()
        for capitulo in capitulos:
            idioma = capitulo.obra.idioma_original or "en"
            for pagina in capitulo.paginas:
                mudou = False
                for bloco in pagina.blocos:
                    if not bloco.traducao or bloco.traducao_editada:
                        continue
                    nova = abrasileirar(bloco.traducao)
                    alertas = json.loads(bloco.alertas_json or "[]")
                    if any(a.get("tipo") == "a_mais" for a in alertas):
                        original = corrigir_texto_lido(bloco.texto_original, idioma)
                        cortada = conferencia.sem_o_inventado(original, nova, idioma)
                        if cortada:
                            nova = cortada
                            alertas = [a for a in alertas if a.get("tipo") != "a_mais"]
                            bloco.alertas_json = json.dumps(alertas, ensure_ascii=False)
                    sem_saber_quem_fala = bloco.motor_traducao == ia_local.MARCA and no_masculino(bloco.texto_original, nova)
                    if restos_de_portugal(nova) or sem_saber_quem_fala:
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
# 2 = texto que não muda (um nome, "AHH!") fica com a letra do artista. 3 = letras inclinadas como as do original, palavra
# inteira nos sons, nada por cima do texto vizinho e cor da letra sem trocar com a do contorno.
REGRA_INSERCAO = 3


def rever_insercao_antiga() -> list[int]:
    """Páginas com a tradução escrita por uma versão anterior ficam "desatualizadas" (uma vez por
    `REGRA_INSERCAO`). Devolve os capítulos a pôr na fila, só para escrever a tradução de novo."""
    from app.services import configuracoes
    from app.services.leitura import marcar_insercao_desatualizada

    if configuracoes.versao_feita("insercao") >= REGRA_INSERCAO:
        return []
    refazer: set[int] = set()
    with SessionLocal() as db:
        paginas = db.scalars(
            select(Pagina).where(Pagina.arquivo_traduzido.is_not(None), Pagina.propaganda.is_(False))
        ).all()
        for pagina in paginas:
            marcar_insercao_desatualizada(pagina)
            refazer.add(pagina.capitulo_id)
        db.commit()
    configuracoes.marcar_versao_feita("insercao", REGRA_INSERCAO)
    return sorted(refazer)


# Sobe quando melhora o jeito de separar os textos lidos (ocr.separar_baloes) ou o que fica no
# desenho (marcas.de_outra_escrita) ou as listas prontas de falas curtas e sons (falas_curtas): os
# capítulos já lidos são revistos, sem ler de novo.
# 1 = balões encostados viram blocos separados; japonês numa obra em inglês fica no desenho; sons
# desenhados ("CLICK" → "CLIC", não "CLIQUE NELES.") e sem parênteses inventados ("Dash (Dash)").
# 2 = separa também balões em diagonal, sons ao lado da fala e textos com outra inclinação; as páginas de
# mangá são lidas da direita para a esquerda, também em inglês.
# 3 = uma linha mal lida não faz mais do balão inteiro um desenho (ocr.confianca_do_texto): a fala ficava em inglês.
# 4 = cada som desenhado é um texto, no seu lugar; rabiscos e japonês saem da fala; sons mal lidos ("SHTVER") e novos na
# lista pronta.
REGRA_TEXTOS = 4


def rever_textos_lidos() -> list[int]:
    """Uma vez por `REGRA_TEXTOS`, nos textos que a usuária não mexeu:

    - balões encostados que a leitura juntou num bloco só (o texto saía misturado e a tradução
      atravessava a borda dos balões) viram um bloco por balão, usando as linhas já lidas
      (`linhas_json`). Os blocos novos ficam sem tradução; se a área apagada é a mesma, só a
      tradução da página é escrita de novo;
    - a fala que ficava no desenho por causa de uma linha mal lida é apagada: a página é limpa de novo;
    - texto de outra escrita (japonês numa obra em inglês) perde a tradução, e a página é limpa de
      novo para ele voltar ao desenho;
    - fala curta ou som com tradução pronta (`falas_curtas`) recebe a
      tradução da lista, e os parênteses que o tradutor inventou saem (e, nas páginas que vão ser
      escritas de novo, o ponto final que ele pôs onde o original não tinha);
    - os textos das páginas de mangá ganham a ordem de leitura de hoje.

    Devolve os capítulos a pôr na fila (traduzir os blocos novos e escrever de novo)."""
    import json

    from app.models.tabelas import Bloco
    from app.pipeline.conferencia import sem_ponto_inventado
    from app.pipeline.limpeza import parece_desenho
    from app.pipeline.marcas import de_outra_escrita
    from app.pipeline.ocr import Linha, _montar_bloco, separar_baloes
    from app.pipeline.ordem_leitura import e_tira
    from app.pipeline.preparo import TermoTroca
    from app.services import configuracoes
    from app.services.leitura import marcar_insercao_desatualizada, novo_bloco, renumerar_blocos

    if configuracoes.versao_feita("textos") >= REGRA_TEXTOS:
        return []
    refazer: set[int] = set()
    with SessionLocal() as db:
        capitulos = db.scalars(
            select(Capitulo).options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        ).all()
        for capitulo in capitulos:
            idioma = capitulo.obra.idioma_original or "en"
            sites = sites_do_capitulo(capitulo)
            trocas = [TermoTroca(t.original, t.traducao) for t in capitulo.obra.termos]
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
                    if bloco.traducao:
                        nova = _traducao_consertada(bloco.texto_original, bloco.traducao, idioma, trocas)
                        if nova != bloco.traducao:
                            bloco.traducao = nova
                            bloco.alertas_json = "[]"
                            marcar_insercao_desatualizada(pagina)
                            if pagina.insercao_feita_em is not None:
                                refazer.add(capitulo.id)
                    if e_marca_dagua(bloco.texto_original, sites):
                        continue
                    try:
                        guardadas = json.loads(bloco.linhas_json or "[]")
                        linhas = [Linha(l["texto"], l["confianca"], l["caixa"]) for l in guardadas]
                    except (ValueError, TypeError, KeyError):
                        continue
                    if not linhas:
                        continue
                    grupos = [linhas] if bloco.vertical else separar_baloes(linhas, idioma)
                    partes = [_montar_bloco(g, idioma) for g in grupos]
                    ficava = parece_desenho(bloco.texto_original, bloco.confianca, False)
                    if any(parece_desenho(p.texto, p.confianca, False) != ficava for p in partes):
                        marcar_limpeza_desatualizada(pagina)
                        if pagina.limpeza_feita_em is not None:
                            refazer.add(capitulo.id)
                    if len(partes) < 2:
                        bloco.confianca = partes[0].confianca
                        continue
                    for parte in partes:
                        db.add(novo_bloco(pagina.id, bloco.ordem, parte))
                    traduzida = traduzida or bool(bloco.traducao)
                    db.delete(bloco)
                    separou = True
                if separou:
                    db.flush()
                    renumerar_blocos(db, pagina.id, idioma)
                    marcar_insercao_desatualizada(pagina)
                    if traduzida:  # capítulo ainda não traduzido: a fila o pega quando ela pedir
                        refazer.add(capitulo.id)
                elif not e_tira(pagina.largura, pagina.altura):
                    renumerar_blocos(db, pagina.id, idioma)
                if pagina.insercao_desatualizada:
                    # A página vai ser escrita de novo de qualquer jeito: sai o ponto final inventado.
                    for bloco in db.scalars(select(Bloco).where(Bloco.pagina_id == pagina.id)).all():
                        if bloco.traducao and not bloco.traducao_editada:
                            bloco.traducao = sem_ponto_inventado(bloco.texto_original, bloco.traducao)
        db.commit()
    configuracoes.marcar_versao_feita("textos", REGRA_TEXTOS)
    return sorted(refazer)


def _traducao_consertada(original: str, traducao: str, idioma: str, trocas: list) -> str:
    """A tradução com os consertos de hoje que não precisam do tradutor: a lista pronta
    de falas curtas e sons (se o glossário não mexe no texto, como na hora de traduzir) e sem os
    parênteses inventados."""
    from app.pipeline import falas_curtas, preparo
    from app.pipeline.conferencia import sem_parenteses_inventados

    if preparo.aplicar_glossario(original, trocas).lower() == original.lower():
        pronta = falas_curtas.traducao_pronta(original.strip(), idioma)
        if pronta:
            return pronta.upper() if preparo.esta_em_caixa_alta(original) else pronta
    return sem_parenteses_inventados(original, traducao)


# Sobe quando melhora o jeito de reconhecer os créditos do grupo (pipeline/marcas.py).
# 1 = o app aprende o nome do grupo e da equipe, e tira do capítulo as páginas que são só deles.
REGRA_CREDITOS = 1


def rever_creditos() -> list[int]:
    """Uma vez por `REGRA_CREDITOS`: tira dos capítulos já lidos as páginas feitas só pelo grupo de tradução, e
    nas páginas da história apaga os créditos que antes passavam por fala (tinham até tradução). Devolve os
    capítulos com página para limpar de novo."""
    from app.services import configuracoes, propaganda

    if configuracoes.versao_feita("creditos") >= REGRA_CREDITOS:
        return []
    refazer = set()
    with SessionLocal() as db:
        obras: dict[int, list[int]] = {}
        for id_, obra_id in db.execute(select(Capitulo.id, Capitulo.obra_id).order_by(Capitulo.numero)):
            obras.setdefault(obra_id, []).append(id_)
    for obra_id, capitulos in obras.items():
        propaganda.aprender_grupo(obra_id)
        for capitulo_id in capitulos:
            propaganda.tirar_paginas_do_grupo(capitulo_id)
            with SessionLocal() as db:
                capitulo = db.scalar(
                    select(Capitulo)
                    .where(Capitulo.id == capitulo_id)
                    .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
                )
                sites = sites_do_capitulo(capitulo)
                for pagina in capitulo.paginas:
                    for bloco in pagina.blocos:
                        if not bloco.traducao or bloco.traducao_editada or not e_marca_dagua(bloco.texto_original, sites):
                            continue
                        bloco.traducao = None
                        bloco.alertas_json = "[]"
                        if pagina.limpeza_feita_em is not None:
                            marcar_limpeza_desatualizada(pagina)
                            refazer.add(capitulo_id)
                db.commit()
    configuracoes.marcar_versao_feita("creditos", REGRA_CREDITOS)
    return sorted(refazer)


# Sobe quando melhora o jeito de achar o anúncio que o grupo de tradução pôs na página (pipeline/anuncios.py).
# 1 = a faixa colada some inteira, mesmo grudada num quadro; do quadro com o anúncio escrito por cima some só o texto
# (antes, sumia o quadro). Os capítulos que já vieram em português também perdem os anúncios.
REGRA_ANUNCIOS = 1


def rever_anuncios() -> list[int]:
    """Uma vez por `REGRA_ANUNCIOS`: as páginas já limpas em que a regra de hoje apagaria outra coisa ficam para limpar de
    novo, e os capítulos que já vieram em português, para ler de novo. Devolve os capítulos a pôr na fila."""
    from app.services import configuracoes, ja_em_portugues
    from app.services.limpeza import o_que_apagar

    if configuracoes.versao_feita("anuncios") >= REGRA_ANUNCIOS:
        return []
    with SessionLocal() as db:
        em_portugues = Capitulo.em_portugues.is_(True)
        refazer = set(db.scalars(select(Capitulo.id).where(em_portugues)))
        limpos = db.scalars(
            select(Capitulo.id).where(~em_portugues, Capitulo.paginas.any(Pagina.arquivo_limpo.is_not(None)))
        ).all()
    for capitulo_id in refazer:
        ja_em_portugues.preparar(capitulo_id)
    a_conferir = []
    for capitulo_id in limpos:
        with SessionLocal() as db:
            capitulo = db.scalar(
                select(Capitulo)
                .where(Capitulo.id == capitulo_id)
                .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
            )
            sites = sites_do_capitulo(capitulo)
            for pagina in paginas_da_historia(capitulo):
                areas, _ = o_que_apagar(pagina, sites)
                if pagina.arquivo_limpo and any(area.anuncio for area in areas):
                    a_conferir.append((pagina.id, DATA_DIR / pagina.arquivo, DATA_DIR / pagina.arquivo_limpo, areas))
    with ThreadPoolExecutor(3) as juntas:  # abrir as imagens é o que demora
        como_hoje = juntas.map(lambda pagina: anuncios_apagados_como_hoje(*pagina[1:]), a_conferir)
        mudaram = [pagina[0] for pagina, igual in zip(a_conferir, como_hoje) if not igual]
    with SessionLocal() as db:
        for pagina in db.scalars(select(Pagina).where(Pagina.id.in_(mudaram))):
            marcar_limpeza_desatualizada(pagina)
            refazer.add(pagina.capitulo_id)
        db.commit()
    configuracoes.marcar_versao_feita("anuncios", REGRA_ANUNCIOS)
    return sorted(refazer)


# Sobe quando melhora o jeito de conferir a ordem das páginas ou de achar as imagens que não são da história.
REGRA_PAGINAS = 1


def rever_paginas() -> None:
    """Uma vez por `REGRA_PAGINAS`, nos capítulos que já foram lidos."""
    from app.services import configuracoes, ordem_paginas, propaganda

    if configuracoes.versao_feita("paginas") >= REGRA_PAGINAS:
        return
    with SessionLocal() as db:
        lidos = db.scalars(select(Capitulo.id).where(Capitulo.paginas.any(Pagina.ocr_feito_em.is_not(None)))).all()
    for capitulo_id in lidos:
        ordem_paginas.conferir(capitulo_id, olhar_o_desenho=False)  # abrir todas as tiras levaria minutos
        propaganda.tirar_as_das_pontas(capitulo_id)
    configuracoes.marcar_versao_feita("paginas", REGRA_PAGINAS)


# Sobe quando melhora o jeito de achar os nomes da obra (glossario_auto.nomes_provaveis).
# 1 = só nomes, com a obra inteira de prova; os termos que o tradutor antigo traduziu sozinho saem.
REGRA_GLOSSARIO = 1


def rever_glossario_automatico() -> None:
    """Uma vez por `REGRA_GLOSSARIO`, nos termos que o app aprendeu sozinho (os da usuária ficam):

    - saem os que o tradutor antigo traduziu ("Inhale" → "inalador", "Stalker" → "perseguidor"), a não ser
      que combinem com um termo dela ("Grim Reaper" → "Ceifador", porque ela pôs "Reaper" → "Ceifador");
    - saem os "nomes" que não são ("Ador", de "ADOR- ABLE") e entram os que faltavam."""
    from app.models.tabelas import Bloco, Obra, Termo
    from app.pipeline.glossario_auto import forma_de_exibir, nomes_provaveis
    from app.services import configuracoes
    from app.services.capitulos import precisa_traduzir

    if configuracoes.versao_feita("glossario") >= REGRA_GLOSSARIO:
        return
    with SessionLocal() as db:
        for obra in db.scalars(select(Obra).where(Obra.idioma_original == "en")).all():
            textos = []
            for capitulo in obra.capitulos:
                sites = sites_do_capitulo(capitulo)
                textos += [
                    sem_marca(b.texto_original, sites)
                    for p in capitulo.paginas for b in p.blocos if precisa_traduzir(b.texto_original, sites)
                ]
            nomes = set(nomes_provaveis(textos))
            dela = {t.original.lower(): t.traducao.lower() for t in obra.termos if t.origem != "auto"}
            for termo in [t for t in obra.termos if t.origem == "auto"]:
                original, traducao = termo.original.lower(), termo.traducao.lower()
                combina = any(f" {o} " in f" {original} " and t == traducao for o, t in dela.items())
                if not combina and (original != traducao or original not in nomes):
                    db.delete(termo)
                nomes.discard(original)
            db.add_all(
                Termo(obra_id=obra.id, original=n, traducao=n, observacao="Nome: fica igual.", origem="auto")
                for n in map(forma_de_exibir, sorted(nomes - set(dela)))
            )
        db.commit()
    configuracoes.marcar_versao_feita("glossario", REGRA_GLOSSARIO)


def capitulos_a_refazer() -> list[int]:
    """Capítulos já traduzidos que o app de hoje faz melhor: lidos antes de a leitura melhorar
    (`capitulos.falta_ler`), ou com textos que um tradutor já trocado por um melhor (`ia_local.MARCA`) traduziu.
    São refeitos sozinhos, menos o que a usuária corrigiu à mão. As páginas de hoje continuam aparecendo até as
    novas ficarem prontas. Das obras mais novas para as mais antigas."""
    from app.models.tabelas import Bloco
    from app.pipeline import ia_local
    from app.pipeline.ocr import REGRA_LEITURA
    from app.services.capitulos import falta_ler, falta_traduzir, leitura_antiga, precisa_traduzir

    refazer = []
    with SessionLocal() as db:
        de_outro = Bloco.motor_traducao.is_(None) | (Bloco.motor_traducao != ia_local.MARCA)
        antiga = Pagina.regra_leitura < REGRA_LEITURA
        candidatos = select(Pagina.capitulo_id).join(Bloco).where(Bloco.traducao.is_not(None), de_outro | antiga)
        for capitulo in db.scalars(
            select(Capitulo)
            .where(Capitulo.id.in_(candidatos))
            .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
            .order_by(Capitulo.obra_id.desc(), Capitulo.numero)
        ).all():
            sites = sites_do_capitulo(capitulo)
            for pagina in capitulo.paginas:  # a leitura que continua valendo não é olhada de novo a cada abertura
                if pagina.ocr_feito_em is not None and not leitura_antiga(pagina):
                    pagina.regra_leitura = REGRA_LEITURA
            if any(
                falta_ler(p)
                or any(b.traducao and falta_traduzir(b) and precisa_traduzir(b.texto_original, sites) for b in p.blocos)
                for p in paginas_da_historia(capitulo)
            ):
                refazer.append(capitulo.id)
        db.commit()
    return refazer


def ajustes_em_segundo_plano() -> None:
    """Ao abrir o app, sem atrasar a abertura: tira as páginas que não são da história, revê o que foi feito
    com regras antigas (o que mudou entra na fila) e continua a fila. O que o próprio app manda refazer
    espera o que a usuária pediu."""
    from app.services import fila, propaganda
    from app.services.processamento import minha_vez

    def ajustar(ajuste: Callable) -> list[int]:
        """Um ajuste que falhou não impede os outros, e é tentado de novo: ela pode ter apagado um capítulo na hora."""
        for _ in range(2):
            try:
                return ajuste() or []
            except Exception:  # noqa: BLE001
                logging.getLogger(__name__).exception("Falha num ajuste ao abrir o app")
        return []

    if not os.environ.get("TRADUTOR_SEM_AJUSTES"):  # nos testes (eles chamam cada ajuste direto)
        with minha_vez(na_frente=True):  # nenhum capítulo é processado enquanto isso (ela espera uns segundos)
            ajustar(propaganda.rever_todas_as_obras)
            mudaram = ajustar(rever_creditos)  # antes do glossário: nome da equipe não é nome da história
            ajustar(rever_paginas)
            # O glossário vem antes: um termo ruim faz a lista pronta de sons não valer ("Click" → "Clique em").
            ajustar(rever_glossario_automatico)
            for ajuste in (rever_textos_lidos, rever_traducoes_antigas, rever_insercao_antiga, rever_anuncios):
                mudaram += ajustar(ajuste)
            refazer = ajustar(capitulos_a_refazer)
        ajustar(lambda: fila.adicionar([*refazer, *mudaram], sem_pressa=True))
    fila.retomar()


def _limpa_melhor_agora(pagina: Pagina) -> bool:
    """A regra 4 (balões pequenos inteiros) muda as páginas de mangá. Nas tiras quase nada muda (3 de 147 textos),
    e limpar todas de novo levaria mais de uma hora."""
    from app.pipeline.ordem_leitura import e_tira

    return pagina.regra_limpeza < 4 and pagina.arquivo_limpo is not None and not e_tira(pagina.largura, pagina.altura)


REGRA_DAS_MARCAS = 3  # desta versão da limpeza em diante, as marcas d'água já saíram da página


def rever_paginas_limpas_com_regra_antiga() -> int:
    """Páginas limpas antes das regras atuais: se a regra nova apaga algo que a antiga deixava
    (marcas d'água) ou apaga melhor, a página fica "desatualizada", e o "Processar capítulo" a
    limpa de novo sozinho. Roda uma vez por página. Devolve quantas foram marcadas."""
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
                mudou = _limpa_melhor_agora(pagina)
                if pagina.regra_limpeza < REGRA_DAS_MARCAS:
                    if pagina.capitulo_id not in sites_por_capitulo:
                        capitulo = db.scalar(
                            select(Capitulo)
                            .where(Capitulo.id == pagina.capitulo_id)
                            .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
                        )
                        sites_por_capitulo[pagina.capitulo_id] = sites_do_capitulo(capitulo)
                    sites = sites_por_capitulo[pagina.capitulo_id]
                    mudou = mudou or any(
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

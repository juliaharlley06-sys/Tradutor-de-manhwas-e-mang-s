"""Páginas que não são da história, tiradas do capítulo:

- **propaganda repetida**: capas de outras obras, créditos e anúncios que vêm IGUAIS (mesmo arquivo, byte por
  byte) em `MINIMO_DE_CAPITULOS` capítulos ou mais. Numa obra real eram 9 por capítulo, quase metade de todas;
- **páginas feitas só pelo grupo de tradução**, achadas pelo texto lido (`marcas.e_pagina_do_grupo` e, nos capítulos que já
  vêm em português, `marcas.creditos_da_pagina`): créditos, convite para o Discord, piada da equipe;
- **página que já apareceu no mesmo capítulo** (pasta salva do navegador, com cada imagem duas vezes) e ícones;
- **imagens estranhas nas pontas de um capítulo de mangá** (`tirar_as_das_pontas`): capas de outras obras que estavam na
  página do site, desenhos e piadas da equipe depois da última página, a faixa com o nome do site.

O app não lê, não traduz, não limpa e não mostra essas páginas. A imagem original continua guardada.
"""

import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median

from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.models.tabelas import Bloco, Capitulo, Obra, Pagina
from app.pipeline.importacao import e_icone
from app.pipeline.marcas import creditos_da_pagina, e_marca_dagua, e_pagina_do_grupo, junto, nomes_do_grupo, sites_nos_textos
from app.pipeline.ordem_leitura import POUCA_COR, e_manga, quanta_cor
from app.pipeline.ordem_paginas import mesma_forma
from app.services import ordem_paginas, tarefas
from app.services.capitulos import paginas_da_historia, sites_do_capitulo, usuaria_mexeu

MINIMO_DE_CAPITULOS = 3
MUITA_COR = 0.15  # numa página do tamanho das outras: as da história às vezes têm um pouco de cor
FAIXA = 0.2  # uma imagem com menos que essa parte da área de uma página é uma faixa do site
CREDITOS = 0.3  # da altura da página: escritos num canto dela, a página é da história


def impressao_digital(dados: bytes) -> str:
    return hashlib.sha1(dados).hexdigest()


def _preencher(db: Session, obra_id: int) -> None:
    """Calcula a impressão digital das páginas que ainda não têm (as importadas antes desta versão)."""
    faltando = db.scalars(
        select(Pagina).join(Capitulo).where(Capitulo.obra_id == obra_id, Pagina.hash_imagem.is_(None))
    ).all()
    for pagina in faltando:
        caminho: Path = DATA_DIR / pagina.arquivo
        if caminho.exists():
            pagina.hash_imagem = impressao_digital(caminho.read_bytes())
    if faltando:
        db.commit()


def repetidas(db: Session, obra_id: int) -> set[str]:
    """Impressões digitais das páginas que aparecem iguais em vários capítulos da obra."""
    return set(
        db.scalars(
            select(Pagina.hash_imagem)
            .join(Capitulo)
            .where(Capitulo.obra_id == obra_id, Pagina.hash_imagem.is_not(None))
            .group_by(Pagina.hash_imagem)
            .having(func.count(func.distinct(Pagina.capitulo_id)) >= MINIMO_DE_CAPITULOS)
        )
    )


def _repetidas_no_capitulo(db: Session, obra_id: int) -> set[int]:
    """Páginas iguais a outra que aparece antes no mesmo capítulo, e ícones salvos junto com as páginas. As que já
    saíram não contam: a usuária pode levar uma página para depois da cópia dela, e as duas sumiriam."""
    paginas = db.execute(
        select(Pagina.id, Pagina.capitulo_id, Pagina.hash_imagem, Pagina.largura, Pagina.altura, Pagina.propaganda)
        .join(Capitulo)
        .where(Capitulo.obra_id == obra_id)
        .order_by(Pagina.capitulo_id, Pagina.ordem)
    ).all()
    maior: dict[int, int] = {}
    for _, capitulo_id, _, largura, altura, _ in paginas:
        maior[capitulo_id] = max(maior.get(capitulo_id, 0), largura * altura)
    tirar, vistas = set(), set()
    for id_, capitulo_id, impressao, largura, altura, ja_saiu in paginas:
        if ja_saiu:
            continue
        if (impressao is not None and (capitulo_id, impressao) in vistas) or e_icone(largura, altura, maior[capitulo_id]):
            tirar.add(id_)
        vistas.add((capitulo_id, impressao))
    return tirar


def desfazer(db: Session, pagina: Pagina) -> None:
    """A página perde os textos lidos e as versões limpa e traduzida (o original nunca muda), como se tivesse acabado de
    chegar."""
    for bloco in list(pagina.blocos):
        db.delete(bloco)
    for arquivo in (pagina.arquivo_limpo, pagina.arquivo_traduzido):
        if arquivo:
            (DATA_DIR / arquivo).unlink(missing_ok=True)
    pagina.arquivo_limpo = pagina.arquivo_traduzido = None
    pagina.ocr_feito_em = pagina.limpeza_feita_em = pagina.insercao_feita_em = None
    pagina.limpeza_desatualizada = pagina.insercao_desatualizada = False


def deixar_como_veio(db: Session, pagina: Pagina) -> None:
    """A página original, que já conta como pronta."""
    desfazer(db, pagina)
    pagina.ocr_feito_em = pagina.limpeza_feita_em = pagina.insercao_feita_em = datetime.now()


def _tirar(db: Session, pagina: Pagina) -> None:
    """A página sai do capítulo."""
    deixar_como_veio(db, pagina)
    pagina.propaganda = True


def marcar_propaganda(obra_id: int, capitulo_liberado: int | None = None) -> int:
    """Tira as páginas repetidas da obra. Pula capítulos com outra tarefa em andamento (exceto
    `capitulo_liberado`, o da tarefa que chamou) e páginas em que a usuária mexeu. Devolve quantas saíram."""
    marcadas = 0
    with SessionLocal() as db:
        _preencher(db, obra_id)
        paginas = db.scalars(
            select(Pagina)
            .join(Capitulo)
            .where(
                Capitulo.obra_id == obra_id,
                Pagina.hash_imagem.in_(repetidas(db, obra_id)) | Pagina.id.in_(_repetidas_no_capitulo(db, obra_id)),
                Pagina.propaganda.is_(False),
            )
            .options(selectinload(Pagina.blocos))
        ).all()
        for pagina in paginas:
            if pagina.capitulo_id != capitulo_liberado and tarefas.capitulo_ocupado(pagina.capitulo_id):
                continue
            if not usuaria_mexeu(pagina):
                _tirar(db, pagina)
                marcadas += 1
        db.commit()
    return marcadas


def aprender_grupo(obra_id: int) -> None:
    """Guarda na obra o site do grupo de tradução e os nomes dele e da equipe que aparecem nos créditos. Os já
    aprendidos ficam (as páginas de onde vieram já foram tiradas)."""
    with SessionLocal() as db:
        obra = db.get(Obra, obra_id)
        lidos = select(Bloco.texto_original, Capitulo.em_portugues).join(Pagina, Bloco.pagina_id == Pagina.id).join(Capitulo)
        textos = db.execute(lidos.where(Capitulo.obra_id == obra_id)).all()
        grupo = json.loads(obra.grupo_json)
        nomes = nomes_do_grupo(texto for texto, _ in textos).union(grupo.get("nomes", []))
        vezes = Counter(site for texto, em_portugues in textos for site in sites_nos_textos([texto], bool(em_portugues)))
        sites = {s for s, n in vezes.items() if n >= 3 and len(s) >= 6}  # o resto é o nome mal lido ("manga.org")
        obra.grupo_json = json.dumps({"nomes": sorted(nomes), "sites": sorted(sites.union(grupo.get("sites", [])))})
        db.commit()


def tirar_paginas_do_grupo(capitulo_id: int) -> int:
    """Tira do capítulo (já lido) as páginas feitas só pelo grupo de tradução. Devolve quantas saíram."""
    tiradas = 0
    with SessionLocal() as db:
        capitulo = db.scalar(
            select(Capitulo)
            .where(Capitulo.id == capitulo_id)
            .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        )
        sites = sites_do_capitulo(capitulo)
        for pagina in paginas_da_historia(capitulo):
            textos = [b.texto_original for b in pagina.blocos]
            do_grupo = e_pagina_do_grupo(textos, pagina.largura, pagina.altura, sites) or _so_de_creditos(pagina, sites)
            if do_grupo and not usuaria_mexeu(pagina):
                _tirar(db, pagina)
                tiradas += 1
        db.commit()
    return tiradas


def _so_de_creditos(pagina: Pagina, sites: frozenset[str]) -> bool:
    """A página de créditos de um grupo brasileiro: a função de cada um espalhada por ela, e quase nenhum outro texto."""
    textos = [b.texto_original for b in pagina.blocos]
    quais = creditos_da_pagina(textos, sites)
    if not quais:
        return False
    creditos = [pagina.blocos[i] for i in quais]
    espalhados = max(b.y + b.altura for b in creditos) - min(b.y for b in creditos) >= CREDITOS * pagina.altura
    do_grupo = sum(len(junto(t)) for i, t in enumerate(textos) if i in quais or e_marca_dagua(t, sites))
    return espalhados and 2 * do_grupo >= sum(len(junto(t)) for t in textos)


def tirar_as_das_pontas(capitulo_id: int) -> int:
    """Tira de um capítulo de mangá (já lido) as imagens do fim que não são da história, e a faixa do site no começo.
    Devolve quantas saíram.

    Num mangá, as páginas têm todas a mesma forma e são em preto e branco. Do fim para o começo, são suspeitas as de outra
    forma, as coloridas e as de outro tamanho com um pouco de cor, até a primeira página comum. Saem se há prova: uma bem
    diferente (ver `prova`), ou duas de outra forma. Uma página colorida sozinha no fim pode ser da obra, e fica."""
    with SessionLocal() as db:
        capitulo = db.scalar(
            select(Capitulo)
            .where(Capitulo.id == capitulo_id)
            .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        )
        sem_lugar = {p.id for p in ordem_paginas.soltas(capitulo)}  # estão no fim só porque ninguém sabe onde ficam
        paginas = [p for p in paginas_da_historia(capitulo) if p.id not in sem_lugar]
        if len(paginas) < 3 or not e_manga([DATA_DIR / p.arquivo for p in paginas]):
            return 0
        forma = median(p.largura / p.altura for p in paginas)
        largura = median(p.largura for p in paginas)
        area = median(p.largura * p.altura for p in paginas)
        suspeitas: list[Pagina] = []
        estranhas, prova, de_outra_forma = 0, False, 0
        for pagina in reversed(paginas):
            cor = _cor(pagina)
            outra_forma = not mesma_forma(pagina.largura, pagina.altura, forma)
            outro_tamanho = outra_forma or abs(pagina.largura / largura - 1) > 0.1
            dupla = mesma_forma(pagina.largura, pagina.altura, 2 * forma)
            if dupla and (cor <= POUCA_COR or pagina.largura >= 1.3 * largura):
                outra_forma = outro_tamanho = False  # duas páginas da história numa imagem só
            diferente = outra_forma or cor > MUITA_COR
            com_cor = outro_tamanho and cor > POUCA_COR
            if usuaria_mexeu(pagina) or not (diferente or com_cor):
                break
            suspeitas.append(pagina)
            de_outra_forma += outra_forma
            prova = prova or (diferente and com_cor)
            if outro_tamanho:
                estranhas = len(suspeitas)  # as coloridas antes da primeira estranha podem ser da história
        if estranhas > len(paginas) / 3 or not (prova or de_outra_forma >= 2):
            estranhas = 0
        faixas = [p for p in (paginas[0], paginas[-1]) if p.largura * p.altura < FAIXA * area and not usuaria_mexeu(p)]
        tirar = {p.id: p for p in [*suspeitas[:estranhas], *faixas]}
        for pagina in tirar.values():
            _tirar(db, pagina)
        db.commit()
        return len(tirar)


def _cor(pagina: Pagina) -> float:
    try:
        with Image.open(DATA_DIR / pagina.arquivo) as imagem:
            return quanta_cor(imagem)
    except OSError:
        return 0.0


def rever_todas_as_obras() -> int:
    """Ao abrir o app: procura propaganda repetida em todas as obras (inclusive capítulos antigos)."""
    with SessionLocal() as db:
        obras = db.scalars(select(Obra.id)).all()
    return sum(marcar_propaganda(obra_id) for obra_id in obras)

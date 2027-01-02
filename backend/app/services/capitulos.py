"""Gravação de capítulos importados (usada pela importação por arquivo e por link)."""

import hashlib
import json
import shutil
import threading
from collections.abc import Iterable
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR, OBRAS_DIR
from app.models.tabelas import Bloco, Capitulo, Diario, Obra, Pagina
from app.pipeline import ia_local
from app.pipeline.importacao import CapituloExtraido
from app.pipeline.marcas import (
    EM_PORTUGUES,
    ContextoDoCapitulo,
    de_outra_escrita,
    e_marca_dagua,
    idioma_do_contexto,
    sites_nos_textos,
)
from app.pipeline.ocr import REGRA_LEITURA, Linha, pode_ter_perdido_linhas
from app.pipeline.ordem_leitura import e_tira


class NumeroRepetido(Exception):
    def __init__(self, numero: float):
        super().__init__(f"Já existe o capítulo {formatar_numero(numero)} nesta obra.")


def formatar_numero(numero: float) -> str:
    return str(int(numero)) if numero == int(numero) else str(numero)


def sites_do_capitulo(capitulo: Capitulo) -> frozenset[str]:
    """Nomes de sites citados no capítulo ("exemplo") ou que a obra já aprendeu, para reconhecer pedaços soltos
    de marca d'água, junto com o idioma das páginas (para o texto de outra escrita, ver `marcas.de_outra_escrita`) e
    os nomes do grupo de tradução (ver `propaganda.aprender_grupo`)."""
    em_portugues = bool(capitulo.em_portugues)
    sites = sites_nos_textos((b.texto_original for p in capitulo.paginas for b in p.blocos), em_portugues)
    obra = capitulo.obra
    if obra is None:
        return ContextoDoCapitulo(sites)
    grupo = json.loads(obra.grupo_json)
    idioma = EM_PORTUGUES if em_portugues else obra.idioma_original
    return ContextoDoCapitulo(sites.union(grupo.get("sites", [])), idioma, grupo.get("nomes", []))


def precisa_traduzir(texto: str, sites: frozenset[str]) -> bool:
    """Textos que vão para a tradução: com algo escrito, que não são marca d'água / créditos nem
    texto de outra escrita desenhado na página (japonês numa obra em inglês)."""
    return (
        bool(texto.strip())
        and not e_marca_dagua(texto, sites)
        and not de_outra_escrita(texto, idioma_do_contexto(sites))
    )


def falta_traduzir(bloco: Bloco) -> bool:
    """Sem tradução, ou traduzido por um tradutor que o app já trocou por um melhor. Nunca o que a usuária corrigiu à
    mão."""
    return not bloco.traducao_editada and (not bloco.traducao or bloco.motor_traducao != ia_local.MARCA)


def usuaria_mexeu(pagina: Pagina) -> bool:
    return any(b.editado or b.traducao_editada or b.apagar is not None for b in pagina.blocos)


def falta_ler(pagina: Pagina) -> bool:
    """Ainda não lida, ou lida antes de a leitura melhorar (`ocr.REGRA_LEITURA`).
    Lida de novo, a página perde as traduções: nunca a que a usuária mexeu."""
    return pagina.ocr_feito_em is None or (leitura_antiga(pagina) and not usuaria_mexeu(pagina))


def leitura_antiga(pagina: Pagina) -> bool:
    """A leitura de hoje sairia melhor. Nas tiras de manhwa, só onde há texto inclinado (rabiscos e sons em japonês,
    mal lidos, são a maioria e não contam)."""
    if pagina.regra_leitura >= REGRA_LEITURA:
        return False
    return not e_tira(pagina.largura, pagina.altura) or any(
        pode_ter_perdido_linhas(Linha(linha.get("texto") or "", 1.0, linha["caixa"]))
        for bloco in pagina.blocos
        if (bloco.confianca or 0) >= 0.7
        for linha in json.loads(bloco.linhas_json or "[]")
        if linha.get("caixa")
    )


def paginas_da_historia(capitulo: Capitulo) -> list[Pagina]:
    """As páginas do capítulo sem as que não são da história (propaganda, créditos do grupo, páginas
    repetidas: ver services/propaganda.py). Os arquivos originais continuam guardados, só não aparecem."""
    return [p for p in capitulo.paginas if not p.propaganda]


def em_duvida(capitulo: Capitulo) -> bool:
    """O app acha que falta uma página, ou que elas estão fora de ordem (ver services/ordem_paginas.py). Se ela trouxer o
    capítulo de novo, o novo entra no lugar deste."""
    return json.loads(capitulo.ordem_json or "{}").get("estado") == "duvida"


def numeros_ocupados(capitulos: Iterable[Capitulo]) -> set[float]:
    return {c.numero for c in capitulos if not em_duvida(c)}


def pasta_obra(obra_id: int) -> Path:
    return OBRAS_DIR / str(obra_id)


def pasta_capitulo(obra_id: int, capitulo_id: int) -> Path:
    return pasta_obra(obra_id) / "capitulos" / str(capitulo_id)


_trava_das_pastas = threading.Lock()


def reservar_pasta(db: Session, obra_id: int | None = None) -> int:
    """O id de uma obra nova (com `obra_id`, de um capítulo novo dela), já com a pasta criada. O SQLite daria de novo o
    número do último que foi apagado, e a pasta dele continua no disco, com as imagens (ver apagados.py). O número de uma
    obra também não pode ser o de uma que está no diário."""
    tabela, pastas = (Obra, "*") if obra_id is None else (Capitulo, "*/capitulos/*")
    with _trava_das_pastas:
        no_disco = [int(p.name) for p in OBRAS_DIR.glob(pastas) if p.name.isdigit()]
        no_diario = db.scalar(select(func.max(Diario.obra_id))) if obra_id is None else None
        novo = max(db.scalar(select(func.max(tabela.id))) or 0, no_diario or 0, *no_disco) + 1
        (pasta_obra(novo) if obra_id is None else pasta_capitulo(obra_id, novo)).mkdir(parents=True)
    return novo


def verificar_numero_livre(
    db: Session, obra_id: int, numero: float | None, substituir: bool = False
) -> Capitulo | None:
    """Devolve o capítulo que vai dar lugar ao novo, se o que há com esse número está em dúvida, ou se é para `substituir`."""
    if numero is None:
        return None
    ha = db.scalar(select(Capitulo).where(Capitulo.obra_id == obra_id, Capitulo.numero == numero))
    if ha is not None and not em_duvida(ha) and not substituir:
        raise NumeroRepetido(numero)
    return ha


def salvar_capitulo(
    db: Session,
    obra_id: int,
    numero: float | None,
    titulo: str | None,
    extraido: CapituloExtraido,
    em_portugues: bool = False,
    substituir: bool = False,
) -> int:
    """Cria o capítulo, grava as imagens originais e devolve o id do capítulo.

    Sem número, usa o próximo depois do maior capítulo da obra. `em_portugues`: já veio assim, e vai sozinho para a fila, só
    para perder os anúncios do grupo de tradução (ver ja_em_portugues.py).
    `substituir`: o que já há com esse número dá lugar a este (e fica guardado, ver apagados.py).
    """
    from app.services import apagados, capas, fila

    if numero is None:
        numeros = db.scalars(select(Capitulo.numero).where(Capitulo.obra_id == obra_id)).all()
        numero = float(int(max(numeros, default=0)) + 1)
    antigo = verificar_numero_livre(db, obra_id, numero, substituir)
    ordem = extraido.ordem
    if antigo is not None:
        apagados.guardar(obra_id, antigo.id)
        titulo = titulo or antigo.titulo
        if {p.hash_imagem for p in antigo.paginas} == {hashlib.sha1(p.dados).hexdigest() for p in extraido.paginas}:
            ordem = {"estado": "igual"}  # é assim mesmo que ele está no site

    capitulo = Capitulo(
        id=reservar_pasta(db, obra_id),
        obra_id=obra_id,
        numero=numero,
        titulo=(titulo or "").strip() or None,
        ordem_json=json.dumps(ordem) if ordem else None,
        em_portugues=em_portugues or None,
    )
    pasta = pasta_capitulo(obra_id, capitulo.id) / "originais"
    try:
        if antigo is not None:
            db.delete(antigo)
        db.add(capitulo)
        db.flush()
        pasta.mkdir()
        for lugar, pagina in enumerate(extraido.paginas, start=1):
            caminho = pasta / f"{lugar:04d}{pagina.extensao}"
            caminho.write_bytes(pagina.dados)
            db.add(
                Pagina(
                    capitulo_id=capitulo.id,
                    ordem=lugar,
                    arquivo=caminho.relative_to(DATA_DIR).as_posix(),
                    nome_original=pagina.nome[-300:] or None,
                    largura=pagina.largura,
                    altura=pagina.altura,
                    hash_imagem=hashlib.sha1(pagina.dados).hexdigest(),
                )
            )
        db.commit()
    except Exception:
        db.rollback()
        shutil.rmtree(pasta_capitulo(obra_id, capitulo.id), ignore_errors=True)
        raise
    capas.gerar_em_segundo_plano([capitulo.id])  # a capa automática do capítulo
    if em_portugues:
        fila.adicionar([capitulo.id])
    return capitulo.id

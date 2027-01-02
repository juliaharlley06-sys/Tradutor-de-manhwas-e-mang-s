"""Rotas da biblioteca: obras, capítulos e páginas."""

import io
import json
import shutil
import sqlite3
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.texto import plural
from app.core.config import DATA_DIR
from app.core.db import SessionLocal, get_db
from app.models import schemas
from app.models.tabelas import Bloco, Capitulo, Obra, Pagina
from app.pipeline.limpeza import parece_desenho, sera_apagado
from app.pipeline.marcas import e_marca_dagua
from app.pipeline import download_url, sites, suwayomi
from app.pipeline.catalogo import CatalogoFora, Serie
from app.pipeline.importacao import ErroImportacao, extrair_paginas
from app.services import (
    apagados,
    capas,
    catalogo,
    configuracoes,
    diario,
    ja_em_portugues,
    lista,
    meus_sites,
    no_ipad,
    no_site,
    ordem_paginas,
    pasta_automatica,
    tarefas,
    tempo,
    trazer,
)
from app.services.exportacao import arquivo_da_pagina
from app.services.capitulos import (
    NumeroRepetido,
    em_duvida,
    paginas_da_historia,
    pasta_obra,
    precisa_traduzir,
    reservar_pasta,
    salvar_capitulo,
    sites_do_capitulo,
    verificar_numero_livre,
)

router = APIRouter(prefix="/api")

TIPOS_DE_IMAGEM = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
}


# ---------- Auxiliares ----------

def _url_imagem(pagina: Pagina) -> str:
    # O "v" é da imagem: o id da página de um capítulo apagado é dado a outra, e o navegador mostraria a antiga.
    return f"/api/paginas/{pagina.id}/imagem?v={(pagina.hash_imagem or '')[:12]}"


def _url_imagem_limpa(pagina: Pagina) -> str | None:
    if pagina.limpeza_feita_em is None:
        return None
    # O "v" muda a cada limpeza, para o navegador não mostrar a versão antiga guardada.
    return f"/api/paginas/{pagina.id}/imagem?versao=limpa&v={int(pagina.limpeza_feita_em.timestamp())}"


def _estado_limpeza(pagina: Pagina) -> str:
    if pagina.limpeza_feita_em is None:
        return "nao_feita"
    return "desatualizada" if pagina.limpeza_desatualizada else "feita"


def _url_imagem_traduzida(pagina: Pagina) -> str | None:
    if pagina.insercao_feita_em is None:
        return None
    return f"/api/paginas/{pagina.id}/imagem?versao=traduzida&v={int(pagina.insercao_feita_em.timestamp())}"


def _url_miniatura(pagina: Pagina) -> str:
    feita_em = pagina.insercao_feita_em or pagina.limpeza_feita_em
    return f"/api/paginas/{pagina.id}/miniatura?v={int(feita_em.timestamp()) if feita_em else 0}"


def _estado_insercao(pagina: Pagina) -> str:
    if pagina.insercao_feita_em is None:
        return "nao_feita"
    return "desatualizada" if pagina.insercao_desatualizada else "feita"


def pagina_out(pagina: Pagina, sites: frozenset[str] | None = None) -> schemas.PaginaOut:
    if sites is None:
        sites = sites_do_capitulo(pagina.capitulo)
    return schemas.PaginaOut(
        id=pagina.id,
        ordem=pagina.ordem,
        largura=pagina.largura,
        altura=pagina.altura,
        imagem_url=_url_imagem(pagina),
        ocr_feito=pagina.ocr_feito_em is not None,
        imagem_limpa_url=_url_imagem_limpa(pagina),
        limpeza=_estado_limpeza(pagina),
        imagem_traduzida_url=_url_imagem_traduzida(pagina),
        insercao=_estado_insercao(pagina),
        miniatura_url=_url_miniatura(pagina),
        blocos=[bloco_out(b, sites) for b in pagina.blocos],
    )


def alertas_visiveis(bloco: Bloco, sites: frozenset[str] = frozenset()) -> list[dict]:
    """Alertas "Conferir" que aparecem: nada se já conferido, sem tradução, se fica no desenho ou se
    é marca d'água (apagada e não traduzida)."""
    if bloco.conferido or not bloco.traducao or bloco.no_anuncio or not precisa_traduzir(bloco.texto_original, sites):
        return []
    if not sera_apagado(bloco.apagar, bloco.texto_original, bloco.confianca, bloco.editado, sites):
        return []
    try:
        alertas = json.loads(bloco.alertas_json or "[]")
    except ValueError:
        return []
    return [a for a in alertas if isinstance(a, dict) and "tipo" in a and "mensagem" in a]


def bloco_out(bloco: Bloco, sites: frozenset[str] | None = None) -> schemas.BlocoOut:
    if sites is None:
        sites = sites_do_capitulo(bloco.pagina.capitulo)
    return schemas.BlocoOut(
        id=bloco.id,
        pagina_id=bloco.pagina_id,
        ordem=bloco.ordem,
        x=bloco.x,
        y=bloco.y,
        largura=bloco.largura,
        altura=bloco.altura,
        texto_original=bloco.texto_original,
        confianca=bloco.confianca,
        vertical=bloco.vertical,
        editado=bloco.editado,
        traducao=bloco.traducao,
        traducao_editada=bloco.traducao_editada,
        apagar=bloco.apagar,
        parece_desenho=parece_desenho(bloco.texto_original, bloco.confianca, bloco.editado),
        marca_dagua=bloco.no_anuncio or e_marca_dagua(bloco.texto_original, sites),
        sera_apagado=sera_apagado(bloco.apagar, bloco.texto_original, bloco.confianca, bloco.editado, sites),
        alertas=[schemas.AlertaOut(**a) for a in alertas_visiveis(bloco, sites)],
        conferido=bloco.conferido,
    )


def _capitulo_resumo(capitulo: Capitulo) -> schemas.CapituloResumo:
    paginas = paginas_da_historia(capitulo)
    # Marcas d'água não contam como texto a traduzir (são apagadas e ficam sem tradução).
    sites = sites_do_capitulo(capitulo)
    textos = [] if capitulo.em_portugues else [b for p in paginas for b in p.blocos]
    para_traduzir = [b for b in textos if precisa_traduzir(b.texto_original, sites)]
    return schemas.CapituloResumo(
        id=capitulo.id,
        numero=capitulo.numero,
        titulo=capitulo.titulo,
        total_paginas=len(paginas),
        paginas_lidas=sum(1 for p in paginas if p.ocr_feito_em is not None),
        total_blocos=len(para_traduzir),
        blocos_traduzidos=sum(1 for b in para_traduzir if b.traducao),
        paginas_limpas=sum(1 for p in paginas if _estado_limpeza(p) == "feita"),
        paginas_prontas=sum(1 for p in paginas if _estado_insercao(p) == "feita"),
        textos_para_conferir=sum(1 for b in para_traduzir if alertas_visiveis(b, sites)),
        segundos_estimados=tempo.segundos_estimados(capitulo),
        capa_url=_capa_capitulo(capitulo, paginas),
        em_portugues=bool(capitulo.em_portugues),
        no_ipad=capitulo.baixado_em is not None and capitulo.no_ipad is not None and not capitulo.no_ipad.sumiu,
        ordem=_ordem(capitulo),
        criado_em=capitulo.criado_em,
    )


def _ordem(capitulo: Capitulo) -> schemas.OrdemOut | None:
    return schemas.OrdemOut(**json.loads(capitulo.ordem_json)) if capitulo.ordem_json else None


def _versao_do_arquivo(arquivo: str | Path | None) -> int | None:
    """Muda quando o arquivo muda (vai na URL, para o navegador não mostrar a capa antiga). `arquivo`: inteiro ou relativo a
    data/."""
    if not arquivo:
        return None
    try:
        return (DATA_DIR / arquivo).stat().st_mtime_ns // 1_000_000
    except OSError:
        return None


def _capa_capitulo(capitulo: Capitulo, paginas: list[Pagina]) -> str | None:
    """A capa automática (recorte com um rosto, ver services/capas.py); enquanto ela não fica
    pronta, a primeira página."""
    versao = _versao_do_arquivo(capitulo.capa_arquivo)
    if versao is not None:
        return f"/api/capitulos/{capitulo.id}/capa?v={versao}"
    return _url_imagem(paginas[0]) if paginas else None


def capa_da_obra_url(obra: Obra) -> str | None:
    """Enquanto nenhuma ficou pronta, a primeira página."""
    versao = _versao_do_arquivo(capas.arquivo_da_obra(obra))
    if versao is not None:
        return f"/api/obras/{obra.id}/capa?v={versao}"
    primeira = next((paginas[0] for c in obra.capitulos if (paginas := paginas_da_historia(c))), None)
    return None if primeira is None else _url_imagem(primeira)


def _na_lista(capitulos: list[Capitulo]) -> schemas.CapitulosDaLista | None:
    if not capitulos:
        return None
    numeros = [c.numero for c in capitulos]
    return schemas.CapitulosDaLista(
        quantos=len(capitulos), de=min(numeros), ate=max(numeros), ids=[c.id for c in capitulos]
    )


def _leitura(obra: Obra) -> schemas.LeituraOut:
    leitura = lista.ler(obra)
    no_catalogo = json.loads(obra.catalogo_json) if obra.catalogo_json else None
    visto = lista.no_site(obra)
    nao_lidos = [*leitura.com_ela, *leitura.para_baixar, *leitura.em_preparo]
    a_caminho, estao_la = [c for c in leitura.para_baixar if no_ipad.a_caminho(c)], any(c.no_ipad for c in leitura.com_ela)
    return schemas.LeituraOut(
        situacao=leitura.situacao,
        situacao_escolhida=obra.situacao is not None,
        lido_ate=None if leitura.lido_ate == lista.NADA else leitura.lido_ate,
        lido_ate_confirmado=obra.lido_ate is not None,
        com_ela=_na_lista(leitura.com_ela),
        no_ipad=estao_la,
        a_caminho=_na_lista(a_caminho),
        para_baixar=_na_lista([c for c in leitura.para_baixar if c not in a_caminho]),
        vao_sozinhos=(estao_la or bool(a_caminho)) and no_ipad.anda() and configuracoes.opcao("no_ipad"),
        em_preparo=len(leitura.em_preparo),
        em_duvida=[
            schemas.CapituloEmDuvida(id=c.id, numero=c.numero, ordem=_ordem(c))
            for c in sorted(nao_lidos, key=lambda c: c.numero)
            if em_duvida(c)
        ],
        ultimo_no_app=leitura.ultimo_no_app,
        faltando=[schemas.Faixa(de=de, ate=ate) for de, ate in leitura.faltando],
        completa=leitura.completa,
        total_no_original=leitura.total_no_original,
        ultimo_lancado=leitura.ultimo_lancado,
        ultimo_de=leitura.ultimo_de,
        faltam_no_site=leitura.faltam_no_site,
        em_portugues=leitura.em_portugues,
        para_trazer=leitura.para_trazer,
        trancados=leitura.trancados,
        faltam_ler=len(nao_lidos) + sum(ate - de + 1 for de, ate in leitura.faltando) + (leitura.faltam_no_site or 0),
        novidade=schemas.Faixa(de=leitura.novidade[0], ate=leitura.novidade[1]) if leitura.novidade else None,
        perguntar=leitura.perguntar,
        site_url=obra.site_url,
        site_nome=meus_sites.nome_para_ela(obra) if obra.site_url else None,
        no_site=schemas.NoSiteOut(
            estado=visto["estado"],
            olhado_em=visto["em"],
            visto_em=visto["visto_em"],
            ultimo=max(visto["capitulos"], default=None),
        )
        if visto
        else None,
        catalogo=schemas.CatalogoOut(**no_catalogo) if no_catalogo else None,
    )


def _onde_buscar(obra: Obra) -> schemas.OndeBuscar | None:
    versoes = trazer.escolhida(obra)
    if not versoes or not suwayomi.instalado():
        return None
    return schemas.OndeBuscar(
        fonte=versoes[0].fonte,
        olhado_em=trazer.olhou_em(obra),
        em_portugues=max(lista.na_busca(obra, "pt"), default=None),
        em_ingles=max(lista.na_busca(obra, "en"), default=None),
    )


def obra_resumo(obra: Obra) -> schemas.ObraResumo:
    return schemas.ObraResumo(
        id=obra.id,
        titulo=obra.titulo,
        idioma_original=obra.idioma_original,
        criado_em=obra.criado_em,
        total_capitulos=len(obra.capitulos),
        capa_url=capa_da_obra_url(obra),
        capa_personalizada=_versao_do_arquivo(obra.capa_arquivo) is not None,
        nota=obra.nota,
        onde_buscar=_onde_buscar(obra),
        leitura=_leitura(obra),
    )


def _carregar_obra(db: Session, obra_id: int) -> Obra:
    obra = db.scalar(
        select(Obra)
        .where(Obra.id == obra_id)
        .options(selectinload(Obra.capitulos).selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        .execution_options(populate_existing=True)
    )
    if obra is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Obra não encontrada.")
    return obra


def _carregar_capitulo(db: Session, capitulo_id: int) -> Capitulo:
    capitulo = db.scalar(
        select(Capitulo)
        .where(Capitulo.id == capitulo_id)
        .options(
            selectinload(Capitulo.paginas).selectinload(Pagina.blocos),
            selectinload(Capitulo.obra).selectinload(Obra.capitulos),
        )
        .execution_options(populate_existing=True)
    )
    if capitulo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Capítulo não encontrado.")
    return capitulo


def buscar_no_catalogo(serie_id: int) -> Serie:
    try:
        return catalogo.buscar_para_ligar(serie_id)
    except CatalogoFora as erro:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(erro)) from erro


# ---------- Obras ----------

@router.get("/obras", response_model=list[schemas.ObraResumo])
def listar_obras(db: Session = Depends(get_db)):
    obras = db.scalars(
        select(Obra)
        .order_by(Obra.criado_em.desc(), Obra.id.desc())
        .options(selectinload(Obra.capitulos).selectinload(Capitulo.paginas))
    ).all()
    return [obra_resumo(obra) for obra in obras]


@router.post("/obras", response_model=schemas.ObraResumo, status_code=status.HTTP_201_CREATED)
def criar_obra(dados: schemas.ObraCriar, db: Session = Depends(get_db)):
    serie = buscar_no_catalogo(dados.serie_id) if dados.serie_id is not None else None  # antes de criar: pode falhar
    idioma = dados.idioma_original if "idioma_original" in dados.model_fields_set else lista.idioma_de_costume(db)
    obra = Obra(id=reservar_pasta(db), titulo=dados.titulo.strip(), idioma_original=idioma)
    if serie is not None:
        catalogo.ligar(obra, serie)
    db.add(obra)
    db.commit()
    return obra_resumo(_carregar_obra(db, obra.id))


@router.get("/obras/{obra_id}", response_model=schemas.ObraDetalhe)
def detalhar_obra(obra_id: int, db: Session = Depends(get_db)):
    obra = _carregar_obra(db, obra_id)
    return schemas.ObraDetalhe(
        **obra_resumo(obra).model_dump(),
        capitulos=[_capitulo_resumo(c) for c in obra.capitulos],
    )


@router.patch("/obras/{obra_id}", response_model=schemas.ObraResumo)
def atualizar_obra(obra_id: int, dados: schemas.ObraAtualizar, db: Session = Depends(get_db)):
    obra = _carregar_obra(db, obra_id)
    if dados.titulo is not None:
        obra.titulo = dados.titulo.strip()
    enviados = dados.model_fields_set
    for campo in ("idioma_original", "completa", "ultimo_lancado", "nota"):
        if campo in enviados:
            setattr(obra, campo, getattr(dados, campo))
    if "ultimo_lancado" in enviados:
        obra.catalogo_dizia = json.loads(obra.catalogo_json or "{}").get("ultimo")
        lista.nada_e_novidade(obra)  # foi ela quem disse
    if "site_url" in enviados:
        link = sites.colado(dados.site_url) if (dados.site_url or "").strip() else None
        if link is None and (dados.site_url or "").strip():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Isto não parece o link de um site.")
        meus_sites.por_na_obra(db, obra, link)
    if "situacao" in enviados:
        lista.escolher_situacao(db, obra, dados.situacao)
    db.commit()
    if "site_url" in enviados and obra.site_url:
        no_site.comecar(obra_id=obra.id)
    return obra_resumo(obra)


FORMATOS_DE_CAPA = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp", "GIF": ".gif", "BMP": ".bmp"}
TAMANHO_MAXIMO_DA_CAPA = 25 * 1024 * 1024


def _servir_imagem(arquivo: str | Path | None) -> FileResponse:
    caminho = DATA_DIR / arquivo if arquivo else None
    if caminho is None or not caminho.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esta capa não existe.")
    return FileResponse(
        caminho,
        media_type=TIPOS_DE_IMAGEM.get(caminho.suffix.lower(), "application/octet-stream"),
        headers={"Cache-Control": "private, max-age=31536000"},  # a URL muda quando a capa muda
    )


@router.get("/obras/{obra_id}/capa")
def capa_da_obra(obra_id: int, db: Session = Depends(get_db)):
    obra = db.get(Obra, obra_id)
    if obra is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Obra não encontrada.")
    return _servir_imagem(capas.arquivo_da_obra(obra))


@router.post("/obras/{obra_id}/capa", response_model=schemas.ObraResumo)
def trocar_capa_da_obra(obra_id: int, arquivo: UploadFile = File(...), db: Session = Depends(get_db)):
    """A capa escolhida pela usuária (PNG, JPEG, WEBP, GIF ou BMP). Guarda os bytes como vieram."""
    obra = _carregar_obra(db, obra_id)
    dados = arquivo.file.read(TAMANHO_MAXIMO_DA_CAPA + 1)
    if len(dados) > TAMANHO_MAXIMO_DA_CAPA:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Essa imagem é grande demais (máximo 25 MB).")
    try:
        with Image.open(io.BytesIO(dados)) as imagem:
            formato = imagem.format
            imagem.verify()
    except Exception as erro:  # noqa: BLE001
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Não consegui abrir esse arquivo como imagem."
        ) from erro
    if formato not in FORMATOS_DE_CAPA:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Use uma imagem PNG, JPEG, WEBP, GIF ou BMP."
        )
    pasta = pasta_obra(obra_id)
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"capa{FORMATOS_DE_CAPA[formato]}"
    destino.write_bytes(dados)
    antiga = DATA_DIR / obra.capa_arquivo if obra.capa_arquivo else None
    if antiga is not None and antiga != destino:
        antiga.unlink(missing_ok=True)
    obra.capa_arquivo = destino.relative_to(DATA_DIR).as_posix()
    db.commit()
    return obra_resumo(obra)


@router.delete("/obras/{obra_id}/capa", response_model=schemas.ObraResumo)
def voltar_capa_original(obra_id: int, db: Session = Depends(get_db)):
    """Tira a capa escolhida: volta a ser a original (ver services/capas.py)."""
    obra = _carregar_obra(db, obra_id)
    if obra.capa_arquivo:
        (DATA_DIR / obra.capa_arquivo).unlink(missing_ok=True)
        obra.capa_arquivo = None
        db.commit()
    return obra_resumo(obra)


def _guardar_antes_de_apagar(obra_id: int, capitulo_id: int | None = None) -> schemas.Apagou:
    try:
        return schemas.Apagou(apagado_id=apagados.guardar(obra_id, capitulo_id))
    except (OSError, sqlite3.Error) as erro:
        raise HTTPException(
            status.HTTP_507_INSUFFICIENT_STORAGE,
            "Não consegui guardar uma cópia antes de apagar (o disco pode estar cheio). Nada foi apagado.",
        ) from erro


@router.delete("/obras/{obra_id}", response_model=schemas.Apagou)
def apagar_obra(obra_id: int, manter_na_lista: bool = False, db: Session = Depends(get_db)):
    """Sai da biblioteca e fica guardada por um tempo (ver services/apagados.py). Com `manter_na_lista`, só os capítulos
    saem: a obra continua na lista de leitura."""
    obra = _carregar_obra(db, obra_id)
    guardada = _guardar_antes_de_apagar(obra_id)
    capa = capas.arquivo_da_obra(obra)
    lista.vao_sair(db, obra, obra.capitulos)
    if manter_na_lista:
        obra.lido_ate = lista.lido_ate(obra)  # o palpite vem dos capítulos
        if not obra.capa_arquivo and capa is not None and capa != capas.original(obra):  # era a de um capítulo
            obra.capa_arquivo = shutil.copy2(capa, pasta_obra(obra_id) / capa.name).relative_to(DATA_DIR).as_posix()
        for capitulo in list(obra.capitulos):
            db.delete(capitulo)
    else:
        diario.guardar_capa(db, obra, capa)
        db.delete(obra)
    db.commit()
    if not manter_na_lista:
        pasta_automatica.tirar_pasta_vazia(obra)
    return guardada


# ---------- Capítulos ----------

@router.post(
    "/obras/{obra_id}/capitulos",
    response_model=schemas.CapituloResumo,
    status_code=status.HTTP_201_CREATED,
)
def importar_capitulo(
    obra_id: int,
    arquivos: list[UploadFile] = File(...),
    numero: float | None = Form(None),
    titulo: str | None = Form(None),
    em_portugues: bool = Form(False),
    db: Session = Depends(get_db),
):
    """Importa um capítulo a partir de um CBZ/ZIP/PDF ou de várias imagens (ou uma pasta).

    Para pastas, envie cada imagem com o caminho relativo como nome do arquivo,
    para que a ordem das páginas seja preservada. O que já está em português (`em_portugues`) vai sozinho para a fila, só para
    perder os anúncios do grupo de tradução.
    """
    _carregar_obra(db, obra_id)
    try:
        verificar_numero_livre(db, obra_id, numero)
        extraido = extrair_paginas([(a.filename or "", a.file) for a in arquivos])
        capitulo_id = salvar_capitulo(db, obra_id, numero, titulo, extraido, em_portugues)
    except NumeroRepetido as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro
    except ErroImportacao as erro:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(erro)) from erro
    return _capitulo_resumo(_carregar_capitulo(db, capitulo_id))


@router.post(
    "/obras/{obra_id}/capitulos/url",
    response_model=schemas.TarefaCriada,
    status_code=status.HTTP_202_ACCEPTED,
)
def importar_capitulo_por_link(obra_id: int, dados: schemas.ImportarPorLink, db: Session = Depends(get_db)):
    """Começa a baixar um capítulo a partir de links. Acompanhe por GET /api/tarefas/{tarefa_id}."""
    _carregar_obra(db, obra_id)
    try:
        verificar_numero_livre(db, obra_id, dados.numero)
        urls = download_url._validar_urls(dados.urls)
    except NumeroRepetido as erro:
        raise HTTPException(status.HTTP_409_CONFLICT, str(erro)) from erro
    except ErroImportacao as erro:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(erro)) from erro

    def trabalho(tarefa_id: str) -> None:
        def ao_progredir(etapa: str, feito: int, total: int | None) -> None:
            tarefas.atualizar(tarefa_id, etapa=etapa, feito=feito, total=total)

        extraido, aviso = download_url.baixar_paginas(urls, ao_progredir)
        tarefas.atualizar(tarefa_id, etapa="Guardando as páginas na biblioteca…")
        with SessionLocal() as sessao:
            obra = sessao.get(Obra, obra_id)
            if obra is not None and not obra.site_url:
                meus_sites.por_na_obra(sessao, obra, sites.pagina_da_obra(urls[0]))
            try:
                capitulo_id = salvar_capitulo(sessao, obra_id, dados.numero, dados.titulo, extraido, dados.em_portugues)
            except NumeroRepetido as erro:
                raise ErroImportacao(str(erro)) from erro
        tarefas.atualizar(
            tarefa_id,
            estado="concluida",
            etapa=f"Pronto! {plural(len(extraido.paginas), 'página importada', 'páginas importadas')}.",
            feito=len(extraido.paginas),
            total=len(extraido.paginas),
            capitulo_id=capitulo_id,
            aviso=aviso,
        )

    return schemas.TarefaCriada(tarefa_id=tarefas.iniciar(trabalho))


@router.get("/tarefas/{tarefa_id}", response_model=schemas.TarefaOut)
def consultar_tarefa(tarefa_id: str):
    tarefa = tarefas.obter(tarefa_id)
    if tarefa is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tarefa não encontrada.")
    return tarefa


@router.get("/capitulos/{capitulo_id}", response_model=schemas.CapituloDetalhe)
def detalhar_capitulo(capitulo_id: int, db: Session = Depends(get_db)):
    capitulo = _carregar_capitulo(db, capitulo_id)
    irmaos = capitulo.obra.capitulos  # já ordenados por número
    posicao = next(i for i, c in enumerate(irmaos) if c.id == capitulo.id)
    sites = sites_do_capitulo(capitulo)
    return schemas.CapituloDetalhe(
        **_capitulo_resumo(capitulo).model_dump(),
        obra_id=capitulo.obra_id,
        obra_titulo=capitulo.obra.titulo,
        paginas=[pagina_out(p, sites) for p in paginas_da_historia(capitulo)],
        paginas_propaganda=sum(1 for p in capitulo.paginas if p.propaganda),
        capitulo_anterior_id=irmaos[posicao - 1].id if posicao > 0 else None,
        proximo_capitulo_id=irmaos[posicao + 1].id if posicao + 1 < len(irmaos) else None,
    )


@router.patch("/capitulos/{capitulo_id}", response_model=schemas.CapituloResumo)
def atualizar_capitulo(capitulo_id: int, dados: schemas.CapituloAtualizar, db: Session = Depends(get_db)):
    """Corrige o número (ou o título) de um capítulo importado com o número errado, e se ele já está em português. Os
    arquivos ficam na pasta pelo id, então nada muda no disco."""
    capitulo = _carregar_capitulo(db, capitulo_id)
    mudou_o_idioma = dados.em_portugues is not None and dados.em_portugues != bool(capitulo.em_portugues)
    if mudou_o_idioma and tarefas.capitulo_ocupado(capitulo_id):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Este capítulo está sendo processado. Espere terminar e tente de novo."
        )
    if dados.numero is not None and dados.numero != capitulo.numero:
        if any(c.numero == dados.numero for c in capitulo.obra.capitulos if c.id != capitulo.id):
            raise HTTPException(
                status.HTTP_409_CONFLICT, f"Já existe o capítulo {dados.numero:g} nesta obra."
            )
        capitulo.numero = dados.numero
    if "titulo" in dados.model_fields_set:
        capitulo.titulo = (dados.titulo or "").strip() or None
    db.commit()
    if mudou_o_idioma:
        ja_em_portugues.mudar(capitulo_id, dados.em_portugues)
    return _capitulo_resumo(_carregar_capitulo(db, capitulo_id))


@router.put("/capitulos/{capitulo_id}/paginas", response_model=schemas.CapituloDetalhe)
def mudar_ordem_das_paginas(capitulo_id: int, dados: schemas.OrdemDasPaginas, db: Session = Depends(get_db)):
    """Põe as páginas em outra ordem (arquivo importado com páginas embaralhadas). As que não são da história
    continuam no lugar delas."""
    capitulo = _carregar_capitulo(db, capitulo_id)
    paginas = paginas_da_historia(capitulo)
    hoje = [p.id for p in paginas]
    if sorted(dados.pagina_ids) != sorted(hoje):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "As páginas deste capítulo mudaram enquanto você organizava.",
        )
    ordem_paginas.por_em_ordem(paginas, [hoje.index(id_) for id_ in dados.pagina_ids])
    capitulo.ordem_json = json.dumps({"estado": "dela"})
    db.commit()
    return detalhar_capitulo(capitulo_id, db)


@router.get("/capitulos/{capitulo_id}/capa")
def capa_do_capitulo(capitulo_id: int, db: Session = Depends(get_db)):
    capitulo = db.get(Capitulo, capitulo_id)
    if capitulo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Capítulo não encontrado.")
    return _servir_imagem(capitulo.capa_arquivo)


@router.delete("/capitulos/{capitulo_id}", response_model=schemas.Apagou)
def apagar_capitulo(capitulo_id: int, db: Session = Depends(get_db)):
    """Sai da biblioteca e fica guardado por um tempo (ver services/apagados.py)."""
    capitulo = _carregar_capitulo(db, capitulo_id)
    guardado = _guardar_antes_de_apagar(capitulo.obra_id, capitulo_id)
    lista.vao_sair(db, capitulo.obra, [capitulo])
    db.delete(capitulo)
    db.commit()
    return guardado


# ---------- Páginas ----------

@router.get("/paginas/{pagina_id}/imagem")
def imagem_da_pagina(
    pagina_id: int,
    versao: Literal["original", "limpa", "traduzida"] = "original",
    db: Session = Depends(get_db),
):
    """A imagem da página.

    `versao=limpa`: sem o texto original (ou o próprio original, se não havia nada para apagar).
    `versao=traduzida`: com a tradução nos balões (ou a limpa, se não havia tradução para colocar).
    """
    pagina = db.get(Pagina, pagina_id)
    if pagina is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Página não encontrada.")
    if versao == "limpa" and pagina.limpeza_feita_em is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esta página ainda não foi limpa.")
    if versao == "traduzida" and pagina.insercao_feita_em is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "A tradução ainda não foi colocada nesta página.")
    arquivo = pagina.arquivo
    if versao == "traduzida" and pagina.arquivo_traduzido:
        arquivo = pagina.arquivo_traduzido
    elif versao in ("limpa", "traduzida") and pagina.arquivo_limpo:
        arquivo = pagina.arquivo_limpo
    caminho = DATA_DIR / arquivo
    if not caminho.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "O arquivo da página sumiu do disco.")
    return FileResponse(
        caminho,
        # Tipo explícito: o Windows nem sempre conhece formatos como WEBP.
        media_type=TIPOS_DE_IMAGEM.get(caminho.suffix.lower(), "application/octet-stream"),
        headers={"Cache-Control": "private, max-age=86400"},
    )


LARGURA_DA_MINIATURA = 240


@router.get("/paginas/{pagina_id}/miniatura")
def miniatura_da_pagina(pagina_id: int, db: Session = Depends(get_db)):
    """A página pequena, na versão mais pronta (a mesma do leitor). De uma tira alta, só o começo."""
    pagina = db.get(Pagina, pagina_id)
    if pagina is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Página não encontrada.")
    caminhos = [DATA_DIR / arquivo_da_pagina(pagina), DATA_DIR / pagina.arquivo]
    caminho = next((c for c in caminhos if c.is_file()), None)
    if caminho is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "O arquivo da página sumiu do disco.")
    with Image.open(caminho) as imagem:
        imagem.draft("RGB", (2 * LARGURA_DA_MINIATURA, 3 * LARGURA_DA_MINIATURA))  # JPEG abre já menor
        largura, altura = imagem.size
        pequena = imagem.crop((0, 0, largura, min(altura, round(1.5 * largura)))).convert("RGB")
    pequena.thumbnail((LARGURA_DA_MINIATURA, 2 * LARGURA_DA_MINIATURA))
    saida = io.BytesIO()
    pequena.save(saida, format="JPEG", quality=82)
    return Response(saida.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})

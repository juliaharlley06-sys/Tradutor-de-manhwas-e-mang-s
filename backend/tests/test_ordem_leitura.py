"""A ordem de leitura dos textos (pipeline/ordem_leitura.py): o mangá, também em inglês, é lido da direita para a
esquerda."""

from types import SimpleNamespace

import numpy as np
from PIL import Image

from app.core.config import DATA_DIR
from app.core.db import Base, SessionLocal, engine, migrar
from app.models.tabelas import Bloco, Capitulo, Obra, Pagina
from app.pipeline.ordem_leitura import e_manga, ordenar
from app.services import configuracoes

LARGURA, ALTURA = 1280, 1808


def _texto(nome: str, x: int, y: int, largura: int = 160, altura: int = 120):
    return SimpleNamespace(nome=nome, x=x, y=y, largura=largura, altura=altura)


def test_reconhece_o_manga(tmp_path):
    def capitulo(*paginas):
        arquivos = [tmp_path / f"{n}.png" for n in range(len(paginas))]
        for arquivo, pagina in zip(arquivos, paginas):
            Image.fromarray(pagina).save(arquivo)
        return arquivos

    cinza = np.full((ALTURA, LARGURA, 3), 225, np.uint8)
    colorida = np.full((900, 700, 3), (200, 90, 60), np.uint8)
    assert e_manga(capitulo(colorida, cinza, cinza))  # a capa é colorida
    assert not e_manga(capitulo(colorida, colorida, cinza))  # manhwa cortado em páginas curtas
    assert not e_manga(capitulo(cinza, np.zeros((3000, 700, 3), np.uint8)))  # tiras
    assert not e_manga([tmp_path / "sumiu.png"]) and not e_manga([])


def test_da_direita_para_a_esquerda():
    textos = [
        _texto("D", 100, 700), _texto("B", 200, 130), _texto("A", 900, 100), _texto("C", 900, 500),  # o C começa mais acima
    ]
    assert "".join(t.nome for t in ordenar(textos, True)) == "ABCD"
    assert "".join(t.nome for t in ordenar(textos, False)) == "BACD"


def test_tira_de_manhwa_continua_de_cima_para_baixo():
    textos = [_texto("B", 600, 110), _texto("A", 100, 100), _texto("C", 100, 900), _texto("D", 600, 1040)]
    assert "".join(t.nome for t in ordenar(textos, False)) == "ABCD"


def test_os_capitulos_ja_lidos_ganham_a_ordem_nova():
    from app.services.manutencao import rever_textos_lidos

    Base.metadata.create_all(engine)
    migrar()
    (DATA_DIR / "ordem").mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (LARGURA, ALTURA), "white").save(DATA_DIR / "ordem/1.png")
    with SessionLocal() as db:
        obra = Obra(titulo="Mangá em inglês", idioma_original="en")
        db.add(obra)
        db.flush()
        capitulo = Capitulo(obra_id=obra.id, numero=1)
        db.add(capitulo)
        db.flush()
        pagina = Pagina(capitulo_id=capitulo.id, ordem=1, arquivo="ordem/1.png", largura=LARGURA, altura=ALTURA)
        tira = Pagina(capitulo_id=capitulo.id, ordem=2, arquivo="ordem/tira.png", largura=800, altura=9000)
        db.add_all([pagina, tira])
        db.flush()
        for p in (pagina, tira):
            db.add_all(
                Bloco(pagina_id=p.id, ordem=n, x=x, y=y, largura=160, altura=120, texto_original=t, confianca=0.9, vertical=False, linhas_json="[]")
                for n, (t, x, y) in enumerate((("left", 300, 80), ("right", 900, 120)), start=1)
            )
        db.commit()
        ids = pagina.id, tira.id

    def ordem(pagina_id):
        with SessionLocal() as db:
            return [b.texto_original for b in db.get(Pagina, pagina_id).blocos]

    configuracoes._gravar({})
    rever_textos_lidos()
    assert ordem(ids[0]) == ["right", "left"] and ordem(ids[1]) == ["left", "right"]

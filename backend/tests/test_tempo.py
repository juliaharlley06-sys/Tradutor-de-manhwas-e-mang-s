"""Tempo estimado para processar um capítulo e a fila (medido neste computador)."""

from datetime import datetime

import pytest

from app.core.db import Base, SessionLocal, engine, migrar
from app.models.tabelas import Bloco, Capitulo, Obra, Pagina
from app.pipeline import ia_local
from app.pipeline.ocr import REGRA_LEITURA
from app.services import configuracoes, fila, tempo


@pytest.fixture(autouse=True)
def configuracao_limpa():
    Base.metadata.create_all(engine)  # quando este arquivo roda sozinho
    migrar()
    configuracoes._gravar({"motor_traducao": "local"})
    tempo._guardado = None
    yield
    configuracoes._gravar({})
    tempo._guardado = None


def _capitulo(db, lido=False, pronto=False) -> Capitulo:
    obra = Obra(titulo="Tempo", idioma_original="en")
    db.add(obra)
    db.flush()
    capitulo = Capitulo(obra_id=obra.id, numero=1)
    db.add(capitulo)
    db.flush()
    agora = datetime.now()
    for ordem in (1, 2):  # 2 tiras de 800×2500 = 4 megapixels
        pagina = Pagina(capitulo_id=capitulo.id, ordem=ordem, arquivo=f"{ordem}.png", largura=800, altura=2500,
                        ocr_feito_em=agora if lido or pronto else None, regra_leitura=REGRA_LEITURA if lido or pronto else 0,
                        limpeza_feita_em=agora if pronto else None, insercao_feita_em=agora if pronto else None)
        db.add(pagina)
        db.flush()
        if lido or pronto:
            for n in range(3):
                db.add(Bloco(pagina_id=pagina.id, ordem=n, texto_original="HELLO THERE.", x=0, y=0, largura=5,
                             altura=5, confianca=0.95, vertical=False, traducao="OLÁ." if pronto else None,
                             motor_traducao=ia_local.MARCA if pronto else None))
    db.commit()
    db.refresh(capitulo)
    return capitulo


def test_estimativa_pelo_que_falta():
    r, i = tempo.REFERENCIA, tempo.INICIO
    with SessionLocal() as db:
        novo = _capitulo(db)
        assert tempo.pendente(novo) == pytest.approx(
            {"leitura": 4.0, "traducao": 4.0 * r["textos_por_mp"], "limpeza": 4.0, "insercao": 4.0, "novas": 4.0}
        )
        esperado = (i["leitura"] + 4 * r["leitura"] + i[tempo._GRATUITO] + 4 * r["textos_por_mp"] * r[tempo._GRATUITO]
                    + i["limpeza"] + 4 * r["limpeza"] + i["insercao"] + 4 * r["insercao"])
        assert tempo.segundos_estimados(novo) == round(esperado)
        assert tempo.segundos_estimados(novo, "claude") < tempo.segundos_estimados(novo, "local")

        lido = _capitulo(db, lido=True)
        assert tempo.pendente(lido)["leitura"] == 0 and tempo.pendente(lido)["traducao"] == 6  # textos de verdade

        pronto = _capitulo(db, pronto=True)
        assert tempo.segundos_estimados(pronto) == 0

        # Página de mangá lida antes de a leitura melhorar: é lida de novo (duas vezes), e muda inteira.
        for pagina in pronto.paginas:
            pagina.regra_leitura, pagina.largura, pagina.altura = 0, 1000, 2000
        assert tempo.pendente(pronto) == pytest.approx(
            {"leitura": 4.0 * tempo.LEITURA_DUPLA, "traducao": 6, "limpeza": 4.0, "insercao": 4.0, "novas": 0}
        )


def test_medidas_viram_media_e_mudam_a_estimativa(monkeypatch):
    comum = tempo.CAPITULO_COMUM
    tempo.registrar("limpeza", 2.0, comum)
    primeira = tempo.REFERENCIA["limpeza"] * 0.7 + 2.0 * 0.3
    assert configuracoes.tempos_medidos()["limpeza"] == pytest.approx(primeira)
    tempo.registrar("limpeza", 4.0, comum * 5)  # um capítulo enorme não pesa mais que um comum…
    segunda = primeira * 0.7 + 4.0 * 0.3
    assert tempo.taxas()["limpeza"] == pytest.approx(segunda)
    tempo.registrar("limpeza", 40.0, comum / 10)  # …e um pequeno pesa menos
    assert tempo.taxas()["limpeza"] == pytest.approx(segunda * 0.97 + 40.0 * 0.03, abs=1e-3)

    # medir: tira o tempo fixo de começar e divide pelo trabalho
    relogio = [100.0]
    monkeypatch.setattr(tempo.time, "monotonic", lambda: relogio[0])
    feito = []

    def etapa():
        feito.append(1)
        relogio[0] += tempo.INICIO["insercao"] + 8.0

    tempo.medir("insercao", "local", lambda: {"insercao": 4.0}, etapa)
    monkeypatch.undo()
    peso = 0.3 * 4.0 / comum
    esperado = tempo.REFERENCIA["insercao"] * (1 - peso) + 2.0 * peso
    assert feito == [1] and configuracoes.tempos_medidos()["insercao"] == pytest.approx(esperado, abs=1e-3)

    # sem trabalho, nada é medido
    tempo.medir("leitura", "local", lambda: {"leitura": 0.0}, lambda: None)
    assert "leitura" not in configuracoes.tempos_medidos()


def test_fila_soma_o_tempo_dos_capitulos(monkeypatch):
    monkeypatch.setattr(fila, "_garantir_trabalhador", lambda: None)  # não processa de verdade
    with SessionLocal() as db:
        ids = [_capitulo(db).id, _capitulo(db, lido=True).id]
    fila.adicionar(ids)
    try:
        estado = fila.estado()
        meus = [item for item in estado["itens"] if item["capitulo_id"] in ids]
        assert len(meus) == 2 and all(item["segundos_estimados"] > 0 for item in meus)
        assert estado["segundos_total"] == sum(item["segundos_estimados"] for item in estado["itens"])
        # A tela pergunta a cada 3 segundos: a conta de quem só espera não é refeita toda vez.
        contas = []
        monkeypatch.setattr(tempo, "segundos_estimados", lambda capitulo: contas.append(capitulo.id) or 7)
        assert fila.estado()["segundos_total"] == estado["segundos_total"] and not contas
        monkeypatch.setattr(fila, "_atual", {"capitulo_id": ids[0], "tarefa_id": None})
        fila.estado()
        assert contas == [ids[0]]  # a de quem está sendo processado, sim
        monkeypatch.setattr(fila, "_atual", None)
    finally:
        for capitulo_id in ids:
            fila.remover(capitulo_id)

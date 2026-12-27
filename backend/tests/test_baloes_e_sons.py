"""Erros achados num mangá japonês em inglês ("O vizinho da unidade 203…", traduzido pelo gratuito):

- balões encostados que viravam um texto só, com as linhas misturadas;
- japonês desenhado (título da capa, placas) traduzido, apagado e escrito com quadradinhos;
- termos errados aprendidos sozinhos pelo glossário ("Moving" → "Movendo", "Click" → "Clique em");
- sons desenhados virando frases ("CLICK" → "CLIQUE NELES.", "Ding dong" → "O quê?") e parênteses
  ou ponto final inventados ("Dash (Dash)", "SMA.").
"""

import json
from datetime import datetime

import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models.tabelas import Bloco, Capitulo, Obra, Pagina, Termo
from app.pipeline import falas_curtas, glossario_auto
from app.pipeline.conferencia import sem_parenteses_inventados, sem_ponto_inventado
from app.pipeline.limpeza import sera_apagado
from app.pipeline.marcas import ContextoDoCapitulo, de_outra_escrita
from app.pipeline.ocr import Linha, agrupar_em_blocos, separar_colunas
from app.services import configuracoes
from app.services.capitulos import precisa_traduzir, sites_do_capitulo


@pytest.fixture(autouse=True, scope="module")
def _banco():
    from app.core.db import Base, engine, migrar

    Base.metadata.create_all(engine)
    migrar()


def _linha(texto: str, x0: float, x1: float, y0: float, y1: float) -> Linha:
    return Linha(texto, 0.95, [[x0, y0], [x1, y0], [x1, y1], [x0, y1]])


# Linhas de verdade (posições do OCR) de balões encostados do capítulo.
DOIS_BALOES = [  # página 4: "Sus-picious people?" à esquerda, o aviso à direita
    _linha("You", 660, 721, 165, 199), _linha("Sus-", 478, 552, 189, 221),
    _linha("should", 639, 740, 194, 229), _linha("picious", 465, 565, 216, 254),
    _linha("probably be", 604, 771, 223, 262), _linha("people?", 455, 572, 245, 287),
    _linha("careful since", 596, 782, 256, 290), _linha("there's some", 595, 783, 282, 319),
    _linha("suspicious", 612, 765, 317, 348), _linha("people lurking", 589, 786, 343, 382),
    _linha("around the", 608, 769, 374, 408), _linha("neighbor-", 617, 760, 405, 439),
    _linha("hood.", 645, 729, 434, 466),
]
BALOES_GRUDADOS = [  # página 18: o OCR leu "away such a you wore" atravessando os dois balões
    _linha("why", 554, 629, 505, 548), _linha("would", 549, 634, 540, 572),
    _linha("you throw", 521, 667, 571, 605), _linha("Right,", 706, 799, 571, 607),
    _linha("away such a you wore", 501, 820, 598, 638), _linha("nice dress, that dress", 512, 831, 628, 665),
    _linha("that's", 543, 640, 658, 693), _linha("before.", 698, 805, 661, 696),
    _linha("a pity.", 545, 639, 687, 730),
]
EM_DIAGONAL = [  # página 36: a última linha do balão da direita passa por baixo do outro
    _linha("lick", 539, 608, 144, 206), _linha("I'd be", 391, 487, 162, 204),
    _linha("pressing", 366, 513, 195, 235), _linha("your head", 356, 523, 226, 265),
    _linha("against me", 348, 531, 254, 295), _linha("You", 555, 622, 286, 319),
    _linha("gently", 390, 497, 287, 326), _linha("know,", 540, 642, 314, 351),
    _linha("in my", 540, 633, 343, 383), _linha("fantasy", 515, 660, 372, 414),
]


def _textos(blocos) -> list[str]:
    return [b.texto for b in blocos]


def test_baloes_encostados_viram_dois_blocos():
    blocos = agrupar_em_blocos(DOIS_BALOES, "en")
    assert _textos(blocos) == [
        "Sus- picious people?",
        "You should probably be careful since there's some suspicious people lurking around the neighbor- hood.",
    ]


def test_linha_que_atravessa_os_baloes_e_cortada_entre_as_palavras():
    assert _textos(agrupar_em_blocos(BALOES_GRUDADOS, "en")) == [
        "why would you throw away such a nice dress, that's a pity.",
        "Right, you wore that dress before.",
    ]


def test_baloes_em_diagonal():
    assert _textos(agrupar_em_blocos(EM_DIAGONAL, "en")) == [
        "I'd be pressing your head against me gently",
        "lick You know, in my fantasy",
    ]


@pytest.mark.parametrize(
    "linhas",
    [
        # balão com o texto centralizado (linhas de larguras bem diferentes)
        [_linha("Hey,", 180, 220, 0, 30), _linha("what are you doing here", 100, 300, 32, 62),
         _linha("so", 190, 210, 64, 94), _linha("late at night?", 140, 260, 96, 126)],
        # narração alinhada à esquerda
        [_linha("THE NEXT MORNING,", 10, 200, 0, 30), _linha("I", 10, 20, 32, 62),
         _linha("WOKE UP ALONE IN THE ROOM", 10, 300, 64, 94), _linha("AGAIN.", 10, 80, 96, 126)],
        # uma linha que o OCR partiu em dois pedaços, numa fala de duas linhas
        [_linha("Hey,", 100, 150, 0, 30), _linha("by the way", 165, 280, 0, 30),
         _linha("did you", 120, 220, 32, 62), _linha("eat?", 150, 200, 64, 94)],
    ],
)
def test_um_balao_so_continua_um_bloco(linhas):
    assert len(separar_colunas(linhas)) == 1


# ---------- Japonês desenhado numa obra em inglês ----------

def test_texto_de_outra_escrita():
    assert de_outra_escrita("号 の隣人は 鍵束一", "en")
    assert de_outra_escrita("入居者様専用ゴミ置き", "en")
    assert not de_outra_escrita("R18 ADULT ONLY", "en")
    assert not de_outra_escrita("号 の隣人は", "ja")  # numa obra japonesa é o texto da história
    assert de_outra_escrita("쿵", "ja")
    assert not de_outra_escrita("...", "en")
    assert not de_outra_escrita("号の隣人は", None)


def test_texto_de_outra_escrita_fica_no_desenho_e_nao_e_traduzido():
    em_ingles = ContextoDoCapitulo((), "en")
    assert not sera_apagado(None, "号 の隣人は 鍵束一", 0.95, False, em_ingles)
    assert not precisa_traduzir("号 の隣人は 鍵束一", em_ingles)
    assert sera_apagado(True, "号 の隣人は 鍵束一", 0.95, False, em_ingles)  # a escolha dela vale
    assert sera_apagado(None, "Hello there", 0.95, False, em_ingles)
    em_japones = ContextoDoCapitulo((), "ja")
    assert sera_apagado(None, "号の隣人は", 0.95, False, em_japones)
    assert precisa_traduzir("号の隣人は", em_japones)
    # Os nomes de site continuam valendo (é o mesmo frozenset de antes).
    assert "ezmanga" in ContextoDoCapitulo({"ezmanga"}, "en")


def test_sites_do_capitulo_leva_o_idioma_da_obra():
    with SessionLocal() as db:
        obra = Obra(titulo="Idioma no contexto", idioma_original="en")
        db.add(obra)
        db.flush()
        capitulo = Capitulo(obra_id=obra.id, numero=1)
        db.add(capitulo)
        db.flush()
        assert sites_do_capitulo(capitulo).idioma == "en"
        db.rollback()


def test_letra_que_a_fonte_nao_tem_e_omitida_e_nao_vira_quadradinho():
    from app.pipeline.insercao import _qual_fonte, largura_do_texto

    assert _qual_fonte("号") is None
    assert _qual_fonte("の") is None
    assert _qual_fonte("a") == 0
    assert largura_do_texto("号の", 30) == 0


# ---------- Sons desenhados e o que o tradutor inventa ----------

@pytest.mark.parametrize(
    "original, traducao",
    [
        ("CLICK", "CLIC"),
        ("CLiCK CLiCK Click", "Clic clic clic"),
        ("Ding dong", "Ding-dong"),
        ("Woah", "Opa"),
        ("Ahaha", "Ahaha"),
        ("Yawn", "Bocejo"),
        ("THROW", "JOGA"),
        ("Dash", "Corre"),
        ("Beep beep", "Bip bip"),
        ("beep CLICK", "bip CLIC"),
        ("KNOCK KNOCK!", "TOC TOC!"),
        ("rustle....", "farfalha...."),
        ("Hey!", "Ei!"),
    ],
)
def test_sons_desenhados_tem_traducao_pronta(original, traducao):
    assert falas_curtas.traducao_pronta(original, "en") == traducao


def test_fala_comum_nao_vira_som():
    assert falas_curtas.traducao_pronta("Click the button", "en") is None
    assert falas_curtas.traducao_pronta("BRR BRR", "en") is None


def test_parenteses_e_ponto_inventados_saem():
    assert sem_parenteses_inventados("Dash", "Dash (Dash)") == "Dash"
    assert sem_parenteses_inventados("(sigh) fine", "(suspiro) tudo bem") == "(suspiro) tudo bem"
    assert sem_ponto_inventado("SMA", "SMA.") == "SMA"
    assert sem_ponto_inventado("welcome home, you've worked hard", "Bem-vindo de volta.") == "Bem-vindo de volta"
    assert sem_ponto_inventado("Hello.", "Olá.") == "Olá."
    assert sem_ponto_inventado("wait", "espera...") == "espera..."


# ---------- Glossário que aprende sozinho ----------

TEXTOS = [
    "No, it's just that I'm moving.",
    "This is the white Cat Moving Company customer's careline",
    "CLICK", "CLiCK CLiCK Click", "Flap", "Beep beep",
    "The Grim Reaper came for him.", "Only the grim reaper knows.",
    "You drink tea gifted by a stalker...?!", "Miss Stalker gifted me some tea.",
]


@pytest.mark.parametrize("termo", ["Moving", "Click", "Strip", "Timing", "Fwin Twin", "Yabai Soggy Loaf", "Flap", "Aaa"])
def test_termo_recusado(termo):
    assert not glossario_auto.termo_aceitavel(termo, TEXTOS)


@pytest.mark.parametrize("termo", ["Grim Reaper", "Stalker"])
def test_termo_aceito(termo):
    assert glossario_auto.termo_aceitavel(termo, TEXTOS)


@pytest.mark.parametrize(
    "termo, traducao, aceita",
    [
        ("Grim Reaper", "Ceifador", True),
        ("Stalker", "perseguidor", True),
        ("Sneak", "Se esgueirar", False),
        ("Click", "Clique em", False),
        ("Moving", "Movendo", False),
        ("Fwin Twin", "Gémeo Fwin", False),
    ],
)
def test_traducao_do_termo(termo, traducao, aceita):
    assert glossario_auto.traducao_aceitavel(termo, traducao) is aceita


def test_nome_que_fica_igual_nao_e_termo_ruim():
    assert not glossario_auto.termo_automatico_ruim("Hehe", "Hehe", TEXTOS)
    assert not glossario_auto.termo_automatico_ruim("Eliza", "Eliza", TEXTOS)
    assert glossario_auto.termo_automatico_ruim("Moving", "Movendo", TEXTOS)


# ---------- Ajustes nos capítulos já feitos ----------

def _caixa_json(linhas: list[Linha]) -> str:
    return json.dumps([{"texto": l.texto, "confianca": l.confianca, "caixa": l.caixa} for l in linhas])


def test_capitulo_ja_feito_e_consertado_ao_abrir_o_app():
    from app.services.manutencao import REGRA_TEXTOS, rever_textos_lidos, tirar_termos_automaticos_ruins

    agora = datetime.now()
    with SessionLocal() as db:
        obra = Obra(titulo="O vizinho (teste)", idioma_original="en")
        db.add(obra)
        db.flush()
        capitulo = Capitulo(obra_id=obra.id, numero=1)
        db.add(capitulo)
        db.flush()
        paginas = [
            Pagina(capitulo_id=capitulo.id, ordem=i, arquivo=f"{i}.png", largura=1280, altura=1808,
                   ocr_feito_em=agora, limpeza_feita_em=agora, insercao_feita_em=agora)
            for i in (1, 2, 3)
        ]
        db.add_all(paginas)
        db.flush()

        def bloco(pagina: Pagina, ordem: int, texto: str, traducao: str, linhas=None, **extra) -> Bloco:
            return Bloco(pagina_id=pagina.id, ordem=ordem, x=0, y=0, largura=10, altura=10, confianca=0.95,
                         vertical=False, texto_original=texto, traducao=traducao, motor_traducao="local",
                         linhas_json=_caixa_json(linhas or []), **extra)

        grudado = " ".join(l.texto for l in DOIS_BALOES)
        db.add_all([
            Termo(obra_id=obra.id, original="Moving", traducao="Movendo", origem="auto"),
            Termo(obra_id=obra.id, original="Hehe", traducao="Hehe", origem="auto"),
            bloco(paginas[0], 1, grudado, "Você suspeito- deve ser pious…", DOIS_BALOES),
            bloco(paginas[0], 2, "Hey, by the way", "A propósito..."),
            bloco(paginas[1], 1, "号 の隣人は 鍵束一", "号 の隣人は 鍵束一 (o número do vizinho)"),
            bloco(paginas[1], 2, "Ding dong", "O quê?"),
            bloco(paginas[1], 3, "Dash", "Dash (Dash)"),
            bloco(paginas[2], 1, "No, it's just that I'm moving.", "Não, é só que sou Movendo."),
            bloco(paginas[2], 2, "CLICK", "CLIQUE NELES.", traducao_editada=True),  # corrigida à mão
        ])
        db.commit()
        capitulo_id = capitulo.id
        ids = [p.id for p in paginas]

    configuracoes._gravar({})
    assert tirar_termos_automaticos_ruins() == [capitulo_id]
    assert capitulo_id in rever_textos_lidos()
    assert configuracoes.versao_feita("textos") == REGRA_TEXTOS
    assert rever_textos_lidos() == []  # uma vez só

    with SessionLocal() as db:
        assert [t.original for t in db.scalars(select(Termo).join(Obra).where(Obra.titulo == "O vizinho (teste)"))] == ["Hehe"]
        um, dois, tres = (db.get(Pagina, i) for i in ids)
        assert {(b.texto_original, b.traducao) for b in um.blocos} == {
            ("Sus- picious people?", None),
            ("You should probably be careful since there's some suspicious people lurking around the neighbor- hood.", None),
            ("Hey, by the way", "A propósito..."),
        }
        assert sorted(b.ordem for b in um.blocos) == [1, 2, 3]
        assert um.insercao_desatualizada and not um.limpeza_desatualizada  # a área apagada é a mesma
        assert [b.traducao for b in sorted(dois.blocos, key=lambda b: b.ordem)] == [None, "Ding-dong", "Corre"]
        assert dois.limpeza_desatualizada  # o japonês volta ao desenho
        assert [b.traducao for b in sorted(tres.blocos, key=lambda b: b.ordem)] == [None, "CLIQUE NELES."]

"""Erros achados num mangá japonês em inglês ("O vizinho da unidade 203…", traduzido pelo gratuito):

- balões encostados que viravam um texto só, com as linhas misturadas;
- japonês desenhado (título da capa, placas) traduzido, apagado e escrito com quadradinhos;
- sons desenhados virando frases ("CLICK" → "CLIQUE NELES.", "Ding dong" → "O quê?") e parênteses
  ou ponto final inventados ("Dash (Dash)", "SMA.").
"""

import json
import math
from datetime import datetime

import pytest

from app.core.db import SessionLocal
from app.models.tabelas import Bloco, Capitulo, Obra, Pagina
from app.pipeline import falas_curtas
from app.pipeline.conferencia import sem_parenteses_inventados, sem_ponto_inventado
from app.pipeline.limpeza import sera_apagado
from app.pipeline.marcas import ContextoDoCapitulo, de_outra_escrita
from app.pipeline.ocr import Linha, agrupar_em_blocos, separar_baloes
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
    """O som desenhado lá em cima só se ligava à fala pelo balão vizinho: separados os balões, ele sai sozinho."""
    assert _textos(agrupar_em_blocos(EM_DIAGONAL, "en")) == [
        "I'd be pressing your head against me gently",
        "lick",
        "You know, in my fantasy",
    ]


def _torta(texto: str, x: float, y: float, largura: float, altura: float, graus: float) -> Linha:
    """Uma linha inclinada, a partir do canto de cima à esquerda."""
    cos, sen = math.cos(math.radians(graus)), math.sin(math.radians(graus))
    cantos = [(0, 0), (largura, 0), (largura, altura), (0, altura)]
    return Linha(texto, 0.95, [[x + a * cos - b * sen, y + a * sen + b * cos] for a, b in cantos])


@pytest.mark.parametrize(
    ("linhas", "esperado"),
    [
        # os dois lados de um balão só (página real: "Condom ...?" em cima, à direita)
        ([_linha("Sorry,", 1053, 1163, 219, 253), _linha("I don't", 935, 1040, 251, 293), _linha("have", 945, 1029, 288, 323),
          _linha("those", 940, 1036, 316, 352), _linha("things.", 934, 1041, 344, 387)],
         {"Sorry,", "I don't have those things."}),
        # um som ao lado da fala, no meio das linhas dela
        ([_linha("THANK", 100, 200, 0, 30), _linha("YOU SO MUCH", 80, 220, 30, 60), _linha("EXHALE", 235, 300, 32, 60),
          _linha("FOR THAT!", 95, 205, 60, 90)],
         {"THANK YOU SO MUCH FOR THAT!", "EXHALE"}),
        # texto solto no pé de um balão (página real): tem largura em comum, mas em outro eixo
        ([_linha("I PACKED A LOT", 766, 868, 806, 822), _linha("OF SNACKS EARLIER", 754, 882, 822, 838),
          _linha("DURING PRACTICE IN CASE", 735, 901, 836, 852), _linha("MY BLOOD SUGAR", 762, 874, 851, 867),
          _linha("DROPPED.", 784, 850, 866, 882), _linha("YOU HAVE TO", 855, 931, 891, 908),
          _linha("EAT WELL WHEN YOU", 836, 950, 907, 924), _linha("EXERCISE", 862, 924, 925, 941)],
         {"I PACKED A LOT OF SNACKS EARLIER DURING PRACTICE IN CASE MY BLOOD SUGAR DROPPED.",
          "YOU HAVE TO EAT WELL WHEN YOU EXERCISE"}),
        # um aviso torto em cima da fala
        ([_linha("AH... WELL THIS", 100, 230, 60, 84), _linha("TIME AROUND, I", 102, 228, 84, 108), _torta("COUGHS", 60, 20, 80, 24, 18),
          _torta("SOFTLY", 58, 42, 72, 24, 17), _linha("GOT SICK...", 115, 215, 108, 132)],
         {"AH... WELL THIS TIME AROUND, I GOT SICK...", "COUGHS SOFTLY"}),
    ],
)
def test_textos_diferentes_que_a_distancia_juntou(linhas, esperado):
    assert set(_textos(agrupar_em_blocos(linhas, "en"))) == esperado


def _rabisco(texto: str, x0: float, x1: float, y0: float, y1: float, confianca: float) -> Linha:
    return Linha(texto, confianca, _linha(texto, x0, x1, y0, y1).caixa)


@pytest.mark.parametrize(
    ("linhas", "esperado"),
    [
        # o mesmo som duas vezes, quase encostado: cada um fica no seu lugar, com a sua inclinação
        ([_torta("RUB", 100, 100, 60, 30, -20), _torta("RUB", 130, 135, 60, 30, -20)], ["RUB", "RUB"]),
        ([_linha("INHALE", 100, 190, 0, 28), _linha("EXHALE", 104, 196, 34, 62)], ["EXHALE", "INHALE"]),
        ([_linha("Gasp", 60, 120, 0, 28), _linha("OHHH!", 70, 170, 26, 56)], ["Gasp", "OHHH!"]),
        # em volta de uma fala: repetido, ou com outra letra
        ([_linha("SNEER", 120, 180, 0, 22), _linha("LOOK AT", 100, 200, 24, 48), _linha("THAT GUY", 98, 205, 48, 72),
          _linha("SNEER", 122, 182, 74, 96)], ["LOOK AT THAT GUY", "SNEER", "SNEER"]),
        ([_linha("Haa", 60, 97, 2, 24), _linha("I LOVE", 100, 180, 0, 24), _linha("YOU SO MUCH", 80, 210, 24, 48)],
         ["Haa", "I LOVE YOU SO MUCH"]),
        # um coração lido como "B" e japonês desenhado, encostados na fala
        ([_linha("I LOVE", 100, 180, 0, 24), _linha("YOU", 115, 165, 24, 48), _rabisco("B", 131, 149, 50, 70, 0.55)], ["B", "I LOVE YOU"]),
        ([_linha("I LOVE", 100, 180, 0, 24), _linha("YOU", 115, 165, 24, 48), _linha("ドキ", 118, 162, 50, 74)], ["I LOVE YOU", "ドキ"]),
        # cada um para um lado
        ([_torta("LOVE", 100, 100, 54, 30, 25), _torta("HATE", 95, 160, 54, 30, -25)], ["HATE", "LOVE"]),
        # duas falas tortas longe uma da outra: só os retângulos em volta delas se encostam
        ([_torta("ARE YOU ALRIGHT?", 100, 100, 260, 28, 30), _torta("I AM FINE NOW", 55, 178, 200, 28, 30)],
         ["ARE YOU ALRIGHT?", "I AM FINE NOW"]),
    ],
)
def test_o_que_nao_e_da_fala_sai_dela(linhas, esperado):
    assert sorted(_textos(agrupar_em_blocos(linhas, "en"))) == esperado


@pytest.mark.parametrize(
    ("linhas", "esperado"),
    [
        # letra que balança: o leitor pega palavra por palavra (página real: saía "look The Tristan's Marquis")
        ([_linha("look", 356, 448, 148, 208), _linha("The", 277, 357, 154, 203), _linha("Tristan's", 371, 556, 191, 244),
          _linha("Marquis", 210, 369, 193, 243), _linha("as he gazes at his", 184, 581, 236, 280)],
         "The look Marquis Tristan's as he gazes at his"),
        ([_linha("TIME", 100, 160, 0, 30), _linha("TO", 92, 130, 36, 64), _linha("BE", 120, 160, 32, 62)], "TIME TO BE"),
        # duas linhas da mesma fala, tortas
        ([_torta("ARE YOU", 100, 100, 130, 28, 30), _torta("ALRIGHT?", 85, 126, 130, 28, 30)], "ARE YOU ALRIGHT?"),
        # um som que também é uma palavra da fala, e a palavrinha mal lida dela
        ([_linha("PULL", 120, 180, 0, 24), _linha("YOURSELF", 100, 200, 24, 48), _linha("TOGETHER!", 98, 202, 48, 72)],
         "PULL YOURSELF TOGETHER!"),
        ([_linha("THIS IS", 100, 180, 0, 24), _rabisco("MY", 122, 158, 24, 48, 0.65), _linha("BROTHER", 95, 185, 48, 72)],
         "THIS IS MY BROTHER"),
        ([_linha("EEEEHH", 100, 190, 0, 28), _linha("?!", 192, 215, 0, 28)], "EEEEHH ?!"),
    ],
)
def test_a_fala_continua_inteira_e_na_ordem(linhas, esperado):
    assert _textos(agrupar_em_blocos(linhas, "en")) == [esperado]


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
        # a pontuação lida à parte é da fala
        [_linha("WHAT", 100, 180, 0, 30), _linha("?!", 188, 210, 2, 30)],
        # fala inteira inclinada: as linhas andam para o lado, mas no eixo dela
        [_torta("SO HE SAW", 100, 0, 150, 30, 25), _torta("THAT", 125, 45, 60, 30, 26), _torta("AGAIN, HUH?", 73, 58, 150, 30, 24)],
        # texto vertical: as colunas nunca têm largura em comum
        [_linha("隣の人は", 100, 130, 0, 140), _linha("どこへ", 60, 90, 0, 110)],
    ],
)
def test_um_balao_so_continua_um_bloco(linhas):
    assert len(separar_baloes(linhas, "en")) == 1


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
        ("Ouch!", "Ai!"),
        ("SNUGGLE", "ACONCHEGO"),
        ("INHALE EXHALE", "INSPIRA EXPIRA"),
        ("COUGH COUGH HAA", "COF COF HAA"),  # som da lista com outro que fica igual
        ("STROKE STRO TROKE", "ACARICIA ACARICIA ACARICIA"),  # pedaços mal lidos do mesmo som
        ("SHAKE SHAKL", "TREME TREME"),
        ("HUH?!", "Hã?!"),
        ("Huuuh?", "Hã?"),
        ("Um...", "Hum..."),  # "Um..." parecia o número
        ("Sigh.", "Suspiro."),
        ("Phew!", "Ufa!"),
        ("Hmph!", "Hunf!"),
        ("Mmph!", "Mmph!"),  # grito abafado
        ("Fufu", "Fufu"),
        ("AH... AHAHA.", "AH... AHAHA."),
    ],
)
def test_sons_desenhados_tem_traducao_pronta(original, traducao):
    assert falas_curtas.traducao_pronta(original, "en") == traducao


@pytest.mark.parametrize("lido, traducao", [
    # Sons desenhados de verdade, com o que a leitura entendeu (whisper, slide, grab, shock, grope…).
    ("uhisper", "sussurra"), ("SUIDE", "DESLIZA"), ("Gvab", "Agarra"), ("SHCCK", "CHOQUE"), ("Cirope", "Apalpa"),
    ("ffug", "abraça"), ("Flug", "Abraça"), ("MELT", "DERRETE"),
    ("STGMP", "PISA"), ("panf", "arf"), ("Hufl...", "Arf..."), ("Carogs", "Acaricia"), ("TREMMBLE TREMMBLE", "TREME TREME"),
    ("dlick dlick", "clic clic"), ("slunp", "slurp"), ("SHUDDEN", "TREME"), ("CRAB", "AGARRA"),
])
def test_som_desenhado_mal_lido(lido, traducao):
    assert falas_curtas.traducao_pronta(lido, "en") == traducao


@pytest.mark.parametrize("fala", ["SEOM", "GABIN", "LUCE!", "Arnolfo", "WHAT", "CRABS", "dtrg", "YUNA", "HOLD", "WAITT", "aorg"])
def test_palavra_que_nao_e_som_mal_lido(fala):
    assert falas_curtas.traducao_pronta(fala, "en") is None


def test_fala_comum_nao_vira_som():
    assert falas_curtas.traducao_pronta("Click the button", "en") is None
    assert falas_curtas.traducao_pronta("BRR BRR", "en") == "BRR BRR"
    assert falas_curtas.traducao_pronta("ANGRY?", "en") is None  # pergunta: o tradutor vê com quem
    assert falas_curtas.traducao_pronta("SHAKE SHANE", "en") is None  # Shane é um nome
    assert falas_curtas.traducao_pronta("HE...", "en") is None  # "Ele...", não uma risada
    assert falas_curtas.traducao_pronta("lick it clean now", "en") is None
    assert falas_curtas.traducao_pronta("STEP BACK. NOW.", "en") is None


@pytest.mark.parametrize(
    "original, traducao",
    [("Wai-", "Espe-"), ("WH-?!", "O q-?!"), ("Wha-", "O qu-"), ("STO-!", "Par-!"), ("W-", "O q-"), ("W", None), ("TH-", None)],
)
def test_palavra_cortada_no_meio(original, traducao):
    assert falas_curtas.traducao_pronta(original, "en") == traducao


def test_pedaco_de_palavra_sozinho_no_balao():
    assert falas_curtas.pedaco_de_palavra("TH-!") == "TH"
    assert falas_curtas.pedaco_de_palavra("HAA-") is None  # som
    assert falas_curtas.pedaco_de_palavra("T-shirt") is None
    # A palavra inteira está na fala do lado, às vezes gaguejada.
    vizinhas = [("I KNOW.", "EU SEI."), ("TH-THIS IS BAD.", "I-ISSO É RUIM.")]
    assert falas_curtas.terminar_pedaco("TH-", vizinhas) == "IS-"
    assert falas_curtas.terminar_pedaco("Th-", [("This is bad.", "Isso é ruim.")]) == "Is-"
    assert falas_curtas.terminar_pedaco("BU-", vizinhas) is None


def test_parenteses_e_ponto_inventados_saem():
    assert sem_parenteses_inventados("Dash", "Dash (Dash)") == "Dash"
    assert sem_parenteses_inventados("(sigh) fine", "(suspiro) tudo bem") == "(suspiro) tudo bem"
    assert sem_ponto_inventado("SMA", "SMA.") == "SMA"
    assert sem_ponto_inventado("welcome home, you've worked hard", "Bem-vindo de volta.") == "Bem-vindo de volta"
    assert sem_ponto_inventado("Hello.", "Olá.") == "Olá."
    assert sem_ponto_inventado("wait", "espera...") == "espera..."


# ---------- Ajustes nos capítulos já feitos ----------

def _caixa_json(linhas: list[Linha]) -> str:
    return json.dumps([{"texto": l.texto, "confianca": l.confianca, "caixa": l.caixa} for l in linhas])


def test_capitulo_ja_feito_e_consertado_ao_abrir_o_app():
    from app.services.manutencao import REGRA_TEXTOS, rever_textos_lidos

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
            for i in (1, 2, 3, 4)
        ]
        db.add_all(paginas)
        db.flush()

        def bloco(pagina: Pagina, ordem: int, texto: str, traducao: str, linhas=None, **extra) -> Bloco:
            return Bloco(pagina_id=pagina.id, ordem=ordem, x=0, y=0, largura=10, altura=10, confianca=0.95,
                         vertical=False, texto_original=texto, traducao=traducao, motor_traducao="local",
                         linhas_json=_caixa_json(linhas or []), **extra)

        grudado = " ".join(l.texto for l in DOIS_BALOES)
        db.add_all([
            bloco(paginas[0], 1, grudado, "Você suspeito- deve ser pious…", DOIS_BALOES),
            bloco(paginas[0], 2, "Hey, by the way", "A propósito..."),
            bloco(paginas[1], 1, "号 の隣人は 鍵束一", "号 の隣人は 鍵束一 (o número do vizinho)"),
            bloco(paginas[1], 2, "Ding dong", "O quê?"),
            bloco(paginas[1], 3, "Dash", "Dash (Dash)"),
            bloco(paginas[2], 1, "No, it's just that I'm moving.", "Não, é só que sou Movendo."),
            bloco(paginas[2], 2, "CLICK", "CLIQUE NELES.", traducao_editada=True),  # corrigida à mão
        ])
        # Uma linha mal lida fazia do balão um desenho, e a fala ficava em inglês na página.
        mal_lida = [Linha("YOu", 0.62, _linha("", 80, 120, 0, 20).caixa), _linha("DON'T HAVE TO WORRY.", 0, 200, 22, 42)]
        db.add(bloco(paginas[3], 1, "YOu DON'T HAVE TO WORRY.", "NÃO PRECISA SE PREOCUPAR.", mal_lida))
        db.flush()
        paginas[3].blocos[0].confianca = 0.62
        db.commit()
        capitulo_id = capitulo.id
        ids = [p.id for p in paginas]

    configuracoes._gravar({})
    assert capitulo_id in rever_textos_lidos()
    assert configuracoes.versao_feita("textos") == REGRA_TEXTOS
    assert rever_textos_lidos() == []  # uma vez só

    with SessionLocal() as db:
        um, dois, tres, quatro = (db.get(Pagina, i) for i in ids)
        assert {(b.texto_original, b.traducao) for b in um.blocos} == {
            ("Sus- picious people?", None),
            ("You should probably be careful since there's some suspicious people lurking around the neighbor- hood.", None),
            ("Hey, by the way", "A propósito..."),
        }
        assert sorted(b.ordem for b in um.blocos) == [1, 2, 3]
        assert um.insercao_desatualizada and not um.limpeza_desatualizada  # a área apagada é a mesma
        assert [b.traducao for b in sorted(dois.blocos, key=lambda b: b.ordem)] == [None, "Ding-dong", "Corre"]
        assert dois.limpeza_desatualizada  # o japonês volta ao desenho
        assert [b.traducao for b in sorted(tres.blocos, key=lambda b: b.ordem)] == ["Não, é só que sou Movendo.", "CLIQUE NELES."]
        assert not tres.limpeza_desatualizada
        assert quatro.blocos[0].confianca > 0.9 and quatro.limpeza_desatualizada

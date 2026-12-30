""""Obrigado" ou "obrigada": na dúvida, um jeito de dizer que serve para homem e para mulher."""

from datetime import datetime

import pytest

from app.core.db import SessionLocal
from app.models.tabelas import Bloco, Termo
from app.pipeline import falas_curtas, ia_local
from app.pipeline.quem_fala import (
    bem_escrita,
    dependem_de_quem_fala,
    dita_por_homem,
    onde_diz_quem_fala,
    onde_trocar,
    palavras_de_quem_fala,
    serve_para_os_dois,
)
from app.services import configuracoes, manutencao, traducao
from tests.falsos import IAFalsa
from tests.test_ia_local import _mais_textos, _traduzir, usar  # noqa: F401 — fixture
from tests.test_traducao import capitulo, sem_credencial_no_computador  # noqa: F401 — fixtures


@pytest.mark.parametrize(("ingles", "traducao", "palavras"), [
    ("THANK YOU.", "OBRIGADO.", ["OBRIGADO"]),
    ("TH-THANK YOU VERY MUCH!", "M-MUITO O-OBRIGADO!", ["OBRIGADO"]),
    ("I'M SO SURPRISED.", "ESTOU TÃO SURPRESO.", ["SURPRESO"]),
    ("I'm tired and alone.", "Estou cansado e sozinho.", ["cansado", "sozinho"]),
    ("I would be deeply disappointed.", "Eu ficaria profundamente decepcionado.", ["decepcionado"]),
    ("I'll go myself.", "Eu mesmo vou.", ["mesmo"]),
    ("They'll think I was ignored!", "Eles vão pensar que fui ignorado!", ["ignorado"]),
    ("I'm honored.", "Sinto-me honrado.", ["honrado"]),
    ("I was ignored!!", "Passei completamente despercebida!!", ["despercebida"]),
    ("I'm exhausted.", "Estou extenuado.", ["extenuado"]),  # rara: a outra forma nem está no dicionário
    ("Even if they think I'm being possessive,", "Mesmo que pensem que eu esteja sendo possessivo,", ["possessivo"]),
    ("I'm stuck and I can't move.", "Estou preso e não consigo me mexer.", ["preso"]),
    ("I'm exhausted, Mina.", "Estou exausto, Mina.", ["exausto"]),
    ("I was so worried, sorry!", "Eu estava tão preocupada, desculpa!", ["preocupada"]),
    # Não são o jeito de quem fala.
    ("He was tired.", "Ele estava cansado.", []),
    ("I thought he was tired.", "Achei que ele estava cansado.", []),
    ("I think you're prettier than me.", "Acho que você pode ser mais bonito que eu.", []),
    ("I'm better than you.", "Eu sou melhor que você.", []),
    ("I'm giving it to you.", "Estou dando isto a você.", []),
    ("I was out.", "Eu estava fora.", []),
    ("I'm happy.", "Estou feliz.", []),
])
def test_as_palavras_de_quem_fala(ingles, traducao, palavras):
    assert list(palavras_de_quem_fala(ingles, traducao).values()) == palavras


@pytest.mark.parametrize(("ingles", "traducao", "dita_por_mulher", "palavras"), [
    ("THANK YOU.", "OBRIGADO.", "Obrigada.", {"obrigado"}),
    ("I was so embarrassed!", "Fiquei tão envergonhado!", "Eu fiquei super envergonhada!", {"envergonhado"}),
    ("I was sent away.", "Eu fui mandado embora.", "Eu fui enviada embora.", {"mandado"}),  # com outra palavra
    # Na boca de uma mulher a palavra continuou igual, ou nada ficou no feminino: não é o jeito de quem fala.
    ("My training was so hard.", "Meu treino era tão duro.", "Meu treino era tão duro.", set()),
    ("My training was so hard.", "Meu treino era tão duro.", "Meu treino era tão difícil.", set()),
    ("I'm handsome?", "Eu sou bonito?", "Eu sou bonito?", set()),
    ("THANK YOU.", "OBRIGADA.", "Obrigada.", set()),
])
def test_so_importa_a_palavra_que_muda_na_boca_de_uma_mulher(ingles, traducao, dita_por_mulher, palavras):
    assert dependem_de_quem_fala(ingles, traducao, dita_por_mulher) == palavras


@pytest.mark.parametrize(("ingles", "de_antes", "nova", "serve"), [
    ("THANK YOU.", "OBRIGADO.", "AGRADEÇO.", True),
    ("I'm honored.", "Me sinto honrado.", "É uma honra.", True),
    ("I'm so surprised!", "Estou tão surpreso!", "Que surpresa!", True),  # aqui "surpresa" não é o jeito dela
    ("THANK YOU.", "OBRIGADO.", "OBRIGADA.", False),
    ("I'm tired.", "Estou cansado.", "Estou exausto.", False),  # trocou por outra igual
    ("I'm not mad.", "Não tô bravo.", "Não me vejo brava.", False),
    ("I'm not mad.", "Não tô bravo.", "Não deu, bravo.", False),  # só mudou em volta
])
def test_serve_para_homem_e_para_mulher(ingles, de_antes, nova, serve):
    assert serve_para_os_dois(ingles, de_antes, nova) is serve


@pytest.mark.parametrize(("ingles", "de_antes", "nova", "boa"), [
    ("I'm just worried.", "Só tô preocupado.", "Só tá me preocupando.", False),
    ("I'm glad he's here.", "Tô animado que ele tá aqui.", "Que bom que ele tá aqui.", True),  # já estava lá
    ("I feel lonely just because she left.", "Me sinto sozinho só porque ela saiu.", "Me sinto só só porque ela saiu.", False),
    ("Back when I was single.", "Quando eu era solteiro.", "Quando eu era single.", False),
    ("I'm a single, Lee said.", "Sou um single dedicado, disse Lee.", "Sou um single, disse Lee.", True),  # já estava lá
    ("No, I'm a normal person.", "Não, sou normal e honesto.", "A verdade é que sou uma pessoa normal no fundo.", True),  # iguais aqui
])
def test_tropecos_de_quem_procura_outras_palavras(ingles, de_antes, nova, boa):
    assert bem_escrita(ingles, de_antes, nova) is boa


@pytest.mark.parametrize(("ingles", "traducao", "trecho"), [
    ("Thank you.", "Muito obrigado.", "Muito o"),
    ("It's a pleasure. I'm honored to have you.", "É um prazer. Me sinto honrado por você estar aqui.", "Me sinto h"),
    ("They'll think I was ignored!", "Eles vão pensar que fui ignorado!", "fui i"),
    ("If I were alone, I'd cry.", "Se eu estivesse sozinho, choraria.", "eu estivesse s"),
    ("I'm tired and alone.", "Estou cansado e sozinho.", "Estou cansado e s"),
    ("I'm happy.", "Estou feliz.", ""),
])
def test_so_a_parte_da_frase_que_fala_de_eu_muda(ingles, traducao, trecho):
    comeco, fim = onde_trocar(ingles, traducao)
    assert traducao[comeco:fim] == trecho


@pytest.mark.parametrize(("ingles", "traducao", "dele", "trecho"), [
    ("Thank you so much!", "MUITO OBRIGADA!", "MUITO OBRIGADO!", "OBRIGADA"),
    ("I'm tired and alone.", "Estou cansada e sozinha.", "Estou cansado e sozinho.", "cansada e sozinha"),
    ("I'm happy.", "Estou feliz.", "Estou feliz.", ""),
])
def test_a_mesma_fala_dita_por_um_homem(ingles, traducao, dele, trecho):
    assert dita_por_homem(ingles, traducao) == dele
    comeco, fim = onde_diz_quem_fala(ingles, traducao)
    assert traducao[comeco:fim] == trecho


def test_a_lista_de_falas_curtas_nao_diz_quem_fala():
    prontas = [fala for lista in falas_curtas._LISTAS.values() for fala in lista.values()]
    assert "Valeu" in prontas and not [fala for fala in prontas if palavras_de_quem_fala("I", fala)]


# ---------- O capítulo inteiro ----------

SOU_MULHER = traducao._SOU_MULHER


def test_na_duvida_um_jeito_que_serve_para_os_dois(capitulo, usar):  # noqa: F811
    grupo = {
        "Hello, Mina!": "Olá, Mina!", "Thank you so much.": "Muito obrigado.", "I'm not that generous!": "Não sou tão generoso!",
        "I'm willing to help.": "Estou disposto a ajudar.", "I'm handsome?": "Eu sou bonito?", "He was tired.": "Ele estava cansado.",
        "I'm hungry.": "Estou com fome.", "Bye": "Tchau",
    }
    ia = IAFalsa(
        {
            tuple(grupo): list(grupo.values()),
            (SOU_MULHER, "I'm not that generous!"): ["Sou uma mulher.", "Não sou tão generosa!"],
            (SOU_MULHER, "I'm handsome?"): ["Sou uma mulher.", "Eu sou bonito?"],
        },
        jeitos={
            "Thank you so much.": ["Obrigado mesmo.", "Muito obrigada.", "Agradeço muito."],
            "I'm not that generous!": ["Não tenho tanta generosidade!"],
            "I'm willing to help.": ["Tô disposto a ajudar.", "Estou pronto para ajudar."],  # nenhum serve
        },
    )
    usar(ia)
    novos = _mais_textos(
        capitulo, "TH-THANK YOU SO MUCH.", "I'M NOT THAT GENEROUS!", "I'M WILLING TO HELP.", "I'M HANDSOME?", "HE WAS TIRED."
    )
    _tarefa, blocos = _traduzir(capitulo)
    assert [blocos[i][0] for i in novos] == [
        "A-AGRADEÇO MUITO.", "NÃO TENHO TANTA GENEROSIDADE!",
        "ESTOU DISPOSTO A AJUDAR.",  # não achou outro jeito: fica como saiu
        "EU SOU BONITO?", "ELE ESTAVA CANSADO.",  # não dependem de quem fala
    ]
    # Cada procura vê o grupo todo e continua do que já foi escrito, com o jeito novo das falas de antes.
    assert [(fala, feitas) for fala, _textos, feitas, _perda in ia.procuras] == [
        ("Thank you so much.", ("Olá, Mina!",)),
        ("I'm not that generous!", ("Olá, Mina!", "A-agradeço muito.")),
        ("I'm willing to help.", ("Olá, Mina!", "A-agradeço muito.", "Não tenho tanta generosidade!")),
    ]
    assert all(textos == tuple(grupo) for _fala, textos, _feitas, _perda in ia.procuras)
    assert [perda for *_, perda in ia.procuras] == [traducao.PERDA_DO_OBRIGADO, traducao.PERDA, traducao.PERDA]
    # "Obrigado" é sempre de quem fala: não precisa perguntar.
    assert [t[1] for t, _antes in ia.grupos if t[0] == SOU_MULHER] == ["I'm not that generous!", "I'm willing to help.", "I'm handsome?"]


def test_o_jeito_pronto_vem_antes_da_procura(capitulo, usar):  # noqa: F811
    cansado, forcado, preso = _mais_textos(capitulo, "I-I'M SO TIRED.", "I was forced to come.", "HE'S SO TIRED OF ME.")
    ia = IAFalsa({
        "I'm so tired.": ["Estou tão cansado."], (SOU_MULHER, "I'm so tired."): ["Sou uma mulher.", "Estou tão cansada."],
        "I was forced to come.": ["Fui obrigado a vir."],
        "He's so tired of me.": ["Está tão cansado de mim."], (SOU_MULHER, "He's so tired of me."): ["Sou uma mulher.", "Está tão cansado de mim."],
    })
    usar(ia)
    blocos = _traduzir(capitulo)[1]
    assert [blocos[i][0] for i in (cansado, forcado, preso)] == ["Q-QUE CANSAÇO.", "Me obrigaram a vir.", "ESTÁ TÃO CANSADO DE MIM."]
    assert not ia.procuras


@pytest.mark.parametrize(("dita_por_mulher", "certo"), [
    ("Fico muito feliz que acabou.", "FICO MUITO FELIZ QUE ACABOU."),
    ("Fico muito glad que acabou.", "FICO REALMENTE SATISFEITO QUE ACABOU."),  # saiu com problema
])
def test_dita_por_mulher_a_fala_ja_pode_servir_para_os_dois(capitulo, usar, dita_por_mulher, certo):  # noqa: F811
    [fala] = _mais_textos(capitulo, "I'M TRULY GLAD IT'S OVER.")
    ia = IAFalsa({
        "I'm truly glad it's over.": ["Fico realmente satisfeito que acabou."],
        (SOU_MULHER, "I'm truly glad it's over."): ["Sou uma mulher.", dita_por_mulher],
    })
    usar(ia)
    assert _traduzir(capitulo)[1][fala][0] == certo and not ia.procuras


@pytest.mark.parametrize(("quase_igual", "certo"), [
    (0.4, "MUITO AGRADEÇO."),  # em dúvida: o masculino era quase tão provável
    (1.3, "MUITO OBRIGADA."),  # é mulher
])
def test_o_feminino_so_fica_se_o_tradutor_nao_esta_em_duvida(capitulo, usar, quase_igual, certo):  # noqa: F811
    [fala] = _mais_textos(capitulo, "THANK YOU VERY MUCH.")
    ia = IAFalsa({"Thank you very much.": ["Muito obrigada."]}, jeitos={
        "Thank you very much.": ["Muito obrigada.", ("Muito obrigado.", quase_igual), ("Muito agradeço.", 5.0)],
    })
    usar(ia)
    assert _traduzir(capitulo)[1][fala][0] == certo
    assert ia.procuras[0][3] == traducao.DUVIDA and len(ia.procuras) == (2 if quase_igual < 1 else 1)


def test_em_duvida_e_sem_outro_jeito_fica_no_feminino(capitulo, usar):  # noqa: F811
    [fala] = _mais_textos(capitulo, "I'M WILLING.")
    usar(IAFalsa({"I'm willing.": ["Estou disposta."]}, jeitos={"I'm willing.": ["Estou disposta.", ("Estou disposto.", 0.4)]}))
    assert _traduzir(capitulo)[1][fala][0] == "ESTOU DISPOSTA."


def test_o_jeito_pronto_que_ficaria_estranho_nao_vale(capitulo, usar):  # noqa: F811
    """"Me sinto só só porque ela saiu"."""
    fala, feita = "I feel lonely just because she left.", "Me sinto sozinho só porque ela saiu."
    [sozinho] = _mais_textos(capitulo, fala)
    usar(IAFalsa({fala: [feita]}, jeitos={fala: ["Sinto solidão só porque ela saiu."]}))
    assert _traduzir(capitulo)[1][sozinho][0] == "Sinto solidão só porque ela saiu."


@pytest.mark.parametrize("palavra", ["furioso", "furiosa"])
def test_a_palavra_que_ela_escolheu_no_glossario_fica(capitulo, usar, palavra):  # noqa: F811
    with SessionLocal() as db:
        db.add(Termo(obra_id=capitulo["obra_id"], original="mad", traducao=palavra, origem="usuaria"))
        db.commit()
    [fala] = _mais_textos(capitulo, "I'M SO MAD.")
    ia = IAFalsa({f"I'm so {palavra}.": [f"Estou tão {palavra}."]}, jeitos={f"I'm so {palavra}.": ["Estou tão furioso.", "Que raiva."]})
    usar(ia)
    assert _traduzir(capitulo)[1][fala][0] == f"ESTOU TÃO {palavra.upper()}." and not ia.procuras


@pytest.mark.parametrize(("vistas", "certo"), [
    (["Eu estou disposta.", "Eu estou disposto."], "EU ESTOU DISPOSTA."),
    (["Eu estou disposto.", "Eu estou disposta."], "ESTOU DISPOSTO."),  # o mais provável é que conta
    (["Eu estou disposta, willing."], "ESTOU DISPOSTO."),  # saiu com problema
    (["Eu estou disposta, tá."], "ESTOU DISPOSTO."),
])
def test_sem_outro_jeito_vale_a_segunda_leitura(capitulo, usar, vistas, certo):  # noqa: F811
    """Relendo a fala com tudo o que veio antes, o tradutor pode ver que é uma mulher."""
    [fala] = _mais_textos(capitulo, "I'M WILLING.")
    usar(IAFalsa({"I'm willing.": ["Estou disposto."]}, jeitos={"I'm willing.": vistas}))
    assert _traduzir(capitulo)[1][fala][0] == certo


def test_o_jeito_novo_passa_pela_conferencia(capitulo, usar):  # noqa: F811
    """O que fica em inglês ou tem palavra que não existe não vale, e o que soa de Portugal é acertado."""
    [fala] = _mais_textos(capitulo, "I'M SO DETERMINED TODAY.")
    usar(IAFalsa(
        {"I'm so determined today.": ["Estou tão determinado hoje."], (SOU_MULHER, "I'm so determined today."): ["Sou uma mulher.", "Estou tão determinada hoje."]},
        jeitos={"I'm so determined today.": ["Estou tão determined hoje.", "Que vontadagem hoje.", "Estou a morrer de vontade hoje.", "Que vontade hoje."]},
    ))
    assert _traduzir(capitulo)[1][fala][0] == "ESTOU MORRENDO DE VONTADE HOJE."


def test_a_fala_refeita_no_fim_por_causa_de_um_personagem_tambem(capitulo, usar):  # noqa: F811
    with SessionLocal() as db:
        db.add(Termo(obra_id=capitulo["obra_id"], original="Asahina", traducao="Asahina", origem="auto"))
        db.commit()
    fala = "Thank you for saving Asahina-san."
    usar(IAFalsa(
        {"Asahina-san is here.": ["O Asahina-san está aqui."],
         fala: ["Agradeço por salvar a Asahina-san.", "Obrigado por salvar o Asahina-san."]},
        jeitos={fala: ["Agradeço por salvar o Asahina-san."]},
    ))
    salvou, *_ = _mais_textos(capitulo, fala, *["Asahina-san is here."] * 5)
    assert _traduzir(capitulo)[1][salvou][0] == "Agradeço por salvar o Asahina-san."


def test_fala_corrigida_a_mao_nao_muda(capitulo, usar):  # noqa: F811
    [fala] = _mais_textos(capitulo, "THANK YOU.")
    _gravar({fala: ("OBRIGADO.", ia_local.MARCA, True)})
    ia = IAFalsa(jeitos={"Thank you.": ["Agradeço."]})
    usar(ia)
    assert _traduzir(capitulo)[1][fala][0] == "OBRIGADO." and not ia.procuras


def test_o_que_o_tradutor_de_hoje_ja_tinha_feito_e_refeito(capitulo):  # noqa: F811
    deles, delas, a_mao, antiga, alegre = _mais_textos(capitulo, "THANK YOU.", "THANK YOU.", "THANK YOU.", "THANK YOU.", "I'M HAPPY.")
    hoje = ia_local.MARCA
    _gravar({
        deles: ("OBRIGADO.", hoje, False), delas: ("OBRIGADA.", hoje, False), a_mao: ("OBRIGADO.", hoje, True),
        antiga: ("OBRIGADO.", "local", False),  # o capítulo de um tradutor antigo já é refeito inteiro
        alegre: ("ESTOU FELIZ.", hoje, False),
    })
    configuracoes._gravar({})
    assert capitulo["capitulo_id"] in manutencao.rever_traducoes_antigas()
    with SessionLocal() as db:
        assert [db.get(Bloco, i).traducao for i in (deles, delas, a_mao, antiga, alegre)] == [
            None, "OBRIGADA.", "OBRIGADO.", "OBRIGADO.", "ESTOU FELIZ.",
        ]


def _gravar(traducoes):
    with SessionLocal() as db:
        for i, (texto, motor, editada) in traducoes.items():
            bloco = db.get(Bloco, i)
            bloco.traducao, bloco.motor_traducao, bloco.traducao_editada = texto, motor, editada
            bloco.pagina.insercao_feita_em = datetime.now()
        db.commit()

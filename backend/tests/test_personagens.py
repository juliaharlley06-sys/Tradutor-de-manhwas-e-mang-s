"""O mesmo personagem saía "o Asahina" numa fala e "a Asahina" na outra (pipeline/personagens.py)."""

import pytest

from app.core.db import SessionLocal
from app.models.tabelas import Bloco, Capitulo, Pagina, Termo
from app.pipeline import ia_local
from app.pipeline.personagens import HOMEM, MULHER, Personagens
from tests.falsos import IAFalsa
from tests.test_ia_local import _mais_textos, _traduzir, usar  # noqa: F401 — fixture
from tests.test_traducao import _bloco, capitulo, sem_credencial_no_computador  # noqa: F401 — fixtures

ELE = ("ASAHINA-SAN IS HERE!", "O ASAHINA-SAN ESTÁ AQUI!")
ELA = ("Is that Asahina-san?", "É a Asahina-san?")


def _personagens(*falas, observacao="") -> Personagens:
    p = Personagens([("Asahina", observacao), ("Senpai", "")])
    p.ler(original for original, _ in falas)
    p.anotar(falas)
    p.decidir()
    return p


def test_so_decide_com_folga():
    assert _personagens(*[ELE] * 5, *[ELA] * 2)._decididos == {"Asahina": HOMEM}
    assert _personagens(*[ELE] * 4)._decididos == {}  # poucas falas
    assert _personagens(*[ELE] * 6, *[ELA] * 4)._decididos == {}  # dividido
    assert _personagens(*[ELE] * 9, observacao="mulher, colega dela")._decididos == {"Asahina": MULHER}  # ela disse
    assert _personagens(*[("Mr. Asahina?", "Asahina?")] * 5)._decididos == {"Asahina": HOMEM}


def test_sobrenome_de_irmaos_nao_e_uma_pessoa_so():
    p = Personagens([("Jung", ""), ("Yoon", "")])
    irmas = [("Look, Jung Da-min!", "Olha, a Jung Da-min!"), ("Jung Da- seul is here.", "A Jung Da-seul está aqui.")] * 4
    falas = [*irmas, *[("Yoon Seom left.", "A Yoon Seom foi embora.")] * 5]
    p.ler(original for original, _ in falas)
    p.anotar(falas)
    p.decidir()
    assert p.apresentacao(["Jung and Yoon"]) == ("Yoon is a woman.", "A Yoon é uma mulher.")


def test_o_ingles_diz_se_e_ele_ou_ela():
    p = Personagens([("Asahina", ""), ("Mebuki", ""), ("Luce", ""), ("Yoon", ""), ("Seom", "")])
    p.ler(["Yoon Seom doesn't look like she's well."] * 3)
    p.ler([
        "ASAHINA-SAN IS LATE. HE NEVER IS.", "Asahina's hand... It's his left one.", "WHAT IS ASAHINA- SAN DOING TO HIMSELF?",
        "Mebuki-san! He made me cry!", "Mebuki, he left...", "MEBUKI? SHE IS HERE.",  # chamado, não assunto
        "Luce told Asahina she was tired.", "Luce saw Mebuki and her cat.",  # duas pessoas: de quem é o "she"?
        "Luce is late, she never is.", "Luce lost her hat.",  # duas vezes ainda não bastam
    ])
    p.decidir()
    assert p._decididos == {"Asahina": HOMEM, "Yoon": MULHER, "Seom": MULHER}
    p.anotar([("Luce left.", "A Luce saiu.")])
    p.decidir()
    assert p._decididos["Luce"] == MULHER


def test_o_tratamento_tambem_diz():
    p = Personagens([("Mayumi", ""), ("Asahina", ""), ("Elena", ""), ("Seom", "")])
    p.ler(["MAYUMI- CHAN!", "Asahina-kun?", "Lady Elena...", "Seom unnie!", "Seom noona?"] * 5 + ['"I\'m with Seom now," he said.'])
    p.decidir()
    assert p._decididos == {"Mayumi": MULHER, "Asahina": HOMEM, "Elena": MULHER, "Seom": MULHER}


def test_apresentacao_so_de_quem_aparece():
    p = _personagens(*[ELE] * 5)
    assert p.apresentacao(["Good morning, Asahina-san."]) == ("Asahina is a man.", "O Asahina é um homem.")
    assert p.apresentacao(["Good morning."]) is None


@pytest.mark.parametrize(
    "original, saiu, certo",
    [
        ("ASAHINA-SAN'S WATCHING ME!", "A ASAHINA-SAN TÁ ME OLHANDO!", "O ASAHINA-SAN TÁ ME OLHANDO!"),
        ("Asahina-san is late.", "A Asahina-san está atrasada.", "O Asahina-san está atrasada."),  # só o artigo
        ("Because of Asahina.", "Por causa da Asahina.", "Por causa do Asahina."),
        ("I gave it to Asahina.", "Eu dei isso à Asahina.", "Eu dei isso ao Asahina."),
        ("Ask Asahina.", "Pergunte a Asahina.", "Pergunte ao Asahina."),
        ("Asahina-san's hand", "A mão da Srta. Asahina", "A mão do Sr. Asahina"),
        ("Mrs. Asahina is here.", "A Sra. Asahina está aqui.", "A Sra. Asahina está aqui."),  # outra pessoa
        ("Asahina-san?", "Asahina-san?", "Asahina-san?"),
    ],
)
def test_artigo_certo(original, saiu, certo):
    p = _personagens(*[ELE] * 5)
    assert p.errado(original, saiu) == (saiu != certo)
    assert p.acertar(original, saiu) == certo


def test_a_fala_que_errou_o_personagem_e_refeita(capitulo, usar):  # noqa: F811
    with SessionLocal() as db:
        db.add(Termo(obra_id=capitulo["obra_id"], original="Asahina", traducao="Asahina", origem="auto"))
        db.commit()
    ia = IAFalsa({
        "Asahina-san is here.": ["O Asahina-san está aqui."],
        "I saw Asahina-san.": ["Eu vi a Asahina-san cansada.", "Eu vi o Asahina-san cansado."],
        "Asahina-san left.": ["A Asahina-san saiu."],
    })
    usar(ia)
    viu, saiu, *_ = _mais_textos(capitulo, "I SAW ASAHINA-SAN.", "ASAHINA-SAN LEFT.", *["ASAHINA-SAN IS HERE."] * 5)
    blocos = _traduzir(capitulo)[1]
    assert blocos[viu][0] == "EU VI O ASAHINA-SAN CANSADO."  # a segunda tentativa acertou
    assert blocos[saiu][0] == "O ASAHINA-SAN SAIU."  # não acertou: só o artigo foi trocado
    assert ia.apresentacao == ("Asahina is a man.", "O Asahina é um homem.")


def test_vale_o_que_os_outros_capitulos_dizem(capitulo, usar):  # noqa: F811
    with SessionLocal() as db:
        db.add(Termo(obra_id=capitulo["obra_id"], original="Asahina", traducao="Asahina", origem="auto"))
        outro = Capitulo(obra_id=capitulo["obra_id"], numero=77)
        db.add(outro)
        db.flush()
        pagina = Pagina(capitulo_id=outro.id, ordem=1, arquivo="p.png", largura=10, altura=10)
        db.add(pagina)
        db.flush()
        for n in range(12):
            bloco = _bloco(pagina.id, n + 1, ELE[0] if n < 5 else ELA[0])
            bloco.traducao, bloco.motor_traducao = (ELE[1], ia_local.MARCA) if n < 5 else (ELA[1], "local")
            db.add(bloco)
        db.commit()
    ia = IAFalsa({"Asahina-san left.": ["A Asahina-san saiu.", "O Asahina-san saiu."]})
    usar(ia)
    [saiu] = _mais_textos(capitulo, "Asahina-san left.")
    assert _traduzir(capitulo)[1][saiu][0] == "O Asahina-san saiu."  # os do tradutor antigo não contam

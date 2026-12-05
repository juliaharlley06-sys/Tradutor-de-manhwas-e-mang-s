"""Testes da conferência das traduções: conserto da leitura, falas curtas, alertas e escolha de opção."""

from app.pipeline import conferencia
from app.pipeline import traducao_local as local
from app.pipeline.correcao_ocr import corrigir_texto_lido
from app.pipeline.falas_curtas import gaguejar, tirar_gagueira, traducao_pronta


def test_conserta_erros_de_leitura_em_ingles():
    casos = {
        "ACONTEST": "A CONTEST",
        "PICK UP ASWORD": "PICK UP A SWORD",
        "ANDI HAD HIM": "AND I HAD HIM",
        "THE GRIM RÉAPER": "THE GRIM REAPER",
        "THAT'S ENOLIGH!": "THAT'S ENOUGH!",
        # palavras que existem ficam como estão
        "A BASELESS SHOWDOWN": "A BASELESS SHOWDOWN",
        "PRINCE CARLO": "PRINCE CARLO",
        # endereços ficam iguais
        "VISIT EZMANGA.ORG": "VISIT EZMANGA.ORG",
    }
    for lido, certo in casos.items():
        assert corrigir_texto_lido(lido, "en") == certo, lido
    assert corrigir_texto_lido("ANDI", "ja") == "ANDI"  # só no inglês


def test_falas_curtas_usam_a_lista_pronta():
    assert traducao_pronta("Hey.", "en") == "Ei."
    assert traducao_pronta("REALLY?!", "en") == "Sério?!"
    assert traducao_pronta("B-BUT...!", "en") == "M-Mas...!"
    assert traducao_pronta("...Yeah", "en") == "...É"
    assert traducao_pronta("To be continued", "en") == "Continua"
    assert traducao_pronta("Hmmm...", "en") == "Hmmm..."  # som: fica igual
    assert traducao_pronta("本当？", "ja") == "Sério?"
    assert traducao_pronta("진짜!", "ko") == "Sério!"
    assert traducao_pronta("Hey, where are you going?", "en") is None  # frase de verdade: tradutor


def test_gagueira_sai_antes_e_volta_depois():
    assert tirar_gagueira("B-BUT I SAW IT") == "BUT I SAW IT"
    assert gaguejar("Mas eu vi", "B-BUT I SAW IT") == "M-Mas eu vi"
    assert gaguejar("Mas eu vi", "BUT I SAW IT") == "Mas eu vi"


def test_alerta_de_palavra_em_ingles():
    [alerta] = conferencia.alertas("The grim reaper marquis", "O MARQUÊS REAPER", "en")
    assert alerta.tipo == "ingles" and "REAPER" in alerta.mensagem
    # Com a palavra no glossário (a usuária escolheu manter), não avisa.
    assert conferencia.alertas("The grim reaper marquis", "O MARQUÊS REAPER", "en", glossario={"reaper"}) == []
    # Nomes e títulos comuns não contam.
    assert conferencia.alertas("Lady Luce and Carlo", "Lady Luce e Carlo", "en") == []


def test_alertas_de_coisa_a_mais_a_menos_e_sentido():
    assert [a.tipo for a in conferencia.alertas("Hey.", "Olá. O que foi?", "en")] == ["a_mais"]
    pulou = conferencia.alertas("I will never forgive you for what you did to my family", "Nunca.", "en")
    assert [a.tipo for a in pulou] == ["a_menos"]
    mudou = conferencia.alertas(
        "And everyone had a good laugh", "E todos brincaram.", "en", volta="And they all played."
    )
    assert [a.tipo for a in mudou] == ["sentido"] and "And they all played." in mudou[0].mensagem
    # Fala curta dita de outro jeito não é erro.
    assert conferencia.alertas("I will win.", "Eu vou ganhar.", "en", volta="I'm going to win.") == []
    certo = conferencia.alertas("The loser is a coward", "O perdedor é um covarde", "en", volta="The loser is a coward")
    assert certo == []
    assert [a.tipo for a in conferencia.alertas("本当に", "本当に", "ja")] == ["sobra"]


def test_nomes_aportuguesados_voltam():
    assert conferencia.devolver_nomes("Prince Carlo!", "Príncipe Carlos!", "en") == "Príncipe Carlo!"
    assert conferencia.devolver_nomes("I have dogs.", "Eu tenho cães.", "en") == "Eu tenho cães."


def test_escolha_desempata_pela_traducao_de_volta():
    """Duas opções quase empatadas: fica a que, traduzida de volta, mais lembra o original."""

    class TradutorDeMentira(local.TradutorLocal):
        def _gerar(self, textos, origem, destino, opcoes):
            if destino == local.DESTINO:
                return [[("O vencedor é chamado de covarde.", -0.50), ("O perdedor é chamado de covarde.", -0.52)]]
            volta = {"O vencedor é chamado de covarde.": "The winner is called a coward.",
                     "O perdedor é chamado de covarde.": "The loser is called a coward."}
            return [[(volta[t], 0.0)] for t in textos]

    [(traducao, volta)] = TradutorDeMentira().traduzir_e_conferir(["The loser is branded a coward."], "en")
    assert traducao == "O perdedor é chamado de covarde."
    assert volta == "The loser is called a coward."


def test_abrasileirar_regras_novas():
    casos = {
        "NÃO TENS DE TE PREOCUPAR.": "NÃO TEM QUE SE PREOCUPAR.",
        "Tenho a certeza.": "Tenho certeza.",
        "Precisas de estar aqui.": "Precisa estar aqui.",
        "Toda a gente sabe.": "Todo mundo sabe.",
        "ESTAVA SÓ A CONFORTAR A POBRE LUCE.": "ESTAVA SÓ CONFORTANDO A POBRE LUCE.",
        "Os CORRECTORES": "Os CORRETORES",
        "Uma infecção.": "Uma infecção.",  # palavra que é assim mesmo no Brasil
        "Se olhares para trás": "Se olhar para trás",
    }
    for portugal, brasil in casos.items():
        assert local.abrasileirar(portugal) == brasil, portugal


def test_glossario_automatico_acha_nomes_e_expressoes():
    from app.pipeline import glossario_auto

    textos = [
        "PRINCE CARLO CHALLENGED THE GRIM REAPER MARQUIS!",
        "SO LADY LUCE WAS TREATED COLDLY BY THE GRIM REAPER MARQUIS.",
        "CARLO, YOU IDIOT.",
        "POOR LUCE...",
        "LORD ARNOLFO? ARNOLFO! ARNOLFO IS HERE.",
        "ARNOLFO AGAIN",
        "ARNOLFO",
        "PTPBMJFXCJ", "PTPBMJFXCJ", "PTPBMJFXCJ",  # lixo de leitura
    ]
    assert glossario_auto.nomes_provaveis(textos, set()) == ["arnolfo", "carlo", "luce"]
    assert glossario_auto.nomes_provaveis(textos, {"luce"}) == ["arnolfo", "carlo"]  # já no glossário
    assert glossario_auto.frases_candidatas("reaper", textos) == [
        "grim reaper marquis", "grim reaper", "reaper marquis", "reaper"
    ]
    # Não atravessa vírgula nem começa/termina com "the", "you"…
    assert glossario_auto.frases_candidatas("idiot", textos) == ["idiot"]
    assert glossario_auto.forma_de_exibir("grim reaper") == "Grim Reaper"
    assert glossario_auto.contem_termo("THE GRIM RÉAPER", "Grim Reaper")
    assert not glossario_auto.contem_termo("THE GRIM REAPERS", "Grim Reaper")


def test_traducao_de_termo_so_vale_se_passar_na_prova():
    """"reaper" → "Requeijão" volta como "Requirement": recusado. "Ceifador" volta "Reaper": aceito."""

    class TradutorDeMentira(local.TradutorLocal):
        def _gerar(self, textos, origem, destino, opcoes):
            if destino == local.DESTINO:
                return [[("Requeijão", -0.5), ("- O Ceifador .", -0.9), ("Reaper", -0.6)] for _ in textos]
            volta = {"Requeijão": "Requirement", "Ceifador": "Reaper", "O Requeijão.": "The cream cheese.",
                     "O Ceifador.": "The Reaper."}
            return [[(volta.get(t, "?"), 0.0)] for t in textos]

    assert TradutorDeMentira().traduzir_termos(["Reaper"], "en") == {"Reaper": "Ceifador"}

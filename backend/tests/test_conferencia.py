"""Testes da conferência das traduções: conserto da leitura, falas curtas, alertas e escolha de opção."""

from app.pipeline import conferencia, portugues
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
    assert corrigir_texto_lido("LUCE WENTNT THERE", "en") == "LUCE WENT THERE"  # o fim lido duas vezes
    assert corrigir_texto_lido("THAT SMILE 15 GROSS.", "en") == "THAT SMILE IS GROSS."
    assert corrigir_texto_lido("STOP BEING 50 STUBBORN", "en") == "STOP BEING SO STUBBORN"
    for certo in ("CHAPTER 15 IS NOW AVAILABLE", "CHAPTERS UP TO 50 ARE OUT", "I WAITED 15 MINUTES", "THERE ARE 50 PEOPLE", "ROOM 15 LOOKS NICE",
                  "SHE WAS 15 THEN", "IT TOOK 15 LONG YEARS", "15", "50"):
        assert corrigir_texto_lido(certo, "en") == certo


def test_falas_curtas_usam_a_lista_pronta():
    assert traducao_pronta("Wow.", "en") == "Uau."
    assert traducao_pronta("O-OUCH...!", "en") == "A-Ai...!"
    assert traducao_pronta("...Oops", "en") == "...Opa"
    assert traducao_pronta("To be continued", "en") == "Continua"
    assert traducao_pronta("Hmmm...", "en") == "Hmmm..."  # som: fica igual
    assert traducao_pronta("本当？", "ja") == "Sério?"
    assert traducao_pronta("진짜!", "ko") == "Sério!"
    for fala in ("Hey.", "YEAH!", "EXCUSE ME?!", "B-BUT...!", "Hey, where are you going?"):
        assert traducao_pronta(fala, "en") is None  # fala de verdade: depende da cena, vai para o tradutor


def test_gagueira_sai_antes_e_volta_depois():
    assert tirar_gagueira("B-BUT I SAW IT") == "BUT I SAW IT"
    assert gaguejar("Mas eu vi", "B-BUT I SAW IT") == "M-Mas eu vi"
    assert gaguejar("Mas eu vi", "BUT I SAW IT") == "Mas eu vi"
    assert tirar_gagueira("TH-THAT WAS CLOSE") == "THAT WAS CLOSE"
    assert tirar_gagueira("WH- WHAT DID YOU SAY") == "WHAT DID YOU SAY"
    assert tirar_gagueira("RE... REALLY, YOU") == "REALLY, YOU"
    assert gaguejar("Isso foi por pouco", "TH-THAT WAS CLOSE") == "I-Isso foi por pouco"
    for sem_gagueira in ("S-RANK HUNTER", "T-SHIRT", "SO-SO", "HE... HEARD THAT", "RE-ENTRY"):
        assert tirar_gagueira(sem_gagueira) == sem_gagueira


def test_reticencias_sao_tres_pontinhos():
    certo = conferencia.reticencias
    assert certo("ISSO.. É..?") == "ISSO... É...?"
    assert certo("PARA.!!") == "PARA...!!"
    assert certo("É... Fim. Sr. Kim....") == "É... Fim. Sr. Kim...."


def test_ao_pe_da_letra_com_outro_sentido():
    certo = conferencia.sem_pe_da_letra
    assert certo("I wonder what he is doing...", "Será que sei o que ele está fazendo...") == "O que será que ele está fazendo..."
    assert certo("I wonder who it is", "Hum, será que eu sei quem é") == "Hum, quem será que é"
    assert certo("I WONDER WHERE HE WENT...", "SERÁ QUE SEI PARA ONDE ELE FOI...") == "PARA ONDE SERÁ QUE ELE FOI..."
    assert certo("I wonder how strong he is?", "Será que eu sei o quão forte ele é?") == "Quão forte ele é?"
    assert certo("...I wonder... What was that?", "...Será que... O que foi isso?") == "...O que foi isso?"
    assert certo("I wonder what foods he likes...", "Será que sei quais comidas ele gosta...") == "Quais comidas será que ele gosta..."
    assert certo("I wonder who he'll choose?", "Será que eu me pergunto quem ele vai escolher?") == "Quem será que ele vai escolher?"
    assert certo("I wonder what it could be...", "Será que pode ser o quê...") == "O que será que pode ser..."
    assert certo("I wonder if whoever did it is here", "Será que quem fez isso está aqui") == "Será que quem fez isso está aqui"
    assert certo("Do I know what it is?", "Será que sei o que é?") == "Será que sei o que é?"
    assert certo("My family's villa", "A vila da minha família") == "A casa de campo da minha família"
    assert certo("A small village", "Uma vila pequena") == "Uma vila pequena"
    assert certo("LET GO OF ME...!", "SOLTA EU...!") == "ME SOLTA...!"
    assert certo("Didn't I tell you to let go of me, Luce?!", "Eu não disse pra soltar eu, Luce?!") == "Eu não disse pra me soltar, Luce?!"
    assert certo("Let me see.", "Deixa eu ver.") == "Deixa eu ver."
    assert certo("YOU CAN'T TAKE THAT BACK!", "VOCÊ NÃO PODE TIRAR ISSO DE VOLTA!") == "VOCÊ NÃO PODE VOLTAR ATRÁS!"
    assert certo("Take that back!", "Tira isso de volta!") == "Retira o que disse!"
    assert certo("Okay, I take it back.", "Certo, tiro o que falei.") == "Certo, retiro o que falei."
    assert certo("I completely take it back!!", "Eu retrato completamente o que disse!!") == "Eu retiro completamente o que disse!!"
    assert certo("Take that off!", "Tira o que está vestindo!") == "Tira o que está vestindo!"


def test_tratamentos_do_ingles_saem_sempre_iguais():
    certo = conferencia.tratamento_certo
    assert certo("Your Majesty!", "Sua Majestade!") == "Vossa Majestade!"
    assert certo("I can't imagine His Majesty doing it", "Sua Majestade não faria isso") == "Sua Majestade não faria isso"
    assert certo("Your Majesty, Her Highness left", "Vossa Majestade, Sua Alteza saiu") == "Vossa Majestade, Sua Alteza saiu"
    assert certo("Pardon me, Lady Sophia!", "Com licença, Senhora Sophia!") == "Com licença, Lady Sophia!"
    assert certo("THE LADY IS HERE", "A SENHORA ESTÁ AQUI") == "A SENHORA ESTÁ AQUI"


def test_palavra_partida_pelo_tradutor_e_juntada():
    juntar = conferencia.sem_hifen_inventado
    assert juntar("we have m-mutual feelings", "a gente tem senti-mentos mútuos") == "a gente tem sentimentos mútuos"
    for certa in ("Bem-vindo", "Ding-dong", "o guarda-chuva", "Asahina-san"):
        assert juntar("Hello, Asahina-san", certa) == certa


def test_alerta_de_palavra_em_ingles():
    [alerta] = conferencia.alertas("The grim reaper marquis", "O MARQUÊS REAPER", "en")
    assert alerta.tipo == "ingles" and "REAPER" in alerta.mensagem
    # Com a palavra no glossário (a usuária escolheu manter), não avisa.
    assert conferencia.alertas("The grim reaper marquis", "O MARQUÊS REAPER", "en", glossario={"reaper"}) == []
    # Nomes e títulos comuns não contam.
    assert conferencia.alertas("Lady Luce and Carlo", "Lady Luce e Carlo", "en") == []


def test_alertas_de_coisa_a_mais_e_a_menos():
    assert [a.tipo for a in conferencia.alertas("Hey.", "Olá. O que foi?", "en")] == ["a_mais"]
    pulou = conferencia.alertas("I will never forgive you for what you did to my family", "Nunca.", "en")
    assert [a.tipo for a in pulou] == ["a_menos"]
    assert conferencia.alertas("The loser is a coward", "O perdedor é um covarde", "en") == []
    assert [a.tipo for a in conferencia.alertas("本当に", "本当に", "ja")] == ["sobra"]


def test_nomes_aportuguesados_voltam():
    assert conferencia.devolver_nomes("Prince Carlo!", "Príncipe Carlos!", "en") == "Príncipe Carlo!"
    assert conferencia.devolver_nomes("I have dogs.", "Eu tenho cães.", "en") == "Eu tenho cães."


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
        assert portugues.abrasileirar(portugal) == brasil, portugal


def test_nomes_que_o_glossario_aprende():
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
    assert glossario_auto.forma_de_exibir("grim reaper") == "Grim Reaper"
    # Não são nomes: pedaço de palavra cortada ("ADOR- ABLE"), pintas no corpo, som, erro de leitura de "OUT".
    nao_sao = ["YOU'RE SO ADOR- ABLE", "REALLY ADOR- ABLE!", "THE OTHER MOLES", "COUNT THE MOLES", "SHE HAS MOLES HERE",
               "FWIP", "FWIP FWIP", "GET OLT OF HERE", "I'M OLT OF IT"]
    assert glossario_auto.nomes_provaveis(nao_sao) == []


def test_ponto_de_abreviatura_nao_acaba_a_frase():
    assert conferencia.frases("Mr. Ito, come in. Hurry!") == ["Mr. Ito, come in.", "Hurry!"]
    assert conferencia.frases("CHAMEI A SRA. TARTAGLIA... E O DR. JEAN") == ["CHAMEI A SRA. TARTAGLIA...", "E O DR. JEAN"]
    assert conferencia.sem_o_inventado("Now, Miss Stalker", "Agora, Srta. Stalker", "en") is None  # nada a cortar
    assert conferencia.sem_o_inventado("ARE YOU ALRIGHT?", "ESTÁ BEM? SIM.", "en") == "ESTÁ BEM?"


def test_tratamento_prova_que_e_nome():
    from app.pipeline.glossario_auto import nomes_provaveis

    assert nomes_provaveis([
        "VISCOUNT ASTUTO, YOU'RE THE ONE WHO FORGED IT!", "HOW DARE YOU, VISCOUNT ASTUTO!",  # "astuto" existe em português
        "THE TARTAGLIA FAMILY SUPPORTS THE ARTS.", "I AM COUNTESS TARTAGLIA.", "THE PORTRAIT OF COUNT TARTAGLIA.",
        "ASAHINA-SAN, WAIT!", "IS ASAHINA- SAN HOME?",
    ]) == ["asahina", "astuto", "tartaglia"]
    assert nomes_provaveis([
        "MISS LANDLORD, OPEN UP!", "SORRY, MISS LANDLORD.",  # palavra do inglês: é traduzida
        "STA-RE", "STA-RE", "I'M GOING HOME! LING", "TICK LING!", "SAAAN!", "MY SAAAN!", "OH SAAAN...",  # pedaço de palavra e fala esticada
        "nezrurn jun hurtk hegrurin qun", "kumnn drirtrin epth hegrurin qunt", "tut tunt nhr hegrurin jun",  # ilegível
    ]) == []

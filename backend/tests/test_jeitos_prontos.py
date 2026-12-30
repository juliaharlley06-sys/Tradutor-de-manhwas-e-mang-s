"""Jeitos prontos de falar de si sem dizer se é homem ou mulher. Os do feminino não existem aqui: o app só procura outro jeito
para as falas que saíram no masculino."""

import pytest

from app.pipeline.jeitos_prontos import jeito_pronto
from app.pipeline.quem_fala import bem_escrita, serve_para_os_dois


@pytest.mark.parametrize(("ingles", "traducao", "pronta"), [
    # A frase inteira é isso.
    ("I'M SO TIRED...", "ESTOU TÃO CANSADO...", "QUE CANSAÇO..."),
    ("I'm exhausted, Mina.", "Estou exausto, Mina.", "Que cansaço, Mina."),
    ("I worked a lot. I'm exhausted.", "Trabalhei muito. Eu estou exausto.", "Trabalhei muito. Que cansaço."),
    ("I'm so surprised!", "Estou tão surpreso!", "Que surpresa!"),
    ("I was so scared!", "Fiquei tão assustado!", "Que susto!"),
    ("I'm worried.", "Estou preocupado.", "Isso me preocupa."),
    ("I'm just worried.", "Só tô preocupado.", "É só preocupação."),
    ("I was just curious...", "Eu tava só curioso...", "Era só curiosidade..."),
    ("I just got worried, Mina.", "Mas eu só fiquei preocupado, Mina.", "Mas foi só preocupação, Mina."),
    ("I wasn't just curious.", "Eu não estava só curioso.", "Não era só curiosidade."),
    ("I'm alive...!", "Estou vivo...!", "Sobrevivi...!"),
    # Com um nome no lugar.
    ("I'm not mad...", "Eu não tô bravo...", "Eu não tô com raiva..."),
    ("I'm so mad at him!", "Tô tão bravo com ele!", "Tô com tanta raiva dele!"),
    ("How could I be mad at you?", "Como eu ficaria bravo com você?", "Como eu ficaria com raiva de você?"),
    ("You're mad at me? I'm really mad at myself.", "Estou realmente bravo comigo.", "Estou com muita raiva de mim."),
    ("I'm so embarrassed by that.", "Estou tão envergonhado com isso.", "Estou com tanta vergonha disso."),
    ("I'm dizzy.", "Estou tonto.", "Estou com tontura."),
    ("I feel so guilty.", "Me sinto tão culpado.", "Sinto tanta culpa."),
    ("I felt relieved to see you.", "Me senti aliviado em te ver.", "Senti um alívio em te ver."),
    ("I'm so proud of you!", "Tô tão orgulhoso de você!", "Tenho tanto orgulho de você!"),
    ("I was never interested in it.", "Nunca estive interessado nisso.", "Nunca tive interesse nisso."),
    ("I was curious about you.", "Eu tava só curioso sobre você.", "Eu só tinha curiosidade sobre você."),
    ("I'm incredibly lucky.", "Me considero incrivelmente sortudo.", "Tenho muita sorte."),
    # Outras palavras.
    ("I'm looking forward to it.", "Estou ansioso por isso.", "Mal posso esperar por isso."),
    ("I was so excited to see you.", "Eu estava tão animado para te ver.", "Mal podia esperar para te ver."),
    ("I'm so excited!", "Estou tão animado!", "Mal posso esperar!"),
    ("I never said I was lonely.", "Eu nunca disse que estava solitário.", "Eu nunca disse que estava só."),
    ("I can't decide this on my own.", "Não posso decidir isso sozinho.", "Não posso decidir isso por conta própria."),
    ("To be honest, it's bad.", "Para ser honesto, é ruim.", "Para falar a verdade, é ruim."),
    ("Should I be honest with her?", "Devo ser honesto com ela?", "Devo falar a verdade para ela?"),
    ("Not as long as I'm alive!", "Não enquanto eu estiver vivo!", "Não enquanto eu viver!"),
    ("I made a promise to myself.", "Fiz uma promessa para mim mesmo.", "Fiz uma promessa para mim."),
    ("I'm busy today.", "Estou ocupado hoje.", "Estou sem tempo hoje."),
    ("Back when I was single since birth,", "Quando eu era solteiro desde o nascimento,", "Quando eu não tinha ninguém desde o nascimento,"),
    ("I'm still single.", "Ainda estou solteiro.", "Ainda não tenho ninguém."),
    ("I'm much older than you.", "Eu sou muito mais velho que você.", "Eu tenho muito mais idade que você."),
    ("I'm used to it.", "Estou acostumado com isso.", "Já me acostumei com isso."),
    ("I'm glad you're fine.", "Fico aliviado por você estar bem.", "É um alívio você estar bem."),
    ("I get anxious thinking about it.", "Eu fico ansioso pensando nisso.", "Me dá ansiedade pensar nisso."),
    ("I guess I got nervous.", "Acho que fiquei nervoso por causa disso.", "Acho que me deu um nervosismo por causa disso."),
    # "Fiquei decepcionado" → "me decepcionei".
    ("I also got disappointed.", "Eu também fiquei decepcionado.", "Eu também me decepcionei."),
    ("I'd be deeply disappointed.", "Eu ficaria profundamente decepcionado.", "Eu me decepcionaria profundamente."),
    ("I'm worried about you.", "Estou preocupado com você.", "Me preocupo com você."),
    ("I was so worried about you.", "Eu estava tão preocupado com você.", "Eu me preocupei tanto com você."),
    ("I got hurt.", "Fiquei machucado.", "Me machuquei."),
    ("I'm not used to it.", "Não estou acostumado com isso.", "Não me acostumei com isso."),
    ("I'm tired of waiting.", "Estou cansado de esperar.", "Me cansei de esperar."),
    ("I was really moved by it.", "Fiquei realmente emocionado com isso.", "Realmente me emocionei com isso."),
    ("I'm in love with you.", "Estou apaixonado por você.", "Me apaixonei por você."),
    ("I was distracted.", "Eu estava distraído.", "Eu me distraí."),
    ("He was curious. I also got disappointed.", "Ele estava curioso. Eu também fiquei decepcionado.", "Ele estava curioso. Eu também me decepcionei."),
    ("I'd be lost without you.", "Eu ficaria perdido sem você.", "Eu me perderia sem você."),
    # "Fui enganado" → "me enganaram".
    ("They'll think I was completely ignored!", "Vão pensar que fui completamente ignorado!", "Vão pensar que me ignoraram completamente!"),
    ("I was never invited.", "Eu nunca fui convidado.", "Nunca me convidaram."),
    ("I was betrayed!", "Fui traído!", "Me traíram!"),
    ("I was well treated.", "Fui bem tratado.", "Me trataram bem."),
    ("I was forced to come.", "Fui obrigado a vir.", "Me obrigaram a vir."),
    ("I feel like I'll be punished.", "Sinto que vou ser punido.", "Sinto que vão me punir."),
    ("I can't get caught!", "Não posso ser pego!", "Não podem me pegar!"),
    ("I'm being followed.", "Estou sendo seguido.", "Estão me seguindo."),
    ("Did I just get dumped?", "Acabei de ser abandonado?", "Acabaram de me abandonar?"),
    ("What if I get expelled?", "E se eu for expulso?", "E se me expulsarem?"),
    ("If I were caught...", "Se eu fosse descoberto...", "Se me descobrissem..."),
    ("I'd be fired.", "Eu seria demitido.", "Me demitiriam."),
    ("I'm afraid of being rejected.", "Tenho medo de ser rejeitado.", "Tenho medo de me rejeitarem."),
    ("I want to be loved.", "Eu quero ser amado.", "Quero que me amem."),
    ("I don't want to be touched.", "Não quero ser tocado.", "Não quero que me toquem."),
    ("I wanted to be loved.", "Eu queria ser amado.", "Queria que me amassem."),
])
def test_jeito_pronto(ingles, traducao, pronta):
    assert jeito_pronto(ingles, traducao) == pronta
    assert jeito_pronto(ingles, traducao.upper()) == pronta.upper()
    assert serve_para_os_dois(ingles, traducao, pronta) and bem_escrita(ingles, traducao, pronta)


@pytest.mark.parametrize(("ingles", "traducao"), [
    ("Thank you.", "Obrigado."),  # este quem acha é o tradutor
    ("I'm happy.", "Estou feliz."),
    ("He was tired. I left.", "Ele estava cansado. Eu fui embora."),  # não é quem fala
    ("I was deceived by him.", "Fui enganado por ele."),  # quem fez está na frase
    ("I'm tired and alone.", "Estou cansado e sozinho."),  # duas palavras
    ("I'm so tired. I'm locked in.", "Estou tão cansado. Estou trancado."),
    ("I'm tired and sad.", "Estou cansado e triste."),  # "me cansei e triste"
    ("I'm tired, sad and nervous.", "Estou cansado, triste e nervoso."),
    ("No! I-I'm tired of it.", "Não! E-estou cansado disso."),  # "E-me cansei"
    ("I, however, was invited.", "Eu, no entanto, fui convidado."),  # "eu, no entanto, me convidaram"
    ("I had no intention of being caught.", "Não tinha a intenção de ser pego."),  # "a intenção de me pegarem"
    ("I hate being chased.", "Odeio ser perseguido."),  # "que me persigam": cada verbo de um jeito
    ("I was brought here.", "Fui trazido aqui."),  # "me trouxeram"
    ("I was careless.", "Fui descuidado."),  # ninguém fez isso com ele
    ("I'm not single.", "Não sou solteiro."),  # "não não tenho ninguém"
    ("I was still unmarried.", "Eu ainda era solteiro."),  # podia ter alguém
    ("I'm locked in.", "Estou trancado."),  # "me tranquei" é outra coisa
    ("I've been away for a long time.", "Fico afastado há muito tempo."),  # "me afasto há muito tempo"
    ("I live by myself.", "Moro sozinho."),  # "moro por conta própria" também
    ("I ate alone with her.", "Eu estava sozinho com ela."),
    ("I was so busy with the party.", "Eu estava tão ocupado com a festa."),
    ("I'm nervous about the test.", "Estou ansioso por causa da prova."),  # não é vontade
])
def test_sem_jeito_pronto(ingles, traducao):
    assert jeito_pronto(ingles, traducao) is None

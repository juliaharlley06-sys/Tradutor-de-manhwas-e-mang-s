"""Melhorias vindas da análise de capítulos reais: português do Brasil, corte do que o tradutor
inventou, termos do glossário e páginas de propaganda repetidas."""

import io
import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.core.db import SessionLocal
from app.main import app
from app.models.tabelas import Bloco, Capitulo, Pagina
from app.pipeline import ocr
from app.pipeline.conferencia import sem_o_inventado
from app.pipeline.glossario_auto import frases_candidatas
from app.pipeline.ocr import BlocoDetectado, Linha
from app.pipeline.traducao_local import abrasileirar
from app.services import configuracoes, tarefas
from app.services.leitura import ler_capitulo
from app.services.manutencao import REGRA_PORTUGUES, rever_traducoes_antigas


@pytest.mark.parametrize(
    "antes, depois",
    [
        ("LAMENTO PELO QUE PASSASTE, MAS...", "LAMENTO PELO QUE PASSOU, MAS..."),
        ("Mas quero que acredites em mim.", "Mas quero que acredite em mim."),
        ("NÃO TE SINTAS MUITO CONFORTÁVEL, ESTÁ BEM?", "NÃO SE SINTA MUITO CONFORTÁVEL, CERTO?"),
        ("Desde o dia em que te tornaste minha mulher...", "Desde o dia em que se tornou minha mulher..."),
        ("ELENA, POR FAVOR PÁRA DE CHORAR.", "ELENA, POR FAVOR PARE DE CHORAR."),
        ("Sê gentil comigo, está bem?", "Seja gentil comigo, certo?"),
        ("Então me vou embora.", "Então vou embora."),
        ("TE CONTROLA, AL.", "SE CONTROLE, AL."),
        ("Te acalma. Não se preocupe.", "Se acalme. Não se preocupe."),
        ("PORQUE NÃO FICAM A NOITE?", "POR QUE NÃO FICAM A NOITE?"),
        ("O MEU ADORÁVEL ARNOLFO...", "MEU ADORÁVEL ARNOLFO..."),
        ("Te fiz sentir ansiosa, peço desculpa.", "Te fiz sentir ansiosa, peço desculpas."),
        ("Está bem.", "Tudo bem."),
        ("Os jornais falam da vossa relação.", "Os jornais falam da sua relação."),
        # Não mexe no que já é do Brasil.
        ("Eu fiz isso porque quis.", "Eu fiz isso porque quis."),
        ("Isso existe e é triste.", "Isso existe e é triste."),
        ("Que casas lindas.", "Que casas lindas."),
        ("Te ama muito.", "Te ama muito."),
        ("Ele assiste TV.", "Ele assiste TV."),
        # Casos achados em capítulos reais (versão 3 das regras).
        ("JÁ TE ACALMASTE?", "JÁ SE ACALMOU?"),
        ("Fiquei feliz por saber que não te cansaste de mim.", "Fiquei feliz por saber que não se cansou de mim."),
        ("ESTE ARTISTA É TÃO POPULAR QUE NEM CONSEGUES UMA RESERVA.", "ESTE ARTISTA É TÃO POPULAR QUE NEM CONSEGUE UMA RESERVA."),
        ("LIGH, LAMENTO IMENSO!", "LIGH, SINTO MUITO!"),
        ("NÃO É MUITO FORTE, POIS NÃO, LADY VIOLA?", "NÃO É MUITO FORTE, NÉ, LADY VIOLA?"),
        ("ELE É GIRO...", "ELE É FOFO..."),
        ("MINHAS DESCULPAS PARA SI TAMBÉM", "MINHAS DESCULPAS PARA VOCÊ TAMBÉM"),
        ("LHE DISSE QUE ERA COVARDE.", "EU LHE DISSE QUE ERA COVARDE."),
        ("SE ELA TE ESTÁ INCOMODANDO, LHE DIZ.", "SE ELA ESTÁ TE INCOMODANDO, DIGA A ELA."),
        ("SÓ QUERIA SABER SE TE ESTÁ DANDO BEM COM ELA.", "SÓ QUERIA SABER SE ESTÁ SE DANDO BEM COM ELA."),
        ("ELA PODE ESTAR A MONTAR UMA ARMADILHA.", "ELA PODE ESTAR MONTANDO UMA ARMADILHA."),
        ("ESTOU SIMPLESMENTE A USAR ESTA OPORTUNIDADE.", "ESTOU SIMPLESMENTE USANDO ESTA OPORTUNIDADE."),
        ("CARTAS A CONVIDAR-VOS PARA FESTAS.", "CARTAS A CONVIDAR VOCÊS PARA FESTAS."),
        ("ENTÃO, PORQUE NÃO NOS RECONCILIAMOS?", "ENTÃO, POR QUE NÃO NOS RECONCILIAMOS?"),
        ("FOI PORQUE EU NÃO PARAVA DE FALAR DELE?", "FOI PORQUE EU NÃO PARAVA DE FALAR DELE?"),
        ("VÊ, MINHA SENHORA?", "VIU, MINHA SENHORA?"),
        ("T-TE ACALMA, ELENA.", "S-SE ACALME, ELENA."),
        ("TENHO MESMO DE GANHAR.", "TENHO MESMO QUE GANHAR."),
        ("EM QUE RAIO ESTÁ PENSANDO...", "EM QUE DIABOS ESTÁ PENSANDO..."),
        ("ISTO É DIFÍCIL.", "ISSO É DIFÍCIL."),
        ("ANTES DE IRES EMBORA.", "ANTES DE IR EMBORA."),
        ("ELE ESTÁ SEMPRE METIDO EM SARILHOS!", "ELE ESTÁ SEMPRE METIDO EM ENCRENCA!"),
        ("Pensei que te tinha aborrecido...", "Pensei que tinha te aborrecido..."),
        ("O QUE SE PASSA COM ELA?", "O QUE ESTÁ ACONTECENDO COM ELA?"),
        ("PARECE LIGEIRAMENTE TORTO.", "PARECE UM POUCO TORTO."),
        ("ESTÁ BEM, EU ACEITO.", "TUDO BEM, EU ACEITO."),
        ("DEVIAS DESCANSAR.", "DEVIA DESCANSAR."),
        ("VISITE O SÍTIO WEB:", "VISITE O SITE:"),
        # Não mexe no que já é do Brasil.
        ("ALGUMA COISA NÃO ESTÁ BEM...", "ALGUMA COISA NÃO ESTÁ BEM..."),
        ("ELE ESTÁ BEM.", "ELE ESTÁ BEM."),
        ("Ele lhe diz a verdade.", "Ele lhe diz a verdade."),
        ("Que saias lindas.", "Que saias lindas."),
        ("Ele insiste.", "Ele insiste."),
        ("Que contraste!", "Que contraste!"),
        ("Não gaste tudo.", "Não gaste tudo."),
        ("A coisa em si é simples.", "A coisa em si é simples."),
        ("Ele fez isso por si mesmo.", "Ele fez isso por si mesmo."),
        # Achados lendo traduções reais do modelo.
        ("Acabámos de chegar.", "Acabamos de chegar."),
        ("Vou até ao fim.", "Vou até o fim."),
        ("Quero o pequeno almoço.", "Quero o café da manhã."),
        ("Vou te escolher a ti.", "Vou escolher você."),
        ("É suposto eu ficar aqui?", "É para eu ficar aqui?"),
        ("Não é suposto fazeres isso.", "Não é para fazer isso."),
        ("Estou eu a ficar louco?", "Estou eu ficando louco?"),
        ("E perderes tudo?", "E perder tudo?"),
        ("Te sentes bem?", "Se sente bem?"),
        ("Ele se tinha amolecido.", "Ele tinha se amolecido."),
        ("Elas e mulheres.", "Elas e mulheres."),
        ("Ele disse-o ontem.", "Ele o disse ontem."),
        ("Disse-o você mesmo.", "Disse-o você mesmo."),
        ("Se te sentes bem, não devias exagerar.", "Se você se sente bem, não devia exagerar."),
        ("Se te lembra algo, diga.", "Se te lembra algo, diga."),
        # Versão 5: achados lendo todas as traduções reais.
        ("SE PASSA ALGUMA COISA?", "ESTÁ ACONTECENDO ALGUMA COISA?"),
        ("Passa-se alguma coisa?", "Está acontecendo alguma coisa?"),
        ("É DEMASIADO MOLE.", "É MOLE DEMAIS."),
        ("Demasiado lento!", "Lento demais!"),
        ("É demasiado para mim.", "É demais para mim."),
        ("A ESTE RITMO NÃO VAI DAR.", "NESTE RITMO NÃO VAI DAR."),
        ("SE ESTÁ SÓ A ENTREGÁ-LOS, PODIA TER UM CRIADO...", "SE ESTÁ SÓ ENTREGANDO-OS, PODIA TER UM CRIADO..."),
        ("ELE ESTAVA A SEGURÁ-LA O TEMPO TODO?", "ELE ESTAVA SEGURANDO-A O TEMPO TODO?"),
        ("AQUELES DOIS PARECEM ESTAR A SE DIVERTIR.", "AQUELES DOIS PARECEM ESTAR SE DIVERTINDO."),
        ("Tenho andado a querer falar com você.", "Tenho andado querendo falar com você."),
        ("NÃO ME VAI BEIJAR MAIS?", "NÃO VAI ME BEIJAR MAIS?"),
        ("Tenho certeza que não me pode perdoar.", "Tenho certeza que não pode me perdoar."),
        ("Coisas que me quer perguntar.", "Coisas que quer me perguntar."),
        ("Mas não me podes perdoar agora...", "Mas não pode me perdoar agora..."),
        ("Me tenho perguntado desde a festa.", "Tenho me perguntado desde a festa."),
        ("Te tinha avisado.", "Tinha te avisado."),
        ("Me vai beijar?", "Vai me beijar?"),
        ("O corpo é tão sensível, a minha voz...", "O corpo é tão sensível, minha voz..."),
        ("DESCULPA POR TE TER DEIXADO ANSIOSO.", "DESCULPA POR TER TE DEIXADO ANSIOSO."),
        ("Deve se ter cansado de mim.", "Deve ter se cansado de mim."),
        ("Deve-se ter cansado de mim.", "Deve ter se cansado de mim."),
        ("NA ALTURA, AS GAROTAS TINHAM MEDO DE MIM.", "NA ÉPOCA, AS GAROTAS TINHAM MEDO DE MIM."),
        ("Houve uma altura em que ele mentiu.", "Houve uma época em que ele mentiu."),
        ("NÃO TEREMOS HIPÓTESE.", "NÃO TEREMOS CHANCE."),
        ("E PERDEU A HIPÓTESE DE FAZER UM MOVIMENTO.", "E PERDEU A CHANCE DE FAZER UM MOVIMENTO."),
        ("COMO CORREU A NOITE PASSADA?", "COMO FOI A NOITE PASSADA?"),
        ("ENTÃO TEM DE O FAZER COM O SEU CORPO!", "ENTÃO TEM QUE O FAZER COM O SEU CORPO!"),
        ("E SE APANHAS UM RESFRIADO OU ASSIM?", "E SE PEGA UM RESFRIADO OU ALGO ASSIM?"),
        ("SÓ ME APETECE TE INCOMODAR.", "SÓ QUERO TE INCOMODAR."),
        ("PERCEBIDO.", "ENTENDIDO."),
        ("ESTOU CONTANDO CONSIGO.", "ESTOU CONTANDO COM VOCÊ."),
        ("Desejam falar consigo, Lady Luce.", "Desejam falar com você, Lady Luce."),
        ("LESTE O JORNAL?", "LEU O JORNAL?"),
        ("MAS COMO SAÍSTE?", "MAS COMO SAIU?"),
        ("RAPIDAMENTE CARREGÁMO-LA PARA O QUARTO.", "RAPIDAMENTE CARREGAMO-LA PARA O QUARTO."),
        ("SÓ PRECISO IR À CASA DE BANHO...", "SÓ PRECISO IR AO BANHEIRO..."),
        ("Onde fica a casa de banho?", "Onde fica o banheiro?"),
        ("A BANHEIRO NÃO É POR AQUI?", "O BANHEIRO NÃO É POR AQUI?"),
        ("A IRMÃ DESMAIOU NA BANHEIRO.", "A IRMÃ DESMAIOU NO BANHEIRO."),
        ("O ecrã apagou.", "A tela apagou."),
        ("VOCÊS OS DOIS SE DÃO BEM.", "VOCÊS DOIS SE DÃO BEM."),
        ("NÃO É ASSIM TÃO ASSUSTADOR.", "NÃO É TÃO ASSUSTADOR ASSIM."),
        ("NÃO, NÃO HÁ LÁ NADA.", "NÃO, NÃO HÁ NADA LÁ."),
        ("QUANDO É QUE ISTO ACABA?", "QUANDO ISSO ACABA?"),
        ("Vai-te embora.", "Vá embora."),
        ("VÁ LÁ, BEBE!", "VAMOS, BEBE!"),
        ("POR FAVOR, VEM TE SENTAR AQUI.", "POR FAVOR, VENHA SE SENTAR AQUI."),
        ("SE TE SENTE BEM, NÃO DEVIA EXAGERAR.", "SE VOCÊ SE SENTE BEM, NÃO DEVIA EXAGERAR."),
        ("ESTÁ MESMO TE DANDO BEM COM ELA?", "ESTÁ MESMO SE DANDO BEM COM ELA?"),
        ("NÃO TEM QUE TE DESCULPAR.", "NÃO TEM QUE SE DESCULPAR."),
        ("NUNCA MAIS TE APROXIMES DE MIM.", "NUNCA MAIS SE APROXIME DE MIM."),
        ("NÃO DANÇAS UMA DANÇA COMIGO?", "NÃO DANÇA UMA DANÇA COMIGO?"),
        ("NÃO TOQUES NAQUELE QUADRO!", "NÃO TOQUE NAQUELE QUADRO!"),
        ("Se me amas, fica.", "Se me ama, fica."),
        ("ACABEI POR ADORMECER.", "ACABEI ADORMECENDO."),
        ("ACABÁMOS POR FICAR...", "ACABAMOS FICANDO..."),
        ("OLHA, VÊ?", "OLHA, VIU?"),
        ("POR UM TIPO MAIS VELHO COMO EU...", "POR UM CARA MAIS VELHO COMO EU..."),
        ("ATÉ CHEGARMOS A CASA.", "ATÉ CHEGARMOS EM CASA."),
        ("Estive à sua espera.", "Estive esperando por você."),
        ("Estou à espera dele.", "Estou esperando ele."),
        ("POR QUÊ DEIXAR ESTE RETRATO?", "POR QUE DEIXAR ESTE RETRATO?"),
        ("PORQUÊ DEIXAR ESTE RETRATO?", "POR QUE DEIXAR ESTE RETRATO?"),
        ("Não sei porquê.", "Não sei por quê."),
        ("O QUE ELA ESTÁ PLANEANDO?", "O QUE ELA ESTÁ PLANEJANDO?"),
        ("POR ISSO, TE CERTIFICA DE MATAR ELE.", "POR ISSO, SE CERTIFIQUE DE MATAR ELE."),
        # Não mexe no que já é do Brasil (parecidos com os de cima).
        ("Nessa altura do campeonato, tanto faz.", "Nessa altura do campeonato, tanto faz."),
        ("Tenho uma hipótese sobre o crime.", "Tenho uma hipótese sobre o crime."),
        ("Como correu tão rápido?", "Como correu tão rápido?"),
        ("Ele está satisfeito consigo mesmo.", "Ele está satisfeito consigo mesmo."),
        ("Não consigo mexer o corpo.", "Não consigo mexer o corpo."),
        ("Ele levou a espada consigo.", "Ele levou a espada consigo."),
        ("O sol nasce a leste.", "O sol nasce a leste."),
        ("Ele foi para o leste.", "Ele foi para o leste."),
        ("Não é assim tão grande quanto parece.", "Não é assim tão grande quanto parece."),
        ("Vá lá!", "Vá lá!"),
        ("Não, danças não.", "Não, danças não."),
        ("Que casas lindas.", "Que casas lindas."),
        ("Não sei o porquê disso.", "Não sei o porquê disso."),
        ("Não sou do tipo que fala assim.", "Não sou do tipo que fala assim."),
        ("Ela vai te lembrar disso.", "Ela vai te lembrar disso."),
        ("Se vai chover, fico em casa.", "Se vai chover, fico em casa."),
        ("T-TE VAI CHAMAR.", "T-TE VAI CHAMAR."),
        ("Então, te lembra?", "Então, te lembra?"),
        ("Vou ao banheiro.", "Vou ao banheiro."),
        # Versão 6 (obras em inglês traduzidas pelo gratuito em dez/2026)
        ("BEM-VINDO A CASA, QUERIDO.", "BEM-VINDO DE VOLTA, QUERIDO."),
        ("Tem cuidado com ele.", "Tome cuidado com ele."),
        ("Tem calma.", "Tenha calma."),
        ("Sou muito boa a fazer chá.", "Sou muito boa em fazer chá."),
        ("Deitei fora as cartas.", "Joguei fora as cartas."),
        ("Vou deitar isso fora.", "Vou jogar isso fora."),
        ("Os gémeos chegaram.", "Os gêmeos chegaram."),
        ("Mensagens anónimas.", "Mensagens anônimas."),
        ("SE MUDOU PARA AQUI", "SE MUDOU PARA CÁ"),
        ("Venha pra aqui.", "Venha pra cá."),
        ("Havia alguém à espreita em volta da casa.", "Havia alguém rondando a casa."),
        ("Tem alguém à espreita por aí.", "Tem alguém rondando por aí."),
        ("Devia sempre começar por ter fotos.", "Devia sempre começar tendo fotos."),
        ("Você te machucou?", "Você se machucou?"),
        ("Se o engolires, morres.", "Se o engolir, morre."),
        ("Quando fores lá, avisa.", "Quando for lá, avisa."),
        ("Serás minha.", "Será minha."),
        ("Não quero te ver a sofrer.", "Não quero te ver sofrendo."),
        ("Ela vê-o a correr.", "Ela o vê correndo."),
        ("UMA VEZ, ELE FOI APANHADO A GUARDAR ESCUTAS.", "UMA VEZ, ELE FOI PEGO GUARDANDO ESCUTAS."),
        ("Não o ouças.", "Não o ouça."),
        ("Não chores.", "Não chore."),
        ("Não pares!", "Não pare!"),
        ("Não te atrevas!", "Não se atreva!"),
        ("Espero que possas vir.", "Espero que possa vir."),
        ("Se me tocares, grito.", "Se me tocar, grito."),
        ("DE ONDE CONTINUAS A APARECER?!", "DE ONDE CONTINUA APARECENDO?!"),
        ("Se ele continuasse a correr...", "Se ele continuasse correndo..."),
        ("Você pertences a mim.", "Você pertence a mim."),
        ("Por que perguntas isso?", "Por que pergunta isso?"),
        ("Porque é que fizeste isso...?", "Por que fez isso...?"),
        ("Não me consigo mexer.", "Não consigo me mexer."),
        ("Ele não se vai mexer.", "Ele não vai se mexer."),
        ("Perdi o controlo.", "Perdi o controle."),
        ("Apanhei um resfriado.", "Peguei um resfriado."),
        ("Fomos apanhados!", "Fomos pegos!"),
        ("Te apanhei!", "Te peguei!"),
        ("Vou apanhar um pouco de ar fresco.", "Vou tomar um pouco de ar fresco."),
        ("Vai te sentir bem.", "Vai se sentir bem."),
        ("Deve te sentir nojento.", "Deve se sentir nojento."),
        ("Quem é o tipo ali?", "Quem é o cara ali?"),
        ("Um tipo estranho apareceu.", "Um cara estranho apareceu."),
        ("Não tenho fome.", "Não estou com fome."),
        ("Tens fome?", "Está com fome?"),
        ("Já não.", "Não mais."),
        ("Você me deste um susto.", "Você me deu um susto."),
        ("Raios partam!", "Droga!"),
        ("Isso é mau.", "Isso é ruim."),
        ("É mau para a saúde.", "É ruim para a saúde."),
        ("Nada mau.", "Nada mal."),
        ("Por favor, te mexa.", "Por favor, se mexa."),
        ("Tudo bem, te acalma.", "Tudo bem, se acalme."),
        ("Então te despacha.", "Então se apresse."),
        ("Vou ter com ele.", "Vou até ele."),
        ("Vem ter comigo.", "Vem até mim."),
        ("Na paragem de autocarro.", "Na parada de ônibus."),
        ("Gostava de poder ajudar.", "Gostaria de poder ajudar."),
        ("Seu cobarde!", "Seu covarde!"),
        ("Todos, excepto ele.", "Todos, exceto ele."),
        ("Ele contactou a polícia.", "Ele contatou a polícia."),
        ("Terei de ir.", "Terei que ir."),
        ("Só um bocadinho.", "Só um pouquinho."),
        ("Ela coseu o vestido.", "Ela costurou o vestido."),
        ("Se houver alguma hipótese.", "Se houver alguma chance."),
        # ...e o que essas regras não podem estragar
        ("Você está a par disso?", "Você está a par disso?"),
        ("Estou a favor.", "Estou a favor."),
        ("TEREMOS MENOS TEMPO PARA NOS VER A PARTIR DE AMANHÃ.", "TEREMOS MENOS TEMPO PARA NOS VER A PARTIR DE AMANHÃ."),
        ("Continuou a partir daí.", "Continuou a partir daí."),
        ("Estava fazendo-o.", "Estava fazendo-o."),
        ("Eu o controlo bem.", "Eu o controlo bem."),
        ("Ele apanhou do pai.", "Ele apanhou do pai."),
        ("Vai apanhar!", "Vai apanhar!"),
        ("Quero te sentir bem perto.", "Quero te sentir bem perto."),
        ("O melhor a fazer é esperar.", "O melhor a fazer é esperar."),
        ("Tenho medo.", "Tenho medo."),
        ("Que negócio pode ter com Sua Alteza?", "Que negócio pode ter com Sua Alteza?"),
        ("Não sou desse tipo.", "Não sou desse tipo."),
        ("Ele é mau.", "Ele é mau."),
        ("Que mau humor.", "Que mau humor."),
        ("Pokémon, também, parabéns.", "Pokémon, também, parabéns."),
    ],
)
def test_abrasileirar_formas_de_portugal(antes, depois):
    assert abrasileirar(antes) == depois


def test_corta_o_que_o_tradutor_inventou():
    assert sem_o_inventado("Are you alright?", "Está bem? - Sim.", "en") == "Está bem?"
    assert sem_o_inventado("Sophia!", "Sophia! Não!", "en") == "Sophia!"
    assert sem_o_inventado("Ah, yeah.", "Ah, sim. Eu...", "en") == "Ah, sim."
    assert sem_o_inventado("Hello, my friend!", "Olá, meu amigo!", "en") is None


def test_frase_comum_nao_vira_termo():
    assert frases_candidatas("timing", ["what kind of timing is this", "kind of timing again"]) == ["timing"]
    assert frases_candidatas("reaper", ["the grim reaper", "grim reaper comes"])[0] == "grim reaper"


# ---------- Páginas de propaganda repetidas ----------

def _imagem(cor):
    buffer = io.BytesIO()
    Image.new("RGB", (80, 120), cor).save(buffer, format="PNG")
    return buffer.getvalue()


class LeitorFalso:
    def __init__(self):
        self.trava = ocr.leitor.trava
        self.lidas = 0

    def preparar(self, idioma):
        pass

    def ler_pagina(self, caminho, idioma):
        self.lidas += 1
        caixa = [[5, 5], [60, 5], [60, 20], [5, 20]]
        return [BlocoDetectado(5, 5, 56, 16, "HELLO THERE!", 0.97, False, [Linha("HELLO THERE!", 0.97, caixa)])]


def _ler(capitulo_id):
    tarefa_id = tarefas.criar(capitulo_id)
    tarefas.executar(tarefa_id, lambda t: ler_capitulo(t, capitulo_id, "en", refazer=False), capitulo_id)
    return tarefas.obter(tarefa_id)


def test_paginas_iguais_em_varios_capitulos_sao_propaganda(monkeypatch):
    leitor = LeitorFalso()
    monkeypatch.setattr("app.services.leitura.leitor", leitor)
    propaganda = _imagem((200, 30, 90))
    with TestClient(app) as client:
        obra = client.post("/api/obras", json={"titulo": "Com propaganda", "idioma_original": "en"}).json()

        def importar(numero, cor):
            arquivos = [("arquivos", ("1.png", _imagem(cor), "image/png")), ("arquivos", ("2.png", propaganda, "image/png"))]
            return client.post(f"/api/obras/{obra['id']}/capitulos", files=arquivos, data={"numero": str(numero)}).json()["id"]

        # Dois capítulos: ainda não dá para saber que a página 2 é propaganda.
        cap1 = importar(1, (10, 10, 10))
        cap2 = importar(2, (20, 20, 20))
        _ler(cap1)
        assert leitor.lidas == 2
        # O terceiro com a mesma página: ela vira propaganda (também nos capítulos já lidos).
        cap3 = importar(3, (30, 30, 30))
        tarefa = _ler(cap3)
        assert leitor.lidas == 3  # só a página da história do capítulo 3
        assert "Pulei 1 página de propaganda repetida" in tarefa["etapa"]

        with SessionLocal() as db:
            for capitulo_id in (cap1, cap2, cap3):
                paginas = db.get(Capitulo, capitulo_id).paginas
                assert [p.propaganda for p in paginas] == [False, True]
                assert paginas[1].blocos == [] and paginas[1].ocr_feito_em is not None
                assert paginas[1].limpeza_feita_em is not None and paginas[1].arquivo_limpo is None

        # A página de propaganda é tirada do capítulo (como os créditos escritos nas páginas).
        detalhe = client.get(f"/api/capitulos/{cap1}").json()
        assert len(detalhe["paginas"]) == 1 and detalhe["paginas"][0]["ordem"] == 1
        assert detalhe["paginas_propaganda"] == 1 and detalhe["total_paginas"] == 1
        _ler(cap2)
        assert leitor.lidas == 4  # o capítulo 2 lê só a página da história


def test_termo_automatico_ruim_sai_e_o_texto_e_traduzido_de_novo():
    from app.models.tabelas import Obra, Termo
    from app.services.manutencao import tirar_termos_automaticos_ruins

    with SessionLocal() as db:
        obra = Obra(titulo="Termo ruim", idioma_original="en")
        db.add(obra)
        db.flush()
        capitulo = Capitulo(obra_id=obra.id, numero=1)
        db.add(capitulo)
        db.flush()
        pagina = Pagina(capitulo_id=capitulo.id, ordem=1, arquivo="x.png", largura=10, altura=10,
                        insercao_feita_em=datetime.now())
        db.add(pagina)
        db.flush()
        comuns = dict(pagina_id=pagina.id, x=0, y=0, largura=5, altura=5, confianca=0.95, vertical=False)
        db.add_all([
            Termo(obra_id=obra.id, original="Kind Of Timing", traducao="Tipo de Temporização", origem="auto"),
            Termo(obra_id=obra.id, original="Grim Reaper", traducao="Ceifador", origem="auto"),
            Termo(obra_id=obra.id, original="Lady of Light", traducao="Dama da Luz", origem="usuaria"),
            Bloco(ordem=1, texto_original="IS IT THAT KIND OF TIMING?", traducao="É O TIPO DE TEMPORIZAÇÃO?", **comuns),
            Bloco(ordem=2, texto_original="HELLO.", traducao="OLÁ.", **comuns),
        ])
        db.commit()
        obra_id, capitulo_id, pagina_id = obra.id, capitulo.id, pagina.id

    assert tirar_termos_automaticos_ruins() == [capitulo_id]
    with SessionLocal() as db:
        assert sorted(t.original for t in db.scalars(select(Termo).where(Termo.obra_id == obra_id))) == [
            "Grim Reaper", "Lady of Light"
        ]
        pagina = db.get(Pagina, pagina_id)
        assert [b.traducao for b in pagina.blocos] == [None, "OLÁ."]
        assert pagina.insercao_desatualizada


def test_traducoes_antigas_passam_pelas_regras_novas():
    with SessionLocal() as db:
        from app.models.tabelas import Obra

        obra = Obra(titulo="Traduções antigas", idioma_original="en")
        db.add(obra)
        db.flush()
        capitulo = Capitulo(obra_id=obra.id, numero=1)
        db.add(capitulo)
        db.flush()
        pagina = Pagina(capitulo_id=capitulo.id, ordem=1, arquivo="x.png", largura=10, altura=10,
                        ocr_feito_em=datetime.now(), insercao_feita_em=datetime.now())
        db.add(pagina)
        db.flush()
        comuns = dict(pagina_id=pagina.id, x=0, y=0, largura=5, altura=5, confianca=0.95, vertical=False)
        db.add_all([
            Bloco(ordem=1, texto_original="I'M SORRY FOR WHAT YOU WENT THROUGH.", traducao="LAMENTO PELO QUE PASSASTE.", **comuns),
            Bloco(ordem=2, texto_original="ARE YOU ALRIGHT?", traducao="ESTÁ BEM? - SIM.",
                  alertas_json=json.dumps([{"tipo": "a_mais", "mensagem": "x"}]), **comuns),
            Bloco(ordem=3, texto_original="STOP.", traducao="PÁRA, POR FAVOR.", traducao_editada=True, **comuns),
        ])
        db.commit()
        capitulo_id, pagina_id = capitulo.id, pagina.id

    configuracoes._gravar({})
    assert capitulo_id in rever_traducoes_antigas()
    with SessionLocal() as db:
        pagina = db.get(Pagina, pagina_id)
        assert [b.traducao for b in pagina.blocos] == ["LAMENTO PELO QUE PASSOU.", "TUDO BEM?", "PÁRA, POR FAVOR."]
        assert pagina.blocos[1].alertas_json == "[]"
        assert pagina.insercao_desatualizada
    assert configuracoes.versao_feita("portugues") == REGRA_PORTUGUES
    assert rever_traducoes_antigas() == []  # uma vez só
    configuracoes._gravar({})


def test_detector_de_portugal():
    from app.pipeline.traducao_local import restos_de_portugal

    assert restos_de_portugal("JÁ TE ACALMASTE?")
    assert restos_de_portugal("Tu és linda.")
    assert restos_de_portugal("Diz-lhe a verdade.")
    assert restos_de_portugal("Fá-lo-ei amanhã.")
    assert restos_de_portugal("Estou a comer.")
    assert restos_de_portugal("Lamento imenso.")
    for portugues in ["Era suposto ficares.", "Com quem era suposto.", "O disse você mesmo.", "Acabámos.", "Até ao fim.", "O pequeno almoço.", "Vou te escolher a você."]:
        assert restos_de_portugal(portugues), portugues
    for brasileiro in ["Ele é muito bonito.", "Que contraste!", "Isso existe.", "T-te amo.", "Vou fazê-lo agora.",
                       "Estou comendo.", "Sinto muito.", "Você está bem?"]:
        assert restos_de_portugal(brasileiro) == [], brasileiro
    # Versão 5: o que a troca não alcança (ou não é seguro trocar) e precisa ser traduzido de novo.
    for portugues in ["TREINAS SEMPRE COM TODO MUNDO ASSIM?", "A REPLANTAR AS FLORES?",
                      "SINTO OS MEUS SENTIMENTOS DE ANSIEDADE A DESAPARECER.", "MAS COM TODA ESTA GENTE A VER...",
                      "ELENA, A FUGIR SEM DIZER UMA PALAVRA...", "CARTAS A CONVIDAR VOCÊS PARA FESTAS.",
                      "TE VER A FAZER ESSA CARA...", "E COM O PRÍNCIPE A APOIÁ-LO, ELE VEM.", "É demasiado.", "Se passa alguma coisa?", "Me apetece sair.",
                      "Estava à espera.", "A banheiro é ali.", "Não me vai beijar?", "Como saíste?", "Leste o livro?",
                      "Carregámo-la.", "Acabei por ficar.", "Vocês os dois.", "Nessa altura, já era tarde.",
                      "Não teremos hipótese.", "Falei consigo ontem.", "Planeando tudo.", "Porquê deixar isso?"]:
        assert restos_de_portugal(portugues), portugues
    for brasileiro in ["PREFIRO MORRER A TE TOCAR.", "VOU TER QUE ME CONTER A PARTIR DE AGORA...",
                       "TENHO QUE OBRIGAR A SENHORA VIOLA A DESISTIR DELE.", "É A MULHER COM QUEM QUERO PASSAR A VIDA.",
                       "Tenho muito trabalho a fazer.", "Não há tempo a perder.", "Ele voltou a sair.",
                       "Ajude o paciente a escapar!", "Estou prestes a começar.", "VÃO PRESSIONÁ-LO A PERDER!", "Em vez de a trair...",
                       "Se eu a ver de novo...", "Não tenho nada a ver com ela.", "A partir de agora, sim.",
                       "Que casas lindas.", "Garotas, venham aqui.", "Ele está satisfeito consigo mesmo.",
                       "Não consigo dormir.", "O sol nasce a leste.", "Vou ao banheiro.", "Não sei o porquê.",
                       "Não é assim tão grande quanto parece.", "Estou esperando você.", "Ele vai me beijar."]:
        assert restos_de_portugal(brasileiro) == [], brasileiro
    # Versão 6: o que sobra sem troca é marcado (e traduzido de novo); o que é do Brasil, não.
    for portugues in ["Bem-vindo a casa.", "Tem cuidado.", "Sou boa a fazer chá.", "Ele deitou fora.", "Os gémeos.",
                      "Veio para aqui.", "Ficou à espreita por aí.", "Começa por ler.", "Perdi o controlo.",
                      "Te apanhei!", "Não te quero ver a sofrer.", "Não se vai mexer.", "Raios partam!",
                      "Vou ter com ele.", "Gostava de poder ir.", "Estou a falar.",
                      "ATÉ LHE ENVIOU UM ANÔNIMO A SEGUIR O KURAMA."]:
        assert restos_de_portugal(portugues), portugues
    for brasileiro in ["Você está a par disso?", "Estou a favor.", "Eu o controlo bem.", "Ele apanhou do pai.",
                       "Vai apanhar!", "Quero te sentir bem perto.", "O melhor a fazer é esperar.", "Ele é mau.",
                       "Não sou desse tipo.", "Pokémon", "Continuou a partir daí.", "A seguir, o jantar.",
                       "PARA NOS VER A PARTIR DE AMANHÃ."]:
        assert restos_de_portugal(brasileiro) == [], brasileiro


# Português do Brasil bom, no estilo de diálogo de manhwa: as regras (no modo do Claude) não podem
# mudar nada e o detector não pode marcar nada. Se uma regra nova quebrar uma destas, ela está errada.
FRASES_DO_BRASIL = [
    # "consigo" de conseguir
    "Não consigo dormir sem você.", "Acho que consigo sozinho.", "Fica tranquilo, consigo sim.",
    "Eu consigo fazer isso!", "Se eu me concentrar, consigo vencer ele.", "Não consigo mais aguentar essa dor.",
    "Ele fala consigo mesmo o tempo todo.",
    # lugares, mulheres, olhares
    "Já visitei muitos lugares estranhos.", "Homens e mulheres, todos para fora!",
    "Mulheres não choram por qualquer coisa.", "Senti os olhares de todo mundo em mim.",
    "Esses olhares me dão arrepios.", "Vamos procurar em outros lugares.",
    # ênclise que está certa no Brasil
    "Disse-o você mesmo.", "Prazer em conhecê-lo, senhor.", "Vou protegê-la, custe o que custar.",
    "Não posso deixá-lo sozinho.", "Por favor, ajude-a!", "Encontrei-o no corredor ontem.", "Sente-se, por favor.",
    # "tipo de coisa", "a leste"
    "Que tipo de coisa é essa?", "Esse tipo de gente me irrita.", "O castelo fica a leste daqui.",
    "Eles fugiram para o leste.", "O exército avança a leste do rio!",
    # próclise do Brasil
    "Me deixa em paz!", "Te amo, sabia?", "Me diz a verdade.", "Se acalma, tá tudo bem.", "Ele me disse que viria.",
    "Você vai me ajudar ou não?", "Ela tinha me avisado.", "Não me olhe assim.", "Eu te devo uma, cara.",
    "Me desculpa, não foi por mal.", "Ele está me seguindo há dias.", "Quero te mostrar uma coisa.",
    # gírias e jeito brasileiro
    "Cara, que sinistro!", "Valeu, mano!", "Bora comer alguma coisa?", "Tô morrendo de fome.",
    "Tá ligado no que eu disse?", "Que massa, ficou top!", "Ué, cadê todo mundo?", "Nossa, que susto!",
    "Poxa, você podia ter avisado.", "Para de zoar comigo!", "Pega leve com ele.", "Ele ficou puto comigo.",
    "Caramba, deu ruim!", "Fala sério, de novo isso?", "A gente se vê amanhã, beleza?",
    "Tô nem aí pro que eles pensam.", "Esse cara é muito folgado.", "Que mico, todo mundo viu!",
    # palavras que no Brasil têm outro sentido
    "Você não percebeu nada?", "Ninguém percebeu que ele saiu.", "Percebi que você estava triste.",
    "Vamos passar o fim de semana no sítio do meu avô.", "Ela estava de camisola quando abriu a porta.",
    "Acho que comi demais, tô constipado.", "A esquadra inimiga está se aproximando!",
    "O Sumo Sacerdote quer falar com você.", "Vossa Majestade, os convidados chegaram.",
    "Vossa Alteza não deveria estar aqui.", "Isto é, se você quiser ir.",
    # perguntas, "por que", "está bem"
    "Por que você fez isso?", "Você foi embora por quê?", "Porque eu te amo, entendeu?", "Eu fiquei porque quis.",
    "Não sei o porquê disso tudo.", "Você está bem?", "Ele está bem, só um pouco cansado.",
    "Está bem, eu vou com você.", "Pois não? Posso ajudar?",
    # possessivo sem nome depois
    "A minha é maior que a sua.", "O meu ficou lá em casa.", "Meu Deus, o que aconteceu aqui?",
    # parecem verbos com "tu", mas não são
    "Que lindas flores!", "Que belas palavras, senhor.", "Que saudades de você!", "Ninjas não desistem!",
    "Espadas não mentem.", "Lágrimas não resolvem nada.", "Nunca vi coisas assim.", "Não tenho armas comigo.",
    "Existe alguém aí?", "Ele parece triste hoje.", "Celeste, venha cá!",
    # "a" + infinitivo que é do Brasil
    "Ele me ensinou a lutar.", "Tenho muito a perder.", "Ela começou a chorar do nada.",
    "Isso não tem nada a ver com você.", "Foi a primeira a chegar.", "Estou disposta a tudo.",
    "Voltei a treinar ontem.", "A partir de hoje, você trabalha aqui.",
    # dia a dia
    "Você não precisa se preocupar.", "Ele guardou o segredo até o fim.", "Estou esperando você há horas!",
    "O que está acontecendo aqui?", "Vamos embora daqui, agora!", "Não acredito que você fez isso.",
    "Você tem certeza disso?", "Tenho que ir, desculpa.", "Eu me lembro de tudo.",
    "Nessa altura do campeonato, tanto faz.", "Nesta altura do campeonato, não dá para desistir.",
    "Ele estava a poucos metros de mim.", "Fiquei de olho nele o tempo todo.", "Você me deve um favor.",
    "Não é assim que funciona.", "Eu vou com você até o fim.", "Estou com você, não se preocupe.",
    "Ele se casou com ela no ano passado.", "Você se lembra de mim?", "Eles se conheceram na escola.",
    "Isso é demais pra mim.",
]


def test_frases_do_brasil_nao_mudam_nem_sao_marcadas():
    from app.pipeline.traducao_local import restos_de_portugal

    assert len(FRASES_DO_BRASIL) >= 80
    for frase in FRASES_DO_BRASIL:
        for versao in (frase, frase.upper()):  # os balões costumam vir em CAIXA ALTA
            assert abrasileirar(versao, do_claude=True) == versao, versao
            assert restos_de_portugal(versao) == [], versao


@pytest.mark.parametrize(
    "antes, depois",
    [
        # no tradutor gratuito continuam mudando (ali "perceber" é "entender", "sumo" é "suco")
        ("Não percebeste nada?", "Não entendeu nada?"),
        ("Quer um sumo de laranja?", "Quer um suco de laranja?"),
        ("Vossa Majestade chegou.", "Sua Majestade chegou."),
        # mas nunca nestes casos, em nenhum dos dois tradutores
        ("O Sumo Sacerdote chegou.", "O Sumo Sacerdote chegou."),
        ("A minha é maior.", "A minha é maior."),
        ("Porque eu te amo, entendeu?", "Porque eu te amo, entendeu?"),
        ("Nesta altura do campeonato, tanto faz.", "Nesta altura do campeonato, tanto faz."),
    ],
)
def test_abrasileirar_no_tradutor_gratuito(antes, depois):
    assert abrasileirar(antes) == depois


def test_o_que_ainda_soa_de_portugal_e_traduzido_de_novo():
    from app.core.db import Base, engine, migrar
    from app.models.tabelas import Obra

    Base.metadata.create_all(engine)
    migrar()
    with SessionLocal() as db:
        obra = Obra(titulo="Ainda de Portugal", idioma_original="en")
        db.add(obra)
        db.flush()
        capitulo = Capitulo(obra_id=obra.id, numero=1)
        db.add(capitulo)
        db.flush()
        pagina = Pagina(capitulo_id=capitulo.id, ordem=1, arquivo="x.png", largura=10, altura=10,
                        ocr_feito_em=datetime.now(), insercao_feita_em=datetime.now())
        db.add(pagina)
        db.flush()
        comuns = dict(pagina_id=pagina.id, x=0, y=0, largura=5, altura=5, confianca=0.95, vertical=False)
        db.add_all([
            Bloco(ordem=1, texto_original="I'LL DO IT TOMORROW.", traducao="FÁ-LO-EI AMANHÃ.", **comuns),
            Bloco(ordem=2, texto_original="ARE YOU EATING?", traducao="ESTÁS A COMER?", **comuns),
        ])
        db.commit()
        capitulo_id, pagina_id = capitulo.id, pagina.id

    configuracoes._gravar({})
    assert capitulo_id in rever_traducoes_antigas()
    with SessionLocal() as db:
        blocos = db.get(Pagina, pagina_id).blocos
        assert blocos[0].traducao is None  # a regra não conserta: vai ser traduzido de novo
        assert blocos[1].traducao == "ESTÁ COMENDO?"  # a regra conserta
    configuracoes._gravar({})


def test_revisao_ao_abrir_respeita_o_portugues_do_claude():
    """O Claude já escreve em português do Brasil: a revisão não aplica a ele as trocas feitas para o
    tradutor gratuito ("percebeu" = notou fica; no gratuito vira "entendeu")."""
    with SessionLocal() as db:
        from app.models.tabelas import Obra

        obra = Obra(titulo="Quem traduziu", idioma_original="en")
        db.add(obra)
        db.flush()
        capitulo = Capitulo(obra_id=obra.id, numero=1)
        db.add(capitulo)
        db.flush()
        pagina = Pagina(capitulo_id=capitulo.id, ordem=1, arquivo="x.png", largura=10, altura=10,
                        ocr_feito_em=datetime.now())
        db.add(pagina)
        db.flush()
        comuns = dict(pagina_id=pagina.id, x=0, y=0, largura=5, altura=5, confianca=0.95, vertical=False,
                      texto_original="NOBODY NOTICED.", traducao="NINGUÉM PERCEBEU NADA.")
        db.add_all([Bloco(ordem=1, motor_traducao="claude", **comuns), Bloco(ordem=2, motor_traducao="local", **comuns)])
        db.commit()
        pagina_id = pagina.id

    configuracoes._gravar({})
    rever_traducoes_antigas()
    with SessionLocal() as db:
        claude, gratuito = db.get(Pagina, pagina_id).blocos
        assert claude.traducao == "NINGUÉM PERCEBEU NADA."
        assert gratuito.traducao == "NINGUÉM ENTENDEU NADA."
    configuracoes._gravar({})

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

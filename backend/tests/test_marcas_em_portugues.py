"""O que os grupos de tradução escrevem nos capítulos que já vêm em português, e as falas que se parecem com isso."""

import pytest

from app.pipeline.marcas import (
    EM_PORTUGUES,
    ContextoDoCapitulo,
    creditos_da_pagina,
    e_marca_dagua,
    forca_do_anuncio,
    nomes_do_grupo,
    sites_nos_textos,
)

CONTEXTO = ContextoDoCapitulo(["leitordeexemplo"], EM_PORTUGUES)


@pytest.mark.parametrize(
    "texto",
    [
        "LEIA PRIMEIRO EM: EXEMPLO.COM/",
        "LEIA EM EXEMPLO.COM.BR",
        "https://exemplo.net/obra",
        "EXEMPLO.ORG",
        "LEITORDEEXEMPLO",
        "ENTRE NO NOSSO DISCORD!",
        "ENTREM NO NOSSO DÍSCORD E PARTICIPEM",
        "VISITE NOSSOS SITES PARA VER MAIS CAPÍTULOS",
        "APOIE NOSSA SCAN NO PADRIM",
        "RECRUTAMOS TYPERS E CLEANERS",
        "TRADUZIDO POR: FULANA",
        "FEITO DE FÃ PARA FÃ",
        "PR: Fulano",
        "FULANOS SCAN",
        "EXEMPLO SCAN BR",
    ],
)
def test_o_que_e_do_grupo(texto):
    assert e_marca_dagua(texto, CONTEXTO)


@pytest.mark.parametrize(
    "texto",
    [
        "NÃO SEI.COM LICENÇA",
        "VOCÊ VAI.ME ESPERE!",
        "NÃO.ME SOLTA!",
        "ELE SAIU DO SITE.TO INDO",
        "PR-PRINCE?!",
        "INICIANDO SCAN",
        "ME CHAMA NO DISCORD",
        "EU VI NO FACEBOOK.COM",
        "RECRUTAMOS SOLDADOS PARA A GUERRA",
        "ENTRE NA NOSSA CASA",
        "LEIA ISTO PRIMEIRO",
        "EXEMPLO",
        "LEITOR",
        "A TRADUÇÃO DESTE LIVRO É MINHA",
        "REVISÃO",
    ],
)
def test_o_que_e_fala(texto):
    assert not e_marca_dagua(texto, CONTEXTO)


def test_o_espaco_perdido_depois_do_ponto_nao_vira_um_site():
    falas = ["NÃO SEI.COM LICENÇA", "ZORBAN.COM VOCÊ?", "É O ZORBAN.ME AJUDA!"]
    assert sites_nos_textos(falas, em_portugues=True) == frozenset()
    assert sites_nos_textos(["LEIA EM ZORBAN.COM"], em_portugues=True) == {"zorban"}
    assert not any(e_marca_dagua(fala, CONTEXTO) for fala in falas)


def test_os_creditos_de_uma_pagina():
    ficha = ["TRADUÇÃO", "FULANA", "REVISÃO: BELTRANO", "CICRANA CLEANER", "BOA LEITURA"]
    assert creditos_da_pagina(ficha, CONTEXTO) == {0, 2, 3}
    assert creditos_da_pagina(ficha[:3], CONTEXTO) == set(), "duas funções podem ser falas"
    assert creditos_da_pagina(ficha, ContextoDoCapitulo([], "en")) == set()
    assert creditos_da_pagina(["A LIMPEZA DA CASA É SUA", "FAÇA A REVISÃO DO CARRO", "QUE EDIÇÃO LINDA!"], CONTEXTO) == set()


@pytest.mark.parametrize(
    ("texto", "forca"),
    [
        ("LEIA MAIS CAPÍTULOS EM EXEMPLO.COM", 2),
        ("TRADUZIDO POR FULANOS", 2),
        ("ENTRE NO NOSSO DISCORD", 2),
        ("LEIA PRIMEIRO EM: EXEMPLO.COM/", 0),
    ],
)
def test_a_forca_do_anuncio(texto, forca):
    assert forca_do_anuncio(texto) == forca


def test_quem_gagueja_nao_e_da_equipe():
    textos = ["PR-PR-PRINCE?!", "TS-TSK... QC", "PR: Fulanow TS: Beltranw"]
    assert nomes_do_grupo(textos) == {"fulanow", "beltranw"}

"""Marcas d'água, endereços de site e créditos de grupos de tradução ("VISIT OUR WEBSITE: X.ORG").

Esses textos só poluem a página: no automático, eles são **apagados da imagem** na limpeza e
**não vão para a tradução** (economiza tempo). Na colocação da tradução não
se escreve nada no lugar deles. A usuária pode mudar isso texto a texto na revisão ("manter no
desenho").

Além das regras fixas, o app aprende:
- o nome dos sites do capítulo (`sites_nos_textos`: "exemplo" de "EXEMPLO.ORG"), e reconhece pedaços soltos
  deles que a leitura separou ("PLO EXEMPLO", "EXEMP");
- o nome do grupo e da equipe, na obra inteira (`nomes_do_grupo`: "Exemplo D Translations", "TS: Fulano9"). Texto
  que cita um deles é do grupo; página feita só disso é tirada do capítulo (`e_pagina_do_grupo`).

As regras evitam falas comuns: "Join us!" ou "Read it on the way" sozinhos não são créditos. Nota do
tradutor ("TL/N: suki = gostar") fica: ela explica a história.

Nos capítulos que já vêm em português valem também as regras de lá ("ENTRE NO NOSSO DISCORD", "LEIA PRIMEIRO EM…"). Ali uma
fala apagada por engano não volta com a tradução: na dúvida, o texto fica.
"""

import re
from collections import Counter
from collections.abc import Iterable, Iterator
from difflib import SequenceMatcher
from functools import lru_cache

from app.pipeline.dicionario import frequencia, palavras, sem_acentos

_TLD = r"(?:com|org|net|io|me|co|xyz|site|info|tv|to|cc|gg|ru|club|online|fun|vip|top)"
_SITE = re.compile(rf"(https?://|www\.|\w\.{_TLD}\b)", re.IGNORECASE)
_DOMINIO = re.compile(rf"\b([a-z0-9][a-z0-9-]{{2,}})\.{_TLD}\b(?:/([a-z0-9_-]{{4,}}))?", re.IGNORECASE)
# Créditos e anúncios de grupos de tradução, sem endereço.
_CREDITOS = re.compile(
    r"\bon\s+our\s+(?:web)?site\b|\bour\s+(?:discord|patreon|telegram|website)\b"
    r"|\bjoin\b.{0,25}\b(?:discord|server|telegram|patreon)\b|\bdiscord\s*(?:server|\.gg)\b"
    r"|\bjoin?\s+our\s+d[il]?sc\w*|\bdiscord\s+\w{0,8}\s*:|\binvite\s+code\b"
    r"|\b(?:patreon|ko-?fi|scanlat\w+|scans?\s+group)\b|\btranslated\s+by\b|\braws?\s+(?:provider|by)\b"
    r"|\bour\s+(?:translators?|typesetters?|proofreaders?|redrawers?)\b|\bredrawers?\b|\btypeset(?:ters?|ting)?\b"
    r"|\bcaught\s+up\s+(?:with|to)\s+the\s+raws\b|\bqc\s*note\b"
    r"|\bsupport\s+us\b|\bfollow\s+us\s+(?:on|for)\b|\bread\s+(?:more|the\s+latest|latest|new)\s+chapters?\b"
    # Ficha de créditos: "TL: Fulano", "Proofreader - Fulano", "Typesetter: Fulano". ("PR-PRINCE?!" é alguém gaguejando.)
    r"|^\s*(?P<sigla>tl|pr|ts|qc|cl|rd|tl/pr|cl/?rd|jp?tl)\s*[:\-](?!\s*(?P=sigla))|\b(?:translators?|proofreaders?|typesetter|cleaner|redrawer|"
    r"raw\s+provider|quality\s+check(?:er)?)\s*[:\-]"
    # Título sozinho de uma página de créditos: "PROOFREADERS", "EDITORS".
    # (a leitura às vezes junta as palavras: "CHINESETRANSLATORS", "WEARE HIRING")
    r"|^\W*(?:(?:chinese|korean|japanese|english|raw)\s*)?(?:translators?|proofreaders?|typesetters?|"
    r"cleaners?|redrawers?|editors?|raw\s*providers?|quality\s*checkers?|credits|translations?|scan(?:s|lations?))\W*$"
    # Recrutamento do grupo: "WE ARE HIRING".
    r"|^\W*(?:we\s*are|we'?re)\s*(?:hiring|recruiting)\W*$"
    # Com erros comuns de leitura: "VIST OUR", "ISIT DUR", "VISIT QUR", "VISIT GUR", "OUR WESSITS",
    # "OUR WERSITE", "VISIT XXX WEBSITE".
    r"|\b(?!visit\s+our\b)[vw]?i?s[il]?t\s+[od0qgc]ur\b|\bour\s+we[a-z]{1,2}it|\bvisit\s+\w{2,4}\s+we[a-z]{1,2}ite\b",
    re.IGNORECASE | re.MULTILINE,
)
# Anúncio do grupo que só existe numa faixa pronta de propaganda, colada entre os quadros…
_ANUNCIO_DE_FAIXA = re.compile(
    r"\bread\s+(?:more|the\s+latest|latest|new)\s+chapters?\b|\bchapters?\b.{0,40}\bavailable\b"
    r"|\bfor\s+the\s+(?:fastest|latest)\s+(?:releases?|updates?|chapters?)\b|\bexclusively\b|\bdon'?t\s+miss\b"
    r"|\bunexpired\b|\bjoin\b.{0,25}\bdiscord\b|\bfor\s+reading\b.{0,40}\b(?:translations?|scan\w*)\b"
    r"|^\W*(?:we\s*are|we'?re)\s*(?:hiring|recruiting)\W*$",
    re.IGNORECASE | re.DOTALL,
)
# … e o que também é escrito por cima de um quadro da história ("READ AT X.COM TO SUPPORT US!").
_ANUNCIO_POR_CIMA = re.compile(r"\bsupport\s+us\b|\bfollow\s+us\b|\b(?:patreon|ko-?fi)\b", re.IGNORECASE)
_PALAVRA = re.compile(r"[a-z0-9]+", re.IGNORECASE)
_NAO_SAO_SITES = {
    "www", "discord", "http", "https", "facebook", "instagram", "twitter", "youtube", "telegram", "whatsapp", "tiktok", "google",
    "patreon", "padrim",
}
# Finais de endereço que também são palavras em português.
_TAMBEM_PALAVRAS = {"com", "me", "to", "co", "top", "tv", "site", "info", "online", "vip"}


def _conhecida(palavra: str) -> float:
    return max(frequencia(palavra, "en"), frequencia(palavra, "pt"))


def _enderecos(texto: str, em_portugues: bool) -> Iterator[re.Match]:
    """Os endereços de site. Em português, "NÃO SEI.COM LICENÇA" é uma fala em que a leitura perdeu um espaço."""
    for achado in _DOMINIO.finditer(texto):
        fim = achado[0].partition("/")[0].rpartition(".")[2].lower()
        if not em_portugues or fim not in _TAMBEM_PALAVRAS or _e_endereco(achado, texto):
            yield achado


def _e_endereco(achado: re.Match, texto: str) -> bool:
    antes, depois = texto[: achado.start()], texto[achado.end() :].strip().lower()
    if achado[2] or depois[:1] == "/" or depois[:3] == ".br" or not (antes.strip() or depois):
        return True
    return _conhecida(achado[1]) < 2.5 and (not depois or re.search(r"\b(?:leia|acesse|visite)\b|(?:\bem|[:&])\s*$", antes, re.IGNORECASE) is not None)


def sites_nos_textos(textos: Iterable[str], em_portugues: bool = False) -> frozenset[str]:
    """Nomes de sites citados nos textos (em minúsculas): "EXEMPLO.ORG" → "exemplo",
    "DISCORD.GG/EXEMPLO" → "exemplo"."""
    sites = set()
    for texto in textos:
        for achado in _enderecos(texto, em_portugues):
            for parte in achado.groups(""):
                parte = parte.lower()
                if len(parte) >= 4 and parte.isalpha() and parte not in _NAO_SAO_SITES:
                    sites.add(parte)
    return frozenset(sites)


def _pedaco_de_site(texto: str, sites: frozenset[str]) -> bool:
    """O nome de um site no meio do texto ("VISTT BUR WEBSITE: EXEMPLOORG"), ou texto curto feito só de
    pedaços dele, que na página vem repetido em volta ("PLO EXEMPLO", "EXEMP"). Os nomes dos sites em português são feitos
    de palavras comuns: lá, um pedaço que é uma palavra pode ser uma fala."""
    if any(len(site) >= 6 and site in junto(texto) for site in sites) or _site_mal_lido(texto, sites):
        return True
    partes = [p.lower() for p in _PALAVRA.findall(texto)]
    if not partes or len(partes) > 3:
        return False
    em_portugues = idioma_do_contexto(sites) == EM_PORTUGUES

    def no_site(parte: str) -> bool:
        return any(parte in site * 2 for site in sites)

    def so_dele(parte: str) -> bool:
        return len(parte) >= 4 and no_site(parte) and not (em_portugues and _conhecida(parte) >= 2.5)

    return any(map(so_dele, partes)) and all(len(p) <= 2 or no_site(p) for p in partes)


def _site_mal_lido(texto: str, sites: frozenset[str]) -> bool:
    """O endereço com letras trocadas ("E1MANGAORG", "EZMANGO") ou só o fim dele ("ORG")."""
    letras = junto(texto)
    if re.fullmatch(r"\w?org", letras):
        return True
    if len(letras) < 6 or " " in texto.strip() or _conhecida(letras) >= 2:
        return False
    enderecos = [site + fim for site in sites if len(site) >= 6 for fim in ("", "org", "com")]
    return any(SequenceMatcher(None, letras, endereco).ratio() >= 0.75 for endereco in enderecos)


_VISITE = re.compile(r"\b(come\s+|to\s+)?(?:visit|check\s+out)\s+(?:us|our)\b\W*(\w*)", re.IGNORECASE)


def _convite(texto: str) -> bool:
    """"VISIT OUR" sozinho ou seguido de algo que não é palavra ("VISIT OUR WESSITS", "VISIT OOR WEASIT": a
    leitura troca letras). "Come visit us!" e "Visit our house" são falas."""
    if any(not m[1] and (not m[2] or frequencia(m[2], "en") < 2.5) for m in _VISITE.finditer(texto)):
        return True
    return SequenceMatcher(None, junto(texto)[:18], "visitourwebsite").ratio() >= 0.75


def e_marca_dagua(texto: str, sites: frozenset[str] = frozenset()) -> bool:
    """Endereço de site, crédito ou anúncio do grupo de tradução. `sites` = nomes aprendidos no
    capítulo (ver `sites_nos_textos`), para reconhecer pedaços soltos, e os do grupo (`ContextoDoCapitulo`)."""
    return _e_marca_dagua(texto, frozenset(sites), nomes_do_contexto(sites), idioma_do_contexto(sites) == EM_PORTUGUES)


@lru_cache(maxsize=60_000)  # as telas perguntam dos mesmos milhares de textos a cada vez que abrem
def _e_marca_dagua(texto: str, nomes_de_site: frozenset[str], nomes: frozenset[str], em_portugues: bool) -> bool:
    sites = ContextoDoCapitulo(nomes_de_site, EM_PORTUGUES if em_portugues else None, nomes)
    if em_portugues:
        if _LINK.search(texto) or any(_enderecos(texto, True)) or _creditos_em_portugues(texto):
            return True
    elif _SITE.search(texto):
        return True
    if _CREDITOS.search(texto) or _convite(texto):
        return True
    resto = sem_marca(texto, sites)
    if resto != texto:
        return len(junto(resto)) < 3 or _sobra_do_site(resto, sites) or e_marca_dagua(resto, sites)
    return bool(sites) and _pedaco_de_site(texto, sites) or cita_o_grupo(texto, nomes)


def forca_do_anuncio(texto: str) -> int:
    """2 = propaganda de faixa pronta ("READ MORE CHAPTERS ON…"); 1 = a que também vai por cima dos quadros ("SUPPORT
    US…"); 0 = não é propaganda. A faixa pronta some inteira (ver anuncios.py)."""
    if _ANUNCIO_DE_FAIXA.search(texto) or _FAIXA_EM_PORTUGUES.search(_sem_enfeite(texto)):
        return 2
    return 1 if _ANUNCIO_POR_CIMA.search(texto) else 0


def e_anuncio(texto: str) -> bool:
    return forca_do_anuncio(texto) > 0


# ---------- O que os grupos escrevem em português ----------
# Comparado em minúsculas e sem acento, porque o leitor de inglês erra os acentos.

EM_PORTUGUES = "pt"  # o idioma do contexto, nos capítulos que já vieram em português

_LINK = re.compile(r"https?://|www\.|\bt\.me/", re.IGNORECASE)
_DA_EQUIPE = r"(?:typers?|typeset(?:ter|ters|ting)|cleaners?|redraw(?:er|ers)?|uploaders?|staff|scans?)"
_RECRUTANDO = rf"\brecrut\w*\b.{{0,60}}\b{_DA_EQUIPE}\b|\b{_DA_EQUIPE}\b.{{0,60}}\brecrut"
_CREDITOS_EM_PORTUGUES = re.compile(
    r"\b(?:entr[ae]|acess[ae]|visit[ae]|sig[ao]|curt[ae]|conheca|particip[ae]|apoi[ae]|ajud[ae])m?\b.{0,20}"
    r"\bnoss[oa]s?\s+(?:discord|sites?|paginas?|facebook|instagram|telegram|twitter|padrim|patreon|redes|scans?)\b"
    r"|\bleiam?\s+(?:primeiro|antes|online|gratis|gratuitamente)\s*(?:em|no|na|pelo)\b"
    r"|\bleiam?\s+(?:os\s+)?(?:mais|proximos|ultimos|novos)\s+capitulos\s+(?:em|no|na|pelo)\b"
    r"|\bpadrim\b|\bapoia\.se\b|\bpicpay\s*[:@]|\b(?:do(?:e|ar|acoes)|contribu\w+)\b.{0,30}\bpix\b"
    r"|\bscanlat\w+|\bfansubs?\b|\b(?:a|da|na|pela|nossa|desta|essa)\s+scan\b|\bscan\s+br\b"
    r"|^\W*traduzid[oa]s?\b.{0,15}\bpor\b|\b(?:obra|capitulo|manga|manhwa|manhua)\b.{0,20}\btraduzid[oa]\s+(?:por|pel[ao])\b"
    r"|\bde\s+fas?\s+(?:para|pra)\s+fas?\b|\brepost\w*\b.{0,40}\b(?:obra|capitulos?|traducao|permissao|autorizacao)\b"
    rf"|{_RECRUTANDO}",
    re.DOTALL,
)
_FAIXA_EM_PORTUGUES = re.compile(
    r"\bleiam?\s+(?:os\s+)?(?:mais|proximos|ultimos|novos)\s+capitulos\b|\bcapitulos\b.{0,30}\b(?:disponiveis|adiantados|antecipados)\b"
    rf"|\b(?:entr[ae]|particip[ae]|acess[ae])m?\b.{{0,25}}\bdiscord\b|^\W*traduzid[oa]s?\b.{{0,15}}\bpor\b|{_RECRUTANDO}",
    re.DOTALL,
)
# "FULANOS SCAN" é uma assinatura; "INICIANDO SCAN" é uma máquina da história.
_DE_UMA_MAQUINA = set("um uma o os do de no em para pra fazer faz fazendo iniciar iniciando novo full body brain retina retinal mri ct 3d".split())


def _sem_enfeite(texto: str) -> str:
    return sem_acentos(texto.lower())


def _creditos_em_portugues(texto: str) -> bool:
    texto = _sem_enfeite(texto)
    partes = _PALAVRA.findall(texto)
    assina = 2 <= len(partes) <= 4 and partes[-1] in ("scan", "scans") and not _DE_UMA_MAQUINA.intersection(partes)
    return assina or bool(_CREDITOS_EM_PORTUGUES.search(texto))


# Cada função da equipe, do jeito que os grupos a escrevem.
_FUNCOES = [
    re.compile(rf"^\W*(?:{f})\b|\b(?:{f})\W*$|\b(?:{f})\s*[:|]")
    for f in (
        r"tradu(?:cao|tor(?:a|as|es)?)|translat(?:ion|or)s?",
        r"revis(?:ao|or(?:a|as|es)?)|proof\s*read(?:er|ers|ing)",
        r"limpeza|clean(?:er|ers|ing)?",
        r"edicao|editor(?:a|as|es)?|diagrama(?:cao|dor(?:a|as|es)?)|typ(?:er|ers|ing)|typeset(?:ter|ters|ting)?",
        r"redraw(?:er|ers|ing)?|redesenho",
        r"qc|quality\s*check(?:er)?|controle\s+de\s+qualidade",
        r"raws?(?:\s*provider)?",
    )
]


def creditos_da_pagina(textos: list[str], sites: frozenset[str]) -> set[int]:
    """Num capítulo que já veio em português, quais textos da página dizem quem fez a tradução ("FULANA REVISÃO", "TYPER",
    "TRADUTOR: REVISOR:"). Cada palavra dessas também pode ser uma fala: só valem três funções diferentes na mesma página."""
    if idioma_do_contexto(sites) != EM_PORTUGUES:
        return set()
    funcoes = [{i for i, funcao in enumerate(_FUNCOES) if funcao.search(_sem_enfeite(texto))} for texto in textos]
    if len(set().union(*funcoes)) < 3:
        return set()
    return {i for i, dele in enumerate(funcoes) if dele}


# ---------- O grupo de tradução ----------

_ASSINATURA = r"(?:translations?|scan(?:s|lations?|lators?)|fansubs?)"
_NOME_DO_GRUPO = re.compile(rf"(?<!\w)((?:[^\W\d_][\w']*\s+){{1,3}}?){_ASSINATURA}\b", re.IGNORECASE)
_FUNCAO = (
    r"(?:translat(?:ions?|ors?)|proof\s*read(?:ing|ers?)|typeset(?:ting|ters?)|clean(?:ing|ers?)|redraw(?:ing|ers?)|raws?|"
    r"quality\s*check(?:ing|ers?)?|(?:jap\.?\s*|extra\s*|j|jp|kr|cn)?tl|pr|ts|qc|rd|cl(?:\s*/?\s*rd)?|raws?\s*/\s*qc)"
)
_FUNCAO_E_NOME = re.compile(rf"(?<!\w){_FUNCAO}\s*[:\-]+\s*", re.IGNORECASE)
# "ExemploD Announcement", "Join ExemploD staff": o nome do grupo aparece também assim.
_NAO_SAO_NOMES = {"the", "my", "your", "our", "his", "her", "their", "this", "that", "these", "no", "more", "new", "all", "some", "any",
                  "and", "of", "for", "with", "by", "to", "in", "on", "is", "are", "official", "fan", "machine", "english", "other"}


def junto(texto: str) -> str:
    """Só letras e números, em minúsculas: "Exemplo D" e "EXEMPLOD" ficam iguais."""
    return "".join(c for c in texto.lower() if c.isalnum())


def _inconfundivel(nome: str) -> bool:
    """Nome que não aparece numa fala por acaso: com número ("Fulano9") ou que não é palavra ("Fulanex")."""
    return len(nome) >= 5 and (any(c.isdigit() for c in nome) or frequencia(nome, "en") == frequencia(nome, "pt") == 0)


def e_ficha_de_creditos(texto: str) -> bool:
    """"PR: Fulana  TS: Fulanex  QC: Fulano9": duas ou mais funções da equipe. ("PR-PR-PRINCE?!" é alguém gaguejando.)"""
    return len({junto(funcao) for funcao in _FUNCAO_E_NOME.findall(texto)}) >= 2


def nomes_do_grupo(textos: Iterable[str]) -> frozenset[str]:
    """Nomes do grupo e da equipe citados nos textos da obra (como em `junto`): o grupo assina "X Translations"
    em 2 ou mais lugares; a equipe vem das fichas de créditos. Só os que não se confundem com uma fala, e que
    não aparecem mais na história do que nos créditos (senão é nome de personagem)."""
    textos = list(textos)
    assinaturas: Counter = Counter()
    equipe = set()
    for texto in textos:
        for nome in {junto(m) for m in _NOME_DO_GRUPO.findall(texto) if not _NAO_SAO_NOMES & set(m.lower().split())}:
            assinaturas[nome] += 1
        if e_ficha_de_creditos(texto):
            equipe |= {junto(p) for parte in _FUNCAO_E_NOME.split(texto) for p in re.split(r"[\s,&.:]+", parte)}
    nomes = {n for n, vezes in assinaturas.items() if vezes >= 2} | equipe
    nomes = {n for n in nomes if _inconfundivel(n)}
    juntos = [junto(t) for t in textos if not e_ficha_de_creditos(t) and not _CREDITOS.search(t)]
    return frozenset(n for n in nomes if n in assinaturas or sum(n in j for j in juntos) <= 5)


def _sem_assinatura(texto: str, nomes: frozenset[str]) -> str:
    for nome in nomes:
        solto = r"\W*".join(map(re.escape, nome))
        texto = re.sub(rf"^\W*{solto}\W*{_ASSINATURA}\b\W*|\W*\b{solto}\W*{_ASSINATURA}\W*$", "", texto, flags=re.IGNORECASE)
    return texto


def _sem_site(texto: str, sites: frozenset[str]) -> str:
    """Tira das pontas o nome do site repetido ("TO BE CONTINUED 唱 EZ MANGA EZ MANGA")."""
    partes = texto.split()

    def quantas(ordem: list[str]) -> int:
        """Quantas partes seguidas são pedaço do nome (só vale se o nome inteiro está nelas)."""
        for site in sites:
            n = 0
            while n < len(ordem) and (junto(ordem[n]) in site * 2 or not re.search(r"[a-z]", ordem[n], re.IGNORECASE)):
                n += 1
            if len(site) >= 6 and any(site in "".join(map(junto, lado)) for lado in (ordem[:n], ordem[:n][::-1])):
                return n
        return 0

    do_fim = quantas(partes[::-1])
    partes = partes[: len(partes) - do_fim]
    do_comeco = quantas(partes)
    return " ".join(partes[do_comeco:]) if do_fim or do_comeco else texto


def sem_marca(texto: str, sites: frozenset[str]) -> str:
    """O texto sem a marca d'água ou a assinatura do grupo que a leitura juntou com um balão vizinho
    ("EXEMPLO D TRANSLATIONS I MUST TAKE THE FIRST STEP" → "I MUST TAKE THE FIRST STEP")."""
    return _sem_site(_sem_assinatura(texto, nomes_do_contexto(sites)), sites)


def _sobra_do_site(resto: str, sites: frozenset[str]) -> bool:
    """"AIMPLO EXEMPLO" → "AIMPLO": pedaço mal lido do nome do site."""
    letras = junto(resto)
    parecido = any(SequenceMatcher(None, letras, site).ratio() >= 0.5 for site in sites)
    return parecido and " " not in resto.strip() and _conhecida(letras) < 2.5


def cita_o_grupo(texto: str, nomes: frozenset[str]) -> bool:
    """O texto é do grupo: uma frase com o nome dele ou de alguém da equipe."""
    if not nomes:
        return False
    letras = junto(texto)
    if any(nome in letras for nome in nomes):
        return True
    # Letreiro com a letra enfeitada, lido errado: "Exempno", "Exemplo PFranslatiens".
    if not 6 <= len(letras) <= 24 or len(palavras(texto)) > 3 or all(_conhecida(p) >= 3 for p in palavras(texto)):
        return False
    return any(
        SequenceMatcher(None, letras, alvo).ratio() >= 0.8 for nome in nomes if len(nome) >= 6 for alvo in (nome, nome + "translations")
    )


_DO_LANCAMENTO = re.compile(r"\b(chapters?|series|mangas?|manhwas?|raws|reading|readers|releases?|updates?|donations?)\b", re.IGNORECASE)
_CONVITE = re.compile(r"\bdiscord\b|\binvite\s+code\b|\bjoin?\s+our\s+d[il]?sc", re.IGNORECASE)


def _so_do_grupo(texto: str, nomes: frozenset[str]) -> bool:
    """Coisa que só uma página do grupo tem: ficha de créditos, anúncio, convite, recado assinado. (A marca
    d'água e a assinatura no canto não contam: elas vão por cima das páginas da história.)"""
    if e_ficha_de_creditos(texto) or e_anuncio(texto) or _CONVITE.search(texto):
        return True
    resto = junto(_sem_assinatura(texto, nomes))
    return len(resto) >= 12 and any(nome in resto and nome != resto for nome in nomes)


def e_pagina_do_grupo(textos: Iterable[str], largura: int, altura: int, sites: frozenset[str]) -> bool:
    """A página inteira é do grupo (créditos, convite para o Discord, piada da equipe), e não da história:
    metade ou mais das letras são dele. Tira comprida nunca é: nela, o anúncio é só um pedaço (a limpeza o
    apaga)."""
    nomes = nomes_do_contexto(sites)
    textos = [t for t in textos if len(junto(t)) >= 2 and not de_outra_escrita(t, idioma_do_contexto(sites))]
    if altura > 2.2 * largura or not any(_so_do_grupo(t, nomes) for t in textos):
        return False
    dele = [t for t in textos if e_marca_dagua(t, sites) or len({m.lower().rstrip("s") for m in _DO_LANCAMENTO.findall(t)}) >= 2]
    return len(dele) >= 5 or 2 * sum(len(junto(t)) for t in dele) >= sum(len(junto(t)) for t in textos)


# ---------- Texto de outra escrita ----------
# Numa obra em inglês feita de um mangá japonês, sobra japonês desenhado: o título na capa, placas,
# sons. Ele é parte da arte: não é traduzido nem apagado. (O tradutor devolvia o japonês com um
# pedaço em português no fim, e a fonte não tem essas letras: saíam quadradinhos na capa.)

_KANA = re.compile(r"[\u3040-\u30ff\u31f0-\u31ff\uff66-\uff9f]")
_HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_HANGUL = re.compile(r"[\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]")


class ContextoDoCapitulo(frozenset):
    """Os nomes de site do capítulo (continua sendo o frozenset de antes), o idioma da obra, que decide o que
    é texto de outra escrita, e os nomes do grupo de tradução. Vem de `services.capitulos.sites_do_capitulo`."""

    idioma: str | None
    nomes: frozenset[str]

    def __new__(cls, sites: Iterable[str] = (), idioma: str | None = None, nomes: Iterable[str] = ()):
        contexto = super().__new__(cls, sites)
        contexto.idioma = idioma
        contexto.nomes = frozenset(nomes)
        return contexto


def idioma_do_contexto(sites: frozenset[str]) -> str | None:
    return getattr(sites, "idioma", None)


def nomes_do_contexto(sites: frozenset[str]) -> frozenset[str]:
    return getattr(sites, "nomes", frozenset())


def de_outra_escrita(texto: str, idioma: str | None) -> bool:
    """O texto está (mais da metade das letras) numa escrita que não é a da obra: japonês, chinês ou
    coreano numa obra em inglês, coreano numa japonesa ou chinesa, japonês numa coreana."""
    if not idioma:
        return False
    letras = sum(1 for c in texto if c.isalpha())
    if not letras:
        return False
    kana, han, hangul = (len(r.findall(texto)) for r in (_KANA, _HAN, _HANGUL))
    if idioma in ("ja", "zh"):
        estrangeiras = hangul
    elif idioma == "ko":
        estrangeiras = kana
    else:
        estrangeiras = kana + han + hangul
    return estrangeiras >= 0.5 * letras

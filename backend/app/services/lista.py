"""A lista de leitura: até onde ela leu cada obra, o que já está com ela e quanto falta.

Ela lê no iPad, e o app não vê a leitura: vê o que ela baixa, ou o que ele mesmo põe lá (services/no_ipad.py). Por isso:
- o capítulo baixado, ou que o iCloud já mandou, fica "com ela" (`Capitulo.baixado_em`) até ser contado como lido;
- `Obra.lido_ate` muda quando ela diz até onde leu, ou sozinho: baixar os próximos em outro dia quer dizer que os de
  antes já foram lidos.

A situação da obra (lendo, em dia, quero ler, terminei) sai daí e do que já foi lançado, que quem diz é o site de onde ela
pega a obra (services/no_site.py) ou, se ele não deixa o app olhar, ela mesma ou o catálogo. Os que ela pode trazer pela busca
(services/trazer.py) também contam. Só "dei um tempo" depende de ela escolher.
"""

import json
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import ceil, floor

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.tabelas import Capitulo, Obra, Pagina
from app.pipeline import suwayomi
from app.pipeline.catalogo import FOLGA
from app.services import diario
from app.services.capitulos import paginas_da_historia

DIAS_ATE_PERGUNTAR_DE_NOVO = 3
NADA = -1.0  # em `lido_ate`: ela ainda não começou (o 0 pode ser um capítulo)
BUSCA = {"pt": "portugues_json", "en": "ingles_json"}  # em que coluna da obra fica o que a busca achou em cada idioma


@dataclass(frozen=True)
class Leitura:
    situacao: str  # lendo | em_dia | quero_ler | terminei | tempo
    lido_ate: float  # ou NADA
    ultimo_no_app: float | None
    com_ela: list[Capitulo]  # baixados e ainda não lidos
    para_baixar: list[Capitulo]  # prontos, nem lidos nem baixados
    em_preparo: list[Capitulo]  # no app, ainda sem a tradução pronta
    faltando: list[tuple[int, int]]  # buracos no meio: capítulos que o app não tem
    completa: bool | None  # no original; None = não dá para saber
    total_no_original: float | None  # só quando ainda há capítulos que não chegaram para ela
    ultimo_lancado: float | None
    ultimo_de: str | None  # quem disse: site | portugues | ingles | catalogo | ela
    faltam_no_site: int | None  # depois do último que o app tem
    em_portugues: int  # dos que ela não leu e o app não tem, quantos já existem em português
    para_trazer: int  # e quantos a busca achou, também em inglês
    trancados: list[float]  # depois do último que o app tem: já estão no site, que cobra por eles
    novidade: tuple[float, float] | None  # capítulos que saíram e ela ainda não sabe
    perguntar: bool  # "Já leu?": ela baixou em outro dia e ainda não disse


def carregar(db: Session, obra_id: int) -> Obra | None:
    """A obra com os capítulos e as páginas (sem os textos, que a lista não usa)."""
    return db.scalar(
        select(Obra)
        .where(Obra.id == obra_id)
        .options(selectinload(Obra.capitulos).selectinload(Capitulo.paginas))
        .execution_options(populate_existing=True)
    )


def pronto(capitulo: Capitulo) -> bool:
    def em_dia(pagina: Pagina) -> bool:
        return pagina.insercao_feita_em is not None and not pagina.insercao_desatualizada

    paginas = paginas_da_historia(capitulo)
    return bool(paginas) and all(em_dia(p) for p in paginas)


def idioma_de_costume(db: Session) -> str | None:
    """O idioma das páginas que ela costuma baixar (o da maioria das obras), para uma obra nova já começar com ele."""
    idiomas = Counter(db.scalars(select(Obra.idioma_original).where(Obra.idioma_original.is_not(None))))
    return idiomas.most_common(1)[0][0] if idiomas else None


def lido_ate(obra: Obra) -> float:
    """Enquanto ela não diz, vale o capítulo antes do primeiro que ela trouxe: quem começa a importar do 23 já leu até o
    22 em outro lugar."""
    if obra.lido_ate is not None:
        return obra.lido_ate
    primeiro = min((c.numero for c in obra.capitulos), default=0.0)
    return ceil(primeiro) - 1.0 if primeiro > 1 else NADA


def no_site(obra: Obra) -> dict | None:
    """O que o app viu na página do link; None = ainda não olhou."""
    visto = json.loads(obra.site_json) if obra.site_json else None
    return visto if visto and visto["url"] == obra.site_url else None


def idiomas_da_busca(obra: Obra) -> list[str]:
    """Os capítulos em português servem para toda obra; os em inglês, só para as que o app traduz do inglês."""
    return ["pt", "en"] if obra.idioma_original in (None, "en") else ["pt"]


def na_busca(obra: Obra, *idiomas: str) -> list[float]:
    """Os capítulos que havia lá na última vez em que ela olhou, nestes idiomas ou em qualquer um."""
    if not suwayomi.instalado():
        return []
    servem = [idioma for idioma in idiomas_da_busca(obra) if not idiomas or idioma in idiomas]
    return sorted({n for idioma in servem for n in json.loads(getattr(obra, BUSCA[idioma]) or "{}").get("capitulos", [])})


def sem_a_busca(obra: Obra) -> tuple[float | None, str | None]:
    """O último capítulo que saiu, e quem disse. O site dela é o que conta certo. Sem ele, vale o que ela escreveu, até o
    catálogo saber de outro mais novo."""
    if (visto := no_site(obra)) and visto["capitulos"]:
        return visto["capitulos"][-1], "site"
    do_catalogo = json.loads(obra.catalogo_json or "{}").get("ultimo")
    if obra.ultimo_lancado is not None and (do_catalogo or 0.0) <= max(obra.ultimo_lancado, obra.catalogo_dizia or 0.0):
        return obra.ultimo_lancado, "ela"
    return do_catalogo, None if do_catalogo is None else "catalogo"


def ultimo_que_saiu(obra: Obra) -> tuple[float | None, str | None]:
    """O último que ela consegue pegar, no site dela ou pela busca, e quem disse. Sem o link de um site, só pela busca."""
    ultimo, quem = sem_a_busca(obra)
    achados = [(la[-1], nome) for nome, idioma in (("ingles", "en"), ("portugues", "pt")) if (la := na_busca(obra, idioma))]
    if achados and not obra.site_url:
        ultimo = None
    for numero, nome in achados:
        if ultimo is None or numero >= ultimo:
            ultimo, quem = numero, nome
    return ultimo, quem


def nada_e_novidade(obra: Obra) -> None:
    """Quem conta os capítulos agora é outro: o que já tinha saído até hoje não é novidade."""
    ultimo, quem = sem_a_busca(obra)
    if quem == "ela":
        ultimo = max(ultimo, obra.catalogo_dizia or 0.0)
    obra.novidade_vista = ultimo or 0.0 if quem or obra.catalogo_id else None
    viu_na_busca(obra)


def viu_na_busca(obra: Obra) -> None:
    """Ela mesma acabou de ver até onde tem lá: não é novidade."""
    if obra.novidade_vista is not None:
        obra.novidade_vista = max([obra.novidade_vista, *na_busca(obra)])


def _lista_inteira(capitulos: list[float]) -> bool:
    """O site mostra todos, e não só o primeiro e o último, ou os mais novos."""
    inteiros = {floor(n) for n in capitulos}
    return len(inteiros) >= 0.8 * (max(inteiros) - min(inteiros) + 1)


def _buracos(numeros: list[float], lido: float, existem: list[float]) -> list[tuple[int, int]]:
    """`existem`: os do site e os da busca. Um número que eles também não têm não falta: o capítulo não existe."""
    tem = {floor(n) for n in numeros}
    la = {floor(n) for n in existem}
    nao_existem = set(range(min(la), max(la))) - la if la and _lista_inteira(existem) else set()
    buracos: list[tuple[int, int]] = []
    for n in range(max(1, floor(lido) + 1), max(tem, default=0)):
        if n in tem or n in nao_existem:
            continue
        if buracos and buracos[-1][1] == n - 1:
            buracos[-1] = (buracos[-1][0], n)
        else:
            buracos.append((n, n))
    return buracos


def ler(obra: Obra, hoje: date | None = None) -> Leitura:
    hoje = hoje or date.today()
    lido = lido_ate(obra)
    numeros = [c.numero for c in obra.capitulos]
    ultimo_no_app = max(numeros, default=None)
    nao_lidos = [c for c in obra.capitulos if c.numero > lido]
    com_ela = [c for c in nao_lidos if c.baixado_em]
    prontos = {c.id for c in nao_lidos if not c.baixado_em and pronto(c)}

    do_catalogo = json.loads(obra.catalogo_json or "{}")
    completa = do_catalogo.get("completa", obra.completa)
    ja_tem = max(0.0, lido, *numeros)
    visto = no_site(obra) or {"capitulos": [], "trancados": []}
    achados = na_busca(obra)
    lancado, ultimo_de = ultimo_que_saiu(obra)
    if lancado is not None:
        lancado = max(float(lancado), ja_tem)
    acabou = do_catalogo.get("acabou", completa)
    total = do_catalogo.get("total") or (do_catalogo.get("ultimo") if acabou else None)
    if total is not None and lancado is not None:
        if total <= lancado + FOLGA:  # já não há o que esperar chegar para ela
            acabou, total = completa, None
        else:
            acabou = False

    faltam_no_site = None if lancado is None else max(0, floor(lancado) - floor(ja_tem))
    if ultimo_de == "site" and _lista_inteira(visto["capitulos"]):
        faltam_no_site = sum(n > ja_tem for n in visto["capitulos"])
    elif ultimo_de in ("portugues", "ingles"):
        faltam_no_site = sum(n > ja_tem for n in achados)

    situacao = obra.situacao
    if situacao is None:
        if not numeros and lido == NADA:
            situacao = "quero_ler"
        elif lido < (ja_tem if lancado is None else lancado):
            situacao = "lendo"
        else:
            situacao = "terminei" if acabou and lancado is not None else "em_dia"

    novidade = None
    ja_sabe = max(ja_tem, obra.novidade_vista or 0.0)
    if lancado is not None and obra.novidade_vista is not None and lancado > ja_sabe and situacao in ("lendo", "em_dia"):
        novos = [n for n in visto["capitulos"] if n > ja_sabe] if ultimo_de == "site" else [floor(ja_sabe) + 1.0]
        novidade = (min(novos[0], lancado), lancado)

    return Leitura(
        situacao=situacao,
        lido_ate=lido,
        ultimo_no_app=ultimo_no_app,
        com_ela=com_ela,
        para_baixar=[c for c in nao_lidos if c.id in prontos],
        em_preparo=[c for c in nao_lidos if not c.baixado_em and c.id not in prontos],
        faltando=_buracos(numeros, lido, [*visto["capitulos"], *achados]),
        completa=completa,
        total_no_original=total,
        ultimo_lancado=lancado,
        ultimo_de=ultimo_de,
        faltam_no_site=faltam_no_site,
        em_portugues=sum(n > lido and n not in numeros for n in na_busca(obra, "pt")),
        para_trazer=sum(n > lido and n not in numeros for n in achados),
        trancados=[n for n in visto["trancados"] if n > ja_tem and n not in achados],
        novidade=novidade,
        perguntar=bool(com_ela)
        and situacao in ("lendo", "em_dia")
        and max(c.baixado_em for c in com_ela).date() < hoje
        and (obra.perguntar_em is None or obra.perguntar_em <= hoje),
    )


def marcar_lido(db: Session, obra: Obra, ate: float, dia: date | None = None) -> None:
    """Ela leu até o capítulo `ate`: vai para o diário do dia (menos o que ela já tinha lido antes de usar a lista). Um
    número menor que o de antes é uma correção, e o que passou dele sai do diário."""
    antes = lido_ate(obra)
    ja_usava = obra.lido_ate is not None or any(c.baixado_em for c in obra.capitulos)
    obra.lido_ate = ate
    ainda_nao_leu(obra)  # se sobrou algum com ela, a pergunta espera
    _voltou_a_ler(obra)
    if ate < antes:
        diario.tirar_depois_de(db, obra.id, ate)
    elif ate > antes and ja_usava:
        numeros = [c.numero for c in obra.capitulos]
        # Depois do último que o app tem, ela leu em outro lugar.
        fora_do_app = range(floor(max(0.0, antes, *numeros)) + 1, floor(ate) + 1)
        diario.anotar(
            db,
            obra,
            dia or date.today(),
            lidos=[*(n for n in numeros if antes < n <= ate), *fora_do_app],
            terminou=ler(obra).situacao == "terminei",
        )


def baixou(db: Session, obra: Obra, capitulos: list[Capitulo], agora: datetime | None = None) -> None:
    """Ela baixou estes capítulos para ler. Os que já estavam com ela desde outro dia, e vêm antes destes, contam como
    lidos (os que o app pôs no iPad, não: ela pode nem os ter aberto)."""
    agora = agora or datetime.now()
    leitura = ler(obra)
    novos = [c for c in capitulos if c.baixado_em is None and c.numero > leitura.lido_ate]
    de_antes = [c for c in leitura.com_ela if c.no_ipad is None and c.baixado_em.date() < agora.date()]
    if novos and de_antes and min(c.numero for c in novos) > max(c.numero for c in de_antes):
        _contar_como_lidos(db, obra, de_antes)
    for capitulo in capitulos:
        capitulo.baixado_em = capitulo.baixado_em or agora
    if novos:
        obra.perguntar_em = None
        _voltou_a_ler(obra)
        diario.anotar(db, obra, agora.date(), baixados=[c.numero for c in novos])


def vao_sair(db: Session, obra: Obra, capitulos: list[Capitulo]) -> None:
    """Ela vai tirar estes capítulos do app. Os que já estavam com ela contam como lidos: senão, a lista diria que faltam.
    Mas não se algum de antes deles fica no app."""
    leitura = ler(obra)
    saem = {c.id for c in capitulos}
    baixados = [c for c in leitura.com_ela if c.id in saem]
    ficam = [c for c in leitura.com_ela if c.id not in saem]
    if baixados and not any(
        c.numero < max(b.numero for b in baixados) for c in (*ficam, *leitura.para_baixar, *leitura.em_preparo)
    ):
        _contar_como_lidos(db, obra, baixados)


def _contar_como_lidos(db: Session, obra: Obra, baixados: list[Capitulo]) -> None:
    """Sem ela dizer: no último dia em que mexeu com a obra, que é o de baixar ou o de um "li até…" depois dele."""
    dia = max(c.baixado_em for c in baixados).date()
    marcar_lido(db, obra, max(c.numero for c in baixados), max(dia, diario.ultimo_dia(db, obra.id) or dia))


def _voltou_a_ler(obra: Obra) -> None:
    if obra.situacao in ("quero_ler", "tempo"):
        obra.situacao = None


def ainda_nao_leu(obra: Obra) -> None:
    obra.perguntar_em = date.today() + timedelta(days=DIAS_ATE_PERGUNTAR_DE_NOVO)


def escolher_situacao(db: Session, obra: Obra, situacao: str | None) -> None:
    """A parte da lista que ela escolheu; None = o app decide."""
    obra.situacao = situacao
    diario.marcar_fim(db, obra.id, ler(obra).situacao == "terminei")

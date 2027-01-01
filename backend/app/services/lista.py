"""A lista de leitura: até onde ela leu cada obra, o que já está com ela e quanto falta.

Ela lê no iPad, e o app não vê a leitura: vê o que ela baixa. Por isso:
- o capítulo baixado fica "com ela" (`Capitulo.baixado_em`) até ser contado como lido;
- `Obra.lido_ate` muda quando ela diz até onde leu, ou sozinho: baixar os próximos em outro dia quer dizer que os de
  antes já foram lidos.

A situação da obra (lendo, em dia, quero ler, terminei) sai daí e do que o catálogo diz que já foi lançado. Só "dei um
tempo" depende de ela escolher.
"""

import json
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import ceil, floor

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.tabelas import Capitulo, Obra, Pagina
from app.pipeline.catalogo import FOLGA
from app.services import diario
from app.services.capitulos import paginas_da_historia

DIAS_ATE_PERGUNTAR_DE_NOVO = 3
NADA = -1.0  # em `lido_ate`: ela ainda não começou (o 0 pode ser um capítulo)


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
    total_no_original: float | None  # só quando ainda há capítulos que não saíram em inglês
    ultimo_lancado: float | None
    faltam_no_site: int | None  # depois do último que o app tem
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


def _buracos(numeros: list[float], lido: float) -> list[tuple[int, int]]:
    tem = {floor(n) for n in numeros}
    buracos: list[tuple[int, int]] = []
    for n in range(max(1, floor(lido) + 1), max(tem, default=0)):
        if n in tem:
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
    lancado = do_catalogo.get("ultimo", obra.ultimo_lancado)
    if lancado is not None:
        lancado = max(float(lancado), ja_tem)  # o site dela pode estar na frente do catálogo
    acabou, total = do_catalogo.get("acabou", completa), do_catalogo.get("total")
    if total is not None and total <= lancado + FOLGA:  # já não há o que esperar sair em inglês
        acabou, total = completa, None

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
        novidade = (min(floor(ja_sabe) + 1.0, lancado), lancado)

    return Leitura(
        situacao=situacao,
        lido_ate=lido,
        ultimo_no_app=ultimo_no_app,
        com_ela=com_ela,
        para_baixar=[c for c in nao_lidos if c.id in prontos],
        em_preparo=[c for c in nao_lidos if not c.baixado_em and c.id not in prontos],
        faltando=_buracos(numeros, lido),
        completa=completa,
        total_no_original=total,
        ultimo_lancado=lancado,
        faltam_no_site=None if lancado is None else max(0, floor(lancado) - floor(ja_tem)),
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
    lidos."""
    agora = agora or datetime.now()
    leitura = ler(obra)
    novos = [c for c in capitulos if c.baixado_em is None and c.numero > leitura.lido_ate]
    de_antes = [c for c in leitura.com_ela if c.baixado_em.date() < agora.date()]
    if novos and de_antes and min(c.numero for c in novos) > max(c.numero for c in de_antes):
        _contar_como_lidos(db, obra, de_antes)
    for capitulo in capitulos:
        capitulo.baixado_em = capitulo.baixado_em or agora
    if novos:
        obra.perguntar_em = None
        _voltou_a_ler(obra)
        diario.anotar(db, obra, agora.date(), baixados=[c.numero for c in novos])


def vao_sair(db: Session, obra: Obra, capitulos: list[Capitulo]) -> None:
    """Ela vai tirar estes capítulos do app. Os que já baixou contam como lidos: senão, a lista diria que faltam."""
    leitura = ler(obra)
    saem = {c.id for c in capitulos}
    baixados = [c for c in leitura.com_ela if c.id in saem]
    if baixados and not any(
        c.numero < max(b.numero for b in baixados) for c in (*leitura.para_baixar, *leitura.em_preparo)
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

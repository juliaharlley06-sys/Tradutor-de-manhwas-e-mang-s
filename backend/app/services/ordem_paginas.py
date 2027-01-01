"""As páginas de cada capítulo estão na ordem certa? O app confere sozinho, arruma o que dá para provar e, quando não há
como saber, diz: ela não pode olhar, por causa do spoiler. (As provas estão em pipeline/ordem_paginas.py.)

O que se sabe fica em `Capitulo.ordem_json`: {"estado": …}, que é
- certa;
- arrumada ("quantas" páginas o app mudou de lugar);
- duvida ("motivo" e "quantas"): se ela trouxer o capítulo de novo, o novo entra no lugar deste;
- igual: ela trouxe de novo e veio igual, então é assim que o site o tem;
- dela: ela mesma pôs em ordem, e o app não mexe mais.
Sem nada guardado, nada diz se está certa.
"""

import json
from collections.abc import Sequence
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import DATA_DIR
from app.core.db import SessionLocal
from app.models.tabelas import Capitulo, Pagina
from app.pipeline.ordem_leitura import e_manga
from app.pipeline.ordem_paginas import (
    mesma_forma,
    numero_impresso,
    pelas_emendas,
    pelos_numeros,
    pontas,
    quantas_mudaram,
    soltas_entre_as_repetidas,
)
from app.services.capitulos import em_duvida, paginas_da_historia


def fora_do_lugar(capitulo: Capitulo) -> bool:
    """As páginas podem não estar na ordem. (Se só falta uma, as outras estão.)"""
    return em_duvida(capitulo) and json.loads(capitulo.ordem_json)["motivo"] != "faltam"


def por_em_ordem(paginas: Sequence[Pagina], ordem: Sequence[int]) -> None:
    """`ordem`: as posições de hoje, na ordem nova. Nada muda no disco."""
    lugares = [p.ordem for p in paginas]
    for lugar, i in zip(lugares, ordem, strict=True):
        paginas[i].ordem = lugar


def soltas(capitulo: Capitulo) -> list[Pagina]:
    """As páginas que ninguém sabe onde ficam na história (ver `soltas_entre_as_repetidas`)."""
    if capitulo.ordem_json and not em_duvida(capitulo):
        return []
    como_vieram = sorted(capitulo.paginas, key=lambda p: p.arquivo)
    comum = median(p.largura / p.altura for p in como_vieram)
    sozinhas = [como_vieram[i] for i in soltas_entre_as_repetidas([p.hash_imagem or p.id for p in como_vieram])]
    return [p for p in sozinhas if not p.propaganda and mesma_forma(p.largura, p.altura, comum)]


def conferir(capitulo_id: int, olhar_o_desenho: bool = True) -> None:
    """Depois de lido o texto do capítulo. `olhar_o_desenho`: abrir as tiras, que é a parte demorada."""
    with SessionLocal() as db:
        capitulo = db.scalar(
            select(Capitulo)
            .where(Capitulo.id == capitulo_id)
            .options(selectinload(Capitulo.paginas).selectinload(Pagina.blocos))
        )
        if capitulo is None:
            return
        sabe = json.loads(capitulo.ordem_json or "{}")
        paginas = paginas_da_historia(capitulo)
        if sabe.get("estado") == "dela" or not paginas:
            return
        ordem = _pelos_numeros(paginas)
        if ordem is None and olhar_o_desenho and sabe.get("estado") != "certa":
            arquivos = [DATA_DIR / p.arquivo for p in paginas]
            ordem = None if e_manga(arquivos) else pelas_emendas([pontas(a) for a in arquivos])
        if ordem:
            mudaram = quantas_mudaram(ordem)
            if mudaram:
                por_em_ordem(paginas, ordem)
                sabe = {"estado": "arrumada", "quantas": mudaram}
            elif sabe.get("estado") != "arrumada":
                sabe = {"estado": "certa"}
        elif ordem is not None:
            sabe = {"estado": "duvida", "motivo": "embaralhadas"}
        elif not sabe and (sem_lugar := soltas(capitulo)):
            sabe = {"estado": "duvida", "motivo": "soltas", "quantas": len(sem_lugar)}
        capitulo.ordem_json = json.dumps(sabe) if sabe else None
        db.commit()


def _pelos_numeros(paginas: Sequence[Pagina]) -> list[int] | None:
    numeros = [
        numero_impresso([linha for b in p.blocos for linha in json.loads(b.linhas_json or "[]")], p.altura) for p in paginas
    ]
    comum = median(p.largura / p.altura for p in paginas)
    return pelos_numeros(numeros, [2 if p.largura / p.altura > 1.6 * comum else 1 for p in paginas])

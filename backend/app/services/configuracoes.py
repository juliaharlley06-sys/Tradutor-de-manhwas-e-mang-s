"""Configurações locais do app, guardadas em data/configuracoes.json (fora do git)."""

import json
import threading
import time

from app.core.arquivos import por_no_lugar
from app.core.config import CONFIG_PATH

_trava = threading.Lock()


def _ler() -> dict:
    for tentativa in range(10):
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {}
        except PermissionError:  # no Windows: o arquivo está sendo trocado neste instante
            if tentativa == 9:
                raise
            time.sleep(0.05)
    return {}


def _gravar(dados: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporario = CONFIG_PATH.with_suffix(".tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    por_no_lugar(temporario, CONFIG_PATH)


def apagar_chave_do_claude() -> None:
    """O app já teve a opção de traduzir com o Claude: a chave de acesso que tenha ficado guardada não serve para mais nada."""
    with _trava:
        dados = _ler()
        if {"chave_claude", "motor_traducao"} & dados.keys():
            _gravar({nome: valor for nome, valor in dados.items() if nome not in ("chave_claude", "motor_traducao")})


def opcao(nome: str) -> bool:
    """O que o app faz sozinho e ela pode desligar (schemas.Opcoes)."""
    return bool(_ler().get("opcoes", {}).get(nome, True))


def escolher_opcao(nome: str, ligada: bool) -> None:
    with _trava:
        dados = _ler()
        dados.setdefault("opcoes", {})[nome] = ligada
        _gravar(dados)


def ipad() -> dict:
    """Como os capítulos vão para o iPad (services/no_ipad.py). `formato` None = a tela ainda não disse qual ela costuma
    baixar."""
    return {"formato": None, "espaco": 1_000_000_000, **_ler().get("ipad", {})}


def escolher_ipad(**escolhas) -> None:
    with _trava:
        dados = _ler()
        dados.setdefault("ipad", {}).update(escolhas)
        _gravar(dados)


def versao_feita(nome: str) -> int:
    """Versão de um ajuste automático já aplicado aos dados (0 = nunca)."""
    return int(_ler().get("versoes", {}).get(nome, 0))


def marcar_versao_feita(nome: str, versao: int) -> None:
    with _trava:
        dados = _ler()
        dados.setdefault("versoes", {})[nome] = versao
        _gravar(dados)


def versoes() -> dict[str, int]:
    """Todos os ajustes já aplicados aos dados: vão junto com cada cópia de segurança."""
    return dict(_ler().get("versoes", {}))


def voltar_versoes(da_copia: dict[str, int]) -> bool:
    """Voltaram dados de uma cópia: os ajustes que ela ainda não tinha rodam de novo. Devolve se há algum."""
    with _trava:
        dados = _ler()
        hoje = dados.get("versoes", {})
        atrasados = {nome: da_copia.get(nome, 0) for nome, versao in hoje.items() if da_copia.get(nome, 0) < versao}
        if atrasados:
            dados["versoes"] = {**hoje, **atrasados}
            _gravar(dados)
    return bool(atrasados)


def biblioteca_recuperada() -> dict | None:
    """O aviso de que a biblioteca estava estragada e o app voltou sozinho para uma cópia (até ela ler)."""
    return _ler().get("biblioteca_recuperada")


def avisar_que_recuperou(aviso: dict | None) -> None:
    with _trava:
        dados = _ler()
        dados["biblioteca_recuperada"] = aviso
        _gravar(dados)


def tempos_medidos() -> dict[str, float]:
    """Segundos por unidade de trabalho de cada etapa, medidos neste computador (ver services/tempo.py)."""
    return {k: float(v) for k, v in _ler().get("tempos", {}).items() if isinstance(v, (int, float))}


def salvar_tempo(chave: str, valor: float) -> None:
    with _trava:
        dados = _ler()
        dados.setdefault("tempos", {})[chave] = round(valor, 4)
        _gravar(dados)

"""Configurações locais do app, guardadas em data/configuracoes.json (fora do git)."""

import json
import os
import threading
import time
from pathlib import Path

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
    for tentativa in range(10):
        try:
            temporario.replace(CONFIG_PATH)
            return
        except PermissionError:  # no Windows, o arquivo pode estar aberto por outro leitor por um instante
            if tentativa == 9:
                raise
            time.sleep(0.05)


def chave_salva() -> str | None:
    return _ler().get("chave_claude") or None


def salvar_chave(chave: str) -> None:
    with _trava:
        dados = _ler()
        dados["chave_claude"] = chave.strip()
        _gravar(dados)


def remover_chave() -> None:
    with _trava:
        dados = _ler()
        dados.pop("chave_claude", None)
        _gravar(dados)


def versao_feita(nome: str) -> int:
    """Versão de um ajuste automático já aplicado aos dados (0 = nunca)."""
    return int(_ler().get("versoes", {}).get(nome, 0))


def marcar_versao_feita(nome: str, versao: int) -> None:
    with _trava:
        dados = _ler()
        dados.setdefault("versoes", {})[nome] = versao
        _gravar(dados)


def credencial_do_computador() -> bool:
    """Há uma credencial fora do app (variável de ambiente ou login `ant auth login`)?

    Só confere se existe; nunca lê o conteúdo do arquivo de login.
    """
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    pasta = Path(os.environ.get("APPDATA", "")) / "Anthropic" if os.name == "nt" else Path.home() / ".config" / "anthropic"
    return (pasta / "credentials" / "default.json").exists()


def motor_salvo() -> str | None:
    """Tradutor escolhido pela usuária: "claude" ou "local" (None = ainda não escolheu)."""
    motor = _ler().get("motor_traducao")
    return motor if motor in ("claude", "local") else None


def salvar_motor(motor: str) -> None:
    with _trava:
        dados = _ler()
        dados["motor_traducao"] = motor
        _gravar(dados)


def tempos_medidos() -> dict[str, float]:
    """Segundos por unidade de trabalho de cada etapa, medidos neste computador (ver services/tempo.py)."""
    return {k: float(v) for k, v in _ler().get("tempos", {}).items() if isinstance(v, (int, float))}


def salvar_tempo(chave: str, valor: float) -> None:
    with _trava:
        dados = _ler()
        dados.setdefault("tempos", {})[chave] = round(valor, 4)
        _gravar(dados)

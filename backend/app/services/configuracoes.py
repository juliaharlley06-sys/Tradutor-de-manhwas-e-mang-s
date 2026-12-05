"""Configurações locais do app, guardadas em data/configuracoes.json (fora do git)."""

import json
import os
import threading
from pathlib import Path

from app.core.config import CONFIG_PATH

_trava = threading.Lock()


def _ler() -> dict:
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _gravar(dados: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporario = CONFIG_PATH.with_suffix(".tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    temporario.replace(CONFIG_PATH)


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

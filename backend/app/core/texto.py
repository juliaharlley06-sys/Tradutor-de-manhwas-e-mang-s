"""Pequenos auxiliares para textos mostrados à usuária."""


def plural(quantidade: int, singular: str, plural_: str) -> str:
    """Ex.: plural(1, "página", "páginas") -> "1 página"; plural(3, ...) -> "3 páginas"."""
    return f"{quantidade} {singular if quantidade == 1 else plural_}"

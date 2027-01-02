"""O instalador do Suwayomi, com um pacote de mentira: o que ele tira do pacote, o que fica e quando ele recusa."""

import hashlib
import sys
import zipfile

import pytest

import instalar_suwayomi as instalador
from app.pipeline import suwayomi

LISTA = "https://exemplo.com/lista.pb"


@pytest.fixture
def instalar(tmp_path, monkeypatch):
    pasta = tmp_path / "suwayomi"
    monkeypatch.setattr(suwayomi, "DADOS", pasta / "dados")
    monkeypatch.setattr(instalador, "PASTA_DO_PROGRAMA", pasta / "programa")
    monkeypatch.setattr(suwayomi, "instalar_extensoes", lambda pacotes: [f"Fonte de {p}" for p in pacotes])

    def rodar(versao: str, sha256: str | None = None):
        pacote = tmp_path / "pacote.zip"
        with zipfile.ZipFile(pacote, "w") as z:
            for nome in ("jre/bin/java.exe", "jre/lib/modules", "bin/Suwayomi-Server.jar", "bin/outro.jar", "Abrir.bat"):
                z.writestr(f"Suwayomi-Server-{versao}/{nome}", f"{nome} {versao}")
        sha256 = sha256 or hashlib.sha256(pacote.read_bytes()).hexdigest().upper()
        monkeypatch.setattr(sys, "argv", ["instalar_suwayomi.py", str(pacote), sha256, LISTA, "a.b"])
        instalador.main()
        return pasta

    return rodar


def _arquivos(pasta):
    return {f.relative_to(pasta).as_posix(): f.read_text("utf-8") for f in pasta.rglob("*") if f.is_file()}


def test_poe_so_o_java_e_o_programa_e_ele_so_atende_este_computador(instalar, capsys):
    pasta = instalar("v1")
    assert sorted(_arquivos(pasta)) == [
        "dados/server.conf", "programa/bin/Suwayomi-Server.jar", "programa/jre/bin/java.exe", "programa/jre/lib/modules",
    ]
    conf = (pasta / "dados/server.conf").read_text("utf-8")
    assert 'server.ip = "127.0.0.1"' in conf and LISTA in conf
    assert "Fonte de a.b" in capsys.readouterr().out


def test_um_pacote_mais_novo_troca_so_o_programa(instalar):
    (instalar("v1") / "dados/database.mv.db").write_text("o que ele já sabe", encoding="utf-8")
    arquivos = _arquivos(instalar("v2"))
    assert arquivos["programa/bin/Suwayomi-Server.jar"].endswith("v2")
    assert arquivos["dados/database.mv.db"] == "o que ele já sabe"
    assert not any(nome.startswith("programa-") for nome in arquivos)


def test_recusa_o_pacote_trocado_e_o_programa_aberto(instalar):
    with pytest.raises(SystemExit, match="não é o do lançamento"):
        instalar("v1", sha256="0" * 64)
    pasta = instalar("v1")
    with (pasta / "programa/bin/Suwayomi-Server.jar").open("rb"), pytest.raises(SystemExit, match="Feche o Mangá Lab"):
        instalar("v2")
    arquivos = _arquivos(pasta)
    assert arquivos["programa/bin/Suwayomi-Server.jar"].endswith("v1"), "o de antes continua inteiro"
    assert not any(nome.startswith("programa-") for nome in arquivos)

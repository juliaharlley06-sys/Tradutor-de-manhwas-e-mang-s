import os
from pathlib import Path

# Pasta onde ficam a biblioteca (banco de dados) e as imagens.
# Padrão: <raiz do projeto>/data. Pode ser trocada pela variável TRADUTOR_DATA_DIR (usada nos testes).
DATA_DIR = Path(os.environ.get("TRADUTOR_DATA_DIR", Path(__file__).resolve().parents[3] / "data"))
OBRAS_DIR = DATA_DIR / "obras"
DB_PATH = DATA_DIR / "biblioteca.db"
# Configurações locais (ex.: chave de acesso da IA). Fica dentro de data/, que não vai para o git.
CONFIG_PATH = DATA_DIR / "configuracoes.json"
# Modelos baixados pelo app (ex.: tradutor gratuito). Também fica fora do git.
MODELOS_DIR = DATA_DIR / "modelos"

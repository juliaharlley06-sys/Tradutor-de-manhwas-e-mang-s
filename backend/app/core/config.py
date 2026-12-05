import os
from pathlib import Path

# Pasta onde ficam a biblioteca (banco de dados) e as imagens.
# Padrão: <raiz do projeto>/data. Pode ser trocada pela variável TRADUTOR_DATA_DIR (usada nos testes).
DATA_DIR = Path(os.environ.get("TRADUTOR_DATA_DIR", Path(__file__).resolve().parents[3] / "data"))
OBRAS_DIR = DATA_DIR / "obras"
DB_PATH = DATA_DIR / "biblioteca.db"

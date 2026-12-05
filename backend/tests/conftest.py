import os
import tempfile

# Os testes usam uma pasta de dados temporária, para nunca mexer na biblioteca real.
os.environ["TRADUTOR_DATA_DIR"] = tempfile.mkdtemp(prefix="tradutor-testes-")

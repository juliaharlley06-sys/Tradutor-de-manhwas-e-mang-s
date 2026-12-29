import os
import tempfile

# Os testes usam uma pasta de dados temporária, para nunca mexer na biblioteca real.
os.environ["TRADUTOR_DATA_DIR"] = tempfile.mkdtemp(prefix="tradutor-testes-")
# Os ajustes de quando o app abre rodariam numa thread no meio dos testes; os testes os chamam direto.
os.environ["TRADUTOR_SEM_AJUSTES"] = "1"
# A I.A. de tradução baixaria 3,6 GB; os testes que a usam ligam uma de mentira.
os.environ["TRADUTOR_SEM_IA_LOCAL"] = "1"

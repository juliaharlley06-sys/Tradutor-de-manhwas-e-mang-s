from datetime import datetime

from typing import Literal

from pydantic import BaseModel, Field


Idioma = Literal["ja", "ko", "zh", "en"]


class ObraCriar(BaseModel):
    titulo: str = Field(min_length=1, max_length=300)
    idioma_original: Idioma | None = None


class ObraAtualizar(BaseModel):
    """Só os campos enviados são alterados."""

    titulo: str | None = Field(default=None, min_length=1, max_length=300)
    idioma_original: Idioma | None = None


class CapituloAtualizar(BaseModel):
    """Só os campos enviados são alterados. `titulo` vazio ou null tira o título."""

    numero: float | None = Field(default=None, ge=0, le=100000)
    titulo: str | None = Field(default=None, max_length=300)


class ObraResumo(BaseModel):
    """Obra como aparece na biblioteca."""

    id: int
    titulo: str
    idioma_original: str | None  # ja, ko, zh, en ou None (ainda não escolhido)
    criado_em: datetime
    total_capitulos: int
    capa_url: str | None  # a capa escolhida; senão a automática do primeiro capítulo
    capa_personalizada: bool = False  # True = a usuária escolheu a capa (dá para voltar à automática)


class CapituloResumo(BaseModel):
    id: int
    numero: float
    titulo: str | None
    total_paginas: int
    paginas_lidas: int  # páginas cujo texto já foi lido pelo OCR
    total_blocos: int  # textos do capítulo que vão para a tradução (sem marcas d'água / créditos)
    blocos_traduzidos: int  # quantos desses textos já têm tradução
    paginas_limpas: int  # páginas com a limpeza feita (e em dia)
    paginas_prontas: int  # páginas com a tradução colocada (e em dia)
    textos_para_conferir: int  # traduções com alerta "Conferir" ainda não conferidas
    segundos_estimados: int = 0  # quanto falta para o capítulo ficar pronto (0 = pronto)
    capa_url: str | None
    criado_em: datetime


class ObraDetalhe(ObraResumo):
    capitulos: list[CapituloResumo]


class AlertaOut(BaseModel):
    # "ingles" (palavra ficou em inglês), "sobra" (pedaço sem traduzir), "a_mais" (coisa inventada),
    # "a_menos" (pulou um pedaço), "sentido" (a tradução de volta ficou diferente do original).
    tipo: str
    mensagem: str
    palavras: list[str] = []  # no "ingles": as palavras que ficaram em inglês (para o glossário)


class BlocoOut(BaseModel):
    id: int
    pagina_id: int
    ordem: int  # ordem de leitura na página, começa em 1
    x: int
    y: int
    largura: int
    altura: int
    texto_original: str
    confianca: float  # 0 a 1; abaixo de ~0.8 vale conferir
    vertical: bool
    editado: bool
    traducao: str | None  # None = ainda não traduzido
    traducao_editada: bool  # corrigida à mão (a IA não sobrescreve)
    apagar: bool | None  # escolha da usuária; None = automático
    parece_desenho: bool  # o app acha que é um pedaço do desenho lido por engano
    marca_dagua: bool  # endereço de site / créditos: no automático, fica no desenho
    sera_apagado: bool  # decisão final usada na limpeza
    # Sinais de que vale conferir a tradução (vazio se conferido ou se o texto fica no desenho).
    alertas: list[AlertaOut]
    conferido: bool  # a usuária disse que a tradução está certa


class BlocoAtualizar(BaseModel):
    texto_original: str | None = Field(default=None, max_length=5000)
    traducao: str | None = Field(default=None, max_length=5000)
    x: int | None = Field(default=None, ge=0)
    y: int | None = Field(default=None, ge=0)
    largura: int | None = Field(default=None, gt=0)
    altura: int | None = Field(default=None, gt=0)
    # "sim" = apagar do desenho, "nao" = manter no desenho, "auto" = o app decide.
    apagar: Literal["sim", "nao", "auto"] | None = None
    # True = "Está certo" (some o alerta "Conferir"); False = volta a mostrar os alertas.
    conferido: bool | None = None


class AreaNova(BaseModel):
    """Retângulo desenhado pela usuária, em pixels da imagem original."""

    x: int = Field(ge=0)
    y: int = Field(ge=0)
    largura: int = Field(gt=4)
    altura: int = Field(gt=4)


class PaginaOut(BaseModel):
    id: int
    ordem: int  # começa em 1
    largura: int
    altura: int
    imagem_url: str
    ocr_feito: bool
    # Imagem sem o texto original (None = limpeza ainda não feita).
    imagem_limpa_url: str | None
    limpeza: Literal["nao_feita", "feita", "desatualizada"]
    # Imagem final, com a tradução nos balões (None = ainda não feita).
    imagem_traduzida_url: str | None
    insercao: Literal["nao_feita", "feita", "desatualizada"]
    miniatura_url: str  # a versão mais pronta, pequena (tiras altas: só o começo)
    blocos: list[BlocoOut]


class OrdemDasPaginas(BaseModel):
    pagina_ids: list[int]  # todas as páginas que aparecem no capítulo, na ordem nova


class LerTexto(BaseModel):
    idioma: Idioma | None = None  # se vazio, usa o idioma da obra
    refazer: bool = False  # True = lê de novo páginas já lidas (apaga correções)


class CapituloDetalhe(CapituloResumo):
    obra_id: int
    obra_titulo: str
    # Só as páginas da história. As que não são da história (capas de outras obras, créditos do
    # grupo) são tiradas do capítulo; aqui vai só quantas foram tiradas.
    paginas: list[PaginaOut]
    paginas_propaganda: int = 0
    capitulo_anterior_id: int | None
    proximo_capitulo_id: int | None


class ImportarPorLink(BaseModel):
    urls: list[str] = Field(min_length=1)
    numero: float | None = None
    titulo: str | None = None


class TarefaCriada(BaseModel):
    tarefa_id: str


class TarefaOut(BaseModel):
    id: str
    estado: str  # em_andamento | concluida | erro
    etapa: str  # texto amigável do que está acontecendo
    feito: int
    total: int | None
    capitulo_id: int | None
    erro: str | None
    aviso: str | None  # ex.: algumas imagens não puderam ser baixadas
    # Só no "Processar capítulo": passo atual (começa em 1), quantos são e o nome do passo.
    passo: int | None = None
    total_passos: int | None = None
    nome_passo: str | None = None
    resultados: list[str] = []  # no fim do "Processar capítulo": o resumo de cada passo


class TermoCriar(BaseModel):
    original: str = Field(min_length=1, max_length=200)
    traducao: str = Field(min_length=1, max_length=200)
    observacao: str = Field(default="", max_length=500)


class TermoAtualizar(BaseModel):
    original: str | None = Field(default=None, min_length=1, max_length=200)
    traducao: str | None = Field(default=None, min_length=1, max_length=200)
    observacao: str | None = Field(default=None, max_length=500)


class TermoOut(BaseModel):
    id: int
    original: str
    traducao: str
    observacao: str
    # "ia" (sugerido pelo Claude), "auto" (aprendido sozinho pelo tradutor gratuito) ou "usuaria".
    origem: str
    criado_em: datetime | None  # quando entrou no glossário


# "claude" = Claude, pela internet (melhor qualidade, pago); "local" = tradutor gratuito no computador.
Motor = Literal["claude", "local"]


class Traduzir(BaseModel):
    # True = traduz de novo textos já traduzidos pela IA (os corrigidos à mão são mantidos).
    refazer: bool = False
    # Tradutor desta vez; vazio = o escolhido nas Configurações.
    motor: Motor | None = None
    # Só estes textos (ex.: depois de ensinar um termo no glossário); traduz de novo mesmo os já
    # traduzidos, menos os corrigidos à mão.
    blocos: list[int] | None = Field(default=None, max_length=5000)


class ConfiguracaoIA(BaseModel):
    configurada: bool  # há alguma forma de acesso disponível
    origem: str | None  # "app" (chave salva no app), "computador" (variável/login do computador) ou None
    final_da_chave: str | None  # últimos caracteres da chave salva, para conferência
    modelo: str
    motor: Motor  # tradutor usado por padrão
    local_baixado: bool  # o tradutor gratuito já foi baixado?
    tamanho_local: str  # tamanho do download do tradutor gratuito, ex.: "1,4 GB"


class EscolherMotor(BaseModel):
    motor: Motor


class SalvarChave(BaseModel):
    chave: str = Field(min_length=20, max_length=300)


class ResultadoTeste(BaseModel):
    ok: bool
    mensagem: str


class Limpar(BaseModel):
    # True = limpa de novo páginas já limpas; False = só as que faltam ou ficaram desatualizadas.
    refazer: bool = False


class ColocarTraducao(BaseModel):
    # True = escreve de novo em páginas já prontas; False = só as que faltam ou ficaram desatualizadas.
    refazer: bool = False


class Processar(BaseModel):
    idioma: Idioma | None = None  # vazio = o idioma da obra
    motor: Motor | None = None  # vazio = o tradutor escolhido nas Configurações


class GlossarioDaObra(BaseModel):
    """Glossário de uma obra, como aparece na lista "Glossários" (todas as obras)."""

    obra: ObraResumo
    termos: list[TermoOut]
    aprendidos_sozinho: int  # termos com origem "ia" ou "auto" (não escritos à mão)


# ---------- Vários capítulos de uma vez + fila de processamento ----------

class PlanejarLote(BaseModel):
    nomes: list[str]  # nome de cada subpasta (ou CBZ/ZIP/PDF) da pasta escolhida


class CapituloDoLoteOut(BaseModel):
    nome: str
    numero: float
    numero_adivinhado: bool  # o nome não tinha número: vem depois do maior
    repetido: bool  # esse número já existe na obra (ou repete no lote): vai ser pulado


class AdicionarNaFila(BaseModel):
    capitulo_ids: list[int]


class AdicionadosNaFila(BaseModel):
    adicionados: int


class ItemDaFila(BaseModel):
    capitulo_id: int
    obra_id: int
    obra_titulo: str
    numero: float
    titulo: str | None
    estado: str  # processando | esperando
    tarefa_id: str | None  # do capítulo em processamento (acompanhe por GET /api/tarefas/{id})
    segundos_estimados: int = 0  # quanto falta para este capítulo ficar pronto


class ResultadoDaFila(BaseModel):
    capitulo_id: int
    obra_id: int
    obra_titulo: str
    numero: float
    titulo: str | None
    estado: str  # concluida | erro
    mensagem: str
    tarefa_id: str | None


class FilaOut(BaseModel):
    itens: list[ItemDaFila]  # o que está sendo processado primeiro, depois a ordem da fila
    recentes: list[ResultadoDaFila]  # últimos capítulos terminados, o mais novo primeiro
    segundos_total: int = 0  # tempo estimado para a fila toda terminar


class CopiaOut(BaseModel):
    """Uma cópia de segurança da biblioteca."""

    nome: str
    quando: datetime
    obras: int
    capitulos: int


class BibliotecaRecuperada(BaseModel):
    """O banco estava estragado ao abrir, e o app voltou sozinho para uma cópia."""

    quando: datetime
    copia: datetime  # de quando era a cópia


class CopiasOut(BaseModel):
    copias: list[CopiaOut]  # da mais nova para a mais antiga
    recuperada: BibliotecaRecuperada | None  # até ela ler o aviso


class Apagou(BaseModel):
    apagado_id: str  # para "Desfazer"


class ApagadoOut(BaseModel):
    """Um capítulo (ou uma obra inteira) apagado que ainda dá para devolver."""

    id: str
    quando: datetime
    some_em: datetime  # quando o app apaga de vez
    obra_id: int
    obra_titulo: str
    obra_inteira: bool
    numeros: list[float]  # dos capítulos
    titulo: str | None  # do capítulo, quando é um só
    megabytes: int


class Devolveu(BaseModel):
    obra_id: int

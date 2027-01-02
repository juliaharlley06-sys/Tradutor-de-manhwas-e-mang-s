from datetime import date, datetime

from typing import Literal

from pydantic import BaseModel, Field


Idioma = Literal["ja", "ko", "zh", "en"]


class ObraCriar(BaseModel):
    titulo: str = Field(min_length=1, max_length=300)
    idioma_original: Idioma | None = None  # sem ele, o idioma de costume
    serie_id: int | None = None  # a obra no catálogo, se ela a escolheu lá


class ObraAtualizar(BaseModel):
    """Só os campos enviados são alterados."""

    titulo: str | None = Field(default=None, min_length=1, max_length=300)
    idioma_original: Idioma | None = None
    # A parte da lista que ela escolheu; null = o app decide.
    situacao: Literal["quero_ler", "terminei", "tempo"] | None = None
    site_url: str | None = Field(default=None, max_length=1000)  # vazio ou null tira o link
    # Para a obra que o catálogo não tem.
    completa: bool | None = None
    ultimo_lancado: float | None = Field(default=None, ge=0, le=100000)
    nota: int | None = Field(default=None, ge=0, le=5)  # as estrelas dela; null tira


class CapituloAtualizar(BaseModel):
    """Só os campos enviados são alterados. `titulo` vazio ou null tira o título."""

    numero: float | None = Field(default=None, ge=0, le=100000)
    titulo: str | None = Field(default=None, max_length=300)
    em_portugues: bool | None = None  # as páginas já estão em português; se mudou, ele vai para a fila


# ---------- A lista de leitura ----------

class Faixa(BaseModel):
    """Do capítulo `de` ao capítulo `ate`."""

    de: float
    ate: float


class CapitulosDaLista(Faixa):
    quantos: int
    ids: list[int]


EstadoDaObra = Literal["completa", "em_andamento", "em_pausa", "cancelada"]


class NovelOut(BaseModel):
    """A light novel em que a obra foi inspirada."""

    veio: bool  # False = a obra não veio de uma
    estado: EstadoDaObra | None
    volumes: int | None
    capitulos: int | None  # só quando ela não tem volumes


class CatalogoOut(BaseModel):
    """A obra no catálogo (MangaUpdates)."""

    titulo: str
    url: str
    estado: EstadoDaObra | None
    # Uma versão de antes do app não guardava estes: ficam vazios até a próxima conferida.
    idioma: str | None = None  # o do original: ja, ko, zh, en
    originais: list[str] = []  # quem a publica no original
    novel: NovelOut | None = None  # None = o app ainda não sabe


class NoSiteOut(BaseModel):
    """A última olhada do app na página do link da obra."""

    estado: Literal["ok", "nao_deixa", "sem_lista", "sumiu"]
    olhado_em: datetime
    visto_em: datetime | None  # a última vez em que ele viu a lista de capítulos
    ultimo: float | None  # o último que ele viu lá (os que o site cobra não contam)


class OrdemOut(BaseModel):
    """O que o app sabe da ordem das páginas do capítulo (ver services/ordem_paginas.py)."""

    estado: Literal["certa", "arrumada", "duvida", "igual", "dela"]
    motivo: Literal["nomes", "faltam", "soltas", "embaralhadas"] | None = None  # da dúvida
    quantas: int = 0  # páginas que o app mudou de lugar, que faltam ou que ficaram soltas


class CapituloEmDuvida(BaseModel):
    id: int
    numero: float
    ordem: OrdemOut


class LeituraOut(BaseModel):
    """Uma obra na lista de leitura (ver services/lista.py)."""

    situacao: Literal["lendo", "em_dia", "quero_ler", "terminei", "tempo"]
    situacao_escolhida: bool  # ela escolheu; False = o app decidiu
    lido_ate: float | None  # None = ainda não começou
    lido_ate_confirmado: bool  # False = palpite: o capítulo antes do primeiro que ela trouxe para o app
    com_ela: CapitulosDaLista | None  # já baixados ou no iPad, ainda não lidos
    no_ipad: bool  # foi o app que os pôs lá (services/no_ipad.py)
    a_caminho: CapitulosDaLista | None  # o iCloud os está mandando, ou eles esperam a vez
    para_baixar: CapitulosDaLista | None  # prontos, ainda não baixados nem a caminho
    vao_sozinhos: bool  # os próximos também vão para o iPad, sem ela baixar
    em_preparo: int  # no app, ainda sem a tradução pronta
    em_duvida: list[CapituloEmDuvida]  # não lidos, e as páginas podem estar fora do lugar ou faltar
    ultimo_no_app: float | None
    faltando: list[Faixa]  # buracos no meio
    completa: bool | None  # no original; None = não dá para saber
    total_no_original: float | None  # quantos são no original, só quando ainda há os que não chegaram para ela
    ultimo_lancado: float | None  # que ela consegue pegar, no site ou pela busca; None = não dá para saber
    # Quem disse (portugues e ingles: a busca). O catálogo costuma atrasar.
    ultimo_de: Literal["site", "portugues", "ingles", "catalogo", "ela"] | None
    faltam_no_site: int | None  # os que já saíram, depois do último que o app tem
    em_portugues: int  # dos que ela não leu e o app não tem, quantos já existem em português
    para_trazer: int  # e quantos a busca achou, também em inglês
    trancados: list[float]  # estão no site, que cobra por eles (só os de depois do último que o app tem)
    faltam_ler: int  # todos os que já saíram e ela não leu
    novidade: Faixa | None  # saíram e ela ainda não sabe
    perguntar: bool  # "Você baixou do 27 ao 33. Já leu?"
    site_url: str | None
    site_nome: str | None
    no_site: NoSiteOut | None  # None = o app ainda não olhou
    catalogo: CatalogoOut | None


class LidoAte(BaseModel):
    ate: float | None = Field(ge=0, le=100000)  # null = ainda não começou


class EscolherNoCatalogo(BaseModel):
    serie_id: int


class ObraDoCatalogo(BaseModel):
    serie_id: int
    titulo: str
    url: str  # a página dela no catálogo
    tipo: str  # Manga, Manhwa, Manhua…
    ano: str
    adulta: bool
    capa_url: str | None


class OndeBuscar(BaseModel):
    """De onde o app traz os capítulos de uma obra, e o último que havia lá na última vez em que ela olhou."""

    fonte: str
    olhado_em: datetime
    em_portugues: float | None  # None = não havia nenhum
    em_ingles: float | None


class ObraResumo(BaseModel):
    """Obra como aparece na biblioteca."""

    id: int
    titulo: str
    idioma_original: str | None  # ja, ko, zh, en ou None (ainda não escolhido)
    criado_em: datetime
    total_capitulos: int
    capa_url: str | None  # a capa escolhida ou a original; sem elas, a do primeiro capítulo
    capa_personalizada: bool = False  # True = a usuária escolheu a capa (dá para voltar à original)
    nota: int | None  # de 0 a 5 estrelas; None = ela ainda não deu
    onde_buscar: OndeBuscar | None  # None = ela ainda não a escolheu na busca (ou falta o Suwayomi)
    leitura: LeituraOut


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
    em_portugues: bool  # já veio assim: só perde os anúncios do grupo de tradução
    no_ipad: bool  # o app o mandou, ele chegou, e ela ainda não o apagou
    ordem: OrdemOut | None  # das páginas; None = nada diz se está certa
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
    em_portugues: bool = False  # False = o app vê sozinho, quando lê o texto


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
    # "auto" (aprendido sozinho pelo tradutor) ou "usuaria".
    origem: str
    criado_em: datetime | None  # quando entrou no glossário


class Traduzir(BaseModel):
    # True = traduz de novo textos já traduzidos pela IA (os corrigidos à mão são mantidos).
    refazer: bool = False
    # Só estes textos (ex.: depois de ensinar um termo no glossário); traduz de novo mesmo os já
    # traduzidos, menos os corrigidos à mão.
    blocos: list[int] | None = Field(default=None, max_length=5000)


class Limpar(BaseModel):
    # True = limpa de novo páginas já limpas; False = só as que faltam ou ficaram desatualizadas.
    refazer: bool = False


class ColocarTraducao(BaseModel):
    # True = escreve de novo em páginas já prontas; False = só as que faltam ou ficaram desatualizadas.
    refazer: bool = False


class Processar(BaseModel):
    idioma: Idioma | None = None  # vazio = o idioma da obra


class GlossarioDaObra(BaseModel):
    """Glossário de uma obra, como aparece na lista "Glossários" (todas as obras)."""

    obra: ObraResumo
    termos: list[TermoOut]
    aprendidos_sozinho: int  # termos com origem "auto" (não escritos à mão)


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


# ---------- Sites ----------

class ObraDoSite(BaseModel):
    id: int
    titulo: str
    url: str


class SiteOut(BaseModel):
    id: int
    nome: str
    dominio: str
    url: str
    obras: list[ObraDoSite]  # as que ela pega nele
    estado: Literal["ok", "nao_deixa", "sem_lista", "sumiu"] | None  # se o app vê os capítulos lá; None = não sabe ainda


class SiteCriar(BaseModel):
    url: str = Field(min_length=1, max_length=1000)
    nome: str = Field(default="", max_length=100)  # vazio = o endereço


class SiteAtualizar(BaseModel):
    url: str | None = Field(default=None, min_length=1, max_length=1000)
    nome: str | None = Field(default=None, max_length=100)


class OlhadaNosSites(BaseModel):
    olhando: bool
    mudancas: int  # aumenta quando chega a resposta de um site


# ---------- Diário ----------

Carimbo = Literal["amei", "chorei", "ri", "quero_mais", "que_raiva"]


class NotaDoDiario(BaseModel):
    """Uma obra num dia."""

    id: int
    dia: date
    obra_id: int | None  # None = a obra não está mais na biblioteca
    obra_titulo: str
    capa_url: str | None
    lidos: list[float]  # números dos capítulos
    baixados: list[float]  # baixados nesse dia, menos os que ela leu no mesmo dia
    carimbos: list[Carimbo]
    terminou: bool


class ResumoDoMes(BaseModel):
    capitulos: int  # lidos
    dias: int  # com leitura
    obras: int
    terminadas: int
    preferida: str | None  # a obra com mais capítulos lidos no mês


class DiarioDoMes(BaseModel):
    notas: list[NotaDoDiario]  # em ordem de dia
    resumo: ResumoDoMes
    primeiro_dia: date | None  # a nota mais antiga do diário inteiro


class NotaAtualizar(BaseModel):
    """Só os campos enviados são alterados."""

    carimbos: list[Carimbo] | None = None
    dia: date | None = None


# ---------- O que o app faz sozinho ----------

class ChegouNaPasta(BaseModel):
    obra_id: int
    obra_titulo: str
    nome: str  # do arquivo (ou da pasta)
    numero: float
    capitulo_id: int | None
    estado: Literal["entrou", "repetido", "problema"]
    quando: datetime


class ProblemaNaPasta(BaseModel):
    obra_id: int
    obra_titulo: str
    nome: str
    mensagem: str


class PastaAutomatica(BaseModel):
    pasta: str
    entraram: int  # quantos capítulos desde que o app abriu (quando muda, a biblioteca mudou)
    recentes: list[ChegouNaPasta]  # do mais novo para o mais antigo
    problemas: list[ProblemaNaPasta]  # o que está na pasta e não entrou


class Opcoes(BaseModel):
    """O que ela pode desligar."""

    catalogo: bool  # procurar as obras na internet
    no_site: bool  # olhar os capítulos no site de cada obra
    pasta_automatica: bool
    no_ipad: bool  # pôr os capítulos prontos no iCloud Drive


class OpcoesAtualizar(BaseModel):
    catalogo: bool | None = None
    no_site: bool | None = None
    pasta_automatica: bool | None = None
    no_ipad: bool | None = None


class IndoParaOIpad(BaseModel):
    obra_titulo: str
    numero: float


class NoIpadOut(BaseModel):
    """Os capítulos que o app põe no iCloud Drive (ver services/no_ipad.py)."""

    pasta: str | None  # None = este computador não tem o iCloud Drive
    formato: Literal["cbz", "pdf"] | None  # None = a tela ainda não disse qual ela costuma baixar
    espaco: int  # em bytes: quanto os capítulos podem ocupar lá
    ocupado: int
    capitulos: int  # quantos estão lá
    subindo: int  # desses, quantos o iCloud ainda não mandou: só existem neste computador
    na_vez: int  # quantos vão em seguida, quando o iCloud mandar os que estão subindo
    sem_espaco: int  # quantos esperam ela ler os que estão lá
    mandando: IndoParaOIpad | None
    mudancas: int  # muda quando um capítulo vai ou sai (a tela sabe que precisa olhar de novo)
    problema: str | None


class NoIpadAtualizar(BaseModel):
    formato: Literal["cbz", "pdf"] | None = None
    espaco: int | None = Field(default=None, ge=100_000_000, le=1_000_000_000_000)


# ---------- A busca de capítulos ----------

IdiomaDaBusca = Literal["pt", "en"]


class ObraLa(BaseModel):
    """Uma obra que a busca achou (ver services/trazer.py)."""

    ids: list[int]  # o da versão de cada idioma
    titulo: str
    fonte: str
    idiomas: list[IdiomaDaBusca]  # em que há capítulos; o português vem primeiro
    capa_url: str


class CapituloLa(BaseModel):
    numero: float
    em_portugues: bool  # False = em inglês: o app traduz
    no_app: bool  # traduzido pelo app ou já em português
    pedido: bool  # está a caminho


class ObraParaTrazer(BaseModel):
    nome: str  # para procurar
    idiomas: list[IdiomaDaBusca]  # em que o app procura
    escolhida: ObraLa | None
    capitulos: list[CapituloLa]


class EscolherObraLa(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=2)


class TrazerCapitulos(BaseModel):
    numeros: list[float] = Field(min_length=1, max_length=5000)


class CapituloVindo(BaseModel):
    obra_id: int
    numero: float
    em_portugues: bool
    estado: Literal["esperando", "vindo", "erro"]
    feitas: int  # páginas
    paginas: int  # 0 = ainda não se sabe
    mensagem: str | None  # do erro


class CapituloQueChegou(BaseModel):
    obra_id: int
    obra_titulo: str
    numero: float
    em_portugues: bool
    quando: datetime


class Trazendo(BaseModel):
    instalado: bool  # sem o Suwayomi, nada disto aparece na tela
    pedidos: list[CapituloVindo]
    chegaram: list[CapituloQueChegou]  # desde que o app abriu, do mais novo para o mais antigo

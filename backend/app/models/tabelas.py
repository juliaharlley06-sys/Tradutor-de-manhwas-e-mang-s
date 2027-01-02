from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class Obra(Base):
    __tablename__ = "obras"

    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(300))
    # Idioma do texto original: ja, ko, zh ou en (usado pelo OCR).
    idioma_original: Mapped[str | None] = mapped_column(String(5), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    # Capa escolhida pela usuária (relativa a data/). None = a original (ver services/capas.py).
    capa_arquivo: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # O grupo de tradução, aprendido nos créditos (ver propaganda.aprender_grupo): {"nomes": […], "sites": […]}.
    grupo_json: Mapped[str] = mapped_column(Text, default="{}", server_default="{}")

    # A lista de leitura (ver services/lista.py).
    # A parte da lista que ela escolheu: "quero_ler", "terminei" ou "tempo" (deu um tempo). None = o app decide.
    situacao: Mapped[str | None] = mapped_column(String(10), nullable=True)
    lido_ate: Mapped[float | None] = mapped_column(Float, nullable=True)  # None = ela ainda não disse
    perguntar_em: Mapped[date | None] = mapped_column(Date, nullable=True)  # "Já leu?" só volta nesse dia
    site_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)  # onde ela pega os capítulos
    site_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # o que há lá (ver services/no_site.py)
    # Escritos por ela: se terminou, quando o catálogo não a tem, e o último capítulo, quando o app não consegue ver o site.
    completa: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    ultimo_lancado: Mapped[float | None] = mapped_column(Float, nullable=True)
    catalogo_dizia: Mapped[float | None] = mapped_column(Float, nullable=True)  # o último, para ele, quando ela o escreveu
    # A obra no catálogo (ver services/catalogo.py), o que ele disse e quando.
    catalogo_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    catalogo_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    catalogo_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    novidade_vista: Mapped[float | None] = mapped_column(Float, nullable=True)  # último lançamento que ela já sabe
    nota: Mapped[int | None] = mapped_column(Integer, nullable=True)  # as estrelas dela, de 0 a 5
    # A pasta da obra na pasta automática (ver services/pasta_automatica.py).
    pasta_nome: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # O que a busca achou em cada idioma (ver services/trazer.py).
    portugues_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    ingles_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    capitulos: Mapped[list["Capitulo"]] = relationship(
        back_populates="obra",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Capitulo.numero",
    )
    termos: Mapped[list["Termo"]] = relationship(
        back_populates="obra",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Termo.original",
    )


class Site(Base):
    """Um site de onde ela pega capítulos. O do link de uma obra entra sozinho; ela também acrescenta, muda e tira (ver
    services/meus_sites.py)."""

    __tablename__ = "sites"

    id: Mapped[int] = mapped_column(primary_key=True)
    dominio: Mapped[str] = mapped_column(String(255), unique=True)  # sites.nome_do_site: é o que não se repete
    nome: Mapped[str] = mapped_column(String(100))  # como ela o chama; no começo, o próprio endereço
    url: Mapped[str] = mapped_column(String(1000))


class Termo(Base):
    """Entrada do glossário da obra: como traduzir um nome ou termo, sempre do mesmo jeito."""

    __tablename__ = "termos"

    id: Mapped[int] = mapped_column(primary_key=True)
    obra_id: Mapped[int] = mapped_column(ForeignKey("obras.id", ondelete="CASCADE"), index=True)
    original: Mapped[str] = mapped_column(String(200))
    traducao: Mapped[str] = mapped_column(String(200))
    observacao: Mapped[str] = mapped_column(String(500), default="")
    # "auto" = aprendido sozinho pelo tradutor; "usuaria" = criado ou editado à mão (a tradução automática nunca
    # troca esses).
    origem: Mapped[str] = mapped_column(String(10), default="usuaria")
    # Quando entrou no glossário (None em termos de versões antigas do app).
    criado_em: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, default=datetime.now, server_default=func.now()
    )

    obra: Mapped[Obra] = relationship(back_populates="termos")


class Capitulo(Base):
    __tablename__ = "capitulos"

    id: Mapped[int] = mapped_column(primary_key=True)
    obra_id: Mapped[int] = mapped_column(ForeignKey("obras.id", ondelete="CASCADE"), index=True)
    numero: Mapped[float] = mapped_column(Float)
    titulo: Mapped[str | None] = mapped_column(String(300), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    # Posição na fila de processamento (None = fora da fila). Fica no banco: a fila continua
    # depois que o app é fechado e aberto de novo.
    fila_ordem: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Capa automática (recorte de uma página: ver pipeline/capas.py), relativa a data/.
    capa_arquivo: Mapped[str | None] = mapped_column(String(500), nullable=True)
    capa_pagina_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # página de onde veio
    capa_regra: Mapped[int] = mapped_column(Integer, default=0)  # services.capas.REGRA_CAPA de quando foi feita
    # Quando ela o baixou para ler, ou o app o pôs no iPad dela.
    baixado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ordem_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # ver services/ordem_paginas.py
    em_portugues: Mapped[bool | None] = mapped_column(Boolean, nullable=True)  # ver services/ja_em_portugues.py

    obra: Mapped[Obra] = relationship(back_populates="capitulos")
    paginas: Mapped[list["Pagina"]] = relationship(
        back_populates="capitulo",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Pagina.ordem",
    )
    no_ipad: Mapped["NoIpad | None"] = relationship(viewonly=True, lazy="selectin")


class NoIpad(Base):
    """Um arquivo que o app pôs na pasta do iPad (ver services/no_ipad.py). Ele só tira de lá os que estão aqui."""

    __tablename__ = "no_ipad"

    arquivo: Mapped[str] = mapped_column(String(500), primary_key=True)  # dentro da pasta
    capitulo_id: Mapped[int | None] = mapped_column(  # None = o capítulo saiu do app, e o arquivo continua lá
        ForeignKey("capitulos.id", ondelete="SET NULL"), unique=True, nullable=True
    )
    tamanho: Mapped[int] = mapped_column(Integer)
    versao: Mapped[str] = mapped_column(String(40))
    sumiu: Mapped[bool] = mapped_column(Boolean, default=False)  # ela o apagou no iPad


class ATrazer(Base):
    """Um capítulo da busca que ela pediu e ainda não chegou (ver services/trazer.py)."""

    __tablename__ = "a_trazer"
    __table_args__ = (UniqueConstraint("obra_id", "numero"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    obra_id: Mapped[int] = mapped_column(ForeignKey("obras.id", ondelete="CASCADE"))
    numero: Mapped[float] = mapped_column(Float)
    id_la: Mapped[int] = mapped_column(Integer)  # no Suwayomi
    endereco: Mapped[str] = mapped_column(String(1000))  # no site: confere se ainda é o mesmo capítulo
    idioma: Mapped[str] = mapped_column(String(5), default="pt")  # pt (só perde os anúncios) ou en (vai ser traduzido)
    erro: Mapped[str | None] = mapped_column(String(300), nullable=True)  # None = ainda vai ser trazido


class Pagina(Base):
    __tablename__ = "paginas"

    id: Mapped[int] = mapped_column(primary_key=True)
    capitulo_id: Mapped[int] = mapped_column(ForeignKey("capitulos.id", ondelete="CASCADE"), index=True)
    ordem: Mapped[int] = mapped_column(Integer)
    # Caminho do arquivo original, relativo à pasta de dados.
    arquivo: Mapped[str] = mapped_column(String(500))
    nome_original: Mapped[str | None] = mapped_column(String(300), nullable=True)  # o do arquivo, quando ela o trouxe
    largura: Mapped[int] = mapped_column(Integer)
    altura: Mapped[int] = mapped_column(Integer)
    # Quando o texto da página foi lido pelo OCR (None = ainda não foi lido).
    ocr_feito_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    regra_leitura: Mapped[int] = mapped_column(Integer, default=0)  # ocr.REGRA_LEITURA de quando foi lida
    # Imagem limpa (sem o texto original), relativa à pasta de dados. None = sem nada para apagar
    # (ou ainda não limpa: ver limpeza_feita_em). O original nunca é alterado.
    arquivo_limpo: Mapped[str | None] = mapped_column(String(500), nullable=True)
    limpeza_feita_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # True quando os textos da página mudaram depois da limpeza (vale limpar de novo).
    limpeza_desatualizada: Mapped[bool] = mapped_column(Boolean, default=False)
    # Versão das regras de limpeza usada na última limpeza (ver limpeza.REGRA_LIMPEZA).
    regra_limpeza: Mapped[int] = mapped_column(Integer, default=2)
    # Imagem final, com a tradução escrita nos balões (relativa à pasta de dados). None = não havia
    # tradução para colocar (ou ainda não foi feita: ver insercao_feita_em).
    arquivo_traduzido: Mapped[str | None] = mapped_column(String(500), nullable=True)
    insercao_feita_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # True quando a tradução, os textos ou a limpeza mudaram depois (vale colocar de novo).
    insercao_desatualizada: Mapped[bool] = mapped_column(Boolean, default=False)
    # Impressão digital do arquivo original (para achar páginas iguais em vários capítulos).
    hash_imagem: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    # Página que não é da história (capa de outra obra, créditos do grupo, página repetida): não é lida,
    # traduzida, limpa nem mostrada; o arquivo original fica guardado. Ver services/propaganda.py.
    propaganda: Mapped[bool] = mapped_column(Boolean, default=False)

    capitulo: Mapped[Capitulo] = relationship(back_populates="paginas")
    blocos: Mapped[list["Bloco"]] = relationship(
        back_populates="pagina",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Bloco.ordem",
    )


class Bloco(Base):
    """Uma área de texto da página (geralmente um balão), com o texto original lido pelo OCR."""

    __tablename__ = "blocos"

    id: Mapped[int] = mapped_column(primary_key=True)
    pagina_id: Mapped[int] = mapped_column(ForeignKey("paginas.id", ondelete="CASCADE"), index=True)
    ordem: Mapped[int] = mapped_column(Integer)  # ordem de leitura na página, começa em 1
    # Retângulo em pixels da imagem original.
    x: Mapped[int] = mapped_column(Integer)
    y: Mapped[int] = mapped_column(Integer)
    largura: Mapped[int] = mapped_column(Integer)
    altura: Mapped[int] = mapped_column(Integer)
    texto_original: Mapped[str] = mapped_column(Text, default="")
    confianca: Mapped[float] = mapped_column(Float, default=0.0)
    vertical: Mapped[bool] = mapped_column(Boolean, default=False)
    # Linhas detectadas (texto, confiança e os 4 cantos), em JSON; usadas depois na limpeza.
    linhas_json: Mapped[str] = mapped_column(Text, default="[]")
    # True quando a usuária criou ou corrigiu o bloco à mão.
    editado: Mapped[bool] = mapped_column(Boolean, default=False)
    # Tradução para o português (None = ainda não traduzido).
    traducao: Mapped[str | None] = mapped_column(Text, nullable=True)
    # True quando a usuária corrigiu a tradução à mão (a IA não sobrescreve).
    traducao_editada: Mapped[bool] = mapped_column(Boolean, default=False)
    # Apagar este texto do desenho na limpeza? None = automático (não apaga o que parece desenho).
    apagar: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # Sinais de tradução que vale conferir (lista JSON de {tipo, mensagem}; ver pipeline/conferencia.py).
    alertas_json: Mapped[str] = mapped_column(Text, default="[]")
    # True quando a usuária olhou os alertas e disse que a tradução está certa.
    conferido: Mapped[bool] = mapped_column(Boolean, default=False)
    # Quem traduziu: o tradutor de hoje (`ia_local.MARCA`) ou um mais antigo, que o app já trocou (None = antes de
    # guardar isso).
    motor_traducao: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # Sumiu junto com uma faixa de anúncio na última limpeza ("Obrigado!"): nada é escrito no lugar. Ver pipeline/anuncios.py.
    no_anuncio: Mapped[bool] = mapped_column(Boolean, default=False)

    pagina: Mapped[Pagina] = relationship(back_populates="blocos")


class Diario(Base):
    """Uma obra num dia do diário: os capítulos que ela leu, os que baixou para ler e os carimbos. Continua aqui quando
    a obra é apagada (por isso o título, e não uma chave estrangeira)."""

    __tablename__ = "diario"
    __table_args__ = (UniqueConstraint("dia", "obra_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    dia: Mapped[date] = mapped_column(Date)
    obra_id: Mapped[int] = mapped_column(Integer, index=True)
    obra_titulo: Mapped[str] = mapped_column(String(300))
    lidos_json: Mapped[str] = mapped_column(Text, default="[]")  # números dos capítulos
    baixados_json: Mapped[str] = mapped_column(Text, default="[]")
    carimbos_json: Mapped[str] = mapped_column(Text, default="[]")
    terminou: Mapped[bool] = mapped_column(Boolean, default=False)  # leu o último capítulo nesse dia

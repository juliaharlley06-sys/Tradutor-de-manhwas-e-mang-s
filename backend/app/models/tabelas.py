from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class Obra(Base):
    __tablename__ = "obras"

    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(300))
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    capitulos: Mapped[list["Capitulo"]] = relationship(
        back_populates="obra",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Capitulo.numero",
    )


class Capitulo(Base):
    __tablename__ = "capitulos"

    id: Mapped[int] = mapped_column(primary_key=True)
    obra_id: Mapped[int] = mapped_column(ForeignKey("obras.id", ondelete="CASCADE"), index=True)
    numero: Mapped[float] = mapped_column(Float)
    titulo: Mapped[str | None] = mapped_column(String(300), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    obra: Mapped[Obra] = relationship(back_populates="capitulos")
    paginas: Mapped[list["Pagina"]] = relationship(
        back_populates="capitulo",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Pagina.ordem",
    )


class Pagina(Base):
    __tablename__ = "paginas"

    id: Mapped[int] = mapped_column(primary_key=True)
    capitulo_id: Mapped[int] = mapped_column(ForeignKey("capitulos.id", ondelete="CASCADE"), index=True)
    ordem: Mapped[int] = mapped_column(Integer)
    # Caminho do arquivo original, relativo à pasta de dados.
    arquivo: Mapped[str] = mapped_column(String(500))
    largura: Mapped[int] = mapped_column(Integer)
    altura: Mapped[int] = mapped_column(Integer)

    capitulo: Mapped[Capitulo] = relationship(back_populates="paginas")

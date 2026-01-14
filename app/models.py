from sqlalchemy import (
    String, Integer, Date, DateTime, Enum, Boolean, ForeignKey,
    CheckConstraint, UniqueConstraint
)
from sqlalchemy.orm import relationship, Mapped, mapped_column
from .db import Base

# Nota: per MySQL Enum va bene anche così (SQLAlchemy lo gestisce)
STATO_PARTITA = ("programmata", "giocata")

class Squadra(Base):
    __tablename__ = "squadre"

    id_squadra: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    citta: Mapped[str] = mapped_column(String(120), nullable=False)
    anno_fondazione: Mapped[int] = mapped_column(Integer, nullable=False)

    giocatori = relationship("Giocatore", back_populates="squadra", cascade="all, delete-orphan")

    # Relazioni "logiche" verso Partite (due FK diverse)
    partite_casa = relationship(
        "Partita",
        back_populates="squadra_casa",
        foreign_keys="Partita.id_squadra_casa",
    )
    partite_ospite = relationship(
        "Partita",
        back_populates="squadra_ospite",
        foreign_keys="Partita.id_squadra_ospite",
    )


class Giocatore(Base):
    __tablename__ = "giocatori"

    id_giocatore: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    ruolo: Mapped[str] = mapped_column(String(50), nullable=False)
    numero_maglia: Mapped[int] = mapped_column(Integer, nullable=False)
    data_nascita: Mapped[Date] = mapped_column(Date, nullable=False)

    id_squadra: Mapped[int] = mapped_column(ForeignKey("squadre.id_squadra", ondelete="RESTRICT"), nullable=False)
    squadra = relationship("Squadra", back_populates="giocatori")

    presenze = relationship("Presenza", back_populates="giocatore", cascade="all, delete-orphan")

    __table_args__ = (
        # Numero maglia unico per squadra
        UniqueConstraint("id_squadra", "numero_maglia", name="uq_giocatori_squadra_maglia"),
    )


class Partita(Base):
    __tablename__ = "partite"

    id_partita: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    data_partita: Mapped[DateTime] = mapped_column(DateTime, nullable=False)

    id_squadra_casa: Mapped[int] = mapped_column(ForeignKey("squadre.id_squadra", ondelete="RESTRICT"), nullable=False)
    id_squadra_ospite: Mapped[int] = mapped_column(ForeignKey("squadre.id_squadra", ondelete="RESTRICT"), nullable=False)

    gol_casa: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gol_ospite: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    stato: Mapped[str] = mapped_column(Enum(*STATO_PARTITA), nullable=False, default="programmata")

    squadra_casa = relationship("Squadra", back_populates="partite_casa", foreign_keys=[id_squadra_casa])
    squadra_ospite = relationship("Squadra", back_populates="partite_ospite", foreign_keys=[id_squadra_ospite])

    presenze = relationship("Presenza", back_populates="partita", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("id_squadra_casa <> id_squadra_ospite", name="ck_partite_squadre_diverse"),
        CheckConstraint("gol_casa >= 0 AND gol_ospite >= 0", name="ck_partite_gol_non_negativi"),
    )


class Presenza(Base):
    __tablename__ = "presenze"

    id_presenza: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    id_partita: Mapped[int] = mapped_column(ForeignKey("partite.id_partita", ondelete="CASCADE"), nullable=False)
    id_giocatore: Mapped[int] = mapped_column(ForeignKey("giocatori.id_giocatore", ondelete="CASCADE"), nullable=False)

    minuti_giocati: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gol_segnati: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ammonizione: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    espulsione: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    partita = relationship("Partita", back_populates="presenze")
    giocatore = relationship("Giocatore", back_populates="presenze")

    __table_args__ = (
        CheckConstraint("minuti_giocati >= 0 AND minuti_giocati <= 120", name="ck_presenze_minuti"),
        CheckConstraint("gol_segnati >= 0", name="ck_presenze_gol_non_negativi"),
        # un giocatore al massimo una riga presenza per partita
        UniqueConstraint("id_partita", "id_giocatore", name="uq_presenze_partita_giocatore"),
    )

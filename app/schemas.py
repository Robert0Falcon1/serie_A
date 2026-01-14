from datetime import date, datetime
from pydantic import BaseModel, Field
from typing import Optional

class SquadraOut(BaseModel):
    id_squadra: int
    nome: str
    citta: str
    anno_fondazione: int

    class Config:
        from_attributes = True

class GiocatoreOut(BaseModel):
    id_giocatore: int
    nome: str
    ruolo: str
    numero_maglia: int
    data_nascita: date
    id_squadra: int

    class Config:
        from_attributes = True

class PartitaOut(BaseModel):
    id_partita: int
    data_partita: datetime
    id_squadra_casa: int
    id_squadra_ospite: int
    gol_casa: int
    gol_ospite: int
    stato: str

    class Config:
        from_attributes = True

class PresenzaOut(BaseModel):
    id_presenza: int
    id_partita: int
    id_giocatore: int
    minuti_giocati: int
    gol_segnati: int
    ammonizione: bool
    espulsione: bool

    class Config:
        from_attributes = True

class PartitaCreate(BaseModel):
    data_partita: datetime
    id_squadra_casa: int
    id_squadra_ospite: int

class PartitaSetRisultato(BaseModel):
    gol_casa: int = Field(ge=0)
    gol_ospite: int = Field(ge=0)

# Classifica
class ClassificaRiga(BaseModel):
    id_squadra: int
    nome: str
    PG: int
    V: int
    N: int
    P: int
    GF: int
    GS: int
    DR: int
    punti: int

import os
from fastapi import FastAPI, Depends, HTTPException, Header
from sqlalchemy.orm import Session
from sqlalchemy import text

from .db import Base, engine, get_db
from .models import Squadra, Giocatore, Partita, Presenza
from .schemas import (
    SquadraOut,
    GiocatoreOut,
    PartitaOut,
    PresenzaOut,
    PartitaCreate,
    PartitaSetRisultato,
    ClassificaRiga,
)
from .seed import run_seed
from .seed_real import seed_real

app = FastAPI(title="Lega Calcistica API")


@app.get("/")
def root():
    return {"service": "Lega Calcistica API", "docs": "/docs", "health": "/health"}

def on_startup():
    Base.metadata.create_all(bind=engine)

@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/squadre", response_model=list[SquadraOut])
def list_squadre(db: Session = Depends(get_db)):
    return db.query(Squadra).order_by(Squadra.nome.asc()).all()


@app.get("/giocatori", response_model=list[GiocatoreOut])
def list_giocatori(db: Session = Depends(get_db)):
    return (
        db.query(Giocatore)
        .order_by(Giocatore.id_squadra.asc(), Giocatore.numero_maglia.asc())
        .all()
    )


@app.get("/partite", response_model=list[PartitaOut])
def list_partite(db: Session = Depends(get_db)):
    return db.query(Partita).order_by(Partita.data_partita.asc()).all()


@app.post("/partite", response_model=PartitaOut)
def crea_partita(payload: PartitaCreate, db: Session = Depends(get_db)):
    if payload.id_squadra_casa == payload.id_squadra_ospite:
        raise HTTPException(status_code=400, detail="Casa e ospite devono essere squadre diverse.")

    casa = db.get(Squadra, payload.id_squadra_casa)
    ospite = db.get(Squadra, payload.id_squadra_ospite)
    if not casa or not ospite:
        raise HTTPException(status_code=404, detail="Squadra casa o ospite non trovata.")

    partita = Partita(
        data_partita=payload.data_partita,
        id_squadra_casa=payload.id_squadra_casa,
        id_squadra_ospite=payload.id_squadra_ospite,
        gol_casa=0,
        gol_ospite=0,
        stato="programmata",
    )
    db.add(partita)
    db.commit()
    db.refresh(partita)
    return partita


@app.patch("/partite/{id_partita}/risultato", response_model=PartitaOut)
def set_risultato(id_partita: int, payload: PartitaSetRisultato, db: Session = Depends(get_db)):
    partita = db.get(Partita, id_partita)
    if not partita:
        raise HTTPException(status_code=404, detail="Partita non trovata.")

    partita.gol_casa = payload.gol_casa
    partita.gol_ospite = payload.gol_ospite
    partita.stato = "giocata"
    db.commit()
    db.refresh(partita)
    return partita


@app.get("/presenze", response_model=list[PresenzaOut])
def list_presenze(db: Session = Depends(get_db)):
    return (
        db.query(Presenza)
        .order_by(Presenza.id_partita.asc(), Presenza.id_giocatore.asc())
        .all()
    )


@app.get("/classifica", response_model=list[ClassificaRiga])
def classifica(db: Session = Depends(get_db)):
    sql = text(
        """
        SELECT
          s.id_squadra AS id_squadra,
          s.nome AS nome,
          COUNT(p.id_partita) AS PG,
          SUM(
            CASE
              WHEN (s.id_squadra = p.id_squadra_casa AND p.gol_casa > p.gol_ospite)
                OR (s.id_squadra = p.id_squadra_ospite AND p.gol_ospite > p.gol_casa)
              THEN 1 ELSE 0
            END
          ) AS V,
          SUM(CASE WHEN p.gol_casa = p.gol_ospite THEN 1 ELSE 0 END) AS N,
          SUM(
            CASE
              WHEN (s.id_squadra = p.id_squadra_casa AND p.gol_casa < p.gol_ospite)
                OR (s.id_squadra = p.id_squadra_ospite AND p.gol_ospite < p.gol_casa)
              THEN 1 ELSE 0
            END
          ) AS P,
          SUM(
            CASE
              WHEN s.id_squadra = p.id_squadra_casa THEN p.gol_casa
              ELSE p.gol_ospite
            END
          ) AS GF,
          SUM(
            CASE
              WHEN s.id_squadra = p.id_squadra_casa THEN p.gol_ospite
              ELSE p.gol_casa
            END
          ) AS GS,
          (
            SUM(
              CASE
                WHEN s.id_squadra = p.id_squadra_casa THEN p.gol_casa
                ELSE p.gol_ospite
              END
            ) -
            SUM(
              CASE
                WHEN s.id_squadra = p.id_squadra_casa THEN p.gol_ospite
                ELSE p.gol_casa
              END
            )
          ) AS DR,
          SUM(
            CASE
              WHEN (s.id_squadra = p.id_squadra_casa AND p.gol_casa > p.gol_ospite)
                OR (s.id_squadra = p.id_squadra_ospite AND p.gol_ospite > p.gol_casa)
              THEN 3
              WHEN p.gol_casa = p.gol_ospite THEN 1
              ELSE 0
            END
          ) AS punti
        FROM squadre s
        JOIN partite p
          ON s.id_squadra IN (p.id_squadra_casa, p.id_squadra_ospite)
        WHERE p.stato = 'giocata'
        GROUP BY s.id_squadra, s.nome
        ORDER BY punti DESC, DR DESC, GF DESC, s.nome ASC;
        """
    )
    rows = db.execute(sql).mappings().all()
    return [dict(r) for r in rows]


# =========================
# ADMIN: reset + seed "reale"
# =========================

ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")

@app.post("/admin/reset-seed-real")
def admin_reset_seed_real(
    league: str = "Italian Serie A",
    team_limit: int = 20,
    players_per_team: int = 8,
    include_matches: bool = True,
    include_presenze: bool = True,   # <-- aggiungi
    season: str = "",
    rounds: int = 38,
    seed_players: bool = True,
    reset_db: bool = True,
    x_admin_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    if ADMIN_TOKEN and x_admin_token != ADMIN_TOKEN:
        raise HTTPException(status_code=401, detail="Token admin non valido")

    try:
        return seed_real(
            db,
            league_name=league,
            team_limit=team_limit,
            players_per_team=players_per_team,
            include_matches=include_matches,
            include_presenze=include_presenze,  # <-- passa
            season=season,
            rounds=rounds,
            seed_players=seed_players,
            reset_db_first=reset_db,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Seed real fallito: {type(e).__name__}: {e}")

from datetime import date, datetime, timedelta
from sqlalchemy.orm import Session
from .models import Squadra, Giocatore, Partita, Presenza

def run_seed(db: Session):
    # evita seed duplicato
    if db.query(Squadra).count() > 0:
        return

    juve = Squadra(nome="Juventus FC", citta="Torino", anno_fondazione=1897)
    toro = Squadra(nome="Torino FC", citta="Torino", anno_fondazione=1906)
    milan = Squadra(nome="AC Milan", citta="Milano", anno_fondazione=1899)

    db.add_all([juve, toro, milan])
    db.flush()  # per ottenere gli id

    giocatori = [
        Giocatore(nome="Mario Rossi", ruolo="Attaccante", numero_maglia=9, data_nascita=date(1998, 5, 12), id_squadra=juve.id_squadra),
        Giocatore(nome="Luca Bianchi", ruolo="Centrocampista", numero_maglia=8, data_nascita=date(1999, 2, 3), id_squadra=juve.id_squadra),
        Giocatore(nome="Paolo Verdi", ruolo="Difensore", numero_maglia=5, data_nascita=date(1997, 11, 22), id_squadra=toro.id_squadra),
        Giocatore(nome="Gianni Neri", ruolo="Portiere", numero_maglia=1, data_nascita=date(1996, 7, 9), id_squadra=toro.id_squadra),
        Giocatore(nome="Stefano Blu", ruolo="Attaccante", numero_maglia=10, data_nascita=date(2000, 1, 15), id_squadra=milan.id_squadra),
        Giocatore(nome="Carlo Gialli", ruolo="Difensore", numero_maglia=4, data_nascita=date(1995, 9, 30), id_squadra=milan.id_squadra),
    ]
    db.add_all(giocatori)
    db.flush()

    now = datetime.now()
    p1 = Partita(
        data_partita=now + timedelta(days=2),
        id_squadra_casa=juve.id_squadra,
        id_squadra_ospite=toro.id_squadra,
        gol_casa=0,
        gol_ospite=0,
        stato="programmata",
    )

    p2 = Partita(
        data_partita=now - timedelta(days=3),
        id_squadra_casa=milan.id_squadra,
        id_squadra_ospite=juve.id_squadra,
        gol_casa=2,
        gol_ospite=1,
        stato="giocata",
    )

    db.add_all([p1, p2])
    db.flush()

    # Presenze per la partita giocata (p2)
    # Juve: Rossi segna 1, Bianchi assist implicito non gestito (qui non c'è campo assist)
    presenze = [
        Presenza(id_partita=p2.id_partita, id_giocatore=giocatori[0].id_giocatore, minuti_giocati=90, gol_segnati=1, ammonizione=False, espulsione=False),
        Presenza(id_partita=p2.id_partita, id_giocatore=giocatori[1].id_giocatore, minuti_giocati=75, gol_segnati=0, ammonizione=True, espulsione=False),
        Presenza(id_partita=p2.id_partita, id_giocatore=giocatori[4].id_giocatore, minuti_giocati=90, gol_segnati=1, ammonizione=False, espulsione=False),
        Presenza(id_partita=p2.id_partita, id_giocatore=giocatori[5].id_giocatore, minuti_giocati=90, gol_segnati=1, ammonizione=False, espulsione=False),
    ]
    db.add_all(presenze)

    db.commit()

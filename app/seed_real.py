import os
import re
import json
import time as _time
import hashlib
import random
from datetime import datetime, time as dtime
from typing import Any, Dict, List, Optional, Tuple

import requests
from requests import Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from .models import Squadra, Giocatore, Partita, Presenza

TSDB_API_KEY = os.getenv("TSDB_API_KEY", "3")
TSDB_BASE = "https://www.thesportsdb.com/api/v1/json"

DEFAULT_LEAGUE = os.getenv("TSDB_LEAGUE", "Italian Serie A")
DEFAULT_SEASON = os.getenv("TSDB_SEASON", "")

# Cache settings
CACHE_DIR = os.getenv("TSDB_CACHE_DIR", os.path.join(os.path.dirname(__file__), "_cache", "tsdb"))
CACHE_TTL_SECONDS = int(os.getenv("TSDB_CACHE_TTL_SECONDS", str(7 * 24 * 3600)))  # 7 giorni
HTTP_THROTTLE_SECONDS = float(os.getenv("TSDB_THROTTLE_SECONDS", "0.25"))
HTTP_MAX_RETRIES = int(os.getenv("TSDB_MAX_RETRIES", "6"))


# ---------------------------
# Cache helpers
# ---------------------------

def _ensure_cache_dir():
    os.makedirs(CACHE_DIR, exist_ok=True)

def _cache_key(url: str, params: dict) -> str:
    items = "&".join([f"{k}={params[k]}" for k in sorted(params.keys())])
    raw = f"{url}?{items}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def _cache_path(key: str) -> str:
    return os.path.join(CACHE_DIR, f"{key}.json")

def _cache_read(key: str) -> Optional[dict]:
    path = _cache_path(key)
    if not os.path.exists(path):
        return None
    try:
        age = _time.time() - os.stat(path).st_mtime
        if age > CACHE_TTL_SECONDS:
            return None
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

def _cache_write(key: str, data: dict):
    _ensure_cache_dir()
    path = _cache_path(key)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


# ---------------------------
# HTTP + cache
# ---------------------------

def _sleep(seconds: float):
    if seconds and seconds > 0:
        _time.sleep(seconds)

def _get_json(
    url: str,
    params: dict,
    *,
    timeout: int = 30,
    throttle_seconds: float = HTTP_THROTTLE_SECONDS,
    max_retries: int = HTTP_MAX_RETRIES,
    cache: bool = True,
) -> dict:
    key = _cache_key(url, params)
    if cache:
        cached = _cache_read(key)
        if cached is not None:
            return cached

    backoff = 1.0
    last_exc: Optional[Exception] = None

    for _attempt in range(1, max_retries + 1):
        try:
            _sleep(throttle_seconds)
            r: Response = requests.get(url, params=params, timeout=timeout)

            if r.status_code == 429:
                retry_after = r.headers.get("Retry-After")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else backoff
                _sleep(wait)
                backoff = min(backoff * 2, 30.0)
                last_exc = requests.HTTPError(f"429 Too Many Requests for url: {r.url}")
                continue

            if 500 <= r.status_code < 600:
                _sleep(backoff)
                backoff = min(backoff * 2, 30.0)
                last_exc = requests.HTTPError(f"{r.status_code} Server Error for url: {r.url}")
                continue

            r.raise_for_status()
            data = r.json()
            if cache:
                _cache_write(key, data)
            return data

        except Exception as e:
            last_exc = e
            _sleep(backoff)
            backoff = min(backoff * 2, 30.0)

    if last_exc:
        raise last_exc
    raise RuntimeError("HTTP error without exception")


# ---------------------------
# parse helpers
# ---------------------------

def _parse_int(value: Any, default: int = 0) -> int:
    try:
        if value is None:
            return default
        s = str(value).strip()
        if s == "" or s.lower() == "null":
            return default
        return int(float(s))
    except Exception:
        return default

def _parse_date(value: Optional[str]):
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except Exception:
            pass
    return None

def _parse_time(value: Optional[str]) -> Optional[dtime]:
    if not value:
        return None
    v = value.strip()
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(v, fmt).time()
        except Exception:
            pass
    return None

def _parse_datetime(date_str: Optional[str], time_str: Optional[str], timestamp_str: Optional[str]) -> Optional[datetime]:
    if timestamp_str:
        ts = timestamp_str.strip()
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(ts, fmt)
            except Exception:
                pass

    d = _parse_date(date_str)
    if not d:
        return None
    t = _parse_time(time_str) or dtime(15, 0, 0)
    return datetime.combine(d, t)


# ---------------------------
# DB reset
# ---------------------------

def reset_db(db: Session):
    db.execute(text("SET FOREIGN_KEY_CHECKS=0;"))
    db.execute(text("TRUNCATE TABLE presenze;"))
    db.execute(text("TRUNCATE TABLE partite;"))
    db.execute(text("TRUNCATE TABLE giocatori;"))
    db.execute(text("TRUNCATE TABLE squadre;"))
    db.execute(text("SET FOREIGN_KEY_CHECKS=1;"))
    db.commit()


# ---------------------------
# TSDB fetch
# ---------------------------

def fetch_all_leagues() -> List[Dict[str, Any]]:
    url = f"{TSDB_BASE}/{TSDB_API_KEY}/all_leagues.php"
    data = _get_json(url, {}, cache=True)
    return data.get("leagues") or []

def resolve_league_id(league_name: str) -> Optional[str]:
    leagues = fetch_all_leagues()
    target = league_name.strip().lower()
    for l in leagues:
        if (l.get("strLeague") or "").strip().lower() == target:
            return l.get("idLeague")
    return None

def fetch_all_seasons(league_id: str) -> List[str]:
    url = f"{TSDB_BASE}/{TSDB_API_KEY}/search_all_seasons.php"
    data = _get_json(url, {"id": league_id}, cache=True)
    seasons = data.get("seasons") or []
    return [s.get("strSeason") for s in seasons if s.get("strSeason")]

def pick_latest_season(seasons: List[str]) -> Optional[str]:
    if not seasons:
        return None

    def key(season: str) -> Tuple[int, int, str]:
        m = re.match(r"^\s*(\d{4})(?:\s*-\s*(\d{4}))?\s*$", season)
        if m:
            a = int(m.group(1))
            b = int(m.group(2)) if m.group(2) else a
            return (a, b, season)
        return (0, 0, season)

    return sorted(seasons, key=key, reverse=True)[0]

def fetch_teams_by_league_name(league_name: str) -> List[Dict[str, Any]]:
    url = f"{TSDB_BASE}/{TSDB_API_KEY}/search_all_teams.php"
    data = _get_json(url, {"l": league_name}, cache=True)
    return data.get("teams") or []

def fetch_players(team_id: str) -> List[Dict[str, Any]]:
    url = f"{TSDB_BASE}/{TSDB_API_KEY}/lookup_all_players.php"
    data = _get_json(url, {"id": team_id}, cache=True)
    return data.get("player") or []

def fetch_events_round(league_id: str, season: str, round_no: int) -> List[Dict[str, Any]]:
    url = f"{TSDB_BASE}/{TSDB_API_KEY}/eventsround.php"
    data = _get_json(url, {"id": league_id, "r": round_no, "s": season}, cache=True)
    return data.get("events") or []


# ---------------------------
# Team mapping
# ---------------------------

def _norm_team_name(name: str) -> str:
    s = (name or "").lower().strip()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\b(fc|calcio|football|club|ssd|asd|ac|ss|us|uc)\b", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def build_team_map(db: Session) -> Dict[str, int]:
    m: Dict[str, int] = {}
    for s in db.query(Squadra).all():
        m[_norm_team_name(s.nome)] = s.id_squadra
    return m


# ---------------------------
# Presenze + gol per giocatore (coerente col risultato)
# ---------------------------

def _role_weight(ruolo: str) -> float:
    r = (ruolo or "").lower()
    if any(k in r for k in ("striker", "forward", "wing", "attacc")):
        return 3.0
    if any(k in r for k in ("mid", "centroc")):
        return 2.0
    if any(k in r for k in ("def", "back", "difens")):
        return 1.2
    if any(k in r for k in ("goal", "keeper", "port")):
        return 0.3
    return 1.0

def _pick_goal_scorers(rng: random.Random, players: List[Giocatore], goals: int) -> Dict[int, int]:
    if goals <= 0 or not players:
        return {}
    weights = [max(_role_weight(p.ruolo), 0.1) for p in players]
    out: Dict[int, int] = {}
    for _ in range(goals):
        chosen = rng.choices(players, weights=weights, k=1)[0]
        out[chosen.id_giocatore] = out.get(chosen.id_giocatore, 0) + 1
    return out

def _generate_minutes(rng: random.Random, n: int) -> List[int]:
    # minuti plausibili entro il vincolo ck_presenze_minuti (<=120)
    minutes: List[int] = []
    for i in range(n):
        if i < min(6, n):
            minutes.append(rng.randint(70, 100))
        else:
            minutes.append(rng.randint(5, 90))
    rng.shuffle(minutes)
    return minutes

def seed_presenze_for_match(
    db: Session,
    partita: Partita,
    *,
    rng: random.Random,
    per_team_limit: Optional[int] = None,
) -> int:
    # presenze solo per partite giocate
    if partita.stato != "giocata":
        return 0

    # evita duplicati: se esistono presenze per quella partita, non rigenerare
    if db.query(Presenza.id_presenza).filter(Presenza.id_partita == partita.id_partita).first():
        return 0

    home_players = (
        db.query(Giocatore)
        .filter(Giocatore.id_squadra == partita.id_squadra_casa)
        .order_by(Giocatore.numero_maglia.asc())
        .all()
    )
    away_players = (
        db.query(Giocatore)
        .filter(Giocatore.id_squadra == partita.id_squadra_ospite)
        .order_by(Giocatore.numero_maglia.asc())
        .all()
    )

    if per_team_limit and per_team_limit > 0:
        home_players = home_players[:per_team_limit]
        away_players = away_players[:per_team_limit]

    # se non hai giocatori (es. seed_players=false), non puoi creare presenze
    if not home_players or not away_players:
        return 0

    home_minutes = _generate_minutes(rng, len(home_players))
    away_minutes = _generate_minutes(rng, len(away_players))

    home_scorers = _pick_goal_scorers(rng, home_players, int(partita.gol_casa or 0))
    away_scorers = _pick_goal_scorers(rng, away_players, int(partita.gol_ospite or 0))

    def card_flags() -> Tuple[bool, bool]:
        amm = rng.random() < 0.18
        esp = rng.random() < 0.03
        # se espulso, quasi sempre ha ammonizione prima (semplice)
        if esp:
            amm = True
        return amm, esp

    created = 0

    for p, mins in zip(home_players, home_minutes):
        amm, esp = card_flags()
        db.add(Presenza(
            id_partita=partita.id_partita,
            id_giocatore=p.id_giocatore,
            minuti_giocati=min(max(mins, 0), 120),
            gol_segnati=home_scorers.get(p.id_giocatore, 0),
            ammonizione=amm,
            espulsione=esp,
        ))
        created += 1

    for p, mins in zip(away_players, away_minutes):
        amm, esp = card_flags()
        db.add(Presenza(
            id_partita=partita.id_partita,
            id_giocatore=p.id_giocatore,
            minuti_giocati=min(max(mins, 0), 120),
            gol_segnati=away_scorers.get(p.id_giocatore, 0),
            ammonizione=amm,
            espulsione=esp,
        ))
        created += 1

    db.commit()
    return created


# ---------------------------
# Seed core
# ---------------------------

def seed_real(
    db: Session,
    league_name: str = DEFAULT_LEAGUE,
    team_limit: int = 20,
    players_per_team: int = 8,
    include_matches: bool = True,
    include_presenze: bool = True,
    season: str = "",
    rounds: int = 38,
    max_rounds: int = 38,
    seed_players: bool = True,
    reset_db_first: bool = True,
) -> Dict[str, Any]:
    if reset_db_first:
        reset_db(db)

    created_teams = 0
    created_players = 0
    created_matches = 0
    created_results = 0
    created_presenze = 0

    rng_master = random.Random(f"{league_name}|{season}|{rounds}")

    # 1) Squadre
    teams = fetch_teams_by_league_name(league_name)
    if team_limit and team_limit > 0:
        teams = teams[:team_limit]

    existing_team_names = set()
    if not reset_db_first:
        existing_team_names = set(n for (n,) in db.query(Squadra.nome).all())

    tsdb_team_ids: List[str] = []
    inserted_team_ids: List[int] = []

    for t in teams:
        name = (t.get("strTeam") or "").strip()
        if not name:
            continue

        if (not reset_db_first) and (name in existing_team_names):
            srow = db.query(Squadra).filter(Squadra.nome == name).first()
            if srow and t.get("idTeam"):
                tsdb_team_ids.append(str(t["idTeam"]))
                inserted_team_ids.append(srow.id_squadra)
            continue

        squadra = Squadra(
            nome=name,
            citta=((t.get("strStadiumLocation") or t.get("strLocation") or "")[:255] or "N/D"),
            anno_fondazione=_parse_int(t.get("intFormedYear"), 0) or 1900,
        )
        db.add(squadra)
        db.flush()
        created_teams += 1
        inserted_team_ids.append(squadra.id_squadra)

        if t.get("idTeam"):
            tsdb_team_ids.append(str(t["idTeam"]))

    db.commit()

    # 2) Giocatori
    if seed_players:
        if inserted_team_ids:
            target_team_ids = inserted_team_ids
        else:
            target_team_ids = [s.id_squadra for s in db.query(Squadra).order_by(Squadra.id_squadra.asc()).all()]

        for idx, team_id in enumerate(tsdb_team_ids):
            if idx >= len(target_team_ids):
                break

            squadra_id = target_team_ids[idx]

            used_numbers: set[int] = set(
                n for (n,) in db.query(Giocatore.numero_maglia)
                .filter(Giocatore.id_squadra == squadra_id)
                .all()
            )

            players = fetch_players(team_id)

            filtered: List[Dict[str, Any]] = []
            for p in players:
                pname = (p.get("strPlayer") or "").strip()
                if not pname:
                    continue
                pos = (p.get("strPosition") or "").strip().lower()
                if pos in ("manager", "coach", "head coach"):
                    continue
                filtered.append(p)

            filtered = filtered[: max(players_per_team, 0)]

            for p in filtered:
                full = (p.get("strPlayer") or "").strip()
                parts = full.split()
                nome = (parts[0] if parts else full)[:120]  # colonna String(120)

                ruolo = ((p.get("strPosition") or "N/D")[:50])

                maglia = _parse_int(p.get("strNumber"), 0)
                if maglia <= 0 or maglia in used_numbers:
                    for cand in range(1, 100):
                        if cand not in used_numbers:
                            maglia = cand
                            break

                if maglia in used_numbers:
                    continue
                used_numbers.add(maglia)

                dob = _parse_date(p.get("dateBorn")) or _parse_date(p.get("dateBornLocal"))
                if not dob:
                    dob = datetime(1995, 1, 1).date()  # NOT NULL

                db.add(Giocatore(
                    nome=nome,
                    ruolo=ruolo,
                    numero_maglia=maglia,
                    data_nascita=dob,
                    id_squadra=squadra_id,
                ))
                created_players += 1

            db.commit()

    # 3) Partite + risultati
    used_league_id = None
    used_season = season.strip()

    if include_matches:
        used_league_id = resolve_league_id(league_name) or (
            "4332" if league_name.strip().lower() == "italian serie a" else None
        )
        if not used_league_id:
            return {
                "ok": False,
                "error": f"Impossibile risolvere idLeague per '{league_name}'.",
                "seeded": {"teams": created_teams, "players": created_players, "matches": 0, "results": 0, "presenze": 0},
            }

        if not used_season:
            if DEFAULT_SEASON:
                used_season = DEFAULT_SEASON
            else:
                used_season = pick_latest_season(fetch_all_seasons(used_league_id)) or ""

        if not used_season:
            return {
                "ok": False,
                "error": "Impossibile determinare la season (passa ?season=2025-2026 oppure imposta TSDB_SEASON).",
                "seeded": {"teams": created_teams, "players": created_players, "matches": 0, "results": 0, "presenze": 0},
            }

        team_map = build_team_map(db)

        existing_keys = set()
        if not reset_db_first:
            for p in db.query(Partita.data_partita, Partita.id_squadra_casa, Partita.id_squadra_ospite).all():
                existing_keys.add((p[0], p[1], p[2]))

        rounds_to_fetch = min(max(rounds, 0), max_rounds)
        for r in range(1, rounds_to_fetch + 1):
            events = fetch_events_round(used_league_id, used_season, r)

            for e in events:
                home = e.get("strHomeTeam")
                away = e.get("strAwayTeam")
                if not home or not away:
                    continue

                home_id = team_map.get(_norm_team_name(home))
                away_id = team_map.get(_norm_team_name(away))
                if not home_id or not away_id:
                    continue

                dt = _parse_datetime(e.get("dateEvent"), e.get("strTime"), e.get("strTimestamp"))
                if not dt:
                    continue

                if not reset_db_first and (dt, home_id, away_id) in existing_keys:
                    continue

                hs = e.get("intHomeScore")
                as_ = e.get("intAwayScore")
                has_score = (
                    hs is not None and str(hs).strip() != "" and
                    as_ is not None and str(as_).strip() != ""
                )

                gol_casa = _parse_int(hs, 0) if has_score else 0
                gol_ospite = _parse_int(as_, 0) if has_score else 0

                partita = Partita(
                    data_partita=dt,
                    id_squadra_casa=home_id,
                    id_squadra_ospite=away_id,
                    gol_casa=gol_casa,
                    gol_ospite=gol_ospite,
                    stato="giocata" if has_score else "programmata",
                )
                db.add(partita)
                db.commit()
                db.refresh(partita)

                created_matches += 1
                if has_score:
                    created_results += 1

                # 4) Presenze + gol per giocatore
                if include_presenze and has_score:
                    rng_match = random.Random(f"{partita.id_partita}|{home_id}|{away_id}|{rng_master.random()}")
                    created_presenze += seed_presenze_for_match(db, partita, rng=rng_match)

    return {
        "ok": True,
        "league": league_name,
        "league_id": used_league_id,
        "season": used_season if include_matches else None,
        "seeded": {
            "teams": created_teams,
            "players": created_players,
            "matches": created_matches,
            "results": created_results,
            "presenze": created_presenze,
        },
        "cache": {"dir": CACHE_DIR, "ttl_seconds": CACHE_TTL_SECONDS},
    }

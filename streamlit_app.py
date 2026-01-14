import os
from datetime import datetime
import requests
import streamlit as st

# =========================
# Config
# =========================
API_BASE = os.getenv("API_BASE", "http://127.0.0.1:8000")
TIMEOUT = 20

st.set_page_config(page_title="Lega Calcistica", layout="wide")

def api_get(path: str):
    r = requests.get(f"{API_BASE}{path}", timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()

def api_post(path: str, payload: dict):
    r = requests.post(f"{API_BASE}{path}", json=payload, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()

def api_patch(path: str, payload: dict):
    r = requests.patch(f"{API_BASE}{path}", json=payload, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()

def badge_stato_inline(stato: str) -> str:
    return "🟢 giocata" if stato == "giocata" else "🔵 programmata"

def fmt_team(squadre_by_id: dict, sid: int) -> str:
    return squadre_by_id.get(sid, f"#{sid}")

def fmt_match_label(p: dict, squadre_by_id: dict) -> str:
    casa = fmt_team(squadre_by_id, p["id_squadra_casa"])
    osp = fmt_team(squadre_by_id, p["id_squadra_ospite"])
    dt = p["data_partita"]
    res = f"{p['gol_casa']}-{p['gol_ospite']}"
    return f"#{p['id_partita']} — {casa} vs {osp} — {dt} — {res} ({p['stato']})"

def safe_int(x, default=0):
    try:
        return int(x)
    except Exception:
        return default

st.title("Lega Calcistica")

# =========================
# Sidebar
# =========================
with st.sidebar:
    st.subheader("Connessione")
    api_override = st.text_input("API_BASE", value=API_BASE)
    API_BASE = api_override.strip() if api_override.strip() else API_BASE

    page = st.radio(
        "Sezione",
        ["Dashboard", "Classifica", "Squadre", "Partite", "Giocatori & Presenze"],
        index=0,
    )

    st.divider()
    if st.button("Test /health"):
        try:
            data = api_get("/health")
            st.success(f"OK: {data}")
        except Exception as e:
            st.error(f"Errore: {e}")

# =========================
# Preload (per tutte le pagine, con cache Streamlit)
# =========================
@st.cache_data(ttl=30)
def load_base():
    squadre = api_get("/squadre")
    giocatori = api_get("/giocatori")
    partite = api_get("/partite")
    presenze = api_get("/presenze")
    return squadre, giocatori, partite, presenze

def build_indexes(squadre, giocatori, partite, presenze):
    squadre_by_id = {s["id_squadra"]: s["nome"] for s in squadre}

    gioc_by_id = {g["id_giocatore"]: g for g in giocatori}

    part_by_id = {p["id_partita"]: p for p in partite}

    # join presenze -> arricchita con match + squadra + risultato
    presenze_joined = []
    for pr in presenze:
        gid = pr["id_giocatore"]
        mid = pr["id_partita"]
        g = gioc_by_id.get(gid)
        m = part_by_id.get(mid)

        row = dict(pr)
        if g:
            row["giocatore_nome"] = g.get("nome")
            row["ruolo"] = g.get("ruolo")
            row["numero_maglia"] = g.get("numero_maglia")
            row["id_squadra"] = g.get("id_squadra")
            row["squadra"] = squadre_by_id.get(g.get("id_squadra"), f"#{g.get('id_squadra')}")
        if m:
            row["data_partita"] = m.get("data_partita")
            row["stato_partita"] = m.get("stato")
            row["squadra_casa"] = squadre_by_id.get(m.get("id_squadra_casa"), f"#{m.get('id_squadra_casa')}")
            row["squadra_ospite"] = squadre_by_id.get(m.get("id_squadra_ospite"), f"#{m.get('id_squadra_ospite')}")
            row["risultato"] = f"{m.get('gol_casa', 0)}-{m.get('gol_ospite', 0)}"
        presenze_joined.append(row)

    return squadre_by_id, gioc_by_id, part_by_id, presenze_joined

# =========================
# DASHBOARD
# =========================
if page == "Dashboard":
    st.header("Dashboard")

    try:
        squadre, giocatori, partite, presenze = load_base()
        squadre_by_id = {s["id_squadra"]: s["nome"] for s in squadre}
        played = [p for p in partite if p.get("stato") == "giocata"]
        upcoming = [p for p in partite if p.get("stato") != "giocata"]

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Squadre", len(squadre))
        c2.metric("Giocatori", len(giocatori))
        c3.metric("Partite", len(partite))
        c4.metric("Presenze", len(presenze))

        st.divider()

        colA, colB = st.columns([1, 1])
        with colA:
            st.subheader("Ultime partite giocate")
            if played:
                played_sorted = sorted(played, key=lambda x: x["data_partita"], reverse=True)[:10]

                table = []
                for p in played_sorted:
                    casa = squadre_by_id.get(p["id_squadra_casa"], f"#{p['id_squadra_casa']}")
                    osp = squadre_by_id.get(p["id_squadra_ospite"], f"#{p['id_squadra_ospite']}")
                    table.append({
                        "Partita": f"{casa} - {osp}",
                        "Data": p["data_partita"],
                        "Risultato": f"{p['gol_casa']}-{p['gol_ospite']}",
                        "Stato": p["stato"],
                    })

                st.dataframe(table, use_container_width=True, hide_index=True)
            else:
                st.info("Nessuna partita giocata.")


                

        with colB:
            st.subheader("Prossime partite")
            if upcoming:
                upcoming_sorted = sorted(upcoming, key=lambda x: x["data_partita"])[:10]

                table = []
                for p in upcoming_sorted:
                    casa = squadre_by_id.get(p["id_squadra_casa"], f"#{p['id_squadra_casa']}")
                    osp = squadre_by_id.get(p["id_squadra_ospite"], f"#{p['id_squadra_ospite']}")
                    table.append({
                        "Partita": f"{casa} - {osp}",
                        "Data": p["data_partita"],
                        "Risultato": f"{p['gol_casa']}-{p['gol_ospite']}",
                        "Stato": p["stato"],
                    })

                st.dataframe(table, use_container_width=True, hide_index=True)
            else:
                st.info("Nessuna partita programmata.")




    except Exception as e:
        st.error(f"Errore: {e}")

# =========================
# CLASSIFICA
# =========================
elif page == "Classifica":
    st.header("Classifica")

    col1, col2 = st.columns([1, 2], vertical_alignment="bottom")
    with col1:
        if st.button("Aggiorna"):
            load_base.clear()  # svuota cache
            st.rerun()
    with col2:
        st.caption("Ordinamento: punti, DR, GF, nome (come endpoint).")

    try:
        data = api_get("/classifica")
        if not data:
            st.warning("Nessun dato: servono partite con stato='giocata'.")
        else:
            st.dataframe(data, use_container_width=True, hide_index=True)
    except requests.HTTPError as e:
        st.error("Endpoint /classifica non disponibile oppure errore lato API.")
        st.code(str(e))

# =========================
# SQUADRE
# =========================
elif page == "Squadre":
    st.header("Squadre")
    try:
        squadre = api_get("/squadre")
        st.dataframe(squadre, use_container_width=True, hide_index=True)
    except Exception as e:
        st.error(f"Errore: {e}")

# =========================
# PARTITE
# =========================
elif page == "Partite":
    st.header("Partite")

    try:
        partite = api_get("/partite")
        squadre = api_get("/squadre")
        squadre_by_id = {s["id_squadra"]: s["nome"] for s in squadre}

        st.subheader("Elenco")
        # filtro partite
        colF1, colF2, colF3 = st.columns([1, 1, 1])
        with colF1:
            filtro_stato = st.selectbox("Stato", ["tutte", "giocata", "programmata"], index=0)
        with colF2:
            filtro_squadra = st.selectbox(
                "Squadra",
                options=["tutte"] + [s["id_squadra"] for s in squadre],
                format_func=lambda v: "tutte" if v == "tutte" else squadre_by_id.get(v, str(v)),
            )
        with colF3:
            max_rows = st.number_input("Max righe", min_value=10, max_value=2000, value=50, step=10)

        filtered = partite
        if filtro_stato != "tutte":
            filtered = [p for p in filtered if p.get("stato") == filtro_stato]
        if filtro_squadra != "tutte":
            filtered = [p for p in filtered if p.get("id_squadra_casa") == filtro_squadra or p.get("id_squadra_ospite") == filtro_squadra]

        filtered = sorted(filtered, key=lambda x: x["data_partita"], reverse=True)[: int(max_rows)]

        # tabella più leggibile
        table = []
        for p in filtered:
            table.append({
                "id_partita": p["id_partita"],
                "data_partita": p["data_partita"],
                "casa": fmt_team(squadre_by_id, p["id_squadra_casa"]),
                "ospite": fmt_team(squadre_by_id, p["id_squadra_ospite"]),
                "risultato": f"{p['gol_casa']}-{p['gol_ospite']}",
                "stato": p["stato"],
            })
        st.dataframe(table, use_container_width=True, hide_index=True)

        st.divider()

        st.subheader("Crea partita")
        with st.form("create_match", clear_on_submit=False):
            colA, colB, colC = st.columns(3)
            with colA:
                casa_id = st.selectbox(
                    "Squadra casa",
                    options=[s["id_squadra"] for s in squadre],
                    format_func=lambda sid: squadre_by_id.get(sid, str(sid)),
                )
            with colB:
                osp_id = st.selectbox(
                    "Squadra ospite",
                    options=[s["id_squadra"] for s in squadre],
                    format_func=lambda sid: squadre_by_id.get(sid, str(sid)),
                )
            with colC:
                data_partita = st.text_input(
                    "Data partita (ISO)",
                    value=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
                    help="Esempio: 2026-01-13T20:45:00",
                )

            submitted = st.form_submit_button("Crea")
            if submitted:
                if casa_id == osp_id:
                    st.error("Casa e ospite devono essere diverse.")
                else:
                    try:
                        payload = {
                            "data_partita": data_partita,
                            "id_squadra_casa": int(casa_id),
                            "id_squadra_ospite": int(osp_id),
                        }
                        created = api_post("/partite", payload)
                        st.success(f"Creata partita #{created['id_partita']}")
                        load_base.clear()
                        st.rerun()
                    except Exception as e:
                        st.error(f"Errore: {e}")

        st.subheader("Imposta risultato (chiude partita)")
        with st.form("set_result", clear_on_submit=False):
            col1, col2, col3 = st.columns(3)
            with col1:
                partita_id = st.number_input("id_partita", min_value=1, step=1)
            with col2:
                gol_casa = st.number_input("gol_casa", min_value=0, step=1)
            with col3:
                gol_osp = st.number_input("gol_ospite", min_value=0, step=1)

            submitted2 = st.form_submit_button("Salva risultato")
            if submitted2:
                try:
                    updated = api_patch(
                        f"/partite/{int(partita_id)}/risultato",
                        {"gol_casa": int(gol_casa), "gol_ospite": int(gol_osp)},
                    )
                    st.success(f"Partita #{updated['id_partita']} aggiornata: {updated['gol_casa']}-{updated['gol_ospite']} ({updated['stato']})")
                    load_base.clear()
                    st.rerun()
                except Exception as e:
                    st.error(f"Errore: {e}")

    except Exception as e:
        st.error(f"Errore: {e}")

# =========================
# GIOCATORI & PRESENZE (UNICA SEZIONE)
# =========================
elif page == "Giocatori & Presenze":
    st.header("Giocatori & Presenze")

    try:
        squadre, giocatori, partite, presenze = load_base()
        squadre_by_id, gioc_by_id, part_by_id, presenze_joined = build_indexes(
            squadre, giocatori, partite, presenze
        )

        mode = st.segmented_control(
            "Vista",
            options=["Per Giocatore", "Per Partita", "Top Marcatori"],
            default="Per Giocatore",
        )

        st.divider()

        # -------------------------
        # PER GIOCATORE
        # -------------------------
        if mode == "Per Giocatore":
            # dropdown giocatore
            options = sorted(giocatori, key=lambda g: (g["id_squadra"], g["numero_maglia"], g["nome"]))
            giocatore_id = st.selectbox(
                "Seleziona giocatore",
                options=[g["id_giocatore"] for g in options],
                format_func=lambda gid: (
                    f"{gioc_by_id[gid]['nome']} "
                    f"(#{gioc_by_id[gid]['numero_maglia']} — {gioc_by_id[gid]['ruolo']} — {squadre_by_id.get(gioc_by_id[gid]['id_squadra'])})"
                ),
            )

            g = gioc_by_id.get(giocatore_id)
            if not g:
                st.warning("Giocatore non trovato.")
            else:
                # presenze del giocatore
                rows = [r for r in presenze_joined if r.get("id_giocatore") == giocatore_id]

                # KPI
                tot_pres = len(rows)
                tot_min = sum(safe_int(r.get("minuti_giocati"), 0) for r in rows)
                tot_gol = sum(safe_int(r.get("gol_segnati"), 0) for r in rows)
                amm = sum(1 for r in rows if r.get("ammonizione"))
                esp = sum(1 for r in rows if r.get("espulsione"))

                c1, c2, c3, c4, c5 = st.columns(5)
                c1.metric("Presenze", tot_pres)
                c2.metric("Minuti", tot_min)
                c3.metric("Gol", tot_gol)
                c4.metric("Ammonizioni", amm)
                c5.metric("Espulsioni", esp)

                st.caption(
                    f"Giocatore: {g['nome']} — Squadra: {squadre_by_id.get(g['id_squadra'])} — "
                    f"Maglia: {g['numero_maglia']} — Ruolo: {g['ruolo']}"
                )

                # tabella dettagli
                details = []
                for r in sorted(rows, key=lambda x: x.get("data_partita") or "", reverse=True):
                    details.append({
                        "id_partita": r.get("id_partita"),
                        "data_partita": r.get("data_partita"),
                        "match": f"{r.get('squadra_casa')} vs {r.get('squadra_ospite')}",
                        "risultato": r.get("risultato"),
                        "stato": r.get("stato_partita"),
                        "minuti": r.get("minuti_giocati"),
                        "gol": r.get("gol_segnati"),
                        "amm": r.get("ammonizione"),
                        "esp": r.get("espulsione"),
                    })

                st.subheader("Dettaglio presenze")
                if details:
                    st.dataframe(details, use_container_width=True, hide_index=True)
                else:
                    st.info("Nessuna presenza disponibile per questo giocatore (serve seed presenze).")

        # -------------------------
        # PER PARTITA
        # -------------------------
        elif mode == "Per Partita":
            # dropdown partita
            partite_sorted = sorted(partite, key=lambda p: p["data_partita"], reverse=True)
            partita_id = st.selectbox(
                "Seleziona partita",
                options=[p["id_partita"] for p in partite_sorted],
                format_func=lambda pid: fmt_match_label(part_by_id[pid], squadre_by_id),
            )

            p = part_by_id.get(partita_id)
            if not p:
                st.warning("Partita non trovata.")
            else:
                st.subheader("Riepilogo partita")
                casa = fmt_team(squadre_by_id, p["id_squadra_casa"])
                osp = fmt_team(squadre_by_id, p["id_squadra_ospite"])
                st.write(f"**{casa} vs {osp}** — {p['data_partita']} — Risultato **{p['gol_casa']}-{p['gol_ospite']}** — {badge_stato_inline(p['stato'])}")

                rows = [r for r in presenze_joined if r.get("id_partita") == partita_id]
                if not rows:
                    st.info("Nessuna presenza per questa partita (o partita non giocata).")
                else:
                    # separa casa/ospite
                    casa_rows = [r for r in rows if r.get("id_squadra") == p["id_squadra_casa"]]
                    osp_rows = [r for r in rows if r.get("id_squadra") == p["id_squadra_ospite"]]

                    colA, colB = st.columns(2)
                    with colA:
                        st.subheader(f"Presenze — {casa}")
                        table_c = []
                        for r in sorted(casa_rows, key=lambda x: x.get("gol_segnati", 0), reverse=True):
                            table_c.append({
                                "giocatore": f"{r.get('giocatore_nome')} (#{r.get('numero_maglia')})",
                                "ruolo": r.get("ruolo"),
                                "minuti": r.get("minuti_giocati"),
                                "gol": r.get("gol_segnati"),
                                "amm": r.get("ammonizione"),
                                "esp": r.get("espulsione"),
                            })
                        st.dataframe(table_c, use_container_width=True, hide_index=True)

                    with colB:
                        st.subheader(f"Presenze — {osp}")
                        table_o = []
                        for r in sorted(osp_rows, key=lambda x: x.get("gol_segnati", 0), reverse=True):
                            table_o.append({
                                "giocatore": f"{r.get('giocatore_nome')} (#{r.get('numero_maglia')})",
                                "ruolo": r.get("ruolo"),
                                "minuti": r.get("minuti_giocati"),
                                "gol": r.get("gol_segnati"),
                                "amm": r.get("ammonizione"),
                                "esp": r.get("espulsione"),
                            })
                        st.dataframe(table_o, use_container_width=True, hide_index=True)

        # -------------------------
        # TOP MARCATORI
        # -------------------------
        else:
            st.subheader("Top marcatori")
            # aggrega gol per giocatore
            goals_by_player: Dict[int, int] = {}
            minutes_by_player: Dict[int, int] = {}
            pres_by_player: Dict[int, int] = {}

            for r in presenze_joined:
                gid = r.get("id_giocatore")
                if gid is None:
                    continue
                goals_by_player[gid] = goals_by_player.get(gid, 0) + safe_int(r.get("gol_segnati"), 0)
                minutes_by_player[gid] = minutes_by_player.get(gid, 0) + safe_int(r.get("minuti_giocati"), 0)
                pres_by_player[gid] = pres_by_player.get(gid, 0) + 1

            rows = []
            for gid, gol in goals_by_player.items():
                g = gioc_by_id.get(gid)
                if not g:
                    continue
                rows.append({
                    "giocatore": g["nome"],
                    "squadra": squadre_by_id.get(g["id_squadra"]),
                    "ruolo": g["ruolo"],
                    "gol": gol,
                    "presenze": pres_by_player.get(gid, 0),
                    "minuti": minutes_by_player.get(gid, 0),
                })

            rows = sorted(rows, key=lambda x: (x["gol"], x["minuti"]), reverse=True)
            topn = st.slider("Mostra top N", min_value=10, max_value=100, value=20, step=10)
            st.dataframe(rows[:topn], use_container_width=True, hide_index=True)

    except Exception as e:
        st.error(f"Errore: {e}")

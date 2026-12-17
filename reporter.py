"""Compte rendu JSON structuré — README cc3, partie 2.5.

Émis seulement sur alerte (la politique décide, cf. policy.py). C'est
l'interface entre la couche perception et la couche action : un état,
pas de la prose. `recent_context` = les 10-15 derniers tours, pour
ancrer l'intervention du LLM dans la scène.
"""

from __future__ import annotations

import json

import pandas as pd

N_CONTEXT_TURNS = 12 

PLAYER_FIELDS = ["talk_share", "silence", "last_solicited_by_gm", "pp_interaction",
                 "emotion_trend", "disengagement", "domination", "relance"]


def build_report(tick: int, table: dict, players: list[dict], alerts: list[dict],
                 recent_context: list[dict], window: int) -> dict:
    """Compose le compte rendu JSON (schéma de la partie 2.5)."""
    return {
        "tick": int(tick),
        "window": int(window),
        "table": table,
        "players": players,
        "alerts": alerts,
        "recent_context": recent_context[-N_CONTEXT_TURNS:],
    }


def report_for_tick(sig_df: pd.DataFrame, tick: int, alerts: list[dict],
                    context_events: list[dict]) -> dict:
    """Compte rendu pour un tick, à partir du DataFrame signaux+scorés
    (sortie de diagnostic.diagnose sur signals.run_episode)."""
    rows = sig_df[sig_df["turn_index"] == tick]
    if rows.empty:
        raise ValueError(f"pas de signaux au tick {tick}")
    first = rows.iloc[0]
    table = {"campaign": int(first["campaign"]), "ep_num": str(first["ep_num"]),
             "n_players": int(first["n_players"])}
    players = []
    for r in rows.itertuples():
        entry = {"id": r.player}
        for f in PLAYER_FIELDS:
            v = getattr(r, f)
            entry[f] = round(v, 4) if isinstance(v, float) else v
        players.append(entry)
    context = [{"speaker": e["speaker"], "text": e["text"]} for e in context_events]
    return build_report(tick, table, players, alerts, context, int(first["window"]))


def to_json(report: dict) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    from signals import load_events, run_episode, iter_events
    from diagnostic import diagnose

    df = load_events("data/cr_turns.csv")
    ep = df[(df["campaign"] == 2) & (df["ep_num"] == 65)]
    sig = diagnose(run_episode(ep, window=75))

    # Demo : première alerte "disengagement >= 0.75" (règle jouée par policy.py).
    alert_rows = sig[sig["disengagement"] >= 0.75]
    tick = int(alert_rows["turn_index"].min())
    alerts = [{"type": "disengagement", "target": r.player, "score": round(r.disengagement, 3),
               "urgency": "medium", "persistent_for": 1}
              for r in sig[sig["turn_index"] == tick].itertuples() if r.disengagement >= 0.75]
    context = list(iter_events(ep[ep["turn_index"] <= tick]))
    report = report_for_tick(sig, tick, alerts, context)
    print(to_json(report))

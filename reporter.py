"""Compte rendu JSON (archi 2.5), émis seulement sur alerte.
`recent_context` = les derniers tours, pour ancrer la recommandation du LLM.
"""

from __future__ import annotations

import json

import pandas as pd

N_CONTEXT_TURNS = 12

PLAYER_FIELDS = ["talk_share", "silence", "last_solicited_by_gm", "pp_interaction",
                 "emotion_trend", "disengagement", "domination", "relance"]


def build_report(tick: int, table: dict, players: list[dict], alerts: list[dict],
                 recent_context: list[dict], window: int) -> dict:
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
    """Compte rendu d'un tick depuis le DataFrame scoré (diagnose(run_episode(...)))."""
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
    from policy import run_policy
    from replay import make_policy

    df = load_events("data/cr_turns.csv")
    ep = df[(df["campaign"] == 2) & (df["ep_num"] == "65")]
    sig = diagnose(run_episode(ep, window=75))

    first = run_policy(sig, make_policy())[0]
    context = list(iter_events(ep[ep["turn_index"] <= first["tick"]]))
    print(to_json(report_for_tick(sig, first["tick"], first["alerts"], context)))

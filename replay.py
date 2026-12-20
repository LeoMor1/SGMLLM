"""Rejoue des épisodes tour par tour, de l'événement à la directive lue.

Journalise chaque directive (émission, lecture, délai) pour evaluate.py.
"""

import argparse

import pandas as pd

from diagnostic import diagnose
from directive_queue import DirectiveQueue
from intervention.templates import directive_from_report
from narrator import consume
from policy import Policy, run_policy
from reporter import report_for_tick
from signals import iter_events, load_events, run_episode


def make_policy(window: int = 75, threshold: float = 0.75, cooldown: int = 75,
                global_cooldown: int = 20, domination: float = 0.9) -> Policy:
    """Politique utilisée en replay : pas d'alerte tant que la fenêtre n'est pas
    remplie, une directive max tous les `global_cooldown` tours pour la table,
    et un seuil plus haut pour domination (0.9 ~ 26 % de la parole à 7 joueurs)."""
    return Policy(threshold, cooldown, global_cooldown=global_cooldown, warmup=window,
                  thresholds={"domination": domination})


def replay_episode(ep: pd.DataFrame, window: int = 75, policy: Policy | None = None,
                   players: list[str] | None = None) -> list[dict]:
    """Rejoue un épisode. Le MJ lit la file à chacun de ses tours."""
    policy = policy or make_policy(window)
    sig = diagnose(run_episode(ep, window=window, players=players))
    alerts_by_tick = {r["tick"]: r["alerts"] for r in run_policy(sig, policy)}

    queue = DirectiveQueue()
    context = []
    lues = []
    for event in iter_events(ep):
        tick = event["turn_index"]
        context.append(event)

        if tick in alerts_by_tick:
            report = report_for_tick(sig, tick, alerts_by_tick[tick], context)
            queue.push({"tick": tick, "directive": directive_from_report(report)})

        if event["role"] == "GM":
            lues.extend(consume(queue, tick))

    # Directives émises après le dernier tour du MJ : jamais lues.
    non_lues = [{**item, "read_at": None, "delay": None} for item in queue.pop_all()]
    return lues + non_lues


def to_rows(items: list[dict], campaign, ep_num) -> list[dict]:
    """Une ligne plate par directive, pour le CSV."""
    rows = []
    for item in items:
        directive = item["directive"]
        rows.append({
            "campaign": campaign,
            "ep_num": ep_num,
            "tick": item["tick"],
            "read_at": item["read_at"],
            "delay": item["delay"],
            "type": directive["type"],
            "target": directive["target"],
            "urgency": directive["urgency"],
            "signal": directive["reason"]["signal"],
            "score": directive["reason"]["score"],
            "content": directive["content"],
        })
    return rows


def replay(df: pd.DataFrame, window: int = 75, threshold: float = 0.75, cooldown: int = 75,
           global_cooldown: int = 20, domination: float = 0.9,
           limit: int | None = None, players: list[str] | None = None) -> pd.DataFrame:
    """Rejoue les épisodes du DataFrame (les `limit` premiers si donné)."""
    rows = []
    for i, ((campaign, ep_num), ep) in enumerate(df.groupby(["campaign", "ep_num"], sort=False)):
        if limit is not None and i >= limit:
            break
        policy = make_policy(window, threshold, cooldown, global_cooldown, domination)
        items = replay_episode(ep, window, policy, players)
        rows.extend(to_rows(items, campaign, ep_num))
        print(f"C{campaign}E{ep_num} : {len(items)} directives")
    return pd.DataFrame(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Rejoue des épisodes et journalise les directives.")
    parser.add_argument("--csv", default="data/cr_turns.csv")
    parser.add_argument("--out", default="data/replay_log.csv")
    parser.add_argument("--limit", type=int, default=None, help="nombre d'épisodes (tous par défaut)")
    parser.add_argument("--window", type=int, default=75)
    parser.add_argument("--threshold", type=float, default=0.75)
    parser.add_argument("--cooldown", type=int, default=75)
    parser.add_argument("--global-cooldown", type=int, default=20)
    parser.add_argument("--domination", type=float, default=0.9, help="seuil propre à domination")
    args = parser.parse_args()

    log = replay(load_events(args.csv), args.window, args.threshold, args.cooldown,
                 args.global_cooldown, args.domination, args.limit)
    log.to_csv(args.out, index=False)
    print(f"{len(log)} directives -> {args.out}")

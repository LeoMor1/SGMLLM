"""Évaluateur replay (archi 2.8).

À partir du journal de replay.py (data/replay_log.csv, une ligne par
directive) :
- stats descriptives : volumes par signal/urgence/type/cible, délai
  émission -> lecture par le MJ, directives jamais lues ;
- équilibre du temps de parole : talk_share de la cible dans la fenêtre de
  l'alerte, comparé à sa moyenne sur l'épisode (avec/sans alerte) ;
- si un CSV de fenêtres annotées est fourni (colonnes : campaign, ep_num,
  start_tick, end_tick, signal) : précision / rappel par classe et délai
  de détection (alerte = tick dans la fenêtre annotée).

Usage :
    python evaluate.py --log data/replay_log.csv [--annotations data/annotations.csv]
                       [--csv data/cr_turns.csv] [--limit 10] [--out data/eval_report.json]
"""

from __future__ import annotations

import argparse
import json

import pandas as pd

from signals import load_events, run_episode


def load_log(path: str) -> pd.DataFrame:
    return pd.read_csv(path)


def directive_stats(log: pd.DataFrame) -> dict:
    """Stats descriptives du journal de directives."""
    read = log[log["read_at"].notna()]
    return {
        "n_directives": int(len(log)),
        "n_read": int(len(read)),
        "n_unread": int(log["read_at"].isna().sum()),
        "by_signal": log["signal"].value_counts().to_dict(),
        "by_type": log["type"].value_counts().to_dict(),
        "by_urgency": log["urgency"].value_counts().to_dict(),
        "by_target": log["target"].value_counts().to_dict(),
        "delay": {
            "mean": float(read["delay"].mean()) if len(read) else None,
            "median": float(read["delay"].median()) if len(read) else None,
            "max": float(read["delay"].max()) if len(read) else None,
        },
        "directives_per_episode": float(len(log) / log.groupby(["campaign", "ep_num"]).ngroups) if len(log) else 0.0,
    }


def talk_share_balance(df: pd.DataFrame, log: pd.DataFrame, window: int = 75,
                       limit: int | None = None, players: list[str] | None = None) -> pd.DataFrame:
    """Pour chaque directive : talk_share de la cible dans la fenêtre de
    l'alerte vs sa moyenne sur l'épisode (ratio > 1 = sur-représenté)."""
    rows = []
    log = log.assign(ep_num=log["ep_num"].astype(str))
    df = df.assign(ep_num=df["ep_num"].astype(str))
    episodes = log[["campaign", "ep_num"]].drop_duplicates()
    if limit is not None:
        episodes = episodes.head(limit)
    for _, ep_row in episodes.iterrows():
        c, e = ep_row["campaign"], ep_row["ep_num"]
        ep_df = df[(df["campaign"] == c) & (df["ep_num"] == e)]
        alerts = log[(log["campaign"] == c) & (log["ep_num"] == e)]
        if ep_df.empty or alerts.empty:
            continue
        sig = run_episode(ep_df, window=window, players=players)
        for a in alerts.itertuples():
            row = sig[(sig["turn_index"] == a.tick) & (sig["player"] == a.target)]
            if row.empty:
                continue
            ep_mean = sig[sig["player"] == a.target]["talk_share"].mean()
            rows.append({
                "campaign": c, "ep_num": e, "tick": a.tick, "target": a.target,
                "signal": a.signal, "talk_share_alert": float(row["talk_share"].iloc[0]),
                "talk_share_episode_mean": float(ep_mean),
                "ratio": float(row["talk_share"].iloc[0] / ep_mean) if ep_mean else None,
            })
    return pd.DataFrame(rows)


def precision_recall(log: pd.DataFrame, annotations: pd.DataFrame) -> dict:
    """Précision/rappel/délai par classe de signal contre les fenêtres annotées.

    Une alerte est un TP si son tick tombe dans une fenêtre annotée de même
    épisode et même signal ; délai de détection = tick - start_tick.
    """
    out: dict[str, dict] = {}
    log = log.assign(ep_num=log["ep_num"].astype(str))
    annotations = annotations.assign(ep_num=annotations["ep_num"].astype(str))
    signals = set(annotations["signal"].unique()) | set(log["signal"].unique())
    for signal in sorted(signals):
        windows = annotations[annotations["signal"] == signal]
        alerts = log[log["signal"] == signal]
        tp, delays = 0, []
        matched_alerts = set()
        for w in windows.itertuples():
            hits = alerts[(alerts["campaign"] == w.campaign) & (alerts["ep_num"] == w.ep_num)
                          & (alerts["tick"] >= w.start_tick) & (alerts["tick"] <= w.end_tick)]
            if len(hits):
                tp += 1
                delays.append(float(hits["tick"].min() - w.start_tick))
                matched_alerts.update(hits.index)
        fp = int(len(alerts) - len(matched_alerts))
        fn = int(len(windows) - tp)
        out[signal] = {
            "tp": tp, "fp": fp, "fn": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "mean_detection_delay": float(sum(delays) / len(delays)) if delays else None,
        }
    return out


def evaluate(log_path: str, annotations_path: str | None = None,
             csv_path: str | None = None, limit: int | None = None) -> dict:
    log = load_log(log_path)
    report: dict = {"log": log_path, "directive_stats": directive_stats(log)}
    if csv_path:
        report["talk_share_balance"] = talk_share_balance(
            load_events(csv_path), log, limit=limit).to_dict("records")
    if annotations_path:
        report["precision_recall"] = precision_recall(log, pd.read_csv(annotations_path))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Évalue le journal de replay (archi 2.8).")
    parser.add_argument("--log", default="data/replay_log.csv")
    parser.add_argument("--annotations", default=None, help="CSV fenêtres annotées : campaign,ep_num,start_tick,end_tick,signal")
    parser.add_argument("--csv", default=None, help="cr_turns.csv pour l'équilibre du temps de parole")
    parser.add_argument("--limit", type=int, default=None, help="nb d'épisodes pour talk_share_balance")
    parser.add_argument("--out", default=None, help="écrit le rapport JSON ici")
    args = parser.parse_args()

    report = evaluate(args.log, args.annotations, args.csv, args.limit)
    text = json.dumps(report, ensure_ascii=False, indent=2, default=str)
    print(text)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text)
        print(f"rapport -> {args.out}")

import pandas as pd

from evaluate import directive_stats, precision_recall, talk_share_balance


def log_df():
    return pd.DataFrame([
        {"campaign": 2, "ep_num": "65", "tick": 100, "read_at": 105, "delay": 5,
         "type": "shift_spotlight", "target": "LEO", "urgency": "medium",
         "signal": "disengagement", "score": 0.8, "content": "..."},
        {"campaign": 2, "ep_num": "65", "tick": 200, "read_at": 200, "delay": 0,
         "type": "shift_spotlight", "target": "DALI", "urgency": "low",
         "signal": "domination", "score": 0.95, "content": "..."},
        {"campaign": 2, "ep_num": "65", "tick": 300, "read_at": None, "delay": None,
         "type": "inject_pacing", "target": "LEO", "urgency": "high",
         "signal": "relance", "score": 0.9, "content": "..."},
    ])


def test_directive_stats():
    stats = directive_stats(log_df())
    assert stats["n_directives"] == 3
    assert stats["n_unread"] == 1
    assert stats["by_signal"] == {"disengagement": 1, "domination": 1, "relance": 1}
    assert stats["delay"]["mean"] == 2.5


def test_precision_recall_matches_windows():
    annotations = pd.DataFrame([
        {"campaign": 2, "ep_num": "65", "start_tick": 90, "end_tick": 120, "signal": "disengagement"},
        {"campaign": 2, "ep_num": "65", "start_tick": 500, "end_tick": 600, "signal": "disengagement"},
    ])
    pr = precision_recall(log_df(), annotations)
    dis = pr["disengagement"]
    assert dis["tp"] == 1 and dis["fn"] == 1 and dis["fp"] == 0
    assert dis["precision"] == 1.0 and dis["recall"] == 0.5
    assert dis["mean_detection_delay"] == 10  # tick 100 - start 90
    # domination : aucune fenêtre annotée, une alerte -> 0 précision
    assert pr["domination"]["precision"] == 0.0


def test_talk_share_balance():
    events = []
    for tick in range(320):
        speaker = "MATT" if tick % 2 == 0 else ("LEO" if tick % 4 == 1 else "DALI")
        events.append({"campaign": 2, "ep_num": "65", "turn_index": tick,
                       "speaker": speaker, "role": "GM" if speaker == "MATT" else "player",
                       "text": "x", "word_count": 20 if speaker == "DALI" else 1})
    df = pd.DataFrame(events)
    bal = talk_share_balance(df, log_df(), window=75, players=["LEO", "DALI"])
    row = bal[(bal["tick"] == 200) & (bal["target"] == "DALI")].iloc[0]
    assert row["talk_share_alert"] > row["talk_share_episode_mean"]  # Dali domine
    assert row["ratio"] > 1

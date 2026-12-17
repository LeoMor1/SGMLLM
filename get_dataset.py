import re
import pandas as pd

df = pd.read_parquet("hf://datasets/chargoddard/cr-transcripts/data/train-00000-of-00001.parquet")

turn_re = re.compile(r"\*\*([A-Z][A-Z'’\- ]*)\*\*:\s*(.*)")

turn_re = re.compile(r"\*\*([A-Z][A-Z'’\- ]*)\*\*:\s*(.*)")
rows = []
for _, ep in df.iterrows():
    m = re.match(r"# Critical Role Campaign (\d) Episode (\d+(?:\.\d+)?)", ep["text"])
    if not m:
        continue
    if "One-Shot" in ep["title"] or ep["title"] == "The Nautilus Ark: A Johnson Corp Odyssey":
        continue
    for line in ep["text"].split("\n"):
        t = turn_re.match(line.strip())
        if t and t.group(2).strip():
            rows.append({
                "campaign": int(m.group(1)),
                "ep_num": m.group(2),
                "episode_title": ep["title"],
                "speaker": t.group(1).strip(),
                "text": t.group(2).strip(),
                "word_count": len(t.group(2).split()),
            })

turns = pd.DataFrame(rows)
turns["turn_index"] = turns.groupby(["campaign", "ep_num"]).cumcount()
turns["role"] = (turns["speaker"] == "MATT").map({True: "GM", False: "player"})
first_ok = turns.sort_values("turn_index").groupby("episode_title")["speaker"].first()
keep = first_ok[first_ok == "MATT"].index
turns = turns[turns["episode_title"].isin(keep)].copy()

turns.to_csv("cc3/data/cr_turns.csv", index=False)

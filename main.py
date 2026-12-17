from signals import load_events, run_episode
from diagnostic import diagnose

df = load_events("data/cr_turns.csv")
ep = df[(df["campaign"] == 2) & (df["ep_num"] == 65)]
sig = run_episode(ep, window=75)
last = sig[sig["turn_index"] == sig["turn_index"].max()]
print(diagnose(last).to_string(index=False))
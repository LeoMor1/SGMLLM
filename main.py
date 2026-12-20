from narrator import format_directive
from replay import replay_episode
from signals import load_events

df = load_events("data/cr_turns.csv")
ep = df[(df["campaign"] == 2) & (df["ep_num"] == "65")]

items = replay_episode(ep, window=75)
lues = [item for item in items if item["read_at"] is not None]

for item in lues:
    print(format_directive(item))

if lues:
    delai_moyen = sum(item["delay"] for item in lues) / len(lues)
    print(f"\n{len(lues)} directives lues, délai moyen {delai_moyen:.1f} tours")
print(f"{len(items) - len(lues)} directives jamais lues")

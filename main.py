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

# --- Boucle classique : diagnostic -> compte rendu -> LLM -> directive finale MJ ---
from diagnostic import diagnose
from intervention import llm
from intervention.templates import directive_from_report as template_directive
from policy import run_policy
from replay import make_policy
from reporter import report_for_tick
from signals import iter_events, run_episode

print("\n=== Boucle classique : diagnostic -> compte rendu -> LLM -> MJ ===")
sig = diagnose(run_episode(ep, window=75))
alerts = run_policy(sig, make_policy(window=75))
if not alerts:
    print("aucune alerte sur C2E65")
else:
    tick = alerts[0]["tick"]
    alert = alerts[0]["alerts"][0]
    context = list(iter_events(ep[ep["turn_index"] <= tick]))
    report = report_for_tick(sig, tick, alerts[0]["alerts"], context)
    print(f"alerte au tick {tick} : {alert}")
    try:
        directive = llm.directive_from_report(report)
        print("directive générée par le LLM :")
    except Exception as e:
        print(f"LLM indisponible ({e}) -> fallback templates")
        directive = template_directive(report)
    print(format_directive({"tick": tick, "directive": directive, "read_at": tick, "delay": 0}))

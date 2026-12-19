from diagnostic import diagnose
from directive_queue import DirectiveQueue
from intervention.templates import directive_from_report
from narrator import consume, format_directive
from policy import Policy, run_policy
from reporter import report_for_tick
from signals import iter_events, load_events, run_episode

df = load_events("data/cr_turns.csv")
ep = df[(df["campaign"] == 2) & (df["ep_num"] == 65)]
sig = diagnose(run_episode(ep, window=75))
alerts_by_tick = {r["tick"]: r["alerts"] for r in run_policy(sig, Policy(threshold=0.75, cooldown=75))}

# Replay tour par tour : alerte -> compte rendu -> directive -> file,
# et le MJ lit la file à chacun de ses tours.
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
        for item in consume(queue, tick):
            print(format_directive(item))
            lues.append(item)

if lues:
    delai_moyen = sum(item["delay"] for item in lues) / len(lues)
    print(f"\n{len(lues)} directives lues, délai moyen {delai_moyen:.1f} tours")

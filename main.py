from diagnostic import diagnose
from directive_queue import DirectiveQueue
from policy import Policy, run_policy
from reporter import report_for_tick, to_json
from signals import iter_events, load_events, run_episode

df = load_events("data/cr_turns.csv")
ep = df[(df["campaign"] == 2) & (df["ep_num"] == 65)]
sig = diagnose(run_episode(ep, window=75))
events = list(iter_events(ep))

# Politique -> compte rendu -> file (les templates/LLM viendront entre les deux)
queue = DirectiveQueue()
for result in run_policy(sig, Policy(threshold=0.75, cooldown=75)):
    context = [e for e in events if e["turn_index"] <= result["tick"]]
    queue.push(report_for_tick(sig, result["tick"], result["alerts"], context))

print(f"{len(queue)} comptes rendus en file")
if queue:
    print(to_json(queue.pop()))

"""Consommateur des directives, version MJ humain (archi 2.7).

En replay, le MJ lit la file à chacun de ses tours : c'est le moment où
il reprend la narration. Le délai émission -> lecture sert à l'évaluation.
"""

from directive_queue import DirectiveQueue


def consume(queue: DirectiveQueue, tick: int) -> list[dict]:
    """Vide la file et note quand chaque directive a été lue."""
    return [
        {**item, "read_at": tick, "delay": tick - item["tick"]}
        for item in queue.pop_all()
    ]


def format_directive(item: dict) -> str:
    """Affichage détaillé pour le panneau du MJ : urgence, type, cible,
    ticks d'émission/lecture, délai, signal déclencheur et score, puis la
    recommandation d'action."""
    d = item["directive"]
    reason = d.get("reason", {})
    return (
        f"[{d['urgency'].upper():<6}] {d['type']} -> {d['target']}\n"
        f"    émis au tick {item['tick']}, lu au tick {item['read_at']} "
        f"(délai {item['delay']} tours)\n"
        f"    signal : {reason.get('signal', '?')} "
        f"(score {reason.get('score', '?')})\n"
        f"    recommandation : {d['content']}"
    )

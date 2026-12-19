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
    """Affichage lisible pour le panneau du MJ."""
    directive = item["directive"]
    return (
        f"[tick {item['read_at']}] {directive['urgency'].upper():<6} "
        f"{directive['type']} -> {directive['target']} (délai {item['delay']})\n"
        f"    {directive['content']}"
    )

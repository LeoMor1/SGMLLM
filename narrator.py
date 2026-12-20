"""Consommateur MJ humain (archi 2.7) : en replay, il lit la file à chacun
de ses tours GM, d'où le délai émission -> lecture journalisé."""

from directive_queue import DirectiveQueue


def consume(queue: DirectiveQueue, tick: int) -> list[dict]:
    return [
        {**item, "read_at": tick, "delay": tick - item["tick"]}
        for item in queue.pop_all()
    ]


def format_directive(item: dict) -> str:
    """Affichage panneau MJ."""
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

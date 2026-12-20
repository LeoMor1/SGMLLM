"""Format commun des directives (archi 2.6), partagé LLM et templates."""

# type de directive selon le type d'alerte
DIRECTIVE_TYPES = {
    "disengagement": "shift_spotlight",
    "domination": "shift_spotlight",
    "relance": "inject_pacing",
}


def make_directive(alert: dict, content: str) -> dict:
    return {
        "type": DIRECTIVE_TYPES[alert["type"]],
        "target": alert["target"],
        "urgency": alert["urgency"],
        "content": content,
        "reason": {"signal": alert["type"], "score": alert["score"]},
    }

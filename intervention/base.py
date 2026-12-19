"""Interface commune des générateurs de directives (archi 2.6).

Le LLM et le fallback templates produisent tous les deux une directive
au même format, construite ici.
"""

# Type de directive selon le type d'alerte.
DIRECTIVE_TYPES = {
    "disengagement": "shift_spotlight",
    "domination": "shift_spotlight",
    "relance": "inject_pacing",
}


def make_directive(alert: dict, content: str) -> dict:
    """Directive au format du schéma JSON de l'archi 2.6."""
    return {
        "type": DIRECTIVE_TYPES[alert["type"]],
        "target": alert["target"],
        "urgency": alert["urgency"],
        "content": content,
        "reason": {"signal": alert["type"], "score": alert["score"]},
    }

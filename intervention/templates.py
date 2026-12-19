"""Fallback hors-ligne : phrases à trous, sans appel réseau (archi 2.6).

Sert aux tests, de secours si l'API échoue, et de comparaison avec le LLM.
"""

from intervention.base import make_directive

TEMPLATES = {
    "disengagement": "{target} n'a pas parlé depuis {silence} tours ; "
                     "une situation qui l'oblige à faire un choix serait opportune.",
    "domination": "{target} occupe {talk_share:.0%} de la parole ; "
                  "donne la main à un autre joueur.",
    "relance": "{target} n'interagit pas avec les autres joueurs ; "
               "un PNJ pourrait lui donner une raison d'en interpeller un.",
}


def directive_from_report(report: dict) -> dict:
    """Directive pour la première alerte du compte rendu."""
    alert = report["alerts"][0]
    player = next(p for p in report["players"] if p["id"] == alert["target"])

    content = TEMPLATES[alert["type"]].format(target=alert["target"], **player)

    return make_directive(alert, content)

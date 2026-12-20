"""LLM d'intervention (archi 2.6), même interface que templates.directive_from_report.

Backend unique : litellm, tout fournisseur via `model`
(défaut "mistral/mistral-small-latest"). Clé API en variable d'env
ou dans .env (chargé ci-dessous).
"""

from __future__ import annotations

import importlib.util
import json
import re

from dotenv import load_dotenv

from intervention.base import make_directive

# .env : MISTRAL_API_KEY, OPENAI_API_KEY, ...
load_dotenv()

SYSTEM_PROMPT = """Tu es l'assistant social d'un Maître de Jeu. Tu reçois l'état social
d'une table de jeu de rôle et le contexte récent. Une seule alerte est
active. Rédige une recommandation d'action pour le MJ. Règles :
- ne t'adresse jamais aux joueurs directement, tu conseilles le MJ ;
- "content" est une recommandation concrète : quoi faire, quelle question
  poser, quel PNJ impliquer, quelle situation créer — PAS un texte que le
  MJ dirait à voix haute, c'est lui qui rédige sa narration ;
- ancre la recommandation dans le contexte fourni (une situation en cours,
  un PNJ présent, un enjeu de la scène) ;
- une ou deux phrases maximum, jamais de méta-commentaire ;
- réponds uniquement avec le JSON du schéma fourni."""

DIRECTIVE_SCHEMA = {
    "type": "object",
    "properties": {
        "type": {"enum": ["shift_spotlight", "inject_pacing"]},
        "target": {"type": "string"},
        "urgency": {"enum": ["low", "medium", "high"]},
        "content": {"type": "string"},
        "reason": {"type": "object",
                   "properties": {"signal": {"type": "string"},
                                  "score": {"type": "number"}}},
    },
    "required": ["type", "target", "urgency", "content", "reason"],
}

DEFAULT_MODEL = "mistral/mistral-small-latest"


def build_messages(report: dict) -> list[dict]:
    alert = report["alerts"][0]
    user = (
        "Compte rendu (JSON) :\n" + json.dumps(report, ensure_ascii=False)
        + f"\n\nAlerte active : {json.dumps(alert, ensure_ascii=False)}\n"
        "Réponds uniquement avec le JSON du schéma fourni."
    )
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user}]


def _complete(messages: list[dict], model: str, api_key: str | None,
              timeout: float) -> str:
    if not importlib.util.find_spec("litellm"):
        raise RuntimeError("litellm n'est pas installé : `uv add litellm`.")
    import litellm

    kwargs = {"model": model, "messages": messages,
              "temperature": 0.2, "max_tokens": 300, "timeout": timeout}
    if api_key:
        kwargs["api_key"] = api_key
    try:  # json_schema si le fournisseur le supporte, sinon json_object
        resp = litellm.completion(
            response_format={"type": "json_schema",
                             "json_schema": {"name": "directive", "schema": DIRECTIVE_SCHEMA}},
            **kwargs)
    except Exception:
        resp = litellm.completion(response_format={"type": "json_object"}, **kwargs)
    return resp.choices[0].message.content


def _extract_json(raw: str) -> dict:
    """Premier bloc {...} de la réponse (tolère les balises ```)."""
    raw = re.sub(r"```(?:json)?", "", raw).strip()
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        raise ValueError(f"pas de JSON dans la réponse LLM : {raw[:200]!r}")
    return json.loads(m.group(0))


def parse_directive(raw: str, alert: dict) -> dict:
    """Valide la sortie LLM, calée sur l'alerte (schéma de base.make_directive)."""
    data = _extract_json(raw)
    content = data.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("champ 'content' absent ou vide dans la réponse LLM")
    urgency = data.get("urgency")
    if urgency not in ("low", "medium", "high"):
        urgency = alert["urgency"]
    directive = make_directive(alert, content.strip())
    directive["urgency"] = urgency
    return directive


def directive_from_report(report: dict, model: str = DEFAULT_MODEL,
                          api_key: str | None = None, timeout: float = 30.0) -> dict:
    """Directive LLM pour la première alerte du compte rendu."""
    alert = report["alerts"][0]
    raw = _complete(build_messages(report), model, api_key, timeout)
    return parse_directive(raw, alert)

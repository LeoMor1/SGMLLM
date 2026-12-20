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

SYSTEM_PROMPT = """You are the social assistant of a Game Master (GM). You receive the
social state of a tabletop role-playing table and the recent context. A single
alert is active. Write an action recommendation for the GM. Rules:
- never address the players directly, you advise the GM;
- "content" is a concrete recommendation: what to do, which question to ask,
  which NPC to involve, which situation to create — NOT a text the GM would say
  out loud, the GM writes their own narration;
- anchor the recommendation in the provided context (an ongoing situation,
  a present NPC, a scene stake);
- one or two sentences maximum, never meta-commentary;
- write "content" in the same language as the provided context (the recent
  turns), whatever that language is;
- respond only with the JSON of the provided schema."""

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

# heuristique de langue sur les tours de contexte (stopwords)
_STOPWORDS = {
    "English": {"the", "and", "of", "to", "in", "is", "it", "you", "that",
                "we", "i", "a", "on", "for", "with"},
    "French": {"le", "la", "les", "de", "des", "et", "est", "un", "une",
               "dans", "je", "tu", "il", "que", "pas", "pour"},
}


def _context_language(report: dict) -> str:
    """Langue dominante des tours de contexte (défaut : English)."""
    counts = {lang: 0 for lang in _STOPWORDS}
    for turn in report.get("recent_context", []):
        for word in re.findall(r"[a-zà-ÿ']+", turn.get("text", "").lower()):
            for lang, stops in _STOPWORDS.items():
                if word in stops:
                    counts[lang] += 1
    return max(counts, key=counts.get) if any(counts.values()) else "English"


def build_messages(report: dict) -> list[dict]:
    alert = report["alerts"][0]
    lang = _context_language(report)
    user = (
        "Report (JSON):\n" + json.dumps(report, ensure_ascii=False)
        + f"\n\nActive alert: {json.dumps(alert, ensure_ascii=False)}\n"
        + f"The recent turns of the context are in {lang}. "
        + f"Write 'content' in {lang}. "
        + "Respond only with the JSON of the provided schema."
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

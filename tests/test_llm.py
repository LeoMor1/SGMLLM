import json

import pytest

from intervention import llm
from intervention.llm import parse_directive


def report_with_alert(alert_type="disengagement", score=0.8):
    return {
        "tick": 1234,
        "window": 75,
        "table": {"campaign": 2, "ep_num": "65", "n_players": 7},
        "players": [
            {"id": "LEO", "talk_share": 0.6, "silence": 47},
            {"id": "DALI", "talk_share": 0.1, "silence": 3},
        ],
        "alerts": [{
            "type": alert_type,
            "target": "LEO",
            "score": score,
            "urgency": "medium",
            "persistent_for": 3,
        }],
        "recent_context": [{"speaker": "MATT", "text": "..."}],
    }


def fake_llm_json(**overrides):
    data = {
        "type": "shift_spotlight",
        "target": "LEO",
        "urgency": "high",
        "content": "La scène bascule sur LEO, qui doit choisir.",
        "reason": {"signal": "disengagement", "score": 0.8},
    }
    data.update(overrides)
    return json.dumps(data)


def test_parse_directive_schema():
    alert = report_with_alert()["alerts"][0]
    d = parse_directive(fake_llm_json(), alert)
    assert set(d) == {"type", "target", "urgency", "content", "reason"}
    assert d["type"] == "shift_spotlight"
    assert d["target"] == "LEO"
    assert d["urgency"] == "high"  # urgence valide du LLM conservée
    assert d["reason"] == {"signal": "disengagement", "score": 0.8}


def test_parse_directive_tolere_les_balises_markdown():
    alert = report_with_alert()["alerts"][0]
    d = parse_directive("```json\n" + fake_llm_json() + "\n```", alert)
    assert d["content"].startswith("La scène")


def test_parse_directive_rejette_sans_content():
    alert = report_with_alert()["alerts"][0]
    with pytest.raises(ValueError):
        parse_directive(json.dumps({"type": "shift_spotlight"}), alert)


def test_directive_from_report_passe_le_modele_a_litellm(monkeypatch):
    calls = {}

    def fake_complete(messages, model, api_key, timeout):
        calls["model"] = model
        assert messages[0]["role"] == "system"
        assert "Report (JSON)" in messages[1]["content"]
        return fake_llm_json()

    monkeypatch.setattr(llm, "_complete", fake_complete)
    d = llm.directive_from_report(report_with_alert(), model="openai/gpt-4o-mini")
    assert calls["model"] == "openai/gpt-4o-mini"  # n'importe quel modèle litellm
    assert d["target"] == "LEO"


def test_modele_par_defaut_est_mistral(monkeypatch):
    calls = {}

    def fake_complete(messages, model, api_key, timeout):
        calls["model"] = model
        return fake_llm_json()

    monkeypatch.setattr(llm, "_complete", fake_complete)
    llm.directive_from_report(report_with_alert())
    assert calls["model"] == "mistral/mistral-small-latest"


def test_context_language_detecte_la_langue_des_tours():
    report = report_with_alert()
    report["recent_context"] = [
        {"speaker": "MATT", "text": "You enter the tavern and the room is loud."},
        {"speaker": "SAM", "text": "I am looking for the guard, is he here?"},
    ]
    assert llm._context_language(report) == "English"
    assert "in English" in llm.build_messages(report)[1]["content"]

    report["recent_context"] = [
        {"speaker": "MATT", "text": "Tu entres dans la taverne et la salle est bruyante."},
        {"speaker": "SAM", "text": "Je cherche le garde, est-il ici ?"},
    ]
    assert llm._context_language(report) == "French"
    assert "in French" in llm.build_messages(report)[1]["content"]

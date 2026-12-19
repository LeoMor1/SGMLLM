from intervention.templates import directive_from_report


def report_with_alert(alert_type, score=0.8):
    return {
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
    }


def test_directive_follows_the_schema():
    directive = directive_from_report(report_with_alert("disengagement"))

    assert set(directive) == {"type", "target", "urgency", "content", "reason"}
    assert directive["target"] == "LEO"
    assert directive["urgency"] == "medium"
    assert directive["reason"] == {"signal": "disengagement", "score": 0.8}


def test_directive_type_depends_on_alert_type():
    assert directive_from_report(report_with_alert("disengagement"))["type"] == "shift_spotlight"
    assert directive_from_report(report_with_alert("domination"))["type"] == "shift_spotlight"
    assert directive_from_report(report_with_alert("relance"))["type"] == "inject_pacing"


def test_content_uses_the_target_signals():
    disengagement = directive_from_report(report_with_alert("disengagement"))
    domination = directive_from_report(report_with_alert("domination"))

    assert "LEO n'a pas parlé depuis 47 tours" in disengagement["content"]
    assert "60%" in domination["content"]

import pandas as pd
import pytest

from reporter import build_report, report_for_tick, to_json


def test_build_report_keeps_only_the_last_12_context_events():
    contexte = [{"speaker": "LEO", "text": f"Tour {i}"} for i in range(15)]

    rapport = build_report(
        tick=20,
        table={"campaign": 2, "ep_num": "65", "n_players": 2},
        players=[],
        alerts=[],
        recent_context=contexte,
        window=75,
    )

    assert rapport["tick"] == 20
    assert len(rapport["recent_context"]) == 12
    assert rapport["recent_context"][0]["text"] == "Tour 3"


def test_report_for_tick_builds_a_report_from_signals():
    signaux = pd.DataFrame([{
        "campaign": 2,
        "ep_num": "65",
        "turn_index": 10,
        "window": 75,
        "n_players": 2,
        "player": "LEO",
        "talk_share": 0.25,
        "silence": 20,
        "last_solicited_by_gm": 30,
        "pp_interaction": 0.5,
        "emotion_trend": None,
        "disengagement": 0.45678,
        "domination": 0.2,
        "relance": 0.3,
    }])

    rapport = report_for_tick(
        sig_df=signaux,
        tick=10,
        alerts=[{"type": "disengagement", "target": "LEO"}],
        context_events=[{"speaker": "DALI", "text": "À toi, Léo."}],
    )

    assert rapport["table"]["campaign"] == 2
    assert rapport["players"][0]["id"] == "LEO"
    assert rapport["players"][0]["disengagement"] == 0.4568
    assert rapport["alerts"][0]["target"] == "LEO"
    assert rapport["recent_context"][0]["speaker"] == "DALI"


def test_report_for_tick_raises_an_error_when_tick_does_not_exist():
    signaux = pd.DataFrame([{
        "campaign": 2,
        "ep_num": "65",
        "turn_index": 10,
        "window": 75,
        "n_players": 2,
        "player": "LEO",
    }])

    with pytest.raises(ValueError):
        report_for_tick(signaux, tick=99, alerts=[], context_events=[])


def test_to_json_returns_valid_json():
    rapport = {"message": "À toi, Léo."}

    resultat = to_json(rapport)

    assert '"message": "À toi, Léo."' in resultat
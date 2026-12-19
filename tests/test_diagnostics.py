import pandas as pd

from diagnostic import diagnostic_v1, diagnose


def test_diagnostic_returns_three_scores_between_zero_and_one():
    signaux = {
        "talk_share": 0.2,
        "silence": 20,
        "last_solicited_by_gm": 30,
        "pp_interaction": 0.25,
        "window": 75,
        "n_players": 7,
    }

    scores = diagnostic_v1(signaux)

    assert set(scores) == {"disengagement", "domination", "relance"}
    assert all(0 <= score <= 1 for score in scores.values())


def test_diagnostic_limits_scores_to_one():
    signaux = {
        "talk_share": 1.0,
        "silence": 200,
        "last_solicited_by_gm": 200,
        "pp_interaction": 0.0,
        "window": 75,
        "n_players": 7,
    }

    scores = diagnostic_v1(signaux)

    assert all(score == 1.0 for score in scores.values())


def test_diagnose_adds_scores_to_dataframe():
    signaux = pd.DataFrame([{
        "talk_share": 0.2,
        "silence": 20,
        "last_solicited_by_gm": 30,
        "pp_interaction": 0.25,
        "window": 75,
        "n_players": 7,
    }])

    resultats = diagnose(signaux)

    assert "disengagement" in resultats.columns
    assert "domination" in resultats.columns
    assert "relance" in resultats.columns
    assert len(resultats) == 1
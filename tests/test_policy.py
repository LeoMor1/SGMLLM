import pandas as pd
import pytest

from policy import Policy, run_policy, scores_from_rows


def test_no_alert_when_score_is_below_threshold():
    policy = Policy(threshold=0.75)

    alerts = policy.check(1, {
        "LEO": {"disengagement": 0.5}
    })

    assert alerts == []


def test_alert_is_created_when_score_reaches_threshold():
    policy = Policy(threshold=0.75)

    alerts = policy.check(1, {
        "LEO": {"disengagement": 0.8}
    })

    assert len(alerts) == 1
    assert alerts[0]["type"] == "disengagement"
    assert alerts[0]["target"] == "LEO"
    assert alerts[0]["score"] == 0.8
    assert alerts[0]["urgency"] in ["low", "medium", "high"]
    assert alerts[0]["persistent_for"] == 1


def test_cooldown_prevents_repeated_alerts_for_same_player():
    policy = Policy(threshold=0.75, cooldown=5)
    scores = {"LEO": {"disengagement": 0.8}}

    assert len(policy.check(1, scores)) == 1
    assert policy.check(2, scores) == []


def test_persistence_counts_consecutive_alerts():
    policy = Policy(threshold=0.75, cooldown=1)
    scores = {"LEO": {"disengagement": 0.8}}

    first_alert = policy.check(1, scores)
    second_alert = policy.check(2, scores)

    assert first_alert[0]["persistent_for"] == 1
    assert second_alert[0]["persistent_for"] == 2

def test_alert_is_sent_again_after_cooldown():
    policy = Policy(threshold=0.75, cooldown=5)
    scores = {"LEO": {"disengagement": 0.8}}

    assert len(policy.check(1, scores)) == 1
    assert len(policy.check(6, scores)) == 1


def test_persistence_resets_when_score_goes_below_threshold():
    policy = Policy(threshold=0.75, cooldown=1)

    policy.check(1, {"LEO": {"disengagement": 0.8}})
    policy.check(2, {"LEO": {"disengagement": 0.5}})
    alerts = policy.check(3, {"LEO": {"disengagement": 0.8}})

    assert alerts[0]["persistent_for"] == 1


def test_urgency_increases_with_persistence():
    policy = Policy(threshold=0.75, cooldown=1)
    scores = {"LEO": {"disengagement": 0.8}}

    urgencies = [policy.check(tick, scores)[0]["urgency"] for tick in range(1, 6)]

    assert urgencies == ["low", "low", "medium", "medium", "high"]


def test_only_the_highest_score_is_returned():
    policy = Policy(threshold=0.75)

    alerts = policy.check(1, {
        "LEO": {"disengagement": 0.8},
        "DALI": {"domination": 0.9},
    })

    assert len(alerts) == 1
    assert alerts[0]["target"] == "DALI"


def test_invalid_parameters_raise_an_error():
    with pytest.raises(ValueError):
        Policy(threshold=1.5)

    with pytest.raises(ValueError):
        Policy(cooldown=-1)

    with pytest.raises(ValueError):
        Policy(thresholds={"domination": 2})

    with pytest.raises(ValueError):
        Policy(warmup=-1)


def test_reset_clears_cooldown_and_persistence():
    policy = Policy(threshold=0.75, cooldown=75)
    scores = {"LEO": {"disengagement": 0.8}}

    policy.check(10, scores)
    policy.reset()
    alerts = policy.check(0, scores)

    assert len(alerts) == 1
    assert alerts[0]["persistent_for"] == 1


def scores_row(tick, player, disengagement):
    return {
        "turn_index": tick,
        "player": player,
        "disengagement": disengagement,
        "domination": 0.1,
        "relance": 0.1,
    }


def test_scores_from_rows_groups_scores_by_player():
    rows = pd.DataFrame([scores_row(1, "LEO", 0.8), scores_row(1, "DALI", 0.2)])

    scores = scores_from_rows(rows)

    assert scores["LEO"] == {"disengagement": 0.8, "domination": 0.1, "relance": 0.1}
    assert set(scores) == {"LEO", "DALI"}


def test_run_policy_returns_alerts_with_their_tick():
    signaux = pd.DataFrame([
        scores_row(1, "LEO", 0.5),
        scores_row(2, "LEO", 0.8),
        scores_row(3, "LEO", 0.8),
    ])

    resultats = run_policy(signaux, Policy(threshold=0.75, cooldown=5))

    assert len(resultats) == 1
    assert resultats[0]["tick"] == 2
    assert resultats[0]["alerts"][0]["target"] == "LEO"


def test_no_alert_during_warmup():
    policy = Policy(threshold=0.75, warmup=10)
    scores = {"LEO": {"disengagement": 0.8}}

    assert policy.check(5, scores) == []
    assert len(policy.check(10, scores)) == 1


def test_global_cooldown_limits_directives_for_the_whole_table():
    policy = Policy(threshold=0.75, cooldown=1, global_cooldown=5)

    assert policy.check(1, {"LEO": {"disengagement": 0.8}})[0]["target"] == "LEO"
    assert policy.check(2, {"DALI": {"disengagement": 0.8}}) == []
    assert policy.check(6, {"DALI": {"disengagement": 0.8}})[0]["target"] == "DALI"


def test_threshold_can_be_set_per_alert_type():
    policy = Policy(threshold=0.75, thresholds={"domination": 0.9})

    alerts = policy.check(1, {
        "LEO": {"domination": 0.85},
        "DALI": {"disengagement": 0.8},
    })

    assert alerts[0]["target"] == "DALI"

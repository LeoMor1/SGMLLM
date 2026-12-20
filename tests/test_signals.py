import pandas as pd

from signals import SignalExtractor, load_events, run_episode

PLAYERS = ["Leo", "Dali"]


def event(campaign, episode, tick, speaker, role, text=""):
    return {
        "campaign": campaign,
        "ep_num": episode,
        "turn_index": tick,
        "speaker": speaker,
        "role": role,
        "text": text,
        "word_count": len(text.split()),
    }


def test_load_events_filters_other_speakers(tmp_path):
    fichier = tmp_path / "turns.csv"

    pd.DataFrame([
        event(2, "65", 0, "Leo", "GM", "À Dali."),
        event(2, "65", 1, "Dali", "player", "Je joue."),
        event(2, "65", 2, "INVITE", "player", "Je suis invité."),
    ]).to_csv(fichier, index=False)

    resultats = load_events(str(fichier), players=PLAYERS)

    assert "INVITE" not in resultats["speaker"].values
    assert "Leo" in resultats["speaker"].values
    assert "Dali" in resultats["speaker"].values


def test_snapshot_contains_one_result_per_player():
    extracteur = SignalExtractor(players=PLAYERS)

    extracteur.push(event(2, "65", 0, "Leo", "GM", "À Dali"))
    extracteur.push(event(2, "65", 1, "Dali", "player", "Je réponds"))

    resultats = extracteur.snapshot()

    assert set(resultats) == set(PLAYERS)

    for signaux in resultats.values():
        assert "talk_share" in signaux
        assert "silence" in signaux
        assert "last_solicited_by_gm" in signaux
        assert "pp_interaction" in signaux


def test_run_episode_creates_one_row_per_player_and_per_turn():
    episode = pd.DataFrame([
        event(2, "65", 0, "Leo", "GM", "À Dali"),
        event(2, "65", 1, "Dali", "player", "Je joue"),
        event(2, "65", 2, "Leo", "GM", "Ton tour"),
    ])

    resultats = run_episode(episode, players=PLAYERS)

    nombre_attendu = 3 * len(PLAYERS)

    assert len(resultats) == nombre_attendu
    assert set(resultats["player"]) == set(PLAYERS)


def test_extracteur_resets_for_a_new_episode():
    extracteur = SignalExtractor(players=PLAYERS)

    extracteur.push(event(2, "64", 10, "Dali", "player", "Premier épisode"))
    assert extracteur.snapshot()["Dali"]["silence"] == 0

    extracteur.push(event(2, "65", 0, "Leo", "GM", "Nouvel épisode"))

    resultats = extracteur.snapshot()

    assert "Dali" in resultats
    assert set(resultats) == set(PLAYERS)

def test_load_events_keeps_ep_num_as_text(tmp_path):
    fichier = tmp_path / "turns.csv"

    pd.DataFrame([
        event(1, "115.10", 0, "Leo", "GM", "À Dali."),
        event(1, "115.10", 1, "Dali", "player", "Je joue."),
    ]).to_csv(fichier, index=False)

    resultats = load_events(str(fichier), players=PLAYERS)

    assert list(resultats["ep_num"]) == ["115.10", "115.10"]


def test_load_events_sorts_episodes_numerically(tmp_path):
    fichier = tmp_path / "turns.csv"

    pd.DataFrame([
        event(1, "10", 0, "Leo", "GM"),
        event(1, "2", 0, "Leo", "GM"),
    ]).to_csv(fichier, index=False)

    resultats = load_events(str(fichier), players=PLAYERS)

    assert list(resultats["ep_num"]) == ["2", "10"]

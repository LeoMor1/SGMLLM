import pandas as pd

from replay import replay, replay_episode

PLAYERS = ["Leo", "Dali"]


def event(episode, tick, speaker, role, word_count=2):
    return {
        "campaign": 2,
        "ep_num": episode,
        "turn_index": tick,
        "speaker": speaker,
        "role": role,
        "text": "Je joue.",
        "word_count": word_count,
    }


def episode_where_dali_talks(episode="65", n_turns=80):
    # Le MJ parle un tour sur deux, puis Dali (longues répliques) et Leo (courtes)
    # alternent : Dali domine. Avec W = 75, première alerte possible au tick 75.
    events = []
    for tick in range(n_turns):
        if tick % 2 == 0:
            events.append(event(episode, tick, "MATT", "GM"))
        elif tick % 4 == 1:
            events.append(event(episode, tick, "Dali", "player", word_count=20))
        else:
            events.append(event(episode, tick, "Leo", "player", word_count=1))
    return pd.DataFrame(events)


def test_no_directive_before_the_window_is_full():
    items = replay_episode(episode_where_dali_talks(n_turns=75), players=PLAYERS)

    assert items == []


def test_directive_is_read_at_the_next_gm_turn():
    items = replay_episode(episode_where_dali_talks(), players=PLAYERS)

    assert len(items) == 1
    assert items[0]["directive"]["target"] == "Dali"
    assert items[0]["tick"] == 75
    assert items[0]["read_at"] == 76
    assert items[0]["delay"] == 1


def test_directive_without_gm_turn_after_is_not_read():
    items = replay_episode(episode_where_dali_talks(n_turns=76), players=PLAYERS)

    assert len(items) == 1
    assert items[0]["read_at"] is None
    assert items[0]["delay"] is None


def test_replay_logs_one_row_per_directive_and_per_episode():
    df = pd.concat([episode_where_dali_talks("64"), episode_where_dali_talks("65")])

    log = replay(df, players=PLAYERS)

    assert len(log) == 2
    assert list(log["ep_num"]) == ["64", "65"]
    assert set(log["signal"]) == {"domination"}


def test_replay_stops_after_limit():
    df = pd.concat([episode_where_dali_talks("64"), episode_where_dali_talks("65")])

    log = replay(df, limit=1, players=PLAYERS)

    assert list(log["ep_num"]) == ["64"]

from directive_queue import DirectiveQueue
from narrator import consume, format_directive


def directive(target="LEO"):
    return {
        "type": "shift_spotlight",
        "target": target,
        "urgency": "medium",
        "content": f"{target} n'a pas parlé depuis 47 tours.",
        "reason": {"signal": "disengagement", "score": 0.8},
    }


def test_consume_empties_the_queue_and_computes_delay():
    queue = DirectiveQueue()
    queue.push({"tick": 10, "directive": directive("LEO")})
    queue.push({"tick": 12, "directive": directive("DALI")})

    lues = consume(queue, 15)

    assert len(queue) == 0
    assert [item["delay"] for item in lues] == [5, 3]
    assert all(item["read_at"] == 15 for item in lues)


def test_consume_on_empty_queue_returns_nothing():
    assert consume(DirectiveQueue(), 15) == []


def test_format_directive_shows_the_main_fields():
    item = {"tick": 10, "read_at": 15, "delay": 5, "directive": directive()}

    texte = format_directive(item)

    assert "MEDIUM" in texte
    assert "shift_spotlight -> LEO" in texte
    assert "délai 5" in texte
    assert "LEO n'a pas parlé depuis 47 tours." in texte

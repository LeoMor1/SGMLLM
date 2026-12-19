from directive_queue import DirectiveQueue


def test_pop_returns_directives_in_order():
    queue = DirectiveQueue()

    queue.push({"target": "LEO"})
    queue.push({"target": "DALI"})

    assert len(queue) == 2
    assert queue.pop()["target"] == "LEO"
    assert queue.pop()["target"] == "DALI"


def test_pop_on_empty_queue_returns_none():
    queue = DirectiveQueue()

    assert queue.pop() is None


def test_pop_all_empties_the_queue():
    queue = DirectiveQueue()
    queue.push({"target": "LEO"})

    directives = queue.pop_all()

    assert len(directives) == 1
    assert len(queue) == 0

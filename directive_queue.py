"""File de directives (archi 2.7). En replay : une simple liste.

Nommé directive_queue.py et pas queue.py pour ne pas masquer le module
`queue` de la lib standard.
"""


class DirectiveQueue:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def push(self, directive: dict) -> None:
        self.items.append(directive)

    def pop(self) -> dict | None:
        """Plus ancienne directive, ou None si la file est vide."""
        return self.items.pop(0) if self.items else None

    def pop_all(self) -> list[dict]:
        items, self.items = self.items, []
        return items

    def __len__(self) -> int:
        return len(self.items)

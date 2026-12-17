class Policy:
    def __init__(self, threshold : float = 0.75, cooldown : int = 75) -> None:
        self.last_directive = {}
        self.persistence = {}
        self.threshold = threshold
        self.cooldown = cooldown

    def check(self, tick: int, scores : dict) -> list[dict]:
        
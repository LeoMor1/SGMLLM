class Policy:
    def __init__(self, threshold: float = 0.75, cooldown: int = 75,
                 global_cooldown: int = 0, warmup: int = 0,
                 thresholds: dict[str, float] | None = None) -> None:
        """
        threshold       : seuil par défaut, pour tous les types d'alerte
        thresholds      : seuils propres à certains types, ex. {"domination": 0.9}
        cooldown        : tours minimum entre deux directives pour un même joueur
        global_cooldown : tours minimum entre deux directives pour toute la table
        warmup          : pas d'alerte avant ce tick (fenêtre pas encore remplie)
        """
        thresholds = thresholds or {}
        if not all(0 <= t <= 1 for t in [threshold, *thresholds.values()]):
            raise ValueError("les seuils doivent être compris entre 0 et 1")
        if min(cooldown, global_cooldown, warmup) < 0:
            raise ValueError("cooldown, global_cooldown et warmup ne peuvent pas être négatifs")

        self.threshold = threshold
        self.thresholds = thresholds
        self.cooldown = cooldown
        self.global_cooldown = global_cooldown
        self.warmup = warmup
        self.last_directive: dict[str, int] = {}
        self.last_global: int | None = None
        self.persistence: dict[tuple[str, str], int] = {}

    def reset(self) -> None:
        """Réinitialise l'état avant de commencer un nouvel épisode."""
        self.last_directive.clear()
        self.last_global = None
        self.persistence.clear()

    def check(self, tick: int, scores: dict) -> list[dict]:
        if tick < self.warmup:
            return []

        candidates = []
        active_scores = set()

        for player, player_scores in scores.items():
            for alert_type, score in player_scores.items():
                key = (player, alert_type)
                active_scores.add(key)

                if score < self.thresholds.get(alert_type, self.threshold):
                    self.persistence.pop(key, None)
                    continue

                self.persistence[key] = self.persistence.get(key, 0) + 1

                last_tick = self.last_directive.get(player)
                cooldown_passed = (
                    last_tick is None or tick - last_tick >= self.cooldown
                )

                if cooldown_passed:
                    candidates.append(
                        (score, player, alert_type, self.persistence[key])
                    )

        # On oublie les scores non presents dans la verification
        for key in list(self.persistence):
            if key not in active_scores:
                del self.persistence[key]

        global_cooldown_passed = (
            self.last_global is None or tick - self.last_global >= self.global_cooldown
        )
        if not candidates or not global_cooldown_passed:
            return []

        score, player, alert_type, persistence = max(
            candidates,
            key=lambda candidate: candidate[0],
        )

        if persistence >= 5:
            urgency = "high"
        elif persistence >= 3:
            urgency = "medium"
        else:
            urgency = "low"

        self.last_directive[player] = tick
        self.last_global = tick

        return [{
            "type": alert_type,
            "target": player,
            "score": score,
            "urgency": urgency,
            "persistent_for": persistence,
        }]

SCORE_TYPES = ["disengagement", "domination", "relance"]


def scores_from_rows(rows) -> dict[str, dict[str, float]]:
    """Lignes d'un tick (sortie de diagnose) -> {joueur: {type: score}}."""
    return {
        row["player"]: {t: float(row[t]) for t in SCORE_TYPES}
        for row in rows.to_dict("records")
    }


def run_policy(sig_df, policy: Policy) -> list[dict]:
    """Rejoue la politique tick par tick sur un épisode scoré."""
    policy.reset()
    results = []

    for tick, rows in sig_df.groupby("turn_index", sort=True):
        alerts = policy.check(int(tick), scores_from_rows(rows))
        if alerts:
            results.append({"tick": int(tick), "alerts": alerts})

    return results

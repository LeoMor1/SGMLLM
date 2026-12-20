import pandas as pd

DEFAULT_WINDOW = 75
DEFAULT_N_PLAYERS = 7  # len(signals.DEFAULT_PLAYERS)


def diagnostic_v1(signals: dict, window: int | None = None, n_players: int | None = None) -> dict:
    """Seuils transparents v1. window/n_players lus dans le signal si présents (défaut 75/7)."""
    if window is None:
        window = signals.get("window", DEFAULT_WINDOW)
    if n_players is None:
        n_players = signals.get("n_players", DEFAULT_N_PLAYERS)
    # clamp à W : jamais sollicité dans la fenêtre = W, pas tout l'épisode
    silence = min(signals["silence"], window)
    solicited = min(signals["last_solicited_by_gm"], window)
    return {
        "disengagement": min(1.0, (silence + solicited) / (1.6 * window)),
        "domination":    min(1.0, signals["talk_share"] / (2.0 / n_players)),
        "relance":       min(1.0, signals["silence"] / (0.5 * window)) * (1.0 - signals["pp_interaction"]),
    }


def diagnose(sig_df: pd.DataFrame) -> pd.DataFrame:
    """diagnostic_v1 sur chaque ligne, scores en colonnes en plus."""
    scores = sig_df.apply(diagnostic_v1, axis=1, result_type="expand")
    scores.index = sig_df.index
    return pd.concat([sig_df, scores], axis=1)
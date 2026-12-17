import pandas as pd

DEFAULT_WINDOW = 75
DEFAULT_N_PLAYERS = 7  # len(signals.DEFAULT_PLAYERS)


def diagnostic_v1(signals: dict, window: int | None = None, n_players: int | None = None) -> dict:
    """Seuils transparents, calibrables à la main (README 2.3, v1).

    signals : snapshot d'un joueur (cf. signals.SignalExtractor.snapshot ou
              une ligne de signals.run_episode). Si la ligne porte les
              métadonnées "window" / "n_players", elles sont utilisées ;
              sinon on retombe sur window=75, n_players=7, ou sur les
              paramètres passés explicitement.
    """
    if window is None:
        window = signals.get("window", DEFAULT_WINDOW)
    if n_players is None:
        n_players = signals.get("n_players", DEFAULT_N_PLAYERS)
    # Compteurs clampés à la fenêtre : un joueur jamais adressé par le MJ
    # dans la fenêtre vaut W, pas "tout l'épisode" (évite la saturation).
    silence = min(signals["silence"], window)
    solicited = min(signals["last_solicited_by_gm"], window)
    return {
        "disengagement": min(1.0, (silence + solicited) / (1.6 * window)),
        "domination":    min(1.0, signals["talk_share"] / (2.0 / n_players)),
        "relance":       min(1.0, signals["silence"] / (0.5 * window)) * (1.0 - signals["pp_interaction"]),
    }


def diagnose(sig_df: pd.DataFrame) -> pd.DataFrame:
    """Applique diagnostic_v1 ligne par ligne à un DataFrame de signaux.

    Retourne le DataFrame d'entrée avec les colonnes de scores en plus.
    """
    scores = sig_df.apply(diagnostic_v1, axis=1, result_type="expand")
    scores.index = sig_df.index
    return pd.concat([sig_df, scores], axis=1)
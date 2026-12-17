"""Extracteur de signaux

Recalculé à chaque tick sur une fenêtre glissante de W tours (paramètre
`window`, à balayer par grille). Pur pandas/numpy, zéro appel réseau.

Contrat d'entrée (bus d'événements, un événement par tour) :
    {"campaign": 2, "ep_num": "65", "turn_index": 1234,
     "speaker": "SAM", "role": "player", "text": "...", "word_count": 42}

Les événements role == "other" (annonces, ANNOUNCER, CREW, invités
éphémères) ne sont pas émis sur le bus : le module n'en voit que le jeu.
Dans ce CSV, tout ce qui n'est ni le MJ ni un joueur de la table
(invités, PNJ, ALL, CREW...) est donc écarté au chargement.
"""

from __future__ import annotations

import re
import time
from collections import deque
from dataclasses import dataclass, field

import pandas as pd

# Joueurs de la table (le module ne connaît que le jeu, pas les invités).
DEFAULT_PLAYERS = ["LAURA", "SAM", "TRAVIS", "MARISHA", "TALIESIN", "LIAM", "ASHLEY"]

SIGNALS = ["talk_share", "silence", "last_solicited_by_gm", "pp_interaction"]


def load_events(csv_path: str, players: list[str] | None = None) -> pd.DataFrame:
    """Charge le CSV et n'émet que les événements du jeu (GM + joueurs)."""
    players = players or DEFAULT_PLAYERS
    df = pd.read_csv(csv_path)
    df = df[(df["role"] == "GM") | (df["speaker"].isin(players))]
    return df.sort_values(["campaign", "ep_num", "turn_index"]).reset_index(drop=True)


def iter_events(df: pd.DataFrame):
    """Itère les événements du bus, dans l'ordre chronologique."""
    for row in df.itertuples(index=False):
        yield {
            "campaign": row.campaign,
            "ep_num": row.ep_num,
            "turn_index": row.turn_index,
            "speaker": row.speaker,
            "role": row.role,
            "text": row.text,
            "word_count": row.word_count,
        }


@dataclass
class SignalExtractor:
    """Extracteur en ligne : push() un événement par tick, snapshot() l'état."""

    window: int = 75
    players: list[str] = field(default_factory=lambda: list(DEFAULT_PLAYERS))

    def __post_init__(self):
        self._buf: deque[dict] = deque(maxlen=self.window)
        self._tick: int = -1
        self._episode: tuple | None = None
        # Dernier tour où le joueur a parlé / où le MJ l'a adressé (cumulatif).
        self._last_turn: dict[str, int] = {}
        self._last_gm_solicit: dict[str, int] = {}
        names = "|".join(re.escape(p) for p in self.players)
        self._name_re = re.compile(rf"\b({names})\b", re.IGNORECASE)

    def push(self, event: dict) -> None:
        """Un tick du bus. Reset la fenêtre si on change d'épisode."""
        ep = (event["campaign"], event["ep_num"])
        if ep != self._episode:
            self._episode = ep
            self._buf.clear()
            self._last_turn.clear()
            self._last_gm_solicit.clear()
            self._tick = -1
        self._tick = event["turn_index"]
        self._buf.append(event)
        if event["role"] == "player" and event["speaker"] in self.players:
            self._last_turn[event["speaker"]] = event["turn_index"]
        elif event["role"] == "GM":
            mentioned = {m.upper() for m in self._name_re.findall(event["text"])}
            for p in mentioned:
                if p in self.players:
                    self._last_gm_solicit[p] = event["turn_index"]

    def snapshot(self) -> dict[str, dict[str, float]]:
        """Signaux de base, par joueur, sur la fenêtre courante."""
        buf = list(self._buf)
        total_words = sum(e["word_count"] for e in buf if e["role"] == "player")
        out: dict[str, dict[str, float]] = {}
        for p in self.players:
            turns = [e for e in buf if e["speaker"] == p]
            words = sum(e["word_count"] for e in turns)
            # Tours du joueur qui interpellent un autre joueur.
            others = [q for q in self.players if q != p]
            others_re = re.compile(
                rf"\b({'|'.join(re.escape(q) for q in others)})\b", re.IGNORECASE
            )
            pp = sum(1 for e in turns if others_re.search(e["text"]))
            last = self._last_turn.get(p, -1)
            last_gm = self._last_gm_solicit.get(p, -1)
            out[p] = {
                "talk_share": words / total_words if total_words > 0 else 0.0,
                "silence": self._tick - last,
                "last_solicited_by_gm": self._tick - last_gm,
                "pp_interaction": pp / len(turns) if turns else 0.0,
                "emotion_trend": None,  # option : BERT/GoEmotions, hors-ligne ici
            }
        return out


def run_episode(df_ep: pd.DataFrame, window: int = 75,
                players: list[str] | None = None) -> pd.DataFrame:
    """Rejoue un épisode tour par tour et journalise les signaux à chaque tick.

    Retourne un DataFrame long : une ligne par (turn_index, joueur).
    """
    players = players or DEFAULT_PLAYERS
    ext = SignalExtractor(window=window, players=players)
    rows = []
    for event in iter_events(df_ep):
        ext.push(event)
        snap = ext.snapshot()
        for p, sig in snap.items():
            rows.append({"turn_index": event["turn_index"], "player": p, **sig})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    df = load_events("cc3/data/cr_turns.csv")
    ep = df[(df["campaign"] == 2) & (df["ep_num"] == 65)]
    t0 = time.perf_counter()
    sig = run_episode(ep, window=75)
    dt = time.perf_counter() - t0
    print(f"episode C2E65 : {ep['turn_index'].max() + 1} tours, "
          f"{len(sig)} lignes en {dt:.2f}s ({dt / (ep['turn_index'].max() + 1) * 1e6:.0f} µs/tick)")
    last = sig[sig["turn_index"] == sig["turn_index"].max()]
    print(last.to_string(index=False))

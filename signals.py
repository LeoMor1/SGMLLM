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

# Personnage joué par chaque joueur selon la campagne : dans les transcriptions,
# on s'adresse aux autres par nom de personnage, pas par prénom.
CHARACTERS = {
    1: {"LAURA": ["VEX"], "SAM": ["SCANLAN"], "TRAVIS": ["GROG"],
        "MARISHA": ["KEYLETH"], "TALIESIN": ["PERCY"], "LIAM": ["VAX"], "ASHLEY": ["PIKE"]},
    2: {"LAURA": ["JESTER"], "LIAM": ["CALEB"], "SAM": ["NOTT"],
        "ASHLEY": ["YASHA"], "TRAVIS": ["FJORD"], "MARISHA": ["BEAU"], "TALIESIN": ["CADUCEUS"]},
    3: {"LAURA": ["IMOGEN"], "SAM": ["FCG"], "TRAVIS": ["BERTRAND"],
        "MARISHA": ["FEARNE"], "TALIESIN": ["ASHTON"], "LIAM": ["ORYM"], "ASHLEY": ["LAUDNA"]},
}

SIGNALS = ["talk_share", "silence", "last_solicited_by_gm", "pp_interaction"]


def load_events(csv_path: str, players: list[str] | None = None) -> pd.DataFrame:
    """Charge le CSV et n'émet que les événements du jeu (GM + joueurs)."""
    players = players or DEFAULT_PLAYERS
    # ep_num en texte : certains épisodes sont numérotés "115.10", "141.015"...
    df = pd.read_csv(csv_path, dtype={"ep_num": str})
    df = df[(df["role"] == "GM") | (df["speaker"].isin(players))]
    # Tri numérique des épisodes (2 avant 10), même si ep_num est du texte.
    df = df.sort_values(["campaign", "ep_num", "turn_index"],
                        key=lambda col: col.astype(float) if col.name == "ep_num" else col)
    return df.reset_index(drop=True)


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
    aliases: dict[str, list[str]] = field(default_factory=dict)  # joueur -> noms de perso

    def __post_init__(self):
        self._buf: deque[dict] = deque(maxlen=self.window)
        self._tick: int = -1
        self._episode: tuple | None = None
        self._prev: dict | None = None
        # Dernier tour où le joueur a parlé / où le MJ l'a adressé (cumulatif).
        self._last_turn: dict[str, int] = {}
        self._last_gm_solicit: dict[str, int] = {}
        # Jetons identifiant chaque joueur : prénom + noms de personnage.
        self._tokens = {p: [p] + list(self.aliases.get(p, [])) for p in self.players}
        self._token_to_player = {t.upper(): p for p, ts in self._tokens.items() for t in ts}
        all_tokens = [t for ts in self._tokens.values() for t in ts]
        self._name_re = re.compile(rf"\b({'|'.join(re.escape(t) for t in all_tokens)})\b", re.IGNORECASE)
        # Regex "interpelle un autre joueur" par joueur.
        self._pp_re = {
            p: re.compile(rf"\b({'|'.join(re.escape(t) for q in self.players if q != p for t in self._tokens[q])})\b",
                          re.IGNORECASE)
            for p in self.players
        }

    def push(self, event: dict) -> None:
        """Un tick du bus. Reset la fenêtre si on change d'épisode."""
        ep = (event["campaign"], event["ep_num"])
        if ep != self._episode:
            self._episode = ep
            self._buf.clear()
            self._last_turn.clear()
            self._last_gm_solicit.clear()
            self._tick = -1
            self._prev = None
        self._tick = event["turn_index"]
        self._buf.append(event)
        if event["role"] == "player" and event["speaker"] in self.players:
            self._last_turn[event["speaker"]] = event["turn_index"]
            # Paire adjacente : le MJ s'adresse à qui parle juste après lui.
            if self._prev is not None and self._prev["role"] == "GM":
                self._last_gm_solicit[event["speaker"]] = self._prev["turn_index"]
        elif event["role"] == "GM":
            # Bonus : le MJ nomme explicitement le joueur (prénom ou perso).
            for tok in self._name_re.findall(event["text"]):
                p = self._token_to_player.get(tok.upper())
                if p is not None:
                    self._last_gm_solicit[p] = event["turn_index"]
        self._prev = event

    def snapshot(self) -> dict[str, dict[str, float]]:
        """Signaux de base, par joueur, sur la fenêtre courante."""
        buf = list(self._buf)
        total_words = sum(e["word_count"] for e in buf if e["role"] == "player")
        out: dict[str, dict[str, float]] = {}
        for p in self.players:
            turns = [e for e in buf if e["speaker"] == p]
            words = sum(e["word_count"] for e in turns)
            # Tours du joueur qui interpellent un autre joueur (prénom ou perso).
            pp = sum(1 for e in turns if self._pp_re[p].search(e["text"]))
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
    campaign = int(df_ep["campaign"].iloc[0])
    ep_num = df_ep["ep_num"].iloc[0]
    aliases = CHARACTERS.get(campaign, {})
    ext = SignalExtractor(window=window, players=players, aliases=aliases)
    rows = []
    for event in iter_events(df_ep):
        ext.push(event)
        snap = ext.snapshot()
        for p, sig in snap.items():
            rows.append({"campaign": campaign, "ep_num": ep_num,
                         "turn_index": event["turn_index"], "player": p,
                         "window": window, "n_players": len(players), **sig})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    df = load_events("data/cr_turns.csv")
    ep = df[(df["campaign"] == 2) & (df["ep_num"] == 65)]
    t0 = time.perf_counter()
    sig = run_episode(ep, window=75)
    dt = time.perf_counter() - t0
    print(f"episode C2E65 : {ep['turn_index'].max() + 1} tours, "
          f"{len(sig)} lignes en {dt:.2f}s ({dt / (ep['turn_index'].max() + 1) * 1e6:.0f} µs/tick)")
    last = sig[sig["turn_index"] == sig["turn_index"].max()]
    print(last.to_string(index=False))

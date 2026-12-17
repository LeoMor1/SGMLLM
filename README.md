# CC3 — SGMLLM : état du projet et choix réalisés

Spec d'architecture : `archi.md`. Données : `data/cr_turns.csv` (342 épisodes Critical Role, ~1,05 M tours, 3 campagnes).

## Modules implémentés

| Fichier | Rôle | État |
| --- | --- | --- |
| `get_dataset.py` | Extraction du corpus HF (`chargoddard/cr-transcripts`) vers `data/cr_turns.csv` | fait |
| `signals.py` | Extracteur de signaux (archi 2.2) : fenêtre glissante, `push`/`snapshot`, `run_episode` | fait |
| `diagnostic.py` | Scores v1 (archi 2.3) : `diagnostic_v1`, `diagnose` | fait |
| `reporter.py` | Compte rendu JSON (archi 2.5) : `build_report`, `report_for_tick`, `to_json` | fait |
| `policy.py` | Politique de déclenchement (archi 2.4) | squelette (seuils + cooldown + persistence, sans logique) |
| `main.py` | Démo : rejoue C2E65, affiche signaux + scores du dernier tour | fait |
| `intervention/`, `queue.py`, `narrator.py`, `replay.py`, `evaluate.py` | Couche action + évaluation | à faire |

## Choix réalisés (et pourquoi)

- **Table = 7 joueurs de la distribution officielle** (`DEFAULT_PLAYERS`), MJ = MATT. Tout le reste (invités, PNJ, `ALL`, `CREW`, `ANNOUNCER`...) est filtré au chargement : équivalent du `role == "other"` de la spec, car dans ce CSV les invités sont étiquetés `player`.
- **`last_solicited_by_gm` par paire adjacente** (le MJ s'adresse à qui parle juste après lui), et non par nom dans le texte : le MJ ne cite quasiment jamais les prénoms dans les transcriptions (0-1 fois sur 676 tours GM). La mention explicite du nom reste un bonus.
- **Alias de personnages par campagne** (`CHARACTERS`) : on s'adresse aux autres joueurs par nom de perso ("Vax", "Jester"...), pas par prénom. Utilisé pour `pp_interaction` et la sollicitation MJ. Sans ça, `pp_interaction` était à 0.0 partout.
- **`disengagement` lissé et clampé** : `min(1, (min(silence,W) + min(last_solicited_by_gm,W)) / (1.6*W))`. Le clamp à `W` évite qu'un joueur jamais sollicité sature le score à 1.0 ; la moyenne lisse mieux que le `max`.
- **Métadonnées embarquées dans chaque ligne de signal** (`window`, `n_players`, `campaign`, `ep_num`) : `diagnostic_v1(signals)` suffit, sans repasser les paramètres (défauts 75/7 sinon).
- **Fenêtre par défaut `W = 75`** (plage 50-100 de la spec).

## Résultats mesurés (C2E65, W=75)

- ~95 µs/tick pour signaux+diagnostic (dans l'ordre de grandeur "~µs à ~ms" de l'archi).
- Scores bien répartis dans [0, 1] ; ASHLEY sort le plus en `disengagement` (0.70 au dernier tour, `last_solicited_by_gm` moyen 86 ticks vs 26-43 pour les autres, `silence` moyen 44 tours) — lecture : MJ l'adresse moins, elle participe moins. À confirmer en agrégeant sur les 342 épisodes.
- Premier compte rendu JSON émis sur alerte `disengagement >= 0.75` : tick 44, cible ASHLEY, schéma conforme à l'archi 2.5.

## Reste à faire

- `policy.py` : logique d'alerte réelle (seuil, cooldown, urgence/persistance).
- Couche action : `intervention/` (LLM + fallback templates), `queue.py`, `narrator.py`.
- `replay.py` / `evaluate.py` : rejouage multi-épisodes, métriques vs fenêtres annotées.
- Diagnostic v2 (régression logistique) et signal `emotion_trend` (BERT/GoEmotions) : ablations prévues par l'archi.

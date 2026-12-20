# CC3 — SGMLLM : état du projet et choix réalisés

Spec d'architecture : `archi.md`. Données : `data/cr_turns.csv` (342 épisodes Critical Role, ~1,05 M tours, 3 campagnes).

## Mise en route

```bash
cd /home/leolienne/Projects/univ/llm
uv sync                                  # dépendances (dont litellm, python-dotenv)
cp cc3/.env.example cc3/.env             # puis remplir la clé API
uv run pytest                            # 47 tests, depuis la racine (config pyproject.toml)
```

La clé API se met dans `cc3/.env` (chargé automatiquement par `intervention/llm.py`, ignoré par git) ou en variable d'environnement (`MISTRAL_API_KEY`, `OPENAI_API_KEY`... selon le modèle litellm choisi).

## La boucle, de bout en bout

```
cr_turns.csv → signals.run_episode → diagnostic.diagnose → policy.run_policy
            → reporter.report_for_tick → intervention.llm.directive_from_report
            → directive_queue → narrator.consume (le MJ lit à chacun de ses tours)
```

- **Démo complète** : `cd cc3 && ../.venv/bin/python main.py` — rejoue C2E65 (110 directives lues, délai moyen ~4 tours) puis affiche la boucle classique sur la première alerte : diagnostic → compte rendu → LLM → recommandation pour le MJ.
- **Replay hors-ligne (templates, zéro appel réseau)** :
  ```bash
  ../.venv/bin/python replay.py --limit 5     # 5 premiers épisodes
  ../.venv/bin/python replay.py --global-cooldown 40 --domination 0.95
  ```
  Écrit `data/replay_log.csv` (une ligne par directive : tick, read_at, delay, type, cible, signal, score, texte).
- **Avec le LLM** : `main.py` le fait déjà via `intervention.llm` ; dans `replay.py`, remplacer l'import templates par `from intervention.llm import directive_from_report`. Changer de modèle = paramètre `model` (défaut `mistral/mistral-small-latest`) + clé d'env correspondante.

## Modules implémentés

| Fichier | Rôle | État |
| --- | --- | --- |
| `get_dataset.py` | Extraction du corpus HF vers `data/cr_turns.csv` | fait |
| `signals.py` | Extracteur de signaux (archi 2.2) : fenêtre glissante, `push`/`snapshot`, `run_episode` | fait |
| `diagnostic.py` | Scores v1 (archi 2.3) : `diagnostic_v1`, `diagnose` | fait |
| `policy.py` | Politique de déclenchement (archi 2.4) : `Policy`, `run_policy` | fait |
| `reporter.py` | Compte rendu JSON (archi 2.5) : `build_report`, `report_for_tick`, `to_json` | fait |
| `intervention/base.py` + `templates.py` | Format de directive + fallback hors-ligne (tests, secours, ablation) | fait |
| `intervention/llm.py` | LLM d'intervention via **litellm** (tout fournisseur via `model`), sortie JSON contrainte, `.env` auto | fait |
| `directive_queue.py` | File de directives (archi 2.7), liste en replay | fait |
| `narrator.py` | Consommateur MJ humain : lit la file à ses tours, affiche le détail complet, mesure le délai | fait |
| `replay.py` | Rejoue les épisodes tour par tour, journalise les directives en CSV | fait |
| `main.py` | Démo : replay C2E65 + boucle classique diagnostic → LLM → MJ | fait |
| `tests/` | 50 tests pytest (LLM bouchonné) | fait |
| `evaluate.py` | Évaluation (archi 2.8) : stats du journal, équilibre du temps de parole, précision/rappel si annotations | fait |

## Choix réalisés (et pourquoi)

- **Table = 7 joueurs officiels** (`DEFAULT_PLAYERS`), MJ = MATT ; le reste (invités, PNJ, `ALL`, `CREW`...) est filtré au chargement (`load_events`).
- **`last_solicited_by_gm` par paire adjacente** (le MJ s'adresse à qui parle juste après lui) + mention du nom en bonus : le MJ ne cite quasiment jamais les prénoms (0-1 fois / 676 tours GM).
- **Alias de personnages par campagne** (`CHARACTERS`) pour `pp_interaction` et la sollicitation MJ : on s'appelle par nom de perso, pas par prénom (sinon `pp_interaction` = 0.0 partout).
- **`disengagement` lissé et clampé** : `min(1, (min(silence,W) + min(last_solicited_by_gm,W)) / (1.6*W))`.
- **Métadonnées embarquées dans chaque signal** (`window`, `n_players`, `campaign`, `ep_num`) : `diagnostic_v1(signals)` suffit (défauts 75/7).
- **`W = 75`** par défaut.
- **Politique** : une alerte max par tick (score max hors cooldown) ; en replay `warmup = W`, `global_cooldown = 20`, seuil `domination` à 0.9 (178 → 110 directives sur C2E65). `persistent_for` = ticks consécutifs au-dessus du seuil.
- **`directive_queue.py` plutôt que `queue.py`** (évite de masquer le module stdlib). **Le MJ lit la file à chacun de ses tours GM**.
- **litellm comme unique backend LLM** ; `content` = **recommandation d'action pour le MJ** (quoi faire, quelle question poser, quel PNJ impliquer), pas un texte de narration à lire tel quel — le MJ reste l'auteur de sa narration. `templates.py` reste le fallback hors-ligne / baseline d'ablation.
- **`format_directive`** affiche le détail complet : urgence, type, cible, ticks émission/lecture, délai, signal+score, recommandation.

## Tests

```bash
uv run pytest        # depuis la racine du projet (testpaths + pythonpath = ["cc3"] dans pyproject.toml)
```

## Résultats mesurés (C2E65, W=75)

- ~95 µs/tick pour signaux+diagnostic.
- Scores bien répartis dans [0, 1] ; ASHLEY la plus en `disengagement` (0.70 au dernier tour ; `last_solicited_by_gm` moyen 86 vs 26-43 ; `silence` moyen 44 tours) — à confirmer sur les 342 épisodes.
- Boucle LLM en live (tick 75, alerte LAURA) : recommandation ancrée dans le contexte, ex. « Introduire un élément de tension ou de mystère lié à l'enquête en cours... ».

## Évaluation

```bash
../.venv/bin/python replay.py --limit 10 --out data/replay_log.csv   # journal de directives
../.venv/bin/python evaluate.py --log data/replay_log.csv --csv data/cr_turns.csv --limit 10 --out data/eval_report.json
# avec fenêtres annotées (campaign,ep_num,start_tick,end_tick,signal) :
../.venv/bin/python evaluate.py --log data/replay_log.csv --annotations data/annotations.csv
```

Produit : volumes par signal/urgence/cible, délai émission→lecture, directives jamais lues, `talk_share` de la cible dans la fenêtre d'alerte vs sa moyenne d'épisode, et précision/rappel/délai de détection par classe si annotations fournies. Sur 3 épisodes : 359 directives, délai moyen 3.3 tours, ratio talk_share moyen des alertes `domination` = 1.84× la moyenne de la cible (cohérent avec le seuil à 0.9).

## Reste à faire

- Annotations des fenêtres + évaluation humaine des directives (Likert), ablation LLM vs templates.
- **Diagnostic v2** (régression logistique, même interface que v1) : comparaison v1 vs v2.
- **`emotion_trend`** (BERT/GoEmotions, archi 7.1) : ablation avec/sans.
- Optionnel : narrateur agent LLM (7.3), compte rendu en langage naturel (7.2), tableau de bord MJ (7.4).

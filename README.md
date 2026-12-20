# CC3 — SGMLLM : état du projet et choix réalisés

Spec d'architecture : `archi.md`. Données : `data/cr_turns.csv` (342 épisodes Critical Role, ~1,05 M tours, 3 campagnes).

- [lien rapport](https://www.overleaf.com/project/6b2828b65f850f8dff669aa9)
- [lien video de demo](https://www.youtube.com/watch?v=oHHfLEd44PA)

## Mise en route

```bash
# 1. Dépendances (pandas, litellm, huggingface-hub, python-dotenv...)
cd /home/leolienne/Projects/univ/llm     # racine du projet
uv sync

# 2. Télécharger le corpus — le dossier data/ est ignoré par git,
#    il faut donc le générer après un clone frais (connexion internet requise :
#    télécharge le parquet HF chargoddard/cr-transcripts)
cd cc3
../.venv/bin/python get_dataset.py       # écrit data/cr_turns.csv
                                          # (342 épisodes, ~1 M tours, 3 campagnes)

# 3. Clé API pour les directives LLM (sinon : main.py --no-llm, secours templates)
cp .env.example .env                     # puis remplir MISTRAL_API_KEY

# 4. (optionnel) Vérifier l'installation
cd .. && uv run pytest                   # 51 tests

# 5. Lancer la démo
cd cc3
../.venv/bin/python main.py
# ou depuis la racine du projet :
# .venv/bin/python cc3/main.py --start 60 --episodes 10 --per-episode 3
```

La clé API se met dans `cc3/.env` (chargé automatiquement par `intervention/llm.py`, ignoré par git) ou en variable d'environnement (`MISTRAL_API_KEY`, `OPENAI_API_KEY`... selon le modèle litellm choisi). `get_dataset.py` s'exécute depuis `cc3/` (chemin relatif `data/cr_turns.csv`) ; `main.py` résout ses chemins via `__file__` et fonctionne depuis n'importe où.

## La boucle, de bout en bout

```
cr_turns.csv → signals.run_episode → diagnostic.diagnose → policy.run_policy
            → reporter.report_for_tick → intervention.llm.directive_from_report
            → directive_queue → narrator.consume (le MJ lit à chacun de ses tours)
```

- **Démo multi-épisodes (pour vidéo)** : `cd cc3 && ../.venv/bin/python main.py` — rejoue N épisodes d'une campagne et affiche, pour les premières alertes de chaque épisode, le contexte de la scène (derniers tours) puis la directive LLM : on voit que la recommandation est ancrée dans le contexte de chaque partie. Options : `--campaign`, `--start` (sauter les épisodes d'introduction), `--episodes`, `--per-episode`, `--pause`, `--no-llm`, `--model`.
- **Replay hors-ligne (templates, zéro appel réseau)** :
  ```bash
  ../.venv/bin/python replay.py --limit 5     # 5 premiers épisodes
  ../.venv/bin/python replay.py --global-cooldown 40 --domination 0.95
  ```
  Écrit `data/replay_log.csv` (une ligne par directive : tick, read_at, delay, type, cible, signal, score, texte).
- **Avec le LLM** : `main.py` appelle `intervention.llm` par défaut ; dans `replay.py`, utiliser `--backend llm` (défaut `templates`). Changer de modèle = paramètre `model` / `--model` (défaut `mistral/mistral-small-latest`) + clé d'env correspondante. Le prompt système est en anglais et `content` est rédigé dans la langue du contexte (détectée par `_context_language`) : anglais pour ce corpus.

## Arguments des scripts

### `main.py` (démo)

| Argument | Défaut | Rôle |
| --- | --- | --- |
| `--campaign` | `2` | campagne replayée (1, 2 ou 3) |
| `--start` | `0` | nb d'épisodes sautés en début de campagne — les premiers épisodes sont des présentations de personnages, pauvres en contexte narratif |
| `--episodes` | `10` | nb d'épisodes replayés |
| `--per-episode` | `3` | nb de directives LLM affichées par épisode (chaque directive = 1 appel API, 1-4 s) |
| `--window` | `75` | taille de la fenêtre glissante `W` (en tours) |
| `--pause` | `1.0` | pause en secondes entre les épisodes (utile pour filmer) |
| `--no-llm` | désactivé | pas d'appel API : secours templates hors-ligne (gratuit, sans clé) |
| `--model` | `mistral/mistral-small-latest` | modèle litellm, tout fournisseur (`openai/...`, `anthropic/...`...) |

### `replay.py` (journal de directives)

| Argument | Défaut | Rôle |
| --- | --- | --- |
| `--csv` | `data/cr_turns.csv` | corpus d'entrée |
| `--out` | `data/replay_log.csv` | CSV de sortie : une ligne par directive (tick, read_at, delay, type, cible, signal, score, texte) |
| `--limit` | tous | nb d'épisodes replayés |
| `--window` | `75` | taille de la fenêtre glissante `W` |
| `--threshold` | `0.75` | seuil d'alerte par défaut (scores au-dessus → alerte) |
| `--cooldown` | `75` | cooldown par joueur : une directive max tous les N tours pour un même joueur |
| `--global-cooldown` | `20` | cooldown table : une directive max tous les N tours pour toute la table |
| `--domination` | `0.9` | seuil propre à `domination` (~26 % de la parole à 7 joueurs) |
| `--backend` | `templates` | `templates` (gabarits, hors-ligne, gratuit) ou `llm` (appels API) |
| `--model` | `mistral/mistral-small-latest` | modèle litellm si `--backend llm` |

### `evaluate.py` (métriques)

| Argument | Défaut | Rôle |
| --- | --- | --- |
| `--log` | `data/replay_log.csv` | journal de directives à analyser |
| `--csv` | — | `cr_turns.csv`, requis pour le calcul d'équilibre du temps de parole (`talk_share_balance`) |
| `--limit` | — | nb d'épisodes à considérer pour `talk_share_balance` |
| `--annotations` | — | CSV de fenêtres annotées (`campaign,ep_num,start_tick,end_tick,signal`) : active précision/rappel/délai de détection par classe |
| `--out` | — | écrit le rapport JSON dans ce fichier (sinon il est seulement affiché à l'écran) |

## Modules implémentés

| Fichier | Rôle | État |
| --- | --- | --- |
| `get_dataset.py` | Extraction du corpus HF vers `data/cr_turns.csv` | fait |
| `signals.py` | Extracteur de signaux (archi 2.2) : fenêtre glissante, `push`/`snapshot`, `run_episode` | fait |
| `diagnostic.py` | Scores v1 (archi 2.3) : `diagnostic_v1`, `diagnose` | fait |
| `policy.py` | Politique de déclenchement (archi 2.4) : `Policy`, `run_policy` | fait |
| `reporter.py` | Compte rendu JSON (archi 2.5) : `build_report`, `report_for_tick`, `to_json` | fait |
| `intervention/base.py` + `templates.py` | Format de directive + fallback hors-ligne (tests, secours, ablation) | fait |
| `intervention/llm.py` | LLM d'intervention via **litellm** (tout fournisseur via `model`), sortie JSON contrainte, `.env` auto, prompt EN + langue du contexte | fait |
| `directive_queue.py` | File de directives (archi 2.7), liste en replay | fait |
| `narrator.py` | Consommateur MJ humain : lit la file à ses tours, affiche le détail complet, mesure le délai | fait |
| `replay.py` | Rejoue les épisodes tour par tour, journalise les directives en CSV | fait |
| `main.py` | Démo multi-épisodes : contexte de scène + directives LLM ancrées (pour vidéo) | fait |
| `tests/` | 51 tests pytest (LLM bouchonné) | fait |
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
- **Langue des recommandations** : prompt système en anglais ; `content` est rédigé dans la langue du contexte, détectée par `_context_language` (heuristique stopwords EN/FR, anglais par défaut) et injectée explicitement dans le message utilisateur — une consigne implicite ne suffisait pas avec un petit modèle.
- **`format_directive`** affiche le détail complet : urgence, type, cible, ticks émission/lecture, délai, signal+score, recommandation.

## Tests

```bash
uv run pytest        # depuis la racine du projet (testpaths + pythonpath = ["cc3"] dans pyproject.toml)
```

## Résultats mesurés (C2E65, W=75)

- ~95 µs/tick pour les signaux seuls, ~200 µs/tour avec le diagnostic (mesuré sur C2E65, 2428 tours en ~0,5 s).
- Scores bien répartis dans [0, 1] ; ASHLEY la plus en `disengagement` (0.70 au dernier tour ; `last_solicited_by_gm` moyen 86 vs 26-43 ; `silence` moyen 44 tours) — à confirmer sur les 342 épisodes.
- Boucle LLM en live : recommandation ancrée dans le contexte et rédigée dans la langue de celui-ci (anglais pour ce corpus), ex. « Pose a direct question to Travis about their observations or plans regarding the Bright Queenie's return... » (C2E63).

## Évaluation

```bash
../.venv/bin/python replay.py --limit 10 --out data/replay_log.csv   # journal de directives
../.venv/bin/python evaluate.py --log data/replay_log.csv --csv data/cr_turns.csv --limit 10 --out data/eval_report.json
# avec fenêtres annotées (campaign,ep_num,start_tick,end_tick,signal) :
../.venv/bin/python evaluate.py --log data/replay_log.csv --annotations data/annotations.csv
```

Produit : volumes par signal/urgence/cible, délai émission→lecture, directives jamais lues, `talk_share` de la cible dans la fenêtre d'alerte vs sa moyenne d'épisode, et précision/rappel/délai de détection par classe si annotations fournies. Sur 10 épisodes (campagne 1, `data/eval_report.json`) : 1214 directives, délai moyen 2,96 tours (médiane 1), ratios `talk_share` moyens des alertes : domination 1,88×, relance 0,66×, désengagement 0,50× la moyenne de la cible (cohérents avec les seuils).

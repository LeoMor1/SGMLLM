# SGMLLM : architecture détaillée

Module d'extension social asynchrone, greffable sur tout MJ IA multi-agents ou sur une table à MJ humain. Deux LLM dans la boucle (intervention + narrateur), une couche perception déterministe, aucune directive bloquante.

## 1. Vue d'ensemble

```mermaid
flowchart LR
    subgraph SRC["Source de jeu"]
        REPLAY["Replay corpus<br>342 épisodes Critical Role"]
        LIVE["Table réelle<br>(client, plus tard)"]
    end
    BUS["Bus d'événements<br>{speaker, text, word_count, turn_index}"]
    subgraph P["Couche perception (objectif 1)"]
        SIG["Extracteur de signaux<br>fenêtre glissante 50-100 tours"]
        DIAG["Diagnostic<br>scores par joueur"]
        POL["Politique<br>seuils + cooldown"]
    end
    subgraph A["Couche action (objectif 2)"]
        CR["Compte rendu<br>JSON état social + contexte"]
        LLM1["LLM d'intervention<br>Mistral API, sortie contrainte"]
        FB["Fallback templates<br>(hors-ligne, tests)"]
    end
    QUEUE["File de directives<br>asynchrone, non bloquante"]
    subgraph CONS["Consommateurs"]
        LLM2["LLM MJ / Narrateur<br>(pile multi-agents)"]
        HUMAN["MJ humain<br>(tableau de bord)"]
    end
    EVAL["Évaluateur replay<br>métriques + annotations"]
    REPLAY --> BUS
    LIVE --> BUS
    BUS --> SIG
    SIG --> DIAG
    DIAG --> POL
    POL -->|"seuil dépassé"| CR
    BUS -.->|"10-15 derniers tours"| CR
    CR --> LLM1
    CR --> FB
    LLM1 --> QUEUE
    FB --> QUEUE
    QUEUE --> LLM2
    QUEUE --> HUMAN
    DIAG --> EVAL
    QUEUE --> EVAL
```

Le flux principal va de gauche à droite : chaque tour émis sur le bus met à jour les signaux ; quand la politique décide d'intervenir, un compte rendu est composé, le LLM d'intervention rédige la directive, elle part dans la file, et le MJ la consomme quand il le veut. Le pointillé représente le contexte conversationnel qui accompagne le compte rendu. La narration n'attend jamais le module : c'est la propriété "latence nulle" du CC1, vraie par construction.

## 2. Les étages un par un

### 2.1 Bus d'événements

Le module ne connaît rien du jeu : il consomme un flux chronodaté. En replay, l'horloge est l'index de tour (temps discret). Contrat d'entrée, un événement par tour :

```json
{"campaign": 2, "ep_num": "65", "turn_index": 1234,
 "speaker": "SAM", "role": "player", "text": "...", "word_count": 42}
```

Les événements `role == "other"` (annonces, ANNOUNCER, CREW, invités éphémères) ne sont pas émis sur le bus : le module n'en voit que le jeu.

> **Implémentation (cc3)** : dans `data/cr_turns.csv` les invités sont étiquetés `player` ; le filtrage se fait donc au chargement (`signals.load_events`) : on ne garde que le MJ (MATT) + les 7 joueurs de la distribution officielle (`DEFAULT_PLAYERS`).

### 2.2 Extracteur de signaux

Recalculé à chaque tick sur une fenêtre de 50-100 tours (paramètre `W`, à balayer par grille). Signaux de base, par joueur :


| Signal                   | Définition                                                      | Cible         |
| ------------------------ | --------------------------------------------------------------- | ------------- |
| `talk_share`             | mots du joueur / mots des joueurs dans la fenêtre               | domination    |
| `silence`                | tours depuis la dernière parole du joueur                       | désengagement |
| `last_solicited_by_gm`   | tours depuis que le MJ a adressé le joueur                      | désengagement |
| `pp_interaction`         | tours du joueur qui interpellent un autre joueur / ses tours    | opportunité   |
| `emotion_trend` (option) | trajectoire d'émotion des répliques du joueur (BERT/GoEmotions) | signal faible |

> **Implémentation (cc3/signals.py)** : `last_solicited_by_gm` est détecté par **paire adjacente** (le MJ s'adresse à qui parle juste après lui) + mention explicite du nom en bonus — le MJ ne cite quasiment jamais les prénoms dans les transcriptions. `pp_interaction` et la sollicitation MJ utilisent les **alias de personnages par campagne** (`CHARACTERS`, ex. VAX, JESTER) : sans alias, `pp_interaction` vaut 0.0 partout. Chaque ligne de signal embarque les métadonnées `window`, `n_players`, `campaign`, `ep_num`. Coût mesuré : ~95 µs/tick sur C2E65.

Coût : pur pandas/numpy, microsecondes par tick, zéro appel réseau. C'est l'argument "module léger" du CC1.

### 2.3 Diagnostic (scores continus)

Pas une étiquette binaire, trois scores par joueur, bornés 0-1 :

- `disengagement = f(silence, last_solicited_by_gm)` — normaliser par la taille de la fenêtre
- `domination = g(talk_share)` — relatif à la part équitable attendue (1 / nb joueurs)
- `relance = h(pp_interaction, silence)` — opportunité de provoquer une interaction

Version v1 : fonctions à seuils transparentes (ex. `disengagement = min(1, silence / (0.8 * W))`). Version v2 : régression logistique entraînée sur l'échantillon annoté. Les deux sont évaluées l'une contre l'autre : c'est une mini-comparaison de plus.

> **Implémentation (cc3/diagnostic.py, v1)** : `disengagement = min(1, (min(silence, W) + min(last_solicited_by_gm, W)) / (1.6 * W))` — moyenne lissée des deux compteurs, clampés à `W` pour éviter la saturation quand le MJ n'a jamais adressé le joueur. `domination = min(1, talk_share / (2 / n_players))`, `relance = min(1, silence / (0.5 * W)) * (1 - pp_interaction)`. `window`/`n_players` sont lus dans le signal lui-même si présents (défaut 75/7).

### 2.4 Politique de déclenchement

C'est elle qui décide *quand* alerter, indépendamment des scores : un score au-dessus du seuil crée une alerte ; le `cooldown` (une directive par joueur au minimum tous les `N` tours, ex. 75) empêche le spam ; l'`urgency` monte avec la persistance de l'alerte (combien de fenêtres consécutives au-dessus du seuil). La précision et le throttling priment sur le rappel maximal : une intervention toutes les trente secondes rend le module rejetable même si chaque intervention est bonne.

> **Implémentation (cc3/policy.py)** : `Policy(threshold=0.75, cooldown=75)`, `check(tick, scores)` renvoie au plus une alerte par tick (score max parmi les joueurs hors cooldown). `persistent_for` = ticks consécutifs au-dessus du seuil (`low` < 3 ≤ `medium` < 5 ≤ `high`). `run_policy(sig_df, policy)` rejoue un épisode scoré et fait le `reset()`. Options : `thresholds` (seuil par type), `global_cooldown` (une directive max tous les N tours pour la table), `warmup` (pas d'alerte avant que la fenêtre soit remplie). Réglages du replay : `warmup = W`, `global_cooldown = 20`, `domination` à 0.9.

### 2.5 Compte rendu (JSON structuré)

Émis seulement sur alerte. C'est l'interface entre les deux couches : un état, pas de la prose.

```json
{
  "tick": 1234,
  "window": 75,
  "table": {"campaign": 2, "ep_num": "65", "n_players": 7},
  "players": [
    {"id": "SAM", "talk_share": 0.08, "silence": 47,
     "last_solicited_by_gm": 52, "disengagement": 0.81},
    {"id": "LAURA", "talk_share": 0.31, "domination": 0.74}
  ],
  "alerts": [
    {"type": "disengagement", "target": "SAM", "score": 0.81,
     "urgency": "medium", "persistent_for": 3}
  ],
  "recent_context": [
    {"speaker": "MATT", "text": "..."},
    {"speaker": "SAM", "text": "..."}
  ]
}
```

`recent_context` : les 10-15 derniers tours, c'est ce qui permet au LLM d'ancrer son intervention dans la scène.

> **Implémentation (cc3/reporter.py)** : `build_report` / `report_for_tick` / `to_json` ; `recent_context` tronqué aux 12 derniers tours (`N_CONTEXT_TURNS`). Le reporter ne décide jamais d'émettre : il ne fait que composer le compte rendu à partir des alertes produites par la politique.

### 2.6 LLM d'intervention

Seule brique générative de la couche action. Rôle : traduire l'état social en directive actionnable, en une ou deux phrases ancrées dans le contexte. Prompt système (version actuelle, en anglais) :

```text
You are the social assistant of a Game Master (GM). You receive the
social state of a tabletop role-playing table and the recent context. A single
alert is active. Write an action recommendation for the GM. Rules:
- never address the players directly, you advise the GM;
- "content" is a concrete recommendation: what to do, which question to ask,
  which NPC to involve, which situation to create — NOT a text the GM would say
  out loud, the GM writes their own narration;
- anchor the recommendation in the provided context (an ongoing situation,
  a present NPC, a scene stake);
- one or two sentences maximum, never meta-commentary;
- write "content" in the same language as the provided context (the recent
  turns), whatever that language is;
- respond only with the JSON of the provided schema.
```

Sortie contrainte par schéma JSON (mode `json_schema` de l'API Mistral) :

```json
{
  "type": "object",
  "properties": {
    "type": {"enum": ["shift_spotlight", "inject_pacing"]},
    "target": {"type": "string"},
    "urgency": {"enum": ["low", "medium", "high"]},
    "content": {"type": "string"},
    "reason": {"object": {"signal": "string", "score": "number"}}
  },
  "required": ["type", "target", "urgency", "content", "reason"]
}
```

Le fallback templates génère le même schéma sans réseau ("SAM est silencieux depuis 47 tours ; une situation le mettant face à un choix serait opportune"). Il sert aux tests automatisés, au débit d'API nul, et de comparateur dans l'évaluation (LLM vs gabarits : une ablation gratuite sur le contenu).

> **Implémentation (cc3/intervention/llm.py)** : litellm seul backend, tout modèle via `model`. Le prompt système précise que `content` est une **recommandation d'action pour le MJ** (quoi faire, quelle question poser, quel PNJ impliquer) ancrée dans le contexte — pas un texte de narration à lire tel quel : le MJ reste l'auteur de sa narration. Le prompt est en anglais ; la langue de `content` est celle du contexte, détectée par `_context_language` (heuristique stopwords EN/FR, anglais par défaut) et injectée explicitement dans le message utilisateur (« The recent turns of the context are in English. Write 'content' in English. ») — une consigne implicite ne suffisait pas avec un petit modèle.

> **Implémentation (cc3/intervention/)** : `base.make_directive(alert, content)` construit la directive (`disengagement`/`domination` → `shift_spotlight`, `relance` → `inject_pacing`) ; `templates.directive_from_report(report)` remplit une phrase à trous par type d'alerte (fallback hors-ligne, tests, ablation) ; `llm.directive_from_report(report, model=...)` a la même sortie via litellm. Clé API dans `.env` (python-dotenv), ignoré par git.

### 2.7 File et consommateurs

La directive part dans une file asynchrone (en replay : une liste ; en production : une queue du framework). Deux consommateurs possibles :

- **LLM MJ / Narrateur** : la directive entre dans son contexte de prompt comme consigne de narration ("intègre ceci à la prochaine transition de scène"). C'est la pile multi-agents du CC1.
- **MJ humain** : les directives s'affichent dans un panneau latéral, il en fait ce qu'il veut. Position non substitutive, comme LLMediator.

> **Implémentation (cc3/directive_queue.py)** : `DirectiveQueue` (`push`, `pop`, `pop_all`), une liste en replay. Fichier renommé pour ne pas masquer le module `queue` de la lib standard. `narrator.py` = consommateur MJ humain : en replay, la file est vidée à chaque tour du MJ (`consume`), avec le délai émission → lecture ; `format_directive` affiche le détail complet (urgence, type, cible, ticks, délai, signal+score, recommandation).

### 2.8 Évaluateur

Branche en parallèle : il enregistre tout (signaux, scores, alertes, directives, timestamps de traitement) et produit les métriques du rapport : précision/rappel par classe et délai de détection contre les fenêtres annotées, latence et coût par étage, équilibre du temps de parole avec/sans le filtre d'alertes, évaluation humaine des directives.

## 3. Un tour de boucle, de bout en bout

```mermaid
sequenceDiagram
    participant T as Table (replay)
    participant S as Signaux
    participant P as Politique
    participant L as LLM intervention
    participant MJ as MJ / Narrateur
    T->>S: tour 1234 (SAM, 42 mots)
    S->>S: fenêtre 1160-1234 recalculée (~µs)
    S->>P: scores SAM désengagement 0.81
    P->>P: seuil 0.75 atteint, cooldown expiré → alerte
    P->>L: compte rendu JSON + 12 derniers tours
    L-->>P: directive shift_spotlight (asynchrone, ~1-2 s)
    P-->>MJ: directive en file
    Note over MJ: lecture au prochain point de narration,<br>le fil narratif n'a jamais attendu
```

À noter : pendant les 1-2 secondes du LLM, la table continue de jouer (tours 1235, 1236...). Le module traite les événements suivants pendant ce temps. C'est ce que "asynchrone, non bloquant" signifie concrètement.

## 4. Latences et coûts par étage


| Étage                          | Ordre de grandeur              | Coût                           |
| ------------------------------ | ------------------------------ | ------------------------------ |
| Signaux (fenêtre 75)           | \~µs à \~ms par tick           | nul                            |
| Diagnostic                     | \~µs                           | nul                            |
| Politique                      | \~µs                           | nul                            |
| Compte rendu                   | \~ms (concaténation)           | nul                            |
| LLM intervention               | 1-2 s                          | 1 appel API, \~500-1500 tokens |
| Fallback templates             | \~ms                           | nul                            |
| Latence ajoutée à la narration | **0** (par construction, file) | —                              |


Le coût total dépend uniquement du nombre d'alertes, piloté par la politique : c'est le lien direct entre le paramètre `cooldown` et le budget d'évaluation.

## 5. Découpage en modules (proposition de code)

```
sgmllm/
  bus.py          # émission des événements, filtrage other
  signals.py      # fenêtre glissante + 5 signaux, pur pandas
  diagnostic.py   # scores : seuils v1, logreg v2 (même interface)
  policy.py       # seuils d'alerte, cooldown, urgence
  reporter.py     # composition du compte rendu JSON
  intervention/
    base.py       # interface Directive → JSON
    llm.py        # adaptateur Mistral API (sortie contrainte)
    templates.py  # fallback hors-ligne
  queue.py        # file asynchrone (liste en replay)
  narrator.py     # consommateur : agent LLM ou affichage humain
  replay.py       # rejoue un épisode tour par tour, horloge discrète
  evaluate.py     # journalisation + métriques + figures
```

> **Implémentation réelle (cc3/, plat, pas de package `sgmllm/`)** : `signals.py`, `diagnostic.py`, `policy.py`, `reporter.py`, `intervention/` (base + templates + llm), `directive_queue.py`, `narrator.py`, `replay.py`, `main.py`, `evaluate.py` faits, testés dans `tests/` (51 tests, `uv run pytest` depuis la racine) ; `get_dataset.py` produit les données. `replay.py` enchaîne tout l'épisode tour par tour et journalise les directives dans `data/replay_log.csv` ; `main.py` est une démo multi-épisodes (titre + contexte de scène + directives LLM ancrées, options `--start`/`--episodes`/`--per-episode`/`--no-llm`). Restent à faire : diagnostic v2, `emotion_trend`, annotations + évaluation humaine.

L'interface entre chaque module est un contrat JSON (événement → état → directive) : c'est ça, la greffabilité. Changer le LLM d'intervention, le consommateur, ou la source d'événements ne touche qu'un adaptateur.

## 6. Où chaque résultat du rapport se produit


| Résultat attendu                                   | Produit par                                     |
| -------------------------------------------------- | ----------------------------------------------- |
| Précision / rappel / délai de détection par classe | `evaluate.py` vs fenêtres annotées              |
| Latence et coût par tour                           | instrumentation de chaque étage                 |
| Équilibre du temps de parole avec/sans module      | comparaison des fenêtres signalées vs libres    |
| Qualité des directives                             | évaluation humaine (3-5 évaluateurs, Likert)    |
| LLM vs templates                                   | ablation sur le contenu des directives          |
| JSON vs compte rendu en langage naturel            | variante du format de `reporter.py`             |
| Avec vs sans signal émotion BERT                   | ablation sur les caractéristiques du diagnostic |


## 7. Extensions optionnelles (par valeur ajoutée / effort)

1. **Signal émotion BERT** : encodeur préentraîné (GoEmotions ou équivalent) qui taggue chaque réplique ; `emotion_trend` agrégé par joueur et par fenêtre. Réserve assumée : il détecte l'émotion du texte, souvent celle du personnage ; à présenter comme signal faible, évalué par ablation.
2. **Compte rendu en langage naturel** : variante où le LLM rédige un court rapport textuel au lieu du JSON structuré ; comparer la qualité des directives en aval.
3. **Narrateur multi-agents** : un agent LLM qui consomme les directives et module sa narration, pour une démo bout-en-bout.
4. **Tableau de bord MJ humain** : émission périodique du compte rendu même sans alerte, pour un affichage temps réel pendant une vraie session.

## 8. Points de design à défendre dans le rapport

- Le LLM est réservé aux tâches de langage (rédiger une intervention contextuelle) ; la perception reste déterministe et auditable : compromis coût/latence/précision, position assumée.
- Aucune directive n'est bloquante : latence narrative nulle par construction, mesurable en plus.
- Le module ignore tout du jeu lui-même : il ne voit que des tours et des scores, il se greffe donc sur n'importe quelle pile MJ IA comme sur un MJ humain.
- Le `cooldown` et la précision priment sur le rappel : la métrique opérationnelle est le taux de fausses alertes par heure de jeu.

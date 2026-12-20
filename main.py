"""Démo SGMLLM sur un grand nombre d'épisodes, pour montrer que le contexte
de chaque partie est pris en compte par le LLM d'intervention.

Pour chaque épisode de la campagne choisie, le programme affiche :
  - le titre de l'épisode et le nombre de tours ;
  - quelques tours de contexte (la scène en cours au moment de l'alerte) ;
  - les directives générées par le LLM pour les premières alertes de
    l'épisode — on voit que la recommandation change d'un épisode à l'autre
    parce qu'elle est ancrée dans le contexte (quête, PNJ, lieu...).

Usage (depuis cc3/) :
    ../.venv/bin/python main.py                            # campagne 2, 10 épisodes
    ../.venv/bin/python main.py --campaign 1 --episodes 20
    ../.venv/bin/python main.py --per-episode 5            # 5 directives LLM par épisode
    ../.venv/bin/python main.py --pause 2.0                # pause entre épisodes (filming)
    ../.venv/bin/python main.py --no-llm                   # secours templates (hors-ligne)
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from diagnostic import diagnose
from intervention import llm, templates
from narrator import format_directive
from policy import run_policy
from replay import make_policy
from reporter import report_for_tick
from signals import iter_events, load_events, run_episode

DATA = Path(__file__).parent / "data" / "cr_turns.csv"
BANNER = "=" * 72


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--campaign", type=int, default=2, help="campagne (défaut : 2)")
    parser.add_argument("--start", type=int, default=0,
                        help="nombre d'épisodes à sauter au début de la campagne "
                             "(les premiers épisodes sont des présentations de personnages)")
    parser.add_argument("--episodes", type=int, default=10,
                        help="nombre d'épisodes replayés (défaut : 10)")
    parser.add_argument("--per-episode", type=int, default=3,
                        help="directives LLM affichées par épisode (défaut : 3)")
    parser.add_argument("--window", type=int, default=75, help="fenêtre glissante")
    parser.add_argument("--pause", type=float, default=1.0,
                        help="pause en secondes entre les épisodes (pour le filming)")
    parser.add_argument("--no-llm", action="store_true",
                        help="pas d'appel API : secours templates hors-ligne")
    parser.add_argument("--model", default=None,
                        help="modèle litellm (défaut : mistral/mistral-small-latest)")
    args = parser.parse_args()

    sys.stdout.reconfigure(line_buffering=True)
    model = args.model or llm.DEFAULT_MODEL

    print(BANNER)
    print(" SGMLLM — le contexte de chaque partie est pris en compte")
    print(f" Campagne {args.campaign} : {args.episodes} épisodes, "
          f"{args.per_episode} directives LLM par épisode")
    print(BANNER, flush=True)

    df = load_events(str(DATA))
    camp = df[df["campaign"] == args.campaign]

    n_episodes = n_calls = n_fallbacks = n_alerts_total = 0
    for i, (ep_num, ep) in enumerate(camp.groupby("ep_num", sort=False)):
        if i < args.start:
            continue
        if i >= args.start + args.episodes:
            break
        n_episodes += 1
        title = ep["episode_title"].iloc[0] if "episode_title" in ep.columns else ""
        print(f"\n{BANNER}")
        print(f" C{args.campaign}E{ep_num} — {title} ({len(ep)} tours)")
        print(BANNER, flush=True)

        sig = diagnose(run_episode(ep, window=args.window))
        alerts = run_policy(sig, make_policy(args.window))
        n_alerts_total += len(alerts)
        print(f" {len(alerts)} alertes détectées sur l'épisode "
              f"(seuil 0.75, cooldown 75 tours/joueur, 20 tours/table)")

        for j, alert_tick in enumerate(alerts[: args.per_episode]):
            tick = alert_tick["tick"]
            alert = alert_tick["alerts"][0]
            context = list(iter_events(ep[ep["turn_index"] <= tick]))
            report = report_for_tick(sig, tick, alert_tick["alerts"], context)

            print(f"\n  Alerte n°{j + 1} (tour {tick}) : {alert['type']} sur "
                  f"{alert['target']} (score {alert['score']:.2f}, urgence {alert['urgency']})")
            print("  Contexte de la scène (derniers tours) :")
            for turn in report["recent_context"][-3:]:
                text = turn["text"].replace("\n", " ")
                print(f"    {turn['speaker']:<8}: {text[:95]}")

            t0 = time.perf_counter()
            try:
                if args.no_llm:
                    raise RuntimeError("--no-llm")
                directive = llm.directive_from_report(report, model=model)
                n_calls += 1
                backend = f"LLM {model} ({time.perf_counter() - t0:.1f} s)"
            except Exception as e:
                n_fallbacks += 1
                backend = f"secours templates ({type(e).__name__})"
                directive = templates.directive_from_report(report)
            print(f"  Directive ({backend}) :")
            print(format_directive({"tick": tick, "directive": directive,
                                    "read_at": tick, "delay": 0}))
            sys.stdout.flush()

        time.sleep(args.pause)

    print(f"\n{BANNER}")
    print(f" Bilan : {n_episodes} épisodes, {n_alerts_total} alertes détectées, "
          f"{n_calls} appels LLM")
    if n_fallbacks:
        print(f" (dont {n_fallbacks} secours templates)")
    print(" Chaque recommandation est ancrée dans la scène de son épisode :")
    print(" le contexte de la partie est bien pris en compte.")
    print(BANNER)


if __name__ == "__main__":
    main()

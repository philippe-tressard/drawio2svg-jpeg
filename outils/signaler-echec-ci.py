#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Un rouge de la CI sur la branche principale ouvre un ticket, ou commente celui qui est ouvert.

Le courriel de GitHub ne suffit pas à faire voir un rouge ; un ticket ouvert, si. Sur une PR ou
une autre branche, rien : l'auteur voit le rouge là où il travaille.

    python outils/signaler-echec-ci.py --signaler   dernier pas de chaque job (`if: failure()`, GH_TOKEN posé)
    python outils/signaler-echec-ci.py --verifier   chaque job de chaque workflow a bien ce dernier pas

Un seul ticket ouvert par workflow, reconnu à son titre exact ; un échec suivant y ajoute un
commentaire, au plus un toutes les DELAI_HEURES. Le ticket se ferme à la main, passage vert à l'appui.
Sortie : 0 rien à signaler, signalé ou conforme ; 1 écart (--verifier) ou envoi impossible.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parent.parent / '.github' / 'workflows'
SCRIPT = 'outils/signaler-echec-ci.py'
BRANCHE = 'refs/heads/main'
EVENEMENTS = ('push', 'schedule', 'workflow_dispatch')
DELAI_HEURES = 6
_JOB = re.compile(r'^  ([\w-]+):\s*$')
_PAS = re.compile(r'^      - ')


def gh(*arguments: str) -> str:
    return subprocess.run(('gh',) + arguments, check=True, capture_output=True, text=True).stdout


def signaler() -> int:
    env = os.environ
    if env.get('GITHUB_REF') != BRANCHE or env.get('GITHUB_EVENT_NAME') not in EVENEMENTS:
        print('hors de la branche principale : rien à signaler')
        return 0
    titre = f'CI rouge : {env.get("GITHUB_WORKFLOW", "?")}'
    passage = f'{env.get("GITHUB_SERVER_URL")}/{env.get("GITHUB_REPOSITORY")}/actions/runs/{env.get("GITHUB_RUN_ID")}'
    corps = f'Le job `{env.get("GITHUB_JOB")}` a échoué sur `{env.get("GITHUB_SHA", "")[:12]}` : {passage}'
    try:
        ouverts = json.loads(gh('issue', 'list', '--state', 'open', '--search', f'in:title "{titre}"',
                                '--json', 'number,title,updatedAt'))
        ticket = next((t for t in ouverts if t['title'] == titre), None)
        if ticket is None:
            print(gh('issue', 'create', '--title', titre, '--body', corps).strip())
        elif datetime.now(timezone.utc) - datetime.fromisoformat(ticket['updatedAt'].replace('Z', '+00:00')) \
                >= timedelta(hours=DELAI_HEURES):
            print(gh('issue', 'comment', str(ticket['number']), '--body', corps).strip())
        else:
            print(f'ticket #{ticket["number"]} déjà à jour depuis moins de {DELAI_HEURES} h : pas de commentaire')
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError) as e:
        print(f'ÉCHEC : alerte non envoyée : {getattr(e, "stderr", "") or e}', file=sys.stderr)
        return 1
    return 0


def jobs_sans_alerte(texte: str) -> list:
    """Jobs d'un workflow dont le dernier pas n'est pas l'alerte d'échec."""
    lignes, dans_jobs, jobs, courant = texte.split('\n'), False, {}, None
    for ligne in lignes:
        if not ligne.startswith(' ') and ligne.strip() and not ligne.startswith('#'):
            dans_jobs = ligne.startswith('jobs:')
            continue
        if not dans_jobs:
            continue
        nom = _JOB.match(ligne)
        if nom:
            courant = jobs.setdefault(nom.group(1), [])
        elif courant is not None:
            if _PAS.match(ligne):
                courant.append('')
            if courant:
                courant[-1] += ligne + '\n'
    return [nom for nom, pas in jobs.items()
            if not pas or SCRIPT not in pas[-1] or 'if: failure()' not in pas[-1]]


def verifier() -> int:
    fichiers = sorted(WORKFLOWS.glob('*.yml')) + sorted(WORKFLOWS.glob('*.yaml'))
    if not fichiers:
        print(f'ÉCHEC : aucun workflow dans {WORKFLOWS}', file=sys.stderr)
        return 1
    ecarts = [f'{f.name} : job « {job} » sans alerte d\'échec en dernier pas'
              for f in fichiers for job in jobs_sans_alerte(f.read_text(encoding='utf-8'))]
    sans_job = [f.name for f in fichiers if 'jobs:' not in f.read_text(encoding='utf-8')]
    for ecart in ecarts + [f'{nom} : aucun job lu' for nom in sans_job]:
        print(f'ÉCHEC : {ecart}', file=sys.stderr)
    if not ecarts and not sans_job:
        print(f'  {len(fichiers)} workflow(s) : chaque job finit par l\'alerte d\'échec')
    return 1 if ecarts or sans_job else 0


def main() -> int:
    p = argparse.ArgumentParser(description='Alerte d\'échec de la CI : un ticket sur la branche principale.')
    groupe = p.add_mutually_exclusive_group(required=True)
    groupe.add_argument('--signaler', action='store_true')
    groupe.add_argument('--verifier', action='store_true')
    args = p.parse_args()
    return signaler() if args.signaler else verifier()


if __name__ == '__main__':
    sys.exit(main())

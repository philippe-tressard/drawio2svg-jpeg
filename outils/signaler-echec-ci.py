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
_JOB = re.compile(r'^([\w-]+):\s*$')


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


def _retrait(ligne: str) -> int:
    return len(ligne) - len(ligne.lstrip(' '))


def pas_par_job(texte: str) -> dict:
    """Le texte de chaque pas de chaque job d'un workflow : {job: [pas, …]}, `[]` pour un job sans `steps:`.
    Lu par indentation, quelle qu'elle soit (2 ou 4 espaces, liste de pas au niveau de `steps:` ou en
    retrait) : une indentation valide qu'on lirait mal ferait trouver zéro job, donc zéro écart."""
    lignes = [l.rstrip() for l in texte.split('\n') if l.strip() and not l.lstrip().startswith('#')]
    debut = next((i for i, l in enumerate(lignes) if l.startswith('jobs:')), None)
    if debut is None:
        return {}
    corps = []
    for ligne in lignes[debut + 1:]:
        if _retrait(ligne) == 0:
            break
        corps.append(ligne)
    if not corps:
        return {}
    niveau_job = _retrait(corps[0])
    jobs, courant = {}, None
    for ligne in corps:
        nom = _JOB.match(ligne.strip()) if _retrait(ligne) == niveau_job else None
        if nom:
            courant = jobs.setdefault(nom.group(1), [])
        elif courant is not None:
            courant.append(ligne)
    return {nom: _pas(lignes_du_job) for nom, lignes_du_job in jobs.items()}


def _pas(lignes: list) -> list:
    """Les pas d'un job : à partir de `steps:`, une entrée par ligne « - » au niveau du premier tiret."""
    pos = next((i for i, l in enumerate(lignes) if re.fullmatch(r'steps:\s*(#.*)?', l.strip())), None)
    if pos is None:
        return []
    niveau_steps, pas, niveau_tiret = _retrait(lignes[pos]), [], None
    for ligne in lignes[pos + 1:]:
        tiret = ligne.lstrip().startswith('- ')
        if niveau_tiret is None and tiret:
            niveau_tiret = _retrait(ligne)
        if _retrait(ligne) <= niveau_steps and not tiret:
            break
        if tiret and _retrait(ligne) == niveau_tiret:
            pas.append('')
        if pas:
            pas[-1] += ligne + '\n'
    return pas


def jobs_sans_alerte(texte: str) -> list:
    """Jobs d'un workflow dont le dernier pas n'est pas l'alerte d'échec."""
    return [nom for nom, pas in pas_par_job(texte).items()
            if not pas or SCRIPT not in pas[-1] or 'if: failure()' not in pas[-1]]


def declencheur_push_non_signale(texte: str):
    """Pourquoi `push` peut tourner ailleurs que sur la branche principale, là où l'alerte se tait — ou None.
    Seul `push` sur `branches: [<branche principale>]`, sans étiquette ni exclusion, est sûr ; un `push`
    écrit en ligne n'est pas lu, donc relevé."""
    principale = BRANCHE.removeprefix('refs/heads/')
    en_ligne = "le déclencheur push, écrit en ligne, n'est pas lu : l'écrire en bloc avec `branches:`"
    lignes = [l.rstrip() for l in texte.split('\n') if l.strip() and not l.lstrip().startswith('#')]
    debut = next((i for i, l in enumerate(lignes) if re.match(r'''["']?on["']?\s*:''', l)), None)
    if debut is None:
        return 'aucune clé `on:` lue : les déclencheurs ne sont pas vérifiables'
    reste = lignes[debut].split(':', 1)[1].strip()
    if reste:                                   # `on: push`, `on: [push, …]`, `on: {push: …}`
        return en_ligne if re.search(r'\bpush\b', reste) else None
    bloc = []
    for ligne in lignes[debut + 1:]:
        if _retrait(ligne) == 0:
            break
        bloc.append(ligne)
    pos = next((i for i, l in enumerate(bloc) if re.match(r'push\s*:', l.strip())), None)
    if pos is None:
        return None
    if bloc[pos].split(':', 1)[1].strip():
        return en_ligne
    corps = []
    for ligne in bloc[pos + 1:]:
        if _retrait(ligne) <= _retrait(bloc[pos]):
            break
        corps.append(ligne)
    cles = {m.group(1) for m in (re.match(r'([\w-]+)\s*:', l.strip()) for l in corps) if m}
    if cles & {'tags', 'tags-ignore', 'branches-ignore'}:
        return f'push avec étiquettes ou exclusions : l\'alerte ne signale que {BRANCHE}'
    texte_corps = '\n'.join(corps)
    ligne_branches = re.search(r'branches\s*:\s*\[([^\]]*)\]', texte_corps)
    if ligne_branches:
        noms = [n.strip().strip('"\'') for n in ligne_branches.group(1).split(',') if n.strip()]
    elif 'branches' in cles:
        noms = [m.strip().strip('"\'') for m in re.findall(r'^\s*-\s*(.+)$', texte_corps, re.M)]
    else:
        noms = []
    if noms != [principale]:
        return (f'push sur {noms or "toutes les branches"} : l\'alerte ne signale que {BRANCHE} — '
                f'filtrer `branches: [{principale}]`')
    return None


def verifier(dossier: Path = WORKFLOWS) -> int:
    fichiers = sorted(dossier.glob('*.yml')) + sorted(dossier.glob('*.yaml'))
    if not fichiers:
        print(f'ÉCHEC : aucun workflow dans {dossier}', file=sys.stderr)
        return 1
    textes = {f: f.read_text(encoding='utf-8') for f in fichiers}
    ecarts = [f'{f.name} : job « {job} » sans alerte d\'échec en dernier pas'
              for f, texte in textes.items() for job in jobs_sans_alerte(texte)]
    sans_job = [f.name for f, texte in textes.items() if not pas_par_job(texte)]
    ecarts += [f'{f.name} : {raison}' for f, texte in textes.items()
               if (raison := declencheur_push_non_signale(texte)) is not None]
    for ecart in ecarts + [f'{nom} : aucun job lu' for nom in sans_job]:
        print(f'ÉCHEC : {ecart}', file=sys.stderr)
    if not ecarts and not sans_job:
        print(f'  {len(fichiers)} workflow(s) : chaque job finit par l\'alerte d\'échec, push limité à la branche principale')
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

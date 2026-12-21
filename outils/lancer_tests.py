#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Lance la suite de `tests/` en plusieurs processus, et rend le verdict de l'ensemble.

    python outils/lancer_tests.py [--dossier tests] [options de unittest, comme --durations 15]

Quatre tests portaient plus de la moitié du temps de la suite (234 s sur 415 s, job Ubuntu / Python 3.12,
21/12/2026) : tant qu'elle se joue en un processus, on attend leur somme. Ici chaque test est confié à
l'un des processus (au plus TESTS_PROCESSUS, quatre par défaut), les plus lourds d'abord, chacun au moins
chargé. Sortie : 0 tout est vert ; 1 un échec, un test perdu en route (le nombre joué n'est pas le nombre
trouvé) ou aucun test trouvé.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

LEGER = 0.5     # secondes supposées d'un test dont le poids n'est pas déclaré
PROCESSUS_PAR_DEFAUT = 4
# Les tests lourds, en secondes mesurées (job Ubuntu / Python 3.12, 21/12/2026). Une entrée qui ne désigne
# plus un test fait échouer tests/test_outillage.py : un poids périmé répartirait mal sans rien dire.
POIDS = {
    'test_fichiers_hostiles.FichiersHostiles.test_polices': 92.0,
    'test_gabarits.TousLesGabarits.test_chaine_complete': 77.0,
    'test_image_svg_limites.LecteurSvgAuxLimites.test_mutations_de_documents_reels': 38.0,
    'test_perimetres.Perimetres.test_contours': 28.0,
    'test_bandes.RenduParBandes.test_aretes_echelle_1_0': 22.0,
    'test_fichiers_hostiles.FichiersHostiles.test_texte': 19.0,
    'test_perimetres.Perimetres.test_visee_oblique': 18.0,
    'test_fichiers_hostiles.FichiersHostiles.test_profondeur': 13.0,
    'test_bandes.RenduParBandes.test_formes_arete_echelle_1_0': 13.0,
    'test_image_svg_limites.LecteurSvgAuxLimites.test_documents_enormes': 12.0,
    'test_bandes.RenduParBandes.test_aretes_echelle_1_9': 10.0,
    'test_bandes.RenduParBandes.test_libelles_echelle_1_0': 9.0,
    'test_gabarits.TousLesGabarits.test_decodage_et_dessin': 8.0,
    'test_bandes.RenduParBandes.test_effets_echelle_1_0': 6.0,
    'test_bandes.RenduParBandes.test_formes_arete_echelle_1_9': 6.0,
}


def repartir(ids: list, poids: dict, groupes: int) -> list:
    """`ids` répartis en `groupes` listes de charge voisine : les plus lourds d'abord, chacun dans le groupe
    le moins chargé. Déterministe : l'ordre d'entrée n'y change rien."""
    charges, repartition = [0.0] * groupes, [[] for _ in range(groupes)]
    for identifiant in sorted(ids, key=lambda i: (-poids.get(i, LEGER), i)):
        cible = charges.index(min(charges))
        repartition[cible].append(identifiant)
        charges[cible] += poids.get(identifiant, LEGER)
    return repartition


def _a_plat(suite):
    for element in suite:
        if isinstance(element, unittest.TestSuite):
            yield from _a_plat(element)
        else:
            yield element


def decouvrir(dossier: Path) -> tuple:
    """(identifiants des tests, modules qui n'ont pas pu être chargés)."""
    tests = list(_a_plat(unittest.TestLoader().discover(str(dossier), top_level_dir=str(dossier))))
    casses = [t for t in tests if type(t).__name__ == '_FailedTest']
    return sorted(t.id() for t in tests if t not in casses), casses


def travailler(dossier: Path, fichier_ids: Path, options: list) -> int:
    """Un processus de travail : joue les tests listés dans `fichier_ids`, et écrit à côté (`.joues`) combien
    il en a joué — la sortie ne s'analyse pas : le message d'un échec peut citer une autre suite."""
    sys.path.insert(0, str(dossier))
    ids = fichier_ids.read_text(encoding='utf-8').split()
    programme = unittest.main(module=None, argv=['unittest', *options, *ids], exit=False)
    fichier_ids.with_suffix('.joues').write_text(str(programme.result.testsRun), encoding='utf-8')
    return 0 if programme.result.wasSuccessful() else 1


def lancer(dossier: Path, options: list) -> int:
    debut = time.monotonic()
    ids, casses = decouvrir(dossier)
    if casses:
        unittest.TextTestRunner(stream=sys.stdout).run(unittest.TestSuite(casses))
        print('ÉCHEC : des modules de tests ne se chargent pas', file=sys.stderr)
        return 1
    if not ids:
        print(f'ÉCHEC : aucun test trouvé dans {dossier}', file=sys.stderr)
        return 1
    processus = int(os.environ.get('TESTS_PROCESSUS') or min(PROCESSUS_PAR_DEFAUT, os.cpu_count() or 1))
    groupes = [g for g in repartir(ids, POIDS, max(1, min(processus, len(ids)))) if g]
    joues, echec = 0, False
    with tempfile.TemporaryDirectory(prefix='d2i-lanceur-') as temporaire:
        travaux = []
        for numero, groupe in enumerate(groupes, 1):
            liste, sortie = Path(temporaire, f'ids{numero}.txt'), Path(temporaire, f'sortie{numero}.txt')
            liste.write_text('\n'.join(groupe), encoding='utf-8')
            commande = [sys.executable, '-B', str(Path(__file__).resolve()), '--travailleur', str(liste),
                        '--dossier', str(dossier), *options]
            with sortie.open('wb') as fichier:      # fermé avant le nettoyage : Windows refuse sinon
                travaux.append((numero, groupe, sortie, subprocess.Popen(
                    commande, stdout=fichier, stderr=subprocess.STDOUT,
                    env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})))
        try:
            for numero, groupe, sortie, travail in travaux:
                code = travail.wait()
                texte = sortie.read_text(encoding='utf-8', errors='replace')
                print(f'── processus {numero}/{len(groupes)} : {len(groupe)} tests, code {code}')
                print(texte if (code or options) else '\n'.join(texte.splitlines()[-4:]))
                echec |= code != 0
                compte = Path(temporaire, f'ids{numero}.joues')
                joues += int(compte.read_text(encoding='utf-8')) if compte.exists() else 0
        finally:        # le lanceur tombé n'abandonne pas ses processus (et Windows ne supprime pas un fichier ouvert)
            for _, _, _, travail in travaux:
                if travail.poll() is None:
                    travail.kill()
                    travail.wait()
    if joues != len(ids):
        print(f'ÉCHEC : {joues} tests joués pour {len(ids)} trouvés — un test s\'est perdu en route', file=sys.stderr)
        echec = True
    print(f'Ran {joues} tests en {time.monotonic() - debut:.0f} s sur {len(groupes)} processus : '
          + ('ÉCHEC' if echec else 'OK'))
    return 1 if echec else 0


def main() -> int:
    for flux in (sys.stdout, sys.stderr):    # console Windows en cp1252 : un trait ne doit pas tuer le lanceur
        flux.reconfigure(errors='replace')
    p = argparse.ArgumentParser(description='Lance la suite de tests en plusieurs processus.')
    p.add_argument('--dossier', type=Path, default=Path(__file__).resolve().parent.parent / 'tests')
    p.add_argument('--travailleur', type=Path, help='(interne) fichier des tests à jouer dans ce processus')
    arguments, options = p.parse_known_args()
    dossier = arguments.dossier.resolve()
    if arguments.travailleur:
        return travailler(dossier, arguments.travailleur, options)
    sys.path.insert(0, str(dossier))
    return lancer(dossier, options)


if __name__ == '__main__':
    sys.exit(main())

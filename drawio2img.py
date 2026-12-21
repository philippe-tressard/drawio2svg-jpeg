#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Convertit un fichier draw.io en SVG et en JPEG, entièrement en local.

    drawio2img schema.drawio -o sortie
    drawio2img schema.drawio -o sortie --toutes-les-pages

Aucun service tiers, aucun accès réseau. Le SVG ne demande que la bibliothèque
standard ; le JPEG et le texte « natif » demandent Pillow (pip install pillow).
Codes de retour : 0 réussite ; 1 entrée illisible ; 2 sortie demandée impossible ou
incomplète, ou option refusée ; 3 erreur interne du programme.

Ce fichier n'est que la ligne de commande : la conversion est dans `d2i.conversion`,
qu'un autre programme Python appelle directement (`import d2i`).
"""
from __future__ import annotations

import argparse
import sys

from d2i import ErreurLecture, ErreurSortie, __version__, convertir
from d2i.composition import VARIABLE_STRICTE, mode_strict
from d2i.conversion import (ECHELLE_DEFAUT, QUALITE_DEFAUT, QUALITE_MAX, TEXTE_DEFAUT, TEXTES, THEME_DEFAUT, THEMES)


def _arguments():
    p = argparse.ArgumentParser(description='Convertit un fichier draw.io en SVG et en JPEG, en local.')
    p.add_argument('--version', action='version', version=f'drawio2img {__version__}')
    p.add_argument('entree', help='fichier .drawio ou .xml (compressé ou non), .drawio.svg ou .drawio.png')
    p.add_argument('-o', '--sortie', default='sortie', help='dossier de sortie (défaut : sortie)')
    p.add_argument('--page', type=int, default=1, metavar='N',
                   help='numéro de la page à convertir, à partir de 1 (défaut : 1)')
    p.add_argument('--toutes-les-pages', action='store_true',
                   help='convertit chaque page, dans des fichiers suffixés -1, -2…')
    p.add_argument('--formats', default='svg,jpg', help='formats à produire (défaut : svg,jpg)')
    p.add_argument('--texte', choices=TEXTES, default=TEXTE_DEFAUT,
                   help='libellés du SVG : comme draw.io (HTML embarqué) ou en <text> natif')
    p.add_argument('--theme', choices=THEMES, default=THEME_DEFAUT,
                   help='couleurs du SVG : comme draw.io (suivent le thème clair ou sombre) ou claires seulement')
    p.add_argument('--echelle', type=float, default=ECHELLE_DEFAUT,
                   help=f'pixels par unité pour le JPEG (défaut : {ECHELLE_DEFAUT:g})')
    p.add_argument('--qualite', type=int, default=QUALITE_DEFAUT,
                   help=f'qualité JPEG de 1 à {QUALITE_MAX} (défaut : {QUALITE_DEFAUT})')
    p.add_argument('--bibliotheque', metavar='DOSSIER',
                   help='copie locale de la bibliothèque de formes de draw.io (défaut : le dossier bibliotheque/)')
    return p.parse_args()


def _afficher(page) -> None:
    print(f'page « {page.nom} » : {page.largeur} × {page.hauteur}')
    for fichier in page.fichiers:
        print(f'  écrit : {fichier}')
    for avertissement in page.avertissements:
        print(f'  avertissement : {avertissement}')
    for erreur in page.erreurs:
        print(f'  ERREUR : {erreur}', file=sys.stderr)


def _executer() -> int:
    args = _arguments()
    print(args.entree)
    try:
        resultat = convertir(args.entree, args.sortie, page=args.page, toutes_les_pages=args.toutes_les_pages,
                             formats=args.formats, texte=args.texte, theme=args.theme, echelle=args.echelle,
                             qualite=args.qualite, bibliotheque=args.bibliotheque, suivi=_afficher)
    except ErreurLecture as e:
        print(f'ERREUR : {e}', file=sys.stderr)
        return 1
    except (ErreurSortie, ValueError) as e:
        print(f'ERREUR : {e}', file=sys.stderr)
        return 2
    print(f'  écrit : {resultat.rapport}')
    return 0 if resultat.complet else 2


def sorties_tolerantes() -> None:
    """Une console qui n'a pas un caractère l'écrit « ? » au lieu d'arrêter le programme."""
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, 'reconfigure'):
            flux.reconfigure(errors='replace')


def main() -> int:
    sorties_tolerantes()
    try:
        return _executer()
    except KeyboardInterrupt:
        print('interrompu', file=sys.stderr)
        return 130
    except Exception as e:      # un défaut du programme : un message, pas une trace d'exécution
        if mode_strict():
            raise
        print(f'ERREUR interne : {type(e).__name__} : {e}\n'
              f'  Le défaut est dans le programme, pas dans votre fichier : merci de le signaler avec la commande\n'
              f'  lancée. {VARIABLE_STRICTE}=1 affiche la trace complète.', file=sys.stderr)
        return 3


if __name__ == '__main__':
    sys.exit(main())

#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: MIT
"""Convertit un fichier .drawio en SVG et en JPEG, entièrement en local.

    python drawio2img.py FICHIER.drawio -o sortie
    python drawio2img.py FICHIER.drawio -o sortie --toutes-les-pages

Aucun service tiers, aucun accès réseau. Le SVG ne demande que la bibliothèque
standard ; le JPEG et le texte « natif » demandent Pillow (pip install pillow).
Codes de retour : 0 réussite, 1 entrée illisible, 2 sortie demandée impossible.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading

from d2i import __version__
from d2i.composition import composer_scene
from d2i.gabarits import choisir_dossier
from d2i.modele import ErreurLecture, charger, charger_tout
from d2i.sortie_svg import ecrire_svg


def _arguments():
    p = argparse.ArgumentParser(description='Convertit un fichier .drawio en SVG et en JPEG, en local.')
    p.add_argument('--version', action='version', version=f'drawio2img {__version__}')
    p.add_argument('entree', help='fichier .drawio (compressé ou non)')
    p.add_argument('-o', '--sortie', default='sortie', help='dossier de sortie (défaut : sortie)')
    p.add_argument('--page', type=int, default=0, help='rang de la page à convertir (défaut : 0)')
    p.add_argument('--toutes-les-pages', action='store_true',
                   help='convertit chaque page, dans des fichiers suffixés -1, -2…')
    p.add_argument('--formats', default='svg,jpg', help='formats à produire (défaut : svg,jpg)')
    p.add_argument('--texte', choices=('drawio', 'natif'), default='drawio',
                   help='libellés du SVG : comme draw.io (HTML embarqué) ou en <text> natif')
    p.add_argument('--theme', choices=('adaptatif', 'clair'), default='adaptatif',
                   help='couleurs du SVG : comme draw.io (suivent le thème clair ou sombre) ou claires seulement')
    p.add_argument('--echelle', type=float, default=1.0, help='pixels par unité pour le JPEG (défaut : 1)')
    p.add_argument('--qualite', type=int, default=92, help='qualité JPEG de 1 à 95 (défaut : 92)')
    p.add_argument('--bibliotheque', metavar='DOSSIER',
                   help='copie locale de la bibliothèque de formes de draw.io (défaut : le dossier bibliotheque/)')
    return p.parse_args()


def _mesureur():
    """Mesureur de texte, ou None si Pillow n'est pas installé."""
    try:
        from d2i.polices import Mesureur
    except ImportError:
        return None
    return Mesureur()


PROFONDEUR_ORDINAIRE = 100      # imbrication de cellules que la pile d'appels ordinaire supporte largement
APPELS_PAR_NIVEAU = 40          # marge d'appels imbriqués par niveau de cellule (parcours et écrivains)
PILE_PAR_NIVEAU = 64 * 1024     # octets de pile réservés par niveau
PILE_MAX = 1024 ** 3


def _en_profondeur(fonction, profondeur: int):
    """Exécute `fonction`. Le diagramme se parcourt par récursion : pour une imbrication hors du commun,
    l'exécution passe dans un fil dont la pile et la limite de récursion suivent la profondeur mesurée."""
    if profondeur <= PROFONDEUR_ORDINAIRE:
        return fonction()
    issue = {}

    def corps():
        try:
            issue['resultat'] = fonction()
        except BaseException as e:      # rapportée au fil principal, qui décide
            issue['erreur'] = e

    sys.setrecursionlimit(max(sys.getrecursionlimit(), APPELS_PAR_NIVEAU * profondeur + 1000))
    try:
        threading.stack_size(min(PILE_MAX, 16 * 1024 ** 2 + PILE_PAR_NIVEAU * profondeur))
    except (ValueError, RuntimeError):
        return fonction()               # pile non réglable ici : on tente avec celle du fil principal
    fil = threading.Thread(target=corps)
    fil.start()
    fil.join()
    threading.stack_size(0)
    if 'erreur' in issue:
        raise issue['erreur']
    return issue['resultat']


def _convertir(diagramme, base: str, args, formats: set, mesureur) -> tuple:
    """Écrit les fichiers d'une page ; renvoie (rapport de la page, code de retour)."""
    scene = composer_scene(diagramme, mesureur)
    produits, code = [], 0
    if 'svg' in formats:
        if args.texte == 'natif' and mesureur is None:
            print('ERREUR : --texte natif demande Pillow (pip install pillow)', file=sys.stderr)
            code = 2
        else:
            ecrire_svg(scene, base + '.svg', args.texte, args.theme)
            produits.append(base + '.svg')
    if 'jpg' in formats:
        if mesureur is None:
            print('ERREUR : le JPEG demande Pillow (pip install pillow) ; il n\'a pas été produit', file=sys.stderr)
            code = 2
        else:
            from d2i.sortie_jpeg import ecrire_jpeg
            try:
                ecrire_jpeg(scene, base + '.jpg', mesureur, args.echelle, args.qualite)
                produits.append(base + '.jpg')
            except ValueError as e:
                print(f'ERREUR : {e}', file=sys.stderr)
                code = 2
    journal = scene.journal
    print(f'page « {diagramme.nom} » : {scene.largeur} × {scene.hauteur}')
    for p in produits:
        print(f'  écrit : {p}')
    for a in journal.avertissements:
        print(f'  avertissement : {a}')
    return {'page': diagramme.nom, 'largeur': scene.largeur, 'hauteur': scene.hauteur,
            'produits': [os.path.basename(p) for p in produits],
            'avertissements': journal.avertissements}, code


def main() -> int:
    args = _arguments()
    formats = {f.strip().lower() for f in args.formats.split(',') if f.strip()}
    inconnus = formats - {'svg', 'jpg'}
    if inconnus or not formats:
        print(f'formats inconnus : {", ".join(sorted(inconnus)) or "(aucun)"} — attendu : svg, jpg', file=sys.stderr)
        return 2
    if not 1 <= args.qualite <= 95 or not 0 < args.echelle <= 16:
        print('--qualite attend un entier de 1 à 95, --echelle un nombre entre 0 et 16', file=sys.stderr)
        return 2
    try:
        diagrammes = charger_tout(args.entree) if args.toutes_les_pages else [charger(args.entree, args.page)]
    except ErreurLecture as e:
        print(f'ERREUR : {e}', file=sys.stderr)
        return 1

    if args.bibliotheque:
        choisir_dossier(args.bibliotheque)
    mesureur = _mesureur()
    os.makedirs(args.sortie, exist_ok=True)
    base = os.path.join(args.sortie, os.path.splitext(os.path.basename(args.entree))[0])
    print(args.entree)
    pages, code = [], 0
    for rang, diagramme in enumerate(diagrammes, 1):
        base_page = f'{base}-{rang}' if args.toutes_les_pages else base
        try:
            page, code_page = _en_profondeur(lambda: _convertir(diagramme, base_page, args, formats, mesureur),
                                             diagramme.profondeur)
        except RecursionError:
            print(f'ERREUR : page « {diagramme.nom} » : {diagramme.profondeur} niveaux de cellules imbriquées, '
                  'trop pour la pile d\'appels de cette machine', file=sys.stderr)
            return 1
        pages.append(page)
        code = max(code, code_page)

    rapport = {
        'entree': os.path.basename(args.entree), 'pages': pages,
        'polices': {f'{f} {"gras " if g else ""}{"italique" if i else ""}'.strip(): v
                    for (f, g, i), v in (mesureur.substitutions.items() if mesureur else ())},
    }
    with open(base + '.rapport.json', 'w', encoding='utf-8', newline='\n') as f:
        json.dump(rapport, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(f'  écrit : {base}.rapport.json')
    return code


if __name__ == '__main__':
    sys.exit(main())

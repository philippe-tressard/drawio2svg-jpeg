#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Compare les sorties du convertisseur aux exports de référence de draw.io.

    python comparer.py --svg sortie/F.svg --svg-ref F.drawio.svg \\
                       --jpg sortie/F.jpg --jpg-ref F.jpg

Codes de retour : 0 conforme, 1 écarts constatés, 2 INCONNU (une comparaison
demandée n'a pas pu s'exécuter : fichier absent, tailles différentes, Pillow absent).
Un contrôle qui ne peut pas s'exécuter ne vaut jamais « conforme ».
"""
from __future__ import annotations

import argparse
import os
import sys

from comparaison.svg import comparer_svg

# Seuils du JPEG, étalonnés sur des images dégradées exprès (bloc effacé, zone décalée de 3 px) :
SEUIL_INEXPLIQUE = 0.015    # part tolérée de pixels encrés inexpliqués à 1 px près, sur l'image
SEUIL_PAVE = 0.15           # part tolérée de pixels inexpliqués dans le pavé le plus touché
DETAILS_PAR_CELLULE = 4


def _arguments():
    p = argparse.ArgumentParser(description='Compare un SVG et un JPEG produits à leurs références draw.io.')
    p.add_argument('--svg', help='SVG produit')
    p.add_argument('--svg-ref', help='SVG de référence (export draw.io)')
    p.add_argument('--jpg', help='JPEG produit')
    p.add_argument('--jpg-ref', help='JPEG de référence')
    p.add_argument('--carte', help='image à écrire : référence grisée, écarts en rouge')
    p.add_argument('--tolerance', type=float, default=0.02, help='écart numérique toléré dans le SVG (défaut : 0,02)')
    return p.parse_args()


def _absents(*chemins) -> list:
    return [c for c in chemins if not os.path.isfile(c)]


def rapport_svg(obtenu: str, reference: str, tolerance: float) -> str:
    """Affiche la comparaison SVG ; renvoie « conforme », « écarts » ou « INCONNU »."""
    print('── SVG ─────────────────────────────────────────────────────')
    manquants = _absents(obtenu, reference)
    if manquants:
        print(f'  INCONNU : fichier absent ({", ".join(manquants)})')
        return 'INCONNU'
    try:
        r = comparer_svg(obtenu, reference, tolerance)
    except Exception as e:      # SVG mal formé : la comparaison n'a pas eu lieu
        print(f'  INCONNU : lecture impossible ({e})')
        return 'INCONNU'
    cellules = r['cellules']
    if not cellules:
        print('  INCONNU : aucune cellule (data-cell-id) trouvée, rien n\'a été comparé')
        return 'INCONNU'
    dim_r, dim_o = r['dimensions']
    memes_dimensions = dim_r == dim_o
    print(f'  dimensions   : référence {dim_r[0]} × {dim_r[1]}, obtenu {dim_o[0]} × {dim_o[1]}'
          f' → {"identiques" if dim_r[:3] == dim_o[:3] else "DIFFÉRENTES"}')
    print(f'  style de la page (fond, thème) : {"identique" if dim_r[3:] == dim_o[3:] else "DIFFÉRENT"}')
    if dim_r[3:] != dim_o[3:]:
        print(f'        référence « {dim_r[3]} » / « {dim_r[4]} »\n        obtenu    « {dim_o[3]} » / « {dim_o[4]} »')
    meme_ordre = r['meme_ordre']
    print(f'  ordre d\'empilement des cellules : {"identique" if meme_ordre else "DIFFÉRENT"}')
    inconnus = r['inconnus']
    identiques = sum(1 for ident, e in cellules.items() if not e and ident not in inconnus)
    print(f'  cellules : {identiques} identiques sur {len(cellules)}'
          + (f', {len(inconnus)} en partie non comparable(s)' if inconnus else ''))
    for ident, raisons in inconnus.items():
        print(f'    ? {ident}')
        for raison in raisons:
            print(f'        INCONNU — {raison}')
    for ident, ecarts in cellules.items():
        if ecarts:
            print(f'    ✗ {ident}')
            for e in ecarts[:DETAILS_PAR_CELLULE]:
                print(f'        {e}')
            if len(ecarts) > DETAILS_PAR_CELLULE:
                print(f'        … et {len(ecarts) - DETAILS_PAR_CELLULE} autre(s)')
    print(f'  formes invisibles ignorées (ni fond ni trait) : {r["invisibles"][0]} en référence, '
          f'{r["invisibles"][1]} obtenues')
    if not memes_dimensions or not meme_ordre or any(cellules.values()):
        return 'écarts'
    return f'conforme hors {len(inconnus)} contrôle(s) INCONNU' if inconnus else 'conforme'


def rapport_jpeg(obtenu: str, reference: str, carte: str | None) -> str:
    print('── JPEG ────────────────────────────────────────────────────')
    manquants = _absents(obtenu, reference)
    if manquants:
        print(f'  INCONNU : fichier absent ({", ".join(manquants)})')
        return 'INCONNU'
    try:
        from comparaison.jpeg import PAVE, comparer_jpeg
    except ImportError:
        print('  INCONNU : Pillow absent, comparaison impossible (pip install pillow)')
        return 'INCONNU'
    m = comparer_jpeg(obtenu, reference, carte)
    if 'inconnu' in m:
        print(f'  INCONNU : {m["inconnu"]}')
        return 'INCONNU'
    print(f'  pixels encrés (non blancs dans l\'une ou l\'autre image) : {m["pixels_encres"]} sur {m["pixels"]}')
    print(f'  écart moyen par canal : {m["ecart_moyen_global"]:.2f} / 255 sur toute l\'image, '
          f'{m["ecart_moyen_encre"]:.2f} / 255 sur les pixels encrés')
    print(f'  pixels encrés différents, au pixel près : {m["part_stricte"]:.1%}')
    part, (x, y) = m['pire_pave']
    print(f'  pixels encrés inexpliqués à 1 px près  : {m["part_inexpliquee"]:.1%}'
          f'   (seuil {SEUIL_INEXPLIQUE:.1%} ; une page blanche donnerait {m["repere_page_blanche"]:.1%})')
    print(f'  pavé de {PAVE} px le plus touché            : {part:.1%} de pixels inexpliqués, en ({x}, {y})'
          f'   (seuil {SEUIL_PAVE:.0%})')
    if carte:
        print(f'  carte des écarts : {carte}')
    return 'conforme' if m['part_inexpliquee'] <= SEUIL_INEXPLIQUE and part <= SEUIL_PAVE else 'écarts'


def main() -> int:
    args = _arguments()
    verdicts = []
    if args.svg or args.svg_ref:
        verdicts.append(rapport_svg(args.svg or '', args.svg_ref or '', args.tolerance))
    if args.jpg or args.jpg_ref:
        verdicts.append(rapport_jpeg(args.jpg or '', args.jpg_ref or '', args.carte))
    if not verdicts:
        print('INCONNU : rien à comparer (donner --svg/--svg-ref et/ou --jpg/--jpg-ref)')
        return 2
    print('── Verdict ─────────────────────────────────────────────────')
    print('  ' + ' · '.join(verdicts))
    if 'écarts' in verdicts:
        return 1
    return 2 if any('INCONNU' in v for v in verdicts) else 0


if __name__ == '__main__':
    sys.exit(main())

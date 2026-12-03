# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Couloir (swimlane), d'après mxSwimlane : bandeau de titre, corps, trait de titre, pied, séparateur.

Tout est décrit pour un couloir horizontal, dans un repère (a, b) posé sur son coin :
a court le long du titre, b s'en éloigne. Un couloir vertical (horizontal=0) est le
même dessin transposé — draw.io parcourt alors bandeau et corps arrondis en sens inverse.
"""
from __future__ import annotations

import math

from .scene import chemin
from .styles import HAUTEUR_TITRE


def _renverser(cmds: list) -> list:
    """Même tracé (M, L, Q) parcouru de la fin vers le début."""
    pts = [c[-2:] for c in cmds]
    return [('M', *pts[-1])] + [(cmds[i][0], *cmds[i][1:-2], *pts[i - 1]) for i in range(len(cmds) - 1, 0, -1)]


def _rayon(s, large: float, haut: float, titre: float) -> float:
    """Rayon des coins (getSwimlaneCornerSize, hors swimlaneCorners)."""
    if s.vrai('absoluteArcSize'):
        arc = min(large / 2, haut / 2, s.nb('arcSize', 20) / 2)
    else:
        arc = titre * s.nb('arcSize', 15) / 100 * 3
    return max(0.0, min(haut - titre, titre, arc))


def _pied(large: float, haut: float, pied: float, r: float) -> list:
    """Contour du pied de couloir (mxSwimlane.paintFooter)."""
    rr = min(large / 2, r)
    if pied >= r:
        return [('M', 0, haut - pied), ('L', 0, haut - r), ('Q', 0, haut, rr, haut), ('L', large - rr, haut),
                ('Q', large, haut, large, haut - r), ('L', large, haut - pied), ('Z',)]
    t = 1 - math.sqrt(pied / r)
    return [('M', rr * t * t, haut - pied), ('Q', rr * t, haut, rr, haut), ('L', large - rr, haut),
            ('Q', large - rr * t, haut, large - rr * t * t, haut - pied), ('Z',)]


def couloir(c, b, p, journal) -> list:
    x, y, l, h = b
    s = c.style
    vertical = not s.vrai('horizontal', True)
    large, haut = (h, l) if vertical else (l, h)
    titre = min(max(0.0, s.nb('startSize', HAUTEUR_TITRE)), haut)
    if titre == 0 and not s.vrai('fixedHeader', True):
        return []
    arrondi = s.vrai('rounded')
    r = _rayon(s, large, haut, titre) if arrondi else 0.0

    def poser(cmds: list, renverse: bool = False) -> list:
        if vertical:
            cmds = [(k[0], *[v for i in range(1, len(k), 2) for v in (k[i + 1], k[i])]) for k in cmds]
            if renverse:
                cmds = _renverser(cmds)
        return [(k[0], *[v + (x, y)[i % 2] for i, v in enumerate(k[1:])]) for k in cmds]

    if arrondi:
        rr = min(large / 2, r)
        bandeau = [('M', large, titre), ('L', large, r), ('Q', large, 0, large - rr, 0), ('L', rr, 0),
                   ('Q', 0, 0, 0, r), ('L', 0, titre)]
        corps = [('M', 0, titre), ('L', 0, haut - r), ('Q', 0, haut, rr, haut), ('L', large - rr, haut),
                 ('Q', large, haut, large, haut - r), ('L', large, titre)]
    else:
        bandeau = [('M', 0, titre), ('L', 0, 0), ('L', large, 0), ('L', large, titre)]
        corps = [('M', 0, titre), ('L', 0, haut), ('L', large, haut), ('L', large, titre)]
    formes = [chemin(poser(bandeau, arrondi), **dict(p, trait=p['trait'] if s.vrai('swimlaneHead', True) else None))]
    fond_corps = s.couleur('swimlaneFillColor')
    fond_corps = fond_corps.lower() if fond_corps else None
    evenements = 'all'
    if titre < haut:
        if fond_corps is None or not s.vrai('pointerEvents', True):
            evenements = 'none'
        trait = p['trait'] if s.vrai('swimlaneBody', True) else None
        formes.append(chemin(poser(corps, arrondi), **dict(p, fond=fond_corps, trait=trait), evenements=evenements))
    if s.vrai('swimlaneLine', True) and titre:
        formes.append(chemin(poser([('M', 0, titre), ('L', large, titre)]), **dict(p, fond=None), evenements=evenements))
    pied = min(max(0.0, s.nb('footerSize')), haut - titre)
    if pied > 0:
        formes.append(chemin(poser(_pied(large, haut, pied, r)), **p, evenements=evenements))
    separateur = s.couleur('separatorColor')
    if separateur:
        formes.append(chemin(poser([('M', large, titre), ('L', large, haut)]), trait=separateur.lower(),
                             epaisseur=p['epaisseur'], tirets=s.tirets(p['epaisseur']), evenements=evenements))
    return formes


FORMES = {'swimlane': couloir}

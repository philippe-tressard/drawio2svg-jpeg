# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Calculs de géométrie partagés : croisement de segments, aire, boîte d'un tracé.

`intersection` est le port de mxUtils.intersection (mxGraph, licence Apache 2.0,
© JGraph Holdings Ltd et draw.io AG).
"""
from __future__ import annotations

from .scene import aplatir, etendue

EPSILON = 0.000001      # tolérance de mxUtils.intersection
PAS_BOITE = 200         # une boîte exacte se mesure sur le tracé aplati en autant de pas que son grand côté


def intersection(x0, y0, x1, y1, x2, y2, x3, y3):
    """Point commun aux segments [p0, p1] et [p2, p3], ou None (mxUtils.intersection)."""
    denom = (y3 - y2) * (x1 - x0) - (x3 - x2) * (y1 - y0)
    if denom == 0:      # JavaScript divise quand même : NaN ou l'infini, donc aucun point
        return None
    ua = ((x3 - x2) * (y0 - y2) - (y3 - y2) * (x0 - x2)) / denom
    ub = ((x1 - x0) * (y0 - y2) - (y1 - y0) * (x0 - x2)) / denom
    if -EPSILON <= ua <= 1.0 + EPSILON and -EPSILON <= ub <= 1.0 + EPSILON:
        return (x0 + ua * (x1 - x0), y0 + ua * (y1 - y0))
    return None


def aire(pts: list) -> float:
    """Aire signée d'un polygone : son signe donne le sens de parcours."""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) / 2


def boite_exacte(cmds):
    """Boîte (x0, y0, x1, y1) du tracé lui-même : `etendue` y ajoute les points de contrôle, qui en sortent."""
    large = etendue(cmds)
    pas = max(large[2] - large[0], large[3] - large[1]) / PAS_BOITE if large else 0.0
    points = [p for pts, _ in aplatir(cmds, pas) for p in pts] if pas > 0 else []
    if not points:
        return None
    return (min(p[0] for p in points), min(p[1] for p in points),
            max(p[0] for p in points), max(p[1] for p in points))

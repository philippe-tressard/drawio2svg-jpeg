# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Formes de base de mxGraph (acteur, nuage, double ellipse…) et formes géométriques simples
de Shapes.js : polygones, flèches, bulles, croix."""
from __future__ import annotations

import math

from .formes_outils import (NUAGE_COURBES, NUAGE_DEPART, acteur, avant_plan_rectangle, borne,
                            contour_arrondissable, est_arrondie, fond_rectangle, forme, polygone, rayon_coins, retrait)

DECALAGE_MAX_POINTE = 100       # WedgeCalloutShape.prototype.maxTipOffset


@acteur
def _acteur(cv, s, l, h):
    t = l / 3
    cv.aller(0, h)
    cv.courbe(0, 3 * h / 5, 0, 2 * h / 5, l / 2, 2 * h / 5)
    cv.courbe(l / 2 - t, 2 * h / 5, l / 2 - t, 0, l / 2, 0)
    cv.courbe(l / 2 + t, 0, l / 2 + t, 2 * h / 5, l / 2, 2 * h / 5)
    cv.courbe(l, 2 * h / 5, l, 3 * h / 5, l, h)
    cv.fermer()


@acteur
def _nuage(cv, s, l, h):
    cv.aller(NUAGE_DEPART[0] * l, NUAGE_DEPART[1] * h)
    for courbe in NUAGE_COURBES:
        cv.courbe(*[v for fx, fy in courbe for v in (fx * l, fy * h)])
    cv.fermer()


@forme
def _double_ellipse(cv, s, x, y, l, h):
    cv.ellipse(x, y, l, h)
    cv.remplir_tracer()
    marge = s.nb('margin', min(3 + cv.p['epaisseur'], l / 5, h / 5))
    l, h = l - 2 * marge, h - 2 * marge
    if l > 0 and h > 0:
        cv.ellipse(x + marge, y + marge, l, h)
        cv.tracer()


@forme
def _ligne(cv, s, x, y, l, h):
    cv.segment(x, y + h / 2, x + l, y + h / 2)
    cv.tracer()


def _triangle(s, l, h):
    return [(0, 0), (l, 0.5 * h), (0, h)]


def _hexagone(s, l, h):
    t = retrait(s, l, 0.25, 20, part_fixe=0.5)
    return [(t, 0), (l - t, 0), (l, 0.5 * h), (l - t, h), (t, h), (0, 0.5 * h)]


def _carte(s, l, h):
    t = borne(s, 'size', 30, min(l, h))
    return [(t, 0), (l, 0), (l, h), (0, h), (0, t)]


def _parallelogramme(s, l, h):
    dx = retrait(s, l, 0.2, 20)
    return [(0, h), (dx, 0), (l, 0), (l - dx, h)]


def _trapeze(s, l, h):
    dx = retrait(s, l, 0.2, 20, part_fixe=0.5, part_relative=0.5)
    return [(0, h), (dx, 0), (l - dx, 0), (l, h)]


def _etape(s, l, h):
    t = retrait(s, l, 0.2, 20)
    return [(0, 0), (l - t, 0), (l, h / 2), (l - t, h), (0, h), (t, h / 2)]


def _croix(s, l, h):
    m = min(h, l)
    t = max(0.0, min(m, m * s.nb('size', 0.2)))
    haut, gauche = (h - t) / 2, (l - t) / 2
    bas, droite = haut + t, gauche + t
    return [(0, haut), (gauche, haut), (gauche, 0), (droite, 0), (droite, haut), (l, haut),
            (l, bas), (droite, bas), (droite, h), (gauche, h), (gauche, bas), (0, bas)]


def _dx_dy(s, l, h) -> tuple:
    """Styles dx et dy des formes en équerre, bornés à la boîte."""
    return borne(s, 'dx', 20, l), borne(s, 'dy', 20, h)


def _equerre(s, l, h):
    dx, dy = _dx_dy(s, l, h)
    return [(0, 0), (l, 0), (l, dy), (dx, dy), (dx, h), (0, h)]


def _te(s, l, h):
    dx, dy = _dx_dy(s, l, h)
    return [(0, 0), (l, 0), (l, dy), ((l + dx) / 2, dy), ((l + dx) / 2, h), ((l - dx) / 2, h),
            ((l - dx) / 2, dy), (0, dy)]


def _mesures_fleche(s, l, h) -> tuple:
    """Longueur de la pointe, puis ordonnées haute et basse du fût."""
    largeur = h * borne(s, 'arrowWidth', 0.3)
    pointe = l * borne(s, 'arrowSize', 0.2)
    haut = (h - largeur) / 2
    return pointe, haut, haut + largeur


def _fleche_simple(s, l, h):
    a, haut, bas = _mesures_fleche(s, l, h)
    return [(0, haut), (l - a, haut), (l - a, 0), (l, h / 2), (l - a, h), (l - a, bas), (0, bas)]


def _fleche_double(s, l, h):
    a, haut, bas = _mesures_fleche(s, l, h)
    return [(0, h / 2), (a, 0), (a, haut), (l - a, haut), (l - a, 0), (l, h / 2), (l - a, h),
            (l - a, bas), (a, bas), (a, h)]


@acteur
def _barre_croisee(cv, s, l, h):
    cv.segment(0, 0, 0, h)
    cv.segment(l, 0, l, h)
    cv.segment(0, h / 2, l, h / 2)


@acteur
def _aiguillage(cv, s, l, h):
    courbure = 0.5
    cv.aller(0, 0)
    cv.quad(l / 2, h * courbure, l, 0)
    cv.quad(l * (1 - courbure), h / 2, l, h)
    cv.quad(l / 2, h * (1 - courbure), 0, h)
    cv.quad(l * courbure, h / 2, 0, 0)


@forme
def _plus(cv, s, x, y, l, h):
    fond_rectangle(cv, s, x, y, l, h)
    bord = min(l / 5, h / 5) + 1
    cv.debut()
    cv.segment(x + l / 2, y + bord, x + l / 2, y + h - bord)
    cv.segment(x + bord, y + h / 2, x + l - bord, y + h / 2)
    cv.tracer()
    avant_plan_rectangle(cv, s, x, y, l, h)


@acteur
def _bulle(cv, s, l, h):
    t = borne(s, 'size', 30, h)
    dx = l * borne(s, 'position', 0.5)
    dx2 = l * borne(s, 'position2', 0.5)
    base = borne(s, 'base', 20, l)
    # La pointe (indice 4) n'est jamais arrondie.
    contour_arrondissable(cv, s, [(0, 0), (l, 0), (l, h - t), (min(l, dx + base), h - t), (dx2, h),
                                  (max(0.0, dx), h - t), (0, h - t)], exclus=[4])


def _fini(s, cle, defaut) -> float:
    v = s.nb(cle, defaut)
    return v if math.isfinite(v) else defaut


def _queue(s, l, h):
    """Queue d'une bulle à pointe libre : (base, pointe, base) et indice d'insertion dans le
    contour horaire de la bulle ; None si la pointe est dans la bulle."""
    dx = max(-DECALAGE_MAX_POINTE, min(DECALAGE_MAX_POINTE, _fini(s, 'tipX', -0.25))) * l
    dy = max(-DECALAGE_MAX_POINTE, min(DECALAGE_MAX_POINTE, _fini(s, 'tipY', 1))) * h
    if abs(dx) <= l / 2 and abs(dy) <= h / 2:
        return None
    base = max(0.0, _fini(s, 'base', 20))
    marge = rayon_coins(s) if est_arrondie(s) else 0.0
    pointe = (l / 2 + dx, h / 2 + dy)
    if abs(dx) * h >= abs(dy) * l and dx != 0:      # sortie par la gauche ou la droite
        marge = min(marge, h / 2)
        demi = max(0.0, min(base, h - 2 * marge)) / 2
        ey = h / 2 + dy * (l / 2) / abs(dx)
        ey = max(marge + demi, min(h - marge - demi, ey))
        if dx > 0:
            return [(l, ey - demi), pointe, (l, ey + demi)], 2
        return [(0, ey + demi), pointe, (0, ey - demi)], 4
    marge = min(marge, l / 2)                       # sortie par le haut ou le bas
    demi = max(0.0, min(base, l - 2 * marge)) / 2
    ex = l / 2 + dx * (h / 2) / abs(dy)
    ex = max(marge + demi, min(l - marge - demi, ex))
    if dy > 0:
        return [(ex + demi, h), pointe, (ex - demi, h)], 3
    return [(ex - demi, 0), pointe, (ex + demi, 0)], 1


@acteur
def _bulle_a_pointe(cv, s, l, h):
    pts, exclus = [(0, 0), (l, 0), (l, h), (0, h)], ()
    queue = _queue(s, l, h)
    if queue is not None:
        ajout, i = queue
        pts[i:i] = ajout
        exclus = (i, i + 1, i + 2)
    contour_arrondissable(cv, s, pts, exclus=exclus)


FORMES = {
    'actor': _acteur, 'cloud': _nuage, 'doubleEllipse': _double_ellipse, 'line': _ligne,
    'triangle': polygone(_triangle), 'hexagon': polygone(_hexagone), 'card': polygone(_carte),
    'parallelogram': polygone(_parallelogramme), 'trapezoid': polygone(_trapeze), 'step': polygone(_etape),
    'cross': polygone(_croix, arrondissable=False), 'corner': polygone(_equerre), 'tee': polygone(_te),
    'singleArrow': polygone(_fleche_simple), 'doubleArrow': polygone(_fleche_double),
    'crossbar': _barre_croisee, 'switch': _aiguillage, 'plus': _plus,
    'callout': _bulle, 'wedgeCallout': _bulle_a_pointe,
}

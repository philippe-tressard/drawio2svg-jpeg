# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Formes en volume : cylindres, cube, note à coin plié, formes isométriques."""
from __future__ import annotations

import math

from .formes_outils import acteur, borne, cylindre, forme, valeur
from .scene import arrondi

HAUTEUR_MAX_CALOTTE = 40                    # mxCylinder.prototype.maxHeight
TAN30 = math.tan(math.radians(30))
TAN30_DX = (0.5 - TAN30) / 2


def _calotte(cv, l, dy):
    """Bord avant du dessus d'un cylindre."""
    cv.aller(0, dy)
    cv.courbe(0, 2 * dy, l, 2 * dy, l, dy)


def _corps(cv, l, h, dy):
    cv.aller(0, dy)
    cv.courbe(0, -dy / 3, l, -dy / 3, l, dy)
    cv.ligne(l, h - dy)
    cv.courbe(l, h + dy / 3, 0, h + dy / 3, 0, h - dy)
    cv.fermer()


def _cylindre_a_calottes(hauteur_calotte, decalages):
    """mxCylinder.redrawPath, avec une calotte par décalage vertical (trois pour datastore).

    Les calottes sont tracées à l'avant-plan si la forme a un fond ; sinon chacune est tracée
    à part, avant le corps."""
    def tracer(cv, s, l, h, avant):
        dy = hauteur_calotte(cv, s, h)
        if avant == (cv.p['fond'] is not None):
            for decalage in decalages:
                cv.translater(0, dy * decalage)
                _calotte(cv, l, dy)
                if not avant:
                    cv.tracer()
                    cv.debut()
            cv.translater(0, -dy * sum(decalages))
        if not avant:
            _corps(cv, l, h, dy)
    return cylindre(tracer)


def _calotte_cylindre(cv, s, h):
    """mxCylinder.getCylinderSize, que Shapes.js soumet au style « size »."""
    if valeur(s, 'size') is not None:
        return h * borne(s, 'size', 0)
    return min(HAUTEUR_MAX_CALOTTE, arrondi(h / 5))


def _calotte_magasin(cv, s, h):
    return min(h / 2, arrondi(h / 8) + cv.p['epaisseur'] - 1)


def _cylindre_souple(couvercle_impose):
    """cylinder2, et cylinder3 dont le style « lid » retire le dessus."""
    def peindre(cv, s, x, y, l, h):
        t = borne(s, 'size', 15, h * 0.5)
        couvercle = couvercle_impose or bool(valeur(s, 'lid', True))
        cv.translater(x, y)
        if t == 0:
            cv.rect(0, 0, l, h)
            cv.remplir_tracer()
            return
        if couvercle:
            cv.aller(0, t)
            cv.arc(l * 0.5, t, 0, 0, 1, l * 0.5, 0)
            cv.arc(l * 0.5, t, 0, 0, 1, l, t)
        else:
            cv.aller(0, 0)
            cv.arc(l * 0.5, t, 0, 0, 0, l * 0.5, t)
            cv.arc(l * 0.5, t, 0, 0, 0, l, 0)
        cv.ligne(l, h - t)
        cv.arc(l * 0.5, t, 0, 0, 1, l * 0.5, h)
        cv.arc(l * 0.5, t, 0, 0, 1, 0, h - t)
        cv.fermer()
        cv.remplir_tracer()
        if couvercle:
            cv.debut()
            cv.aller(l, t)
            cv.arc(l * 0.5, t, 0, 0, 1, l * 0.5, 2 * t)
            cv.arc(l * 0.5, t, 0, 0, 1, 0, t)
            cv.tracer()
    return forme(peindre)


def _opacite(s, cle) -> float:
    return max(-1.0, min(1.0, s.nb(cle, 0)))


def _voile(cv, opacite, pts):
    """Voile sur une face (darkOpacity) : blanc si l'opacité est négative, noir sinon."""
    if opacite != 0:
        cv.opacite_fond(abs(opacite))
        cv.fond('#ffffff' if opacite < 0 else '#000000')
        cv.debut()
        cv.points(pts, ferme=True)
        cv.remplir()


@forme
def _cube(cv, s, x, y, l, h):
    t = borne(s, 'size', 20, min(l, h))
    cv.translater(x, y)
    cv.points([(0, 0), (l - t, 0), (l, t), (l, h), (t, h), (0, h - t), (0, 0)], ferme=True)
    cv.remplir_tracer()
    _voile(cv, _opacite(s, 'darkOpacity'), [(0, 0), (l - t, 0), (l, t), (t, t)])
    _voile(cv, _opacite(s, 'darkOpacity2'), [(0, 0), (t, t), (t, h), (0, h - t)])
    cv.debut()
    cv.points([(t, h), (t, t), (0, 0)])
    cv.segment(t, t, l, t)
    cv.tracer()


@forme
def _note(cv, s, x, y, l, h):
    t = borne(s, 'size', 30, min(l, h))
    pli = [(l - t, 0), (l - t, t), (l, t)]
    cv.translater(x, y)
    cv.points([(0, 0), (l - t, 0), (l, t), (l, h), (0, h), (0, 0)], ferme=True)
    cv.remplir_tracer()
    _voile(cv, _opacite(s, 'darkOpacity'), pli)
    cv.debut()
    cv.points(pli)
    cv.tracer()


@acteur
def _rectangle_iso(cv, s, l, h):
    m = min(l, h / TAN30)
    cv.translater((l - m) / 2, (h - m) / 2 + m / 4)
    cv.points([(0, 0.25 * m), (0.5 * m, m * TAN30_DX), (m, 0.25 * m), (0.5 * m, (0.5 - TAN30_DX) * m),
               (0, 0.25 * m)], ferme=True)


@cylindre
def _cube_iso(cv, s, l, h, avant):
    m = min(l, h / (0.5 + TAN30))
    if avant:
        cv.points([(0, 0.25 * m), (0.5 * m, (0.5 - TAN30_DX) * m), (m, 0.25 * m)])
        cv.segment(0.5 * m, (0.5 - TAN30_DX) * m, 0.5 * m, (1 - TAN30_DX) * m)
    else:       # la translation vaut aussi pour l'avant-plan, tracé ensuite
        cv.translater((l - m) / 2, (h - m) / 2)
        cv.points([(0, 0.25 * m), (0.5 * m, m * TAN30_DX), (m, 0.25 * m), (m, 0.75 * m),
                   (0.5 * m, (1 - TAN30_DX) * m), (0, 0.75 * m)], ferme=True)


@forme
def _cube_iso_souple(cv, s, x, y, l, h):
    angle = max(0.01, min(94.0, s.nb('isoAngle', 15))) * math.pi / 200
    hi = min(l * math.tan(angle), h * 0.5)
    cv.translater(x, y)
    cv.points([(l * 0.5, 0), (l, hi), (l, h - hi), (l * 0.5, h), (0, h - hi), (0, hi)], ferme=True)
    cv.remplir_tracer()
    cv.debut()
    cv.points([(0, hi), (l * 0.5, 2 * hi), (l, hi)])
    cv.segment(l * 0.5, 2 * hi, l * 0.5, h)
    cv.tracer()


FORMES = {
    'cylinder': _cylindre_a_calottes(_calotte_cylindre, (0,)),
    'datastore': _cylindre_a_calottes(_calotte_magasin, (0, 0.5, 0.5)),
    'cylinder2': _cylindre_souple(True), 'cylinder3': _cylindre_souple(False),
    'cube': _cube, 'note': _note, 'note2': _note,
    'isoRectangle': _rectangle_iso, 'isoCube': _cube_iso, 'isoCube2': _cube_iso_souple,
}

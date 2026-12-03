# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Formes UML de Shapes.js : acteur, frontière, entité, contrôle, cadre, état, paquet, interfaces,
composants."""
from __future__ import annotations

from .formes_outils import (avant_plan_rectangle, borne, contour_arrondissable, couleur, cylindre, fond_ellipse,
                            fond_rectangle, forme, sommets_losange, valeur)

COIN_CADRE = 10         # UmlFrame.prototype.corner


@forme
def _acteur(cv, s, x, y, l, h):
    cv.translater(x, y)
    cv.ellipse(l / 4, 0, l / 2, h / 4)                 # tête
    cv.remplir_tracer()
    cv.debut()
    cv.segment(l / 2, h / 4, l / 2, 2 * h / 3)
    cv.segment(l / 2, h / 3, 0, h / 3)                 # bras
    cv.segment(l / 2, h / 3, l, h / 3)
    cv.segment(l / 2, 2 * h / 3, 0, h)                 # jambes
    cv.segment(l / 2, 2 * h / 3, l, h)
    cv.tracer()


@forme
def _frontiere(cv, s, x, y, l, h):
    cv.translater(x, y)
    cv.filet(0, h / 4, 0, h * 3 / 4)
    cv.filet(0, h / 2, l / 6, h / 2)
    cv.ellipse(l / 6, 0, l * 5 / 6, h)
    cv.remplir_tracer()


@forme
def _entite(cv, s, x, y, l, h):
    fond_ellipse(cv, s, x, y, l, h)
    cv.filet(x + l / 8, y + h, x + l * 7 / 8, y + h)


@forme
def _destruction(cv, s, x, y, l, h):
    cv.translater(x, y)
    cv.segment(l, 0, 0, h)
    cv.segment(0, 0, l, h)
    cv.tracer()


@forme
def _controle(cv, s, x, y, l, h):
    cv.translater(x, y)
    cv.filet(l * 3 / 8, h / 8 * 1.1, l * 5 / 8, 0)
    cv.ellipse(0, h / 8, l, h * 7 / 8)
    cv.remplir_tracer()
    cv.filet(l * 3 / 8, h / 8 * 1.1, l * 5 / 8, h / 4)


@forme
def _cadre(cv, s, x, y, l, h):
    l0 = min(l, max(COIN_CADRE, s.nb('width', 60)))
    h0 = min(h, max(COIN_CADRE * 1.5, s.nb('height', 30)))
    arriere = couleur(s, 'swimlaneFillColor')
    if arriere is not None:
        cv.fond(arriere)
        cv.rect(x, y, l, h)
        cv.remplir()
    cv.fond(cv.p['fond'])
    cv.debut()
    cv.points([(x, y), (x + l0, y), (x + l0, y + max(0.0, h0 - COIN_CADRE * 1.5)),
               (x + max(0.0, l0 - COIN_CADRE), y + h0), (x, y + h0)], ferme=True)
    cv.remplir_tracer()
    cv.debut()
    cv.points([(x + l0, y), (x + l, y), (x + l, y + h), (x, y + h), (x, y + h0)])
    cv.tracer()


def _rayon_proportionnel(s, l, h, hauteur_utile) -> float:
    """Rayon des angles de folder et umlState : arcSize est une part du petit côté, sauf
    absoluteArcSize."""
    r = s.nb('arcSize', 0.1)
    if not valeur(s, 'absoluteArcSize', False):
        r = min(l, h) * r
    return min(r, l * 0.5, hauteur_utile * 0.5)


def _rectangle_a_arcs(cv, x0, y0, x1, y1, r):
    """Rectangle aux angles en arc de cercle, laissé ouvert ; r nul donne des angles vifs."""
    cv.aller(x0, y0 + r)
    cv.arc(r, r, 0, 0, 1, x0 + r, y0)
    cv.ligne(x1 - r, y0)
    cv.arc(r, r, 0, 0, 1, x1, y0 + r)
    cv.ligne(x1, y1 - r)
    cv.arc(r, r, 0, 0, 1, x1 - r, y1)
    cv.ligne(x0 + r, y1)
    cv.arc(r, r, 0, 0, 1, x0, y1 - r)


@forme
def _paquet(cv, s, x, y, l, h):
    """folder : rectangle surmonté d'un onglet."""
    cv.translater(x, y)
    dx = borne(s, 'tabWidth', 60, l)
    dy = borne(s, 'tabHeight', 20, h)
    r = _rayon_proportionnel(s, l, h, h - dy)
    dx = min(l - r, max(dx, r))             # borné par le rayon, même si la forme n'est pas arrondie
    if not valeur(s, 'rounded', False):
        r = 0.0
    if valeur(s, 'tabPosition', 'right') == 'left':
        cv.points([(max(r, 0.0), dy), (max(r, 0.0), 0), (dx, 0), (dx, dy)])
    else:
        cv.points([(l - dx, dy), (l - dx, 0), (l - max(r, 0.0), 0), (l - max(r, 0.0), dy)])
    _rectangle_a_arcs(cv, 0, dy, l, h, r)
    cv.fermer()
    cv.remplir_tracer()
    if valeur(s, 'folderSymbol') == 'triangle':
        cv.debut()
        cv.points([(l - 30, dy + 20), (l - 20, dy + 10), (l - 10, dy + 20)], ferme=True)
        cv.tracer()


@forme
def _etat(cv, s, x, y, l, h):
    cv.translater(x, y)
    r = _rayon_proportionnel(s, l, h, h) if valeur(s, 'rounded', False) else 0.0
    liaison = valeur(s, 'umlStateConnection')
    _rectangle_a_arcs(cv, 10 if liaison is not None else 0, 0, l, h, r)
    cv.fermer()
    cv.remplir_tracer()
    if valeur(s, 'umlStateSymbol') == 'collapseState':
        for gauche in (l - 40, l - 20):
            cv.rect(gauche, h - 20, 10, 10, 3)
            cv.tracer()
        cv.filet(l - 30, h - 15, l - 20, h - 15)
    if liaison in ('connPointRefEntry', 'connPointRefExit'):
        cv.ellipse(0, h * 0.5 - 10, 20, 20)
        cv.remplir_tracer()
    if liaison == 'connPointRefExit':
        cv.debut()
        cv.segment(5, h * 0.5 - 5, 15, h * 0.5 + 5)
        cv.segment(15, h * 0.5 - 5, 5, h * 0.5 + 5)
        cv.tracer()


def _etat_initial_ou_final(contour_exterieur):
    """startState (disque) et endState (disque cerclé)."""
    def peindre(cv, s, x, y, l, h):
        r = min(4, l / 5, h / 5)
        if l > 0 and h > 0:
            cv.ellipse(x + r, y + r, l - 2 * r, h - 2 * r)
            cv.remplir_tracer()
        if contour_exterieur:
            cv.ellipse(x, y, l, h)
            cv.tracer()
    return forme(peindre)


@forme
def _interface_fournie(cv, s, x, y, l, h):
    t = s.nb('size', 10)
    cv.translater(x, y)
    cv.ellipse((l - t) / 2, 0, t, t)
    cv.remplir_tracer()
    cv.filet(l / 2, t, l / 2, h)


@forme
def _interface_requise_sur_tige(cv, s, x, y, l, h):
    t = s.nb('size', 10)
    r = s.nb('inset', 2) + cv.p['epaisseur']
    cv.translater(x, y)
    cv.filet(l / 2, t + r, l / 2, h)
    cv.debut()
    cv.aller((l - t) / 2 - r, t / 2)
    cv.quad((l - t) / 2 - r, t + r, l / 2, t + r)
    cv.quad((l + t) / 2 + r, t + r, (l + t) / 2 + r, t / 2)
    cv.tracer()


def _demi_cercle(cv, x0, l, h):
    """Arc ouvert vers la gauche, de (x0, 0) à (x0, h) ; tracé seul."""
    cv.debut()
    cv.aller(x0, 0)
    cv.quad(l, 0, l, h / 2)
    cv.quad(l, h, x0, h)
    cv.tracer()


@forme
def _interface_requise(cv, s, x, y, l, h):
    cv.translater(x, y)
    _demi_cercle(cv, 0, l, h)


@forme
def _interface_fournie_et_requise(cv, s, x, y, l, h):
    r = s.nb('inset', 2) + cv.p['epaisseur']
    cv.translater(x, y)
    cv.ellipse(0, r, l - 2 * r, h - 2 * r)
    cv.remplir_tracer()
    _demi_cercle(cv, l / 2, l, h)


def _a_taquets(largeur, hauteur, ordonnees):
    """Rectangle à deux taquets sur le bord gauche (module, component) ; `ordonnees(h, dy)` rend
    le haut de chaque taquet."""
    def tracer(cv, s, l, h, avant):
        dx, dy = s.nb('jettyWidth', largeur), s.nb('jettyHeight', hauteur)
        x0 = dx / 2
        x1 = x0 + dx / 2
        y0, y1 = ordonnees(h, dy)
        if avant:
            for haut in (y0, y1):
                cv.points([(x0, haut), (x1, haut), (x1, haut + dy), (x0, haut + dy)])
        else:
            cv.points([(x0, 0), (l, 0), (l, h), (x0, h), (x0, y1 + dy), (0, y1 + dy), (0, y1), (x0, y1),
                       (x0, y0 + dy), (0, y0 + dy), (0, y0), (x0, y0)], ferme=True)
    return cylindre(tracer)


def _taquets_module(h, dy) -> tuple:
    y0 = min(dy, h - dy)
    return y0, min(y0 + 2 * dy, h - dy)


def _taquets_composant(h, dy) -> tuple:
    return 0.3 * h - dy / 2, 0.7 * h - dy / 2


@forme
def _entite_associative(cv, s, x, y, l, h):
    fond_rectangle(cv, s, x, y, l, h)
    cv.debut()
    contour_arrondissable(cv, s, sommets_losange(x, y, l, h))
    cv.tracer()
    avant_plan_rectangle(cv, s, x, y, l, h)


FORMES = {
    'umlActor': _acteur, 'umlBoundary': _frontiere, 'umlEntity': _entite, 'umlControl': _controle,
    'umlDestroy': _destruction, 'umlFrame': _cadre, 'umlState': _etat, 'folder': _paquet,
    'startState': _etat_initial_ou_final(False), 'endState': _etat_initial_ou_final(True),
    'lollipop': _interface_fournie, 'requires': _interface_requise_sur_tige,
    'requiredInterface': _interface_requise, 'providedRequiredInterface': _interface_fournie_et_requise,
    'module': _a_taquets(20, 10, _taquets_module), 'component': _a_taquets(32, 12, _taquets_composant),
    'associativeEntity': _entite_associative,
}

# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Formes d'organigramme de Shapes.js : processus, document, bande, stockages, opérateurs."""
from __future__ import annotations

from .formes_outils import (acteur, arrondi_relatif, avant_plan_rectangle, borne, contour_courbe, est_arrondie,
                            fond_ellipse, fond_losange, fond_rectangle, forme, polygone, retrait, valeur)
from .scene import arrondi

ONDE = 1.4      # amplitude des bords ondulés (bande, document), en parts du style « size »


@forme
def _processus(cv, s, x, y, l, h):
    fond_rectangle(cv, s, x, y, l, h)
    r = borne(s, 'size', 0.1, l) if valeur(s, 'fixedSize', False) else l * borne(s, 'size', 0.1)
    if est_arrondie(s):
        r = max(r, arrondi_relatif(s, l, h))
    r = arrondi(r)
    cv.debut()
    cv.segment(x + r, y, x + r, y + h)
    cv.segment(x + l - r, y, x + l - r, y + h)
    cv.tracer()
    avant_plan_rectangle(cv, s, x, y, l, h)


@forme
def _stockage_interne(cv, s, x, y, l, h):
    fond_rectangle(cv, s, x, y, l, h)
    avant_plan_rectangle(cv, s, x, y, l, h)
    r = max(0.0, arrondi_relatif(s, l, h)) if est_arrondie(s) else 0.0
    dx = max(r, min(l, s.nb('dx', 20)))
    dy = max(r, min(h, s.nb('dy', 20)))
    cv.filet(x, y + dy, x + l, y + dy)
    cv.filet(x + dx, y, x + dx, y + h)


@acteur
def _bande(cv, s, l, h):
    dy = h * borne(s, 'size', 0.4)
    contour_courbe(cv, s, 0, dy / 2, [
        (l / 4, dy * ONDE, l / 2, dy / 2), (l * 3 / 4, dy * (1 - ONDE), l, dy / 2), (l, h - dy / 2),
        (l * 3 / 4, h - dy * ONDE, l / 2, h - dy / 2), (l / 4, h - dy * (1 - ONDE), 0, h - dy / 2),
        (0, dy / 2)])


@acteur
def _document(cv, s, l, h):
    dy = h * borne(s, 'size', 0.3)
    # Le bord gauche remonte jusqu'au coin si la forme est arrondie, jusqu'à dy / 2 sinon.
    contour_courbe(cv, s, 0, 0, [
        (l, 0), (l, h - dy / 2), (l * 3 / 4, h - dy * ONDE, l / 2, h - dy / 2),
        (l / 4, h - dy * (1 - ONDE), 0, h - dy / 2), (0, 0 if est_arrondie(s) else dy / 2)])


@acteur
def _stockage_donnees(cv, s, l, h):
    t = retrait(s, l, 0.1, 20)
    contour_courbe(cv, s, t, 0, [(l, 0), (l - t * 2, h / 2, l, h), (t, h), (t - t * 2, h / 2, t, 0)])


@acteur
def _ou(cv, s, l, h):
    contour_courbe(cv, s, 0, 0, [(l, 0, l, h / 2), (l, h, 0, h)])


@acteur
def _ou_exclusif(cv, s, l, h):
    contour_courbe(cv, s, 0, 0, [(l, 0, l, h / 2), (l, h, 0, h), (l / 2, h / 2, 0, 0)])


def _saisie_manuelle(s, l, h):
    t = min(h, s.nb('size', 30))
    return [(0, h), (0, t), (l, 0), (l, h)]


def _limite_de_boucle(s, l, h):
    t = min(l / 2, h, s.nb('size', 20))
    return [(t, 0), (l - t, 0), (l, t * 0.8), (l, h), (0, h), (0, t * 0.8)]


def _renvoi_de_page(s, l, h):
    t = h * borne(s, 'size', 3 / 8)
    return [(0, 0), (l, 0), (l, h - t), (l / 2, h), (0, h - t)]


def _bord_bombe(cv, l, h):
    """Côté droit arrondi commun à delay et display."""
    dx = min(l, h / 2)
    cv.ligne(l - dx, 0)
    cv.quad(l, 0, l, h / 2)
    cv.quad(l, h, l - dx, h)


@acteur
def _delai(cv, s, l, h):
    cv.aller(0, 0)
    _bord_bombe(cv, l, h)
    cv.ligne(0, h)
    cv.fermer()


@acteur
def _affichage(cv, s, l, h):
    t = min(l - min(l, h / 2), max(0.0, s.nb('size', 0.25)) * l)
    cv.aller(0, h / 2)
    cv.ligne(t, 0)
    _bord_bombe(cv, l, h)
    cv.ligne(t, h)
    cv.fermer()


def _ellipse_barree(barres):
    """Ellipse traversée de segments : `barres(s, x, y, l, h)` en donne les extrémités."""
    def peindre(cv, s, x, y, l, h):
        fond_ellipse(cv, s, x, y, l, h)
        for barre in barres(s, x, y, l, h):
            cv.filet(*barre)
    return forme(peindre)


def _barres_ou(s, x, y, l, h):
    return [(x, y + h / 2, x + l, y + h / 2), (x + l / 2, y, x + l / 2, y + h)]


def _barres_somme(s, x, y, l, h):
    r = 0.145
    return [(x + l * r, y + h * r, x + l * (1 - r), y + h * (1 - r)),
            (x + l * (1 - r), y + h * r, x + l * r, y + h * (1 - r))]


def _barre_ligne(s, x, y, l, h):
    if valeur(s, 'line') == 'vertical':
        return [(x + l / 2, y, x + l / 2, y + h)]
    return [(x, y + h / 2, x + l, y + h / 2)]


def _barre_bande(s, x, y, l, h):
    return [(x + l / 2, y + h, x + l, y + h)]


@forme
def _tri(cv, s, x, y, l, h):
    fond_losange(cv, s, x, y, l, h)
    cv.filet(x, y + h / 2, x + l, y + h / 2)


@forme
def _interclassement(cv, s, x, y, l, h):
    for base in (y, y + h):
        cv.debut()
        cv.points([(x, base), (x + l, base), (x + l / 2, y + h / 2)], ferme=True)
        cv.remplir_tracer()


FORMES = {
    'process': _processus, 'process2': _processus, 'internalStorage': _stockage_interne,
    'tape': _bande, 'document': _document, 'dataStorage': _stockage_donnees, 'or': _ou, 'xor': _ou_exclusif,
    'manualInput': polygone(_saisie_manuelle), 'loopLimit': polygone(_limite_de_boucle),
    'offPageConnector': polygone(_renvoi_de_page), 'delay': _delai, 'display': _affichage,
    'orEllipse': _ellipse_barree(_barres_ou), 'sumEllipse': _ellipse_barree(_barres_somme),
    'lineEllipse': _ellipse_barree(_barre_ligne), 'tapeData': _ellipse_barree(_barre_bande),
    'sortShape': _tri, 'collate': _interclassement,
}

# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Zone du libellé selon la forme : ports des getLabelBounds et getLabelMargins de draw.io
(mxShape.js, mxRectangleShape.js, mxDoubleEllipse.js, mxSwimlane.js et Shapes.js), à l'échelle 1.
draw.io : licence Apache 2.0, © JGraph Holdings Ltd et draw.io AG.

Une forme réduit la zone de la cellule soit par des marges (gauche, haut, droite, bas), que
draw.io tourne et retourne avec elle, soit en calculant la zone elle-même.
"""
from __future__ import annotations

from .effets import boite_dirigee
from .formes_outils import FACTEUR_ARRONDI, est_arrondie
from .scene import arrondi
from .styles import HAUTEUR_TITRE, actif, nombre, valeur

CYLINDRE_MAX = 40           # mxCylinder.maxHeight
A_PLAT = ('east', 'west')


def _si_borne(marges):
    """Marges qui ne valent qu'avec boundedLbl=1."""
    return lambda s, l, h: marges(s, l, h) if actif(s, 'boundedLbl') else None


def _cylindre(s, l, h) -> tuple:
    return (0, min(CYLINDRE_MAX, h * nombre(s, 'size', 0.15) * 2), 0, 0)


def _cylindre3(s, l, h) -> tuple:
    taille = nombre(s, 'size', 15) / (1 if valeur(s, 'lid', True) else 2)
    return (0, min(h, taille * 2), 0, max(0, taille * 0.3))


def _note2(s, l, h) -> tuple:
    taille = nombre(s, 'size', 15)
    return (0, min(h, taille), 0, max(0, taille))


def _dossier(s, l, h) -> tuple:
    haut = nombre(s, 'tabHeight', 15)
    if not actif(s, 'labelInHeader'):
        return (0, min(h, haut), 0, 0)
    large = nombre(s, 'tabWidth', 15)
    arc = nombre(s, 'arcSize', 0.1)
    if not actif(s, 'absoluteArcSize'):
        arc = min(l, h) * arc
    arc = min(arc, l * 0.5, (h - haut) * 0.5) if actif(s, 'rounded') else 0
    reste = (min(l, l - large), min(h, h - haut))
    if s.get('tabPosition', 'right') == 'left':
        return (arc, 0, *reste)
    return (reste[0], 0, arc, reste[1])


# getLabelMargins : nom de forme → marges(style, largeur, hauteur) ou None.
MARGES = {
    'cube': _si_borne(lambda s, l, h: (nombre(s, 'size', 20), nombre(s, 'size', 20), 0, 0)),
    'datastore': lambda s, l, h: (0, 2.5 * min(h / 2, arrondi(h / 8) + nombre(s, 'strokeWidth', 1) - 1), 0, 0),
    'note2': _si_borne(_note2),
    'umlState': _si_borne(lambda s, l, h: (10, 0, 0, 0) if valeur(s, 'umlStateConnection') is not None else None),
    'document': _si_borne(lambda s, l, h: (0, 0, 0, nombre(s, 'size', 0.3) * h)),
    'cylinder3': _si_borne(_cylindre3),
    'folder': _si_borne(_dossier),
    'callout': lambda s, l, h: (0, 0, 0, nombre(s, 'size', 30)),
    'umlBoundary': lambda s, l, h: (l / 6, 0, 0, 0),
    'umlFrame': lambda s, l, h: (0, 0, l - nombre(s, 'width', 60), h - nombre(s, 'height', 30)),
    'manualInput': _si_borne(lambda s, l, h: (0, nombre(s, 'size', 30), 0, 0)),
    **{nom: _si_borne(_cylindre) for nom in ('cylinder', 'waypoint', 'isoCube', 'note', 'message', 'module',
                                              'component')},
}


def _rentree(zone: tuple, marge: float) -> tuple:
    x, y, l, h = zone
    return (x + marge, y + marge, l - 2 * marge, h - 2 * marge)


def _double(facteur: int):
    """Double contour (double=1) : le libellé se loge dans le contour intérieur."""
    def zone_de(s, zone):
        if valeur(s, 'double') != 1:
            return zone
        return _rentree(zone, max(2, nombre(s, 'strokeWidth', 1) + 1) * facteur + nombre(s, 'margin'))
    return zone_de


def _double_ellipse(s, zone) -> tuple:
    defaut = min(3 + nombre(s, 'strokeWidth', 1), zone[2] / 5, zone[3] / 5)
    return _rentree(zone, nombre(s, 'margin', defaut))


def _au_dessus_du_pied(s, zone) -> tuple:
    """mxRectangleShape.getLabelBounds : le pied (footerSize) est retiré de la zone."""
    x, y, l, h = zone
    return (x, y, l, h - min(h, max(0.0, nombre(s, 'footerSize'))))


def _ruban(s, zone) -> tuple:
    if not actif(s, 'boundedLbl'):
        return zone
    x, y, l, h = zone
    taille = nombre(s, 'size', 0.4)
    if s.get('direction', 'east') in A_PLAT:
        return (x, y + h * taille, l, h - 2 * h * taille)
    return (x + l * taille, y, l - 2 * l * taille, h)


def _processus(s, zone) -> tuple:
    x, y, l, h = zone
    if s.vrai('horizontal', True) != (s.get('direction', 'east') in A_PLAT):
        return zone
    retrait = nombre(s, 'size', 0.1)
    if actif(s, 'fixedSize'):
        retrait = max(0.0, min(l, retrait))
    else:
        retrait = l * max(0.0, min(1.0, retrait))
        if est_arrondie(s):
            f = nombre(s, 'arcSize', FACTEUR_ARRONDI * 100) / 100
            retrait = max(retrait, min(l * f, h * f))
    return (x + arrondi(retrait), y, l - arrondi(2 * retrait), h)


def _ligne_de_vie(s, zone) -> tuple:
    x, y, l, h = zone
    plafond = h / 2 if valeur(s, 'lifelineMirror', 0) == 1 else h
    return (x, y, l, max(0.0, min(plafond, nombre(s, 'size', 40))))


def _bandeau(s, zone: tuple) -> tuple:
    """Zone du titre d'un couloir (mxSwimlane.getLabelBounds)."""
    x, y, l, h = zone
    titre = max(0.0, s.nb('startSize', HAUTEUR_TITRE))
    direction = s.get('direction', 'east')
    debout = direction not in A_PLAT
    a_plat = s.vrai('horizontal', True) != debout
    inverse = direction in ('south', 'west')
    au_bout = (not a_plat and s.vrai('flipH') != inverse) or (a_plat and s.vrai('flipV') != inverse)
    if debout:
        t = min(l, titre)
        return (x + l - t if au_bout else x, y, t, h)
    t = min(h, titre)
    return (x, y + h - t if au_bout else y, l, t)


# getLabelBounds redéfinis : nom de forme → zone(style, zone de la cellule).
ZONES = {
    'swimlane': _bandeau, 'tape': _ruban, 'process': _processus, 'process2': _processus,
    'rhombus': _double(2), 'sortShape': _double(2), 'ext': _double(1),
    'doubleEllipse': _double_ellipse, 'endState': _double_ellipse,
    'umlControl': lambda s, zone: (zone[0], zone[1] + zone[3] / 8, zone[2], zone[3] * 7 / 8),
    'umlLifeline': _ligne_de_vie,
    **{nom: _au_dessus_du_pied for nom in ('rectangle', 'label', 'image', 'plus', 'transparent',
                                           'associativeEntity', 'internalStorage')},
}


def zone_libelle(s, zone: tuple, texte_couche: bool) -> tuple:
    """Zone où la forme loge son libellé, `zone` étant celle de la cellule (shape.getLabelBounds).

    `texte_couche` : le texte est écrit à la verticale (horizontal=0), dans une zone déjà transposée.
    """
    nom = s.get('shape')
    if nom in ZONES:
        return ZONES[nom](s, zone)
    marges = MARGES.get(nom)
    if marges is None:
        return zone
    direction = s.get('direction', 'east')
    l, h = zone[2], zone[3]
    if texte_couche and direction in A_PLAT:     # les marges se calculent sur la forme, non sur le texte
        l, h = h, l
    m = marges(s, l, h)
    if m is None:
        return zone
    retourne_h, retourne_v = valeur(s, 'flipH', 0) == 1, valeur(s, 'flipV', 0) == 1
    if texte_couche:
        m = (m[3], m[0], m[1], m[2])
        retourne_h, retourne_v = retourne_v, retourne_h
    return boite_dirigee(zone, m, direction, retourne_h, retourne_v)

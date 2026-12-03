# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Effets que draw.io applique à la forme d'un sommet, quelle qu'elle soit (mxShape.paint) :
orientation, rotation, retournements, opacités et dégradé du fond.

Les formes sont dessinées droites, dans `boite_de_dessin` ; `habiller` pose ensuite
sur chacune ce que le style demande pour la cellule entière.
"""
from __future__ import annotations

import math

from .geometrie_plane import boite_exacte
from .scene import (Forme, Groupe, ImageScene, Libelle, Transformation, appliquer, arrondi, degrade_de_boite,
                    rotation_autour, transposee)
from .styles import OMBRE_DECALAGE

ROTATION_DIRECTION = {'north': 270.0, 'west': 180.0, 'south': 90.0}     # mxShape.getShapeRotation


def _couchee(s) -> bool:
    return s.get('direction') in ('north', 'south')


def rotation_forme(s) -> float:
    return s.nb('rotation') + ROTATION_DIRECTION.get(s.get('direction'), 0.0)


def boite_de_dessin(c, gabarit: bool = False) -> tuple:
    """Boîte où la forme se dessine : transposée si elle pointe au nord ou au sud.

    Un gabarit gère lui-même cette orientation (mxStencil.computeAspect).
    """
    return transposee(c.boite) if _couchee(c.style) and not gabarit else c.boite


def boite_dirigee(boite: tuple, marges: tuple, direction: str, retourne_h: bool, retourne_v: bool) -> tuple:
    """Boîte réduite des marges (gauche, haut, droite, bas) tournées et retournées avec la forme
    (mxUtils.getDirectedBounds)."""
    x, y, l, h = boite
    debout = direction in ('north', 'south')
    gauche, haut, droite, bas = (arrondi(max(0, min(limite, m))) for m, limite in zip(marges, (l, h, l, h)))
    if retourne_v if debout else retourne_h:
        gauche, droite = droite, gauche
    if retourne_h if debout else retourne_v:
        haut, bas = bas, haut
    if direction == 'south':
        gauche, haut, droite, bas = bas, gauche, haut, droite
    elif direction == 'west':
        gauche, haut, droite, bas = droite, bas, gauche, haut
    elif direction == 'north':
        gauche, haut, droite, bas = haut, droite, bas, gauche
    return (x + gauche, y + haut, l - droite - gauche, h - bas - haut)


def retournements(s, gabarit: bool = False, croiser: bool = True) -> tuple:
    """(retourné à l'horizontale, à la verticale) ; une forme couchée échange les deux si `croiser`."""
    h, v = s.vrai('flipH'), s.vrai('flipV')
    if gabarit:             # anciennes clés propres aux gabarits
        h, v = h or s.vrai('stencilFlipH'), v or s.vrai('stencilFlipV')
    return (v, h) if croiser and _couchee(s) else (h, v)


def transformation(c, gabarit: bool = False) -> Transformation | None:
    """Rotation et retournements de la cellule, autour du centre de sa boîte."""
    h, v = retournements(c.style, gabarit)
    rotation = rotation_forme(c.style)
    if not rotation and not h and not v:
        return None
    x, y, l, haut = c.boite
    return Transformation(rotation, h, v, x + l / 2, y + haut / 2)


def opacites(s) -> tuple:
    """(opacité du fond, opacité du trait) demandées par le style, de 0 à 1."""
    alpha = s.nb('opacity', 100) / 100
    return alpha * s.nb('fillOpacity', 100) / 100, alpha * s.nb('strokeOpacity', 100) / 100


def boite_englobante(c) -> tuple:
    """(x0, y0, x1, y1) occupés par la forme : trait, ombre et rotation compris (mxShape.updateBoundingBox)."""
    s = c.style
    x, y, l, h = transposee(c.boite) if _couchee(s) else c.boite
    if s.vrai('shadow'):
        l, h = l + math.ceil(OMBRE_DECALAGE[0]), h + math.ceil(OMBRE_DECALAGE[1])
    demi = s.nb('strokeWidth', 1) / 2
    x0, y0, x1, y1 = x - demi, y - demi, x + l + demi, y + h + demi
    rotation = rotation_forme(s)
    if not rotation:
        return (x0, y0, x1, y1)
    m = rotation_autour(rotation, (x0 + x1) / 2, (y0 + y1) / 2)
    coins = [appliquer(m, p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    return (min(p[0] for p in coins), min(p[1] for p in coins), max(p[0] for p in coins), max(p[1] for p in coins))


def _feuilles(elements: list):
    """Formes et images, y compris celles d'un groupe anonyme (ombre portée)."""
    for e in elements:
        if isinstance(e, Groupe) and e.id is None:
            yield from _feuilles(e.elements)
        elif isinstance(e, (Forme, ImageScene, Libelle)):
            yield e


def habiller(c, elements: list, gabarit: bool = False) -> None:
    """Pose sur les formes déjà dessinées la transformation, les opacités et le dégradé du style."""
    s = c.style
    t = transformation(c, gabarit)
    a_fond, a_trait = opacites(s)
    fond, fin = s.couleur('fillColor'), s.couleur('gradientColor')
    for e in _feuilles(elements):
        if isinstance(e, Libelle):
            # Texte d'un gabarit : il suit la forme (mxSvgCanvas2D.plainText écrit la transformation de la
            # toile). Un retournement simple déplace l'ancre sans écrire le texte en miroir.
            if t is not None:
                e.x, e.y = appliquer(t.matrice(), (e.x, e.y))
                e.rotation += t.rotation + (180.0 if t.retourne_h and t.retourne_v else 0.0)
            continue
        if e.transformation is None:
            e.transformation = t
        if isinstance(e, ImageScene):
            e.opacite *= a_fond
            continue
        e.opacite_fond *= a_fond
        e.opacite_trait *= a_trait
        # Le dégradé remplace le fond du style partout où la forme l'emploie tel quel.
        if fond and fin and e.degrade is None and e.fond == fond.lower():
            boite = boite_exacte(e.cmds)
            if boite and boite[2] > boite[0] and boite[3] > boite[1]:
                e.degrade = degrade_de_boite(boite, ((0.0, e.fond, 1.0), (1.0, fin.lower(), 1.0)),
                                             s.get('gradientDirection'))

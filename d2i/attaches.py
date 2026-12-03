# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Extrémités des arêtes : sommet réellement visé, point d'attache fixe ou flottant.

Port de mxGraphView (getVisibleTerminal, getFixedTerminalPoint, getFloatingTerminalPoint,
getPerimeterPoint, getPerimeterBounds) et de mxGraph.getConnectionPoint, à l'échelle 1.
draw.io : licence Apache 2.0, © JGraph Holdings Ltd et draw.io AG.
"""
from __future__ import annotations

from .effets import ROTATION_DIRECTION, retournements
from .formes import boite_utile, est_gabarit
from .perimetres import perimetre
from .scene import centre, tourner, transposee


def sommet_vise(diag, ident: str | None):
    """Sommet où l'arête s'attache vraiment : le plus haut ancêtre replié du terminal, sinon lui-même.

    None si le terminal est absent, masqué, ou n'est qu'un calque (mxGraphView.getVisibleTerminal).
    """
    cellule = diag.par_id.get(ident) if ident else None
    meilleur, courant = cellule, cellule
    while courant is not None:
        if not meilleur.visible or courant.replie:
            meilleur = courant
        courant = courant.parent
    if meilleur is None or meilleur.parent is None or meilleur.parent.parent is None:
        return None
    return meilleur if meilleur.sommet and meilleur.boite and meilleur.visible else None


def _affiche(cellule) -> bool:
    """Vrai si draw.io dessine la cellule : elle et ses ancêtres visibles, aucun ancêtre replié."""
    if not cellule.visible:
        return False
    ancetre = cellule.parent
    while ancetre is not None:
        if not ancetre.visible or ancetre.replie:
            return False
        ancetre = ancetre.parent
    return True


def port(diag, style_arete, source: bool, terminal):
    """Sommet désigné par sourcePort ou targetPort, s'il est affiché ; sinon `terminal`
    (mxGraphView.getTerminalPort)."""
    cellule = diag.par_id.get(style_arete.get('sourcePort' if source else 'targetPort'))
    if cellule is not None and cellule.sommet and cellule.boite and _affiche(cellule):
        return cellule
    return terminal


def _marge(t, bord: float) -> float:
    return bord + t.style.nb('perimeterSpacing')


def boite_perimetre(t, bord: float = 0.0) -> tuple:
    """Boîte que le périmètre du sommet entoure, agrandie de `bord` et de son perimeterSpacing."""
    x, y, l, h = boite_utile(t)
    marge = _marge(t, bord)
    return (x - marge, y - marge, l + 2 * marge, h + 2 * marge)


def point_perimetre(t, suivant: tuple, orthogonal: bool, bord: float = 0.0) -> tuple:
    """Point du périmètre de `t` visé depuis `suivant` (mxGraphView.getPerimeterPoint)."""
    s = t.style
    nom = s.get('perimeter')
    boite = boite_perimetre(t, bord)
    if nom in (None, '', 'none') or (boite[2] <= 0 and boite[3] <= 0):
        return centre(t.boite)
    cx, cy = centre(boite)
    miroir_h, miroir_v = retournements(s, est_gabarit(s), croiser=False)

    def miroir(p: tuple) -> tuple:
        return (2 * cx - p[0] if miroir_h else p[0], 2 * cy - p[1] if miroir_v else p[1])

    point = perimetre(nom, boite, s, miroir(suivant), orthogonal, _marge(t, bord))
    return miroir(point) if point is not None else centre(t.boite)


def point_fixe(style_arete, t, source: bool) -> tuple | None:
    """Point d'attache imposé par exitX/exitY ou entryX/entryY (mxGraph.getConnectionPoint)."""
    cle = 'exit' if source else 'entry'
    if t is None or f'{cle}X' not in style_arete or f'{cle}Y' not in style_arete:
        return None
    s = t.style
    boite = boite_perimetre(t)
    pivot = centre(boite)
    direction = s.get('direction')
    if direction in ('north', 'south'):
        boite = transposee(boite)
    point = (boite[0] + style_arete.nb(f'{cle}X') * boite[2] + style_arete.nb(f'{cle}Dx'),
             boite[1] + style_arete.nb(f'{cle}Y') * boite[3] + style_arete.nb(f'{cle}Dy'))
    miroir_h, miroir_v = retournements(s, est_gabarit(s))
    point = (2 * pivot[0] - point[0] if miroir_h else point[0], 2 * pivot[1] - point[1] if miroir_v else point[1])
    if s.vrai('anchorPointDirection', True):
        point = tourner(point, ROTATION_DIRECTION.get(direction, 0.0), pivot)
    if style_arete.vrai(f'{cle}Perimeter', True):
        point = point_perimetre(t, point, False)
    return tourner(point, s.nb('rotation'), pivot)


def point_flottant(style_arete, t, suivant: tuple, source: bool, orthogonal: bool) -> tuple:
    """Point où l'arête touche le périmètre de `t` (mxGraphView.getFloatingTerminalPoint)."""
    rotation = t.style.nb('rotation')
    pivot = centre(t.boite)
    bord = style_arete.nb('perimeterSpacing') + style_arete.nb(
        'sourcePerimeterSpacing' if source else 'targetPerimeterSpacing')
    quart = rotation % 90 == 0
    point = point_perimetre(t, tourner(suivant, -rotation, pivot), quart and orthogonal, bord)
    return tourner(point, rotation, pivot)

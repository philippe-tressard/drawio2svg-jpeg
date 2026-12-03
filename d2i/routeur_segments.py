# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Socle des routeurs d'arête de draw.io et routeur par segments (mxEdgeStyle.SegmentConnector).

Port de mxgraph/src/view/mxEdgeStyle.js, mxGraphView.js et mxUtils.js de draw.io (licence Apache 2.0,
© JGraph Holdings Ltd et draw.io AG), à l'échelle 1 et sans translation de la vue.

Comme dans la source, une fonction de routage reçoit `(arete, source, cible, reperes, resultat)`.
`resultat` arrive garni du seul point de départ (None s'il flotte sur le périmètre du sommet) et
reçoit les points intermédiaires : plusieurs fonctions lisent ce premier élément, d'où sa présence.
Ce module ne dépend que de `styles` : `routeur_orth` puis `routeurs` s'appuient sur lui.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from .styles import nombre, valeur

OUEST, NORD, SUD, EST, TOUTES = 1, 2, 4, 8, 15      # mxConstants.DIRECTION_MASK_*
TOLERANCE = 1                                       # « tol » de SegmentConnector, en unités du modèle
_CENTRES_ROUTAGE = ('routingCenterX', 'routingCenterY')
# portConstraint : côté désigné par chaque nom, selon le quart de tour du sommet.
_COTES_PORT = (('north', (NORD, EST, SUD, OUEST)), ('west', (OUEST, NORD, EST, SUD)),
               ('south', (SUD, OUEST, NORD, EST)), ('east', (EST, SUD, OUEST, NORD)))


def arrondi(v: float, decimales: int = 0) -> float:
    """Math.round(v · 10ⁿ) / 10ⁿ : au plus proche, la demie vers +∞ (round() de Python l'envoie au pair)."""
    k = 10 ** decimales
    return math.floor(v * k + 0.5) / k


def hors_echelle(v: float) -> float:
    """mxUtils.unscale à l'échelle 1 et sans translation : il n'en reste qu'un arrondi à 10⁻⁶."""
    return arrondi(v, 6)


def dixieme(v: float) -> float:
    """Arrondi au dixième de scalePointArray et de scaleCellState."""
    return arrondi(hors_echelle(v), 1)


@dataclass
class EtatSommet:
    """Équivalent de mxCellState pour un sommet. Sans taille ni style, c'est le point fixe que la
    source fabrique par « new mxCellState() »."""
    x: float
    y: float
    largeur: float = 0.0
    hauteur: float = 0.0
    style: dict | None = None
    x_relatif: float | None = None      # abscisse d'une géométrie relative, None sinon

    def cote(self, axe: int) -> tuple:
        """(début, étendue) sur l'axe 0 (x) ou 1 (y)."""
        return (self.x, self.largeur) if axe == 0 else (self.y, self.hauteur)

    def couvre(self, axe: int, v: float) -> bool:
        debut, etendue = self.cote(axe)
        return debut <= v <= debut + etendue

    def contient(self, x: float, y: float) -> bool:
        """mxUtils.contains."""
        return self.couvre(0, x) and self.couvre(1, y)

    def centre_routage(self, axe: int) -> float:
        """mxGraphView.getRoutingCenterX (axe 0) ou getRoutingCenterY (axe 1)."""
        debut, etendue = self.cote(axe)
        return debut + etendue / 2 + nombre(self.style, _CENTRES_ROUTAGE[axe]) * etendue

    def au_dixieme(self) -> EtatSommet:
        """mxEdgeStyle.scaleCellState : copie au rectangle arrondi."""
        return replace(self, x=dixieme(self.x), y=dixieme(self.y),
                       largeur=dixieme(self.largeur), hauteur=dixieme(self.hauteur))


@dataclass
class EtatArete:
    """Ce que les routeurs lisent de l'mxCellState de l'arête : son style et ses absolutePoints,
    réduits à [p0, pe] au moment du routage (None pour une extrémité flottante)."""
    style: dict
    p0: tuple | None
    pe: tuple | None
    grille: float = 10.0                # mxGraph.gridSize, segment par défaut de Loop

    def extremites_au_dixieme(self) -> list:
        """mxEdgeStyle.scalePointArray appliqué à absolutePoints."""
        return [None if p is None else (dixieme(p[0]), dixieme(p[1])) for p in (self.p0, self.pe)]


def contraintes_port(terminal: EtatSommet, arete: EtatArete, source: bool, defaut: int) -> int:
    """Port de mxUtils.getPortConstraints : masque des côtés par où l'arête peut toucher le sommet."""
    directions = valeur(terminal.style, 'portConstraint',
                        valeur(arete.style, 'sourcePortConstraint' if source else 'targetPortConstraint'))
    if directions is None:
        return defaut
    rotation = nombre(terminal.style, 'rotation') if nombre(terminal.style, 'portConstraintRotation') == 1 else 0
    quart = 0
    if rotation > 45:
        quart = 2 if rotation >= 135 else 1
    elif rotation < -45:
        quart = 2 if rotation <= -135 else 3
    masque = 0
    for nom, cotes in _COTES_PORT:
        if nom in str(directions):
            masque |= cotes[quart]
    return masque


def _coude_d_extremite(fixe, canal: EtatSommet | None, indice, pt, horizontal: bool):
    """Coude à poser entre une extrémité et le point de passage voisin `indice`, ou None s'ils sont
    alignés : point fixe de même coordonnée, ou point de passage dans le canal du sommet flottant."""
    axe = 1 if horizontal else 0
    if fixe is not None:
        decale = fixe[axe] != indice[axe]
    else:
        decale = canal is not None and not canal.couvre(axe, indice[axe])
    if not decale:
        return None
    return (pt[0], indice[1]) if horizontal else (indice[0], pt[1])


def connecteur_segments(arete: EtatArete, source_vue, cible_vue, reperes: list, resultat: list) -> None:
    """Port de mxEdgeStyle.SegmentConnector : segments alternativement horizontaux et verticaux
    passant par les points de passage. Les « canaux » (mxGraphView.getChannelBounds) sont ici les
    boîtes des sommets : la variante de Graph.js pour les contours qui n'atteignent pas la boîte
    (nuage, polygone arrondi, périmètre de contour) n'est pas portée."""
    pts = arete.extremites_au_dixieme()
    source = source_vue.au_dixieme() if source_vue is not None else None
    cible = cible_vue.au_dixieme() if cible_vue is not None else None
    provisoires = []                    # tempPoints
    dernier = None                      # lastPushed
    if resultat and resultat[0] is not None:
        dernier = (hors_echelle(resultat[0][0]), hors_echelle(resultat[0][1]))
    horizontal = True                   # le premier segment quitte-t-il la source à l'horizontale ?
    indice = None                       # hint

    def pousser(p) -> None:             # pushPoint : rien à moins d'une tolérance du dernier point
        nonlocal dernier
        p = (arrondi(p[0], 1), arrondi(p[1], 1))
        if dernier is None or abs(dernier[0] - p[0]) >= TOLERANCE or abs(dernier[1] - p[1]) >= TOLERANCE:
            resultat.append(p)
            dernier = p

    pt = pts[0]
    if pt is None and source is not None:
        pt = [source.centre_routage(0), source.centre_routage(1)]
    elif pt is not None:
        pt = list(pt)
    pe = None                           # « var pe » de la source : affecté seulement avec des points de passage

    if reperes:
        indices = [[hors_echelle(r[0]), hors_echelle(r[1])] for r in reperes if r is not None]
        if not indices:
            return
        # Aligne le premier et le dernier point de passage sur les extrémités voisines.
        pe = pts[1]
        for fixe, voisin in ((pt, indices[0]), (pe, indices[-1])):
            for axe in (0, 1):
                if fixe is not None and abs(voisin[axe] - fixe[axe]) < TOLERANCE:
                    voisin[axe] = fixe[axe]
        indice = indices[0]

        # Orientation du premier segment : alignement sur un point fixe ou sur le canal d'un sommet,
        # jugé à la source puis, à défaut, à la cible.
        terme, point, courant = source, pts[0], indice
        for tour in range(2):
            if point is not None:
                terme = None
            aligne_v = point is not None and point[0] == courant[0]
            aligne_h = point is not None and point[1] == courant[1]
            dans_h = terme is not None and terme.couvre(1, courant[1])
            dans_v = terme is not None and terme.couvre(0, courant[0])
            canal_h = aligne_h or (point is None and dans_h)
            canal_v = aligne_v or (point is None and dans_v)
            # Point de passage dans les deux canaux, ou confondu avec le point fixe : la source ne
            # dit rien, l'orientation se déduit de la cible.
            if not (tour == 0 and ((canal_h and canal_v) or (aligne_v and aligne_h))):
                if point is not None and not aligne_h and not aligne_v and (dans_h or dans_v):
                    horizontal = not dans_h
                    break
                if canal_v or canal_h:
                    horizontal = canal_h
                    if tour == 1:       # remonte depuis la cible
                        horizontal = canal_h if len(indices) % 2 == 0 else canal_v
                    break
            if tour == 0:               # la source n'a pas tranché : au tour de la cible
                terme, point, courant = cible, pts[1], indices[-1]
                if aligne_v and aligne_h:
                    indices = indices[1:]

        coude = _coude_d_extremite(pts[0], source, indice, pt, horizontal)
        if coude is not None:
            provisoires.append(coude)
        axe = 1 if horizontal else 0
        pt[axe] = indice[axe]
        for indice in indices:
            horizontal = not horizontal
            axe = 1 if horizontal else 0
            pt[axe] = indice[axe]
            provisoires.append(tuple(pt))
    else:
        indice = pt

    pt = pts[1]
    if pt is None and cible is not None:
        pt = (cible.centre_routage(0), cible.centre_routage(1))
    if pt is not None and indice is not None:
        coude = _coude_d_extremite(pts[1], cible, indice, pt, horizontal)
        if coude is not None:
            provisoires.append(coude)

    # Les coudes tombés dans un sommet flottant disparaissent, sauf sur une boucle dont
    # innerLoopWaypoints garde les points de passage à l'intérieur de la forme.
    if source_vue is None or source_vue is not cible_vue or nombre(arete.style, 'innerLoopWaypoints') != 1:
        if pts[0] is None and source is not None:
            while provisoires and source.contient(*provisoires[0]):
                del provisoires[0]
        if pts[1] is None and cible is not None:
            while provisoires and cible.contient(*provisoires[-1]):
                del provisoires[-1]
    for p in provisoires:
        pousser(p)

    # Retire le dernier point s'il est à une tolérance de l'extrémité fixe, puis aligne le précédent.
    fin = resultat[-1] if resultat else None
    if (pe is not None and fin is not None and abs(pe[0] - hors_echelle(fin[0])) <= TOLERANCE
            and abs(pe[1] - hors_echelle(fin[1])) <= TOLERANCE):
        resultat.pop()
        # La source aligne aussi le point de départ quand il devient le dernier : il n'est pas
        # rendu par ce routeur, seul un point intermédiaire est donc déplacé ici.
        if len(resultat) > 1:
            avant = resultat[-1]
            resultat[-1] = tuple(pe[axe] if abs(hors_echelle(avant[axe]) - pe[axe]) < TOLERANCE else avant[axe]
                                 for axe in (0, 1))

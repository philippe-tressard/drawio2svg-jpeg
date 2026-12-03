# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Styles d'arête de draw.io : choix du routeur et routeurs autres qu'orthogonaux.

Port de mxgraph/src/view/mxEdgeStyle.js (EntityRelation, Loop), des copies de js/grapheditor/Graph.js
qui les remplacent dans le registre (ElbowConnector, SideToSide, TopToBottom), de Shapes.js
(IsometricConnector) et de mxGraphView.js (getEdgeStyle, isLoopStyleEnabled, removeDuplicatePoints).
draw.io : licence Apache 2.0, © JGraph Holdings Ltd et draw.io AG. Échelle 1, translation nulle.

SegmentConnector vit dans `routeur_segments` avec le socle commun, OrthConnector dans `routeur_orth` :
le second s'en remet au premier, et ce module-ci les appelle tous les deux.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .routeur_orth import connecteur_orth
from .routeur_segments import (EST, OUEST, EtatArete, EtatSommet, arrondi, connecteur_segments,
                               contraintes_port, hors_echelle)
from .styles import Style, actif, nombre, valeur

SEGMENT_ENTITE = 30             # mxConstants.ENTITY_SEGMENT
ECART_DOUBLON = 0.01            # tolérance de removeDuplicatePoints
# Vecteurs de base isométriques de Shapes.js : (1, 0) tourné de -30° et de -150°.
_ISO_H = (math.cos(math.radians(-30)), math.sin(math.radians(-30)))
_ISO_V = (math.cos(math.radians(-150)), math.sin(math.radians(-150)))
_SANS_STYLE = object()          # aucun style d'arête : draw.io relie les points de passage tels quels


@dataclass
class Extremite:
    """Sommet d'extrémité d'une arête, vu par un routeur (équivalent de mxCellState)."""
    boite: tuple                        # (x, y, largeur, hauteur) absolus
    style: Style                        # style du sommet
    # Abscisse de la géométrie du sommet quand elle est relative (relative="1"), None sinon :
    # EntityRelation en déduit le côté par lequel l'arête touche un port.
    x_relatif: float | None = None


def _a_gauche(arete: EtatArete, sommet, fixe, autre, autre_fixe, est_source: bool) -> bool:
    """EntityRelation : l'arête touche-t-elle `sommet` par sa gauche ? Par défaut non pour la
    source et oui pour la cible ; sinon selon la géométrie relative du sommet ou la position de
    l'autre extrémité, puis selon ses contraintes de port s'il n'a pas de point d'attache fixe."""
    gauche = not est_source
    if sommet is not None:
        if sommet.x_relatif is not None:
            gauche = sommet.x_relatif <= 0.5
        elif autre is not None:
            bord_autre = autre_fixe[0] if autre_fixe is not None else autre.x + autre.largeur
            gauche = hors_echelle(bord_autre) < hors_echelle(fixe[0] if fixe is not None else sommet.x)
        if fixe is None:
            contrainte = contraintes_port(sommet, arete, est_source, 0)
            if contrainte not in (0, OUEST + EST):
                gauche = contrainte == OUEST
    return gauche


def relation_entite(arete: EtatArete, source, cible, reperes: list, resultat: list) -> None:
    """Port de mxEdgeStyle.EntityRelation : l'arête quitte et rejoint les sommets par leurs flancs,
    à l'horizontale, sur un segment de longueur `segment` (schémas de bases de données)."""
    segment = nombre(arete.style, 'segment', SEGMENT_ENTITE)
    p0, pe = arete.p0, arete.pe
    source_a_gauche = _a_gauche(arete, source, p0, cible, pe, True)
    if p0 is not None:
        source = EtatSommet(p0[0], p0[1])
    elif source is None:
        return
    cible_a_gauche = _a_gauche(arete, cible, pe, source, p0, False)
    if pe is not None:
        cible = EtatSommet(pe[0], pe[1])
    elif cible is None:
        return

    x0 = source.x if source_a_gauche else source.x + source.largeur
    y0 = source.centre_routage(1)
    xe = cible.x if cible_a_gauche else cible.x + cible.largeur
    ye = cible.centre_routage(1)
    depart = (x0 + (-segment if source_a_gauche else segment), y0)
    arrivee = (xe + (-segment if cible_a_gauche else segment), ye)
    if source_a_gauche == cible_a_gauche:
        # Sorties du même côté : un seul segment vertical au-delà des deux sommets.
        x = min(x0, xe) - segment if source_a_gauche else max(x0, xe) + segment
        resultat += [(x, y0), (x, ye)]
    elif (hors_echelle(depart[0]) < hors_echelle(arrivee[0])) == source_a_gauche:
        milieu = y0 + (ye - y0) / 2
        resultat += [depart, (depart[0], milieu), (arrivee[0], milieu), arrivee]
    else:
        resultat += [depart, arrivee]


def boucle(arete: EtatArete, source, cible, reperes: list, resultat: list) -> None:
    """Port de mxEdgeStyle.Loop : boucle d'un sommet sur lui-même, deux points hors du sommet."""
    if arete.p0 is not None and arete.pe is not None:
        resultat += reperes
        return
    if source is None:
        return
    pt = reperes[0] if reperes else None
    if pt is not None and source.contient(pt[0], pt[1]):
        pt = None
    x = dx = y = dy = 0.0
    segment = nombre(arete.style, 'segment', arete.grille)
    sens = valeur(arete.style, 'direction', 'west')
    if sens in ('north', 'south'):
        x, dx = source.centre_routage(0), segment
    else:
        y, dy = source.centre_routage(1), segment

    if pt is None or not source.couvre(0, pt[0]):
        if pt is not None:
            x = pt[0]
            dy = max(abs(y - pt[1]), dy)
        elif sens == 'north':
            y = source.y - 2 * dx
        elif sens == 'south':
            y = source.y + source.hauteur + 2 * dx
        elif sens == 'east':
            x = source.x - 2 * dy
        else:
            x = source.x + source.largeur + 2 * dy
    else:
        x = source.centre_routage(0)
        dx = max(abs(x - pt[0]), dy)
        y, dy = pt[1], 0
    resultat += [(x - dx, y - dy), (x + dx, y + dy)]


def _dans_sommet(sommet: EtatSommet, p) -> bool:
    """elbowContains de Graph.js : le point est-il dans le sommet, comparé en unités du modèle ?
    Le canal du sommet (getChannelBounds) est ici sa boîte, comme dans `routeur_segments`."""
    arrondie = EtatSommet(hors_echelle(sommet.x), hors_echelle(sommet.y),
                          hors_echelle(sommet.largeur), hors_echelle(sommet.hauteur))
    return arrondie.contient(hors_echelle(p[0]), hors_echelle(p[1]))


def _coude_median(arete: EtatArete, source, cible, reperes: list, resultat: list, axe: int) -> None:
    """Corps commun de SideToSide (axe 0) et de TopToBottom (axe 1), que la source écrit deux fois
    en échangeant x et y : un segment médian, de coordonnée commune sur `axe`, relie les extrémités
    à la hauteur de leur centre de routage, ou du point de passage s'il est en face du sommet."""
    travers = 1 - axe
    pt = reperes[0] if reperes else None
    if arete.p0 is not None:
        source = EtatSommet(arete.p0[0], arete.p0[1])
    if arete.pe is not None:
        cible = EtatSommet(arete.pe[0], arete.pe[1])
    if source is None or cible is None:
        return

    def point(commune: float, v: float) -> tuple:
        return (commune, v) if axe == 0 else (v, commune)

    def libre(p) -> bool:
        return not _dans_sommet(cible, p) and not _dans_sommet(source, p)

    def recouvrement(a: int) -> tuple:      # du plus grand début à la plus petite fin
        (debut_s, etendue_s), (debut_c, etendue_c) = source.cote(a), cible.cote(a)
        return max(debut_s, debut_c), min(debut_s + etendue_s, debut_c + etendue_c)

    debut, fin = recouvrement(axe)
    commune = pt[axe] if pt is not None else arrondi(hors_echelle(fin + (debut - fin) / 2))
    for sommet in (source, cible):
        en_face = pt is not None and sommet.couvre(travers, pt[travers])
        p = point(commune, pt[travers] if en_face else sommet.centre_routage(travers))
        if libre(p):
            resultat.append(p)

    if len(resultat) == 1:          # rien n'a suivi le point de départ : un point de secours
        if pt is not None:
            if libre(pt):
                resultat.append((pt[0], pt[1]))
        else:
            debut, fin = recouvrement(travers)
            resultat.append(point(commune, debut + (fin - debut) / 2))


def cote_a_cote(arete: EtatArete, source, cible, reperes: list, resultat: list) -> None:
    """Port de mxEdgeStyle.SideToSide (copie de Graph.js) : coude à segment médian vertical."""
    _coude_median(arete, source, cible, reperes, resultat, 0)


def haut_en_bas(arete: EtatArete, source, cible, reperes: list, resultat: list) -> None:
    """Port de mxEdgeStyle.TopToBottom (copie de Graph.js) : coude à segment médian horizontal."""
    _coude_median(arete, source, cible, reperes, resultat, 1)


def connecteur_coude(arete: EtatArete, source, cible, reperes: list, resultat: list) -> None:
    """Port de mxEdgeStyle.ElbowConnector (copie de Graph.js) : TopToBottom ou SideToSide selon la
    place du point de passage, le contact des deux sommets ou la clé « elbow »."""
    pt = reperes[0] if reperes else None
    vertical = horizontal = False
    if source is not None and cible is not None:
        gauches, droites = (source.x, cible.x), (source.x + source.largeur, cible.x + cible.largeur)
        hauts, bas = (source.y, cible.y), (source.y + source.hauteur, cible.y + cible.hauteur)
        if pt is not None:
            vertical = pt[1] < min(hauts) or pt[1] > max(bas)
            horizontal = pt[0] < min(gauches) or pt[0] > max(droites)
        else:
            vertical = hors_echelle(max(gauches)) == hors_echelle(min(droites))
            horizontal = not vertical and hors_echelle(max(hauts)) == hors_echelle(min(bas))
    if not horizontal and (vertical or arete.style.get('elbow') == 'vertical'):
        haut_en_bas(arete, source, cible, reperes, resultat)
    else:
        cote_a_cote(arete, source, cible, reperes, resultat)


def connecteur_isometrique(arete: EtatArete, source, cible, reperes: list, resultat: list) -> None:
    """Port de mxEdgeStyle.IsometricConnector (Shapes.js) : segments à ±30° de l'horizontale,
    par le point de passage ou, à défaut, par le milieu des deux extrémités."""
    pt = reperes[0] if reperes else None
    p0, pe = arete.p0, arete.pe
    if p0 is None and source is not None:
        p0 = (source.x + source.largeur / 2, source.y + source.hauteur / 2)
    if pe is None and cible is not None:
        pe = (cible.x + cible.largeur / 2, cible.y + cible.hauteur / 2)
    if p0 is None or pe is None:
        return
    (a1, a2), (b1, b2) = _ISO_H, _ISO_V
    horizontal_d_abord = valeur(arete.style, 'elbow', 'horizontal') == 'horizontal'
    dernier = p0

    def ligne_vers(x: float, y: float, deux_segments: bool) -> None:
        nonlocal dernier
        c1, c2 = x - dernier[0], y - dernier[1]
        # Décompose le déplacement sur les deux vecteurs de base.
        h = (b2 * c1 - b1 * c2) / (a1 * b2 - a2 * b1)
        v = (a2 * c1 - a1 * c2) / (a2 * b1 - a1 * b2)
        pas = [(a1 * h, a2 * h), (b1 * v, b2 * v)]
        if not horizontal_d_abord:
            pas.reverse()
        for dx, dy in (pas if deux_segments else pas[1:]):
            dernier = (dernier[0] + dx, dernier[1] + dy)
            resultat.append(dernier)

    if pt is None:
        pt = (p0[0] + (pe[0] - p0[0]) / 2, p0[1] + (pe[1] - p0[1]) / 2)
    ligne_vers(pt[0], pt[1], True)
    ligne_vers(pe[0], pe[1], False)


# mxStyleRegistry : valeur de « edgeStyle » ou de « loopStyle » → routeur. None marque un style que
# draw.io connaît et qui n'est pas porté ici.
_REGISTRE = {
    'elbowEdgeStyle': connecteur_coude,
    'entityRelationEdgeStyle': relation_entite,
    'loopEdgeStyle': boucle,
    'sideToSideEdgeStyle': cote_a_cote,
    'topToBottomEdgeStyle': haut_en_bas,
    'orthogonalEdgeStyle': connecteur_orth,
    'segmentEdgeStyle': connecteur_segments,
    'isometricEdgeStyle': connecteur_isometrique,
    'sequenceEdgeStyle': None,
}
# Routeurs qui calculent leurs points sans les caler sur des points de passage : leurs doublons
# sont retirés (mxGraphView.isDuplicatePointsRemoved, étendu par Shapes.js).
_CALCULES = (connecteur_coude, cote_a_cote, haut_en_bas, relation_entite, connecteur_isometrique)
# mxGraph.isOrthogonalEdgeStyle : routeurs dont les extrémités flottantes visent à angle droit.
_ORTHOGONAUX = (connecteur_segments, connecteur_coude, cote_a_cote, haut_en_bas, relation_entite, connecteur_orth)


def _routeur(style, p0, pe, source, cible, reperes: list, en_boucle: bool | None = None):
    """Port de mxGraphView.getEdgeStyle et isLoopStyleEnabled : la fonction de routage, None si
    elle n'est pas portée, _SANS_STYLE si l'arête n'en a pas (ou porte un nom inconnu du registre)."""
    if en_boucle is None:
        en_boucle = source is not None and source is cible
    # Une boucle d'un sommet sur lui-même prend le style de boucle, sauf avec deux points de passage
    # ou plus, ou avec orthogonalLoop et un point d'attache fixe.
    if en_boucle and len(reperes) < 2 and (not actif(style, 'orthogonalLoop') or (p0 is None and pe is None)):
        nom = valeur(style, 'loopStyle')
        if nom is None:
            return boucle               # mxGraph.defaultLoopStyle
    else:
        nom = None if actif(style, 'noEdgeStyle') else valeur(style, 'edgeStyle')
    return _REGISTRE.get(nom, _SANS_STYLE)


def est_orthogonale(style: Style) -> bool:
    """Port de mxGraph.isOrthogonal : la clé « orthogonal » du style, sinon la nature du routeur
    (draw.io le choisit ici sans regarder les sommets : le style de boucle ne compte pas)."""
    if valeur(style, 'orthogonal') is not None:
        return actif(style, 'orthogonal')
    nom = None if actif(style, 'noEdgeStyle') else valeur(style, 'edgeStyle')
    return _REGISTRE.get(nom, _SANS_STYLE) in _ORTHOGONAUX


def _etat(extremite: Extremite | None) -> EtatSommet | None:
    if extremite is None:
        return None
    x, y, largeur, hauteur = (float(v) for v in extremite.boite)
    return EtatSommet(x, y, largeur, hauteur, extremite.style, extremite.x_relatif)


def router(style: Style, p0, pe, source: Extremite | None, cible: Extremite | None, reperes: list,
           *, grille: float = 10.0, en_boucle: bool | None = None) -> list | None:
    """Points intermédiaires de l'arête, hors p0 et pe (le tableau `result` des fonctions de mxEdgeStyle).

    `style` est le style de l'arête. `p0` et `pe` sont ses extrémités fixes absolues `(x, y)`, ou
    None quand l'extrémité flotte sur le périmètre de son sommet : avec un sommet, un point non None
    est donc un point d'attache fixe (exitX/exitY, entryX/entryY). `reperes` sont les points de
    passage déjà absolus ; `source is cible` désigne une boucle sur un même sommet, sauf si `en_boucle`
    le dit (deux ports d'un même sommet : la boucle se juge sur le sommet, la route sur les ports).
    `grille` est le pas de grille du diagramme (attribut gridSize de mxGraphModel) : Loop en fait
    la longueur par défaut de ses segments.

    Renvoie None si le style d'arête demandé n'est pas porté (sequenceEdgeStyle), et `list(reperes)`
    sans style d'arête : aucun, « noEdgeStyle », un nom que draw.io ne connaît pas, ou une arête
    sans sommet ni point à l'une de ses extrémités, que draw.io n'affiche pas.
    """
    reperes = [(float(r[0]), float(r[1])) for r in reperes if r is not None]
    if (p0 is None and source is None) or (pe is None and cible is None):
        return reperes
    fonction = _routeur(style, p0, pe, source, cible, reperes, en_boucle)
    if fonction is None or fonction is _SANS_STYLE:
        return None if fonction is None else reperes
    p0 = None if p0 is None else (float(p0[0]), float(p0[1]))
    pe = None if pe is None else (float(pe[0]), float(pe[1]))
    etat_source = _etat(source)
    etat_cible = etat_source if cible is source else _etat(cible)
    resultat = [p0]
    fonction(EtatArete(style, p0, pe, grille), etat_source, etat_cible, reperes, resultat)
    return resultat[1:]


def sans_doublons(points: list, style: Style, p0, pe, source: Extremite | None,
                  cible: Extremite | None, reperes: list, en_boucle: bool | None = None) -> list:
    """Port de mxGraphView.removeDuplicatePoints : retire les points intermédiaires confondus avec
    leur voisin, pour les seuls routeurs qui calculent leurs points (une route peut finir dans un
    sommet trop proche ou qui en chevauche un autre).

    À appeler sur la suite complète `points` de l'arête, une fois ses extrémités flottantes posées
    sur les périmètres ; les autres paramètres sont ceux de `router`. Les extrémités restent."""
    pts = list(points)

    def confondus(a, b) -> bool:
        return (a is not None and b is not None
                and abs(a[0] - b[0]) < ECART_DOUBLON and abs(a[1] - b[1]) < ECART_DOUBLON)

    if len(pts) > 2 and any(confondus(a, b) for a, b in zip(pts, pts[1:])):
        fonction = _routeur(style, p0, pe, source, cible, [r for r in reperes if r is not None], en_boucle)
        if fonction in _CALCULES or (fonction is connecteur_orth and not reperes):
            i = len(pts) - 2
            while i > 0 and len(pts) > 2:
                if confondus(pts[i], pts[i + 1]) or confondus(pts[i], pts[i - 1]):
                    del pts[i]
                i -= 1
    return pts

# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Formes d'arête dérivées du connecteur : wire, filledEdge, pipe, taperedArrow et mermaidSankeyLink.

Port de draw.io 32.8 (© JGraph Holdings Ltd et draw.io AG, licence Apache 2.0) :
- mxgraph/src/shape/mxConnector.js : paintEdgeShape, createMarker, augmentBoundingBox ;
- mxgraph/src/shape/mxShape.js : getWaypoints ;
- js/grapheditor/Shapes.js : WireShape, FilledEdge, PipeShape, TaperedArrowShape (createMarker,
  paintEdgeShape, paintTaperedLine, getRoundedPoints, removeLoops, isMergedMarker) et
  MermaidSankeyLinkShape ;
- js/grapheditor/Graph.js : Graph.getCurvePoints.

Chaque forme reçoit les points peints de l'arête (mxShape.getWaypoints, extrémités non raccourcies),
son style et sa peinture : this.fill, this.stroke, this.strokewidth et les tirets du style. Elle rend
ses Formes dans l'ordre où la source les peint. La ligne de wire, filledEdge et pipe est celle du
connecteur ordinaire (ligne_arete.commandes_ligne : arrondis, courbes, sauts des points routés).

Écarts avec la source :
- échelle 1 et translation nulle (repère de la page) ; ombres non portées ;
- un chemin sans fond ni trait n'est pas rendu (la source écrit un nœud invisible) ;
- les longueurs du style sont ramenées entre 0 et BORNE : elles viennent d'un fichier non fiable ;
- un marqueur de nom inconnu, ou dont l'extrémité se confond avec le point voisin, n'est pas peint ;
- les marqueurs qui fixent eux-mêmes leur fond à la couleur du trait (sysMLLost, sysMLFound) suivent
  ici le fond du canevas, donc startFillColor et endFillColor ;
- wire : le fond laissé sur le canevas par le marqueur de départ ne déteint pas sur celui d'arrivée
  (voir `fil`) ;
- mermaidSankeyLink : le mélange « multiply » de la bande avec ce qu'elle recouvre n'est pas porté.
"""
from __future__ import annotations

import math

from .formes_outils import Canevas, borne, couleur, est_arrondie, rayon_coins
from .geometrie_plane import intersection
from .ligne_arete import PAS_COURBE, commandes_ligne, floraison, segments_courbe
from .marqueurs import creer_marqueur
from .scene import chemin, contour
from .styles import BORNE, TAILLE_MARQUEUR, valeur

PAS_ARRONDI = 8             # getRoundedPoints : segments par coin arrondi
PAS_SANKEY = 32             # MermaidSankeyLinkShape : segments de chaque bord du ruban
BOUCLE_MAX = 1000           # TaperedArrowShape.maxLoopPoints
POINTES_FONDUES = {'classic': 2, 'block': 2, 'classicThin': 3, 'blockThin': 3}    # outlineHeads : finesse
MARQUEURS_FONDUS = (*POINTES_FONDUES, 'diamond', 'diamondThin', 'doubleBlock', 'box')     # mergedMarkers
_ENCRE = '\0encre'          # couleur d'un marqueur pas encore teint (voir `teindre`)


# --- Outils communs ----------------------------------------------------------------------------

def points_peints(points: list) -> list:
    """Port de mxShape.getWaypoints à l'échelle 1 : les points de l'arête, sans ceux qui sont à moins
    d'une unité (en x et en y) de leur prédécesseur. Liste vide si un point n'est pas fini et borné."""
    pts = [(float(x), float(y)) for x, y in points]
    if not all(abs(v) < BORNE for pt in pts for v in pt):
        return []
    return pts[:1] + [pe for p0, pe in zip(pts, pts[1:]) if abs(p0[0] - pe[0]) >= 1 or abs(p0[1] - pe[1]) >= 1]


def polygone(sommets: list, style, peinture: dict) -> list:
    """Polygone fermé, rempli et tracé : begin, moveTo, lineTo…, close, fillAndStroke."""
    cv = Canevas(peinture, style)
    cv.points(sommets, ferme=True)
    cv.remplir_tracer()
    return cv.formes


def echantillons(troncon: tuple, pas: int) -> list:
    """Points d'un tronçon de Bézier aux paramètres 1/pas, 2/pas, …, 1."""
    return [floraison(troncon, u / pas, u / pas, u / pas) for u in range(1, pas + 1)]


def points_de_courbe(pts: list, bezier: bool = False, pas=lambda troncon: PAS_COURBE) -> list:
    """Port de Graph.getCurvePoints : polyligne fine de la courbe peinte par ces points (quadratiques
    par les milieux, ou cubiques de bezier=1). `pas` donne le nombre de segments d'un tronçon."""
    if len(pts) < 3:
        return pts
    return [pts[0], *(pt for troncon in segments_courbe(pts, bezier) for pt in echantillons(troncon, pas(troncon)))]


# --- Marqueurs (mxConnector.createMarker) ------------------------------------------------------

def marqueur_extremite(points: list, style, source: bool, ep: float, en_plus: float = 0.0) -> list:
    """Port de mxConnector.createMarker : formes du marqueur d'une extrémité, à passer à `teindre`.

    `points` est modifié : l'extrémité recule jusqu'où le trait doit s'arrêter. `ep` est l'épaisseur
    de l'arête (this.strokewidth), `en_plus` ce que taperedArrow ajoute à la taille du marqueur."""
    cote = 'start' if source else 'end'
    nom = valeur(style, cote + 'Arrow')
    p0, pe = (points[1], points[0]) if source else (points[-2], points[-1])
    dist = math.dist(p0, pe)
    if nom is None or dist == 0:
        return []
    taille = borne(style, cote + 'Size', TAILLE_MARQUEUR, BORNE) + en_plus
    cree = creer_marqueur(nom, pe, (pe[0] - p0[0]) / dist, (pe[1] - p0[1]) / dist, taille, ep,
                          valeur(style, cote + 'Fill') != 0, _ENCRE, source)
    if cree is None:
        return []
    points[0 if source else -1] = cree[0]
    return cree[1]


def teindre(formes: list, etat: dict, trait, fond) -> list:
    """Peint des marqueurs dans l'état du canevas : son épaisseur, ses bouts et ses jointures, sans
    tirets, avec le trait donné et, là où le marqueur remplit, le fond donné."""
    for f in formes:
        f.trait, f.epaisseur = trait, etat['epaisseur']
        f.bout, f.jointure = etat.get('bout', f.bout), etat.get('jointure', f.jointure)
        if f.fond == _ENCRE:
            f.fond = fond
    return [f for f in formes if f.fond is not None or f.trait is not None]


def debord_connecteur(style) -> float:
    """Port de mxConnector.augmentBoundingBox, hors demi-trait : place des marqueurs autour des points."""
    taille = 0.0
    if valeur(style, 'startArrow') is not None:
        taille = borne(style, 'startSize', TAILLE_MARQUEUR, BORNE) + 1
    if valeur(style, 'endArrow') is not None:
        taille = max(taille, borne(style, 'endSize', TAILLE_MARQUEUR, BORNE)) + 1
    return taille


# --- Connecteur et formes qui le repeignent ----------------------------------------------------

def _ligne(pts: list, bouts: tuple, style, etat: dict, routes) -> list:
    """mxPolyline.paintEdgeShape dans l'état de canevas donné : seul le trait reçoit les clics."""
    cmds = commandes_ligne(pts, style, routes, bouts) if etat['trait'] is not None else []
    return [chemin(cmds, **dict(etat, fond=None), evenements='stroke')] if cmds else []


def _tirets(style, peinture: dict, epaisseur: float):
    """Tirets du style pour une autre épaisseur de trait (c.setStrokeWidth, puis c.setDashed)."""
    return style.tirets(epaisseur) if peinture.get('tirets') is not None else None


def connecteur(points: list, style, peinture: dict, routes=None, **canevas) -> list:
    """Port de mxConnector.paintEdgeShape : la ligne, puis le marqueur de départ et celui d'arrivée.

    `canevas` : ce que la forme appelante a changé sur le canevas avant de peindre (trait, epaisseur,
    tirets). La géométrie des marqueurs garde l'épaisseur de `peinture`, leur fond sa couleur de trait."""
    pts, etat, encre = list(points), dict(peinture, **canevas), peinture['trait']
    depart, arrivee = (marqueur_extremite(pts, style, source, peinture['epaisseur']) for source in (True, False))
    trait_depart = couleur(style, 'startStrokeColor') if depart else None
    trait_arrivee = couleur(style, 'endStrokeColor', encre if trait_depart else etat['trait'])
    return [*_ligne(pts, (points[0], points[-1]), style, etat, routes),
            *teindre(depart, etat, trait_depart or etat['trait'], couleur(style, 'startFillColor', encre)),
            *teindre(arrivee, etat, trait_arrivee, couleur(style, 'endFillColor', encre))]


def fil(points: list, style, peinture: dict, routes=None) -> list:
    """WireShape : la ligne en trait plein, la même de la couleur de fond avec les tirets du style,
    puis les marqueurs, trait et fond de la couleur du trait.

    Non porté : la source ne refixe pas le fond entre les deux marqueurs, si bien qu'un marqueur de
    départ qui change le fond du canevas (ERzeroToOne, ERzeroToMany, sysMLReqInt, sysMLProvInt,
    sysMLLost, sysMLFound) déteint sur celui d'arrivée. Ici, celui d'arrivée garde la couleur du trait."""
    pts, bouts, encre, ep = list(points), (points[0], points[-1]), peinture['trait'], peinture['epaisseur']
    marqueurs = [f for source in (True, False) for f in marqueur_extremite(pts, style, source, ep)]
    return [*_ligne(pts, bouts, style, dict(peinture, tirets=None), routes),
            *_ligne(pts, bouts, style, dict(peinture, trait=peinture['fond']), routes),
            *teindre(marqueurs, peinture, encre, encre)]


def arete_remplie(points: list, style, peinture: dict, routes=None) -> list:
    """FilledEdge : le connecteur, puis, si le trait fait au moins 3, le même en plus fin de 2 et de
    la couleur de fond."""
    formes, ep, fond = connecteur(points, style, peinture, routes), peinture['epaisseur'], peinture['fond']
    if ep >= 3 and fond is not None:
        formes += connecteur(points, style, peinture, routes, trait=fond, epaisseur=ep - 2,
                             tirets=_tirets(style, peinture, ep - 2))
    return formes


def tuyau(points: list, style, peinture: dict, routes=None) -> list:
    """PipeShape : le connecteur en trait plein, large de `width` plus deux épaisseurs, puis l'intérieur,
    large de `width`, de la couleur de fond et avec les tirets du style."""
    largeur, fond = borne(style, 'width', 4, BORNE), peinture['fond']
    formes = connecteur(points, style, peinture, routes, epaisseur=largeur + 2 * peinture['epaisseur'], tirets=None)
    if fond is not None:
        formes += connecteur(points, style, peinture, routes, trait=fond, epaisseur=largeur,
                             tirets=_tirets(style, peinture, largeur))
    return formes


# --- taperedArrow ------------------------------------------------------------------------------

def largeurs_effilees(style) -> tuple:
    """TaperedArrowShape.getStartWidth et getEndWidth."""
    return borne(style, 'startWidth', 12, BORNE), borne(style, 'endWidth', 2, BORNE)


def _fondu(style, cote: str) -> bool:
    """TaperedArrowShape.isMergedMarker : le marqueur entre dans le chemin de la bande."""
    return (valeur(style, cote + 'Arrow') in MARQUEURS_FONDUS and valeur(style, cote + 'Fill', 1) != 0
            and valeur(style, cote + 'FillColor') is None)


def _extremite_effilee(pts: list, style, source: bool, ep: float, largeur: float) -> tuple:
    """TaperedArrowShape.createMarker : (pointe fondue dans le contour ou None, formes du marqueur).

    La pointe est celle de mxMarker.createArrow, plus large que la bande : (coin gauche, sommet, coin
    droit) dans le sens de la bande. Les autres marqueurs grandissent de la largeur de la bande."""
    cote = 'start' if source else 'end'
    finesse = POINTES_FONDUES.get(valeur(style, cote + 'Arrow')) if _fondu(style, cote) else None
    formes = marqueur_extremite(pts, style, source, ep, largeur * finesse / 2 if finesse else largeur)
    if not (finesse and formes):
        return None, formes
    (_, *sommet), (_, *c1), *_, (_, *c2), _ = formes[0].cmds
    return ((c2, sommet, c1) if source else (c1, sommet, c2)), []


def _coins_arrondis(pts: list, rayon: float) -> list:
    """TaperedArrowShape.getRoundedPoints : polyligne fine des coins que mxShape.addPoints arrondit."""
    if len(pts) < 3:
        return pts
    axe = []
    for c in contour(pts, True, rayon):
        axe += echantillons((axe[-1], c[1:3], c[3:5]), PAS_ARRONDI) if c[0] == 'Q' else [c[1:3]]
    return axe


def _sans_boucles(pts: list, longueurs: list, portee: float) -> list:
    """TaperedArrowShape.removeLoops : coupe à leur croisement les boucles locales d'un bord de la bande
    (celles dont les bouts sont à moins de `portee` le long de l'axe)."""
    n, courant, i = len(pts), pts[0], 0
    garde = [courant]
    while i < n - 1:
        croisement, j = None, i + 2
        while j < n - 1 and j < i + 2 + BOUCLE_MAX and longueurs[j] - longueurs[i + 1] <= portee:
            j += 1
        j -= 1
        while j >= i + 2 and croisement is None:    # le dernier croisement retire les boucles imbriquées
            croisement = intersection(*courant, *pts[i + 1], *pts[j], *pts[j + 1])
            j -= 1
        courant, i = (croisement, j + 1) if croisement is not None else (pts[i + 1], i + 1)
        garde.append(courant)
    return garde


def _bande(axe: list, large_debut: float, large_fin: float, pointe_debut, pointe_fin) -> list:
    """TaperedArrowShape.paintTaperedLine : contour de la bande, dont la largeur varie linéairement
    le long de l'axe, pointes fondues comprises."""
    p = [pt for i, pt in enumerate(axe) if i == 0 or tuple(pt) != tuple(axe[i - 1])]
    if len(p) < 2:
        return []
    normales, longueurs = [], [0.0]
    for a, b in zip(p, p[1:]):
        d = math.dist(a, b)
        normales.append((-(b[1] - a[1]) / d, (b[0] - a[0]) / d))
        longueurs.append(longueurs[-1] + d)
    gauche, droite = [], []
    for i, pt in enumerate(p):
        demi = (large_debut + (large_fin - large_debut) * longueurs[i] / longueurs[-1]) / 2
        n0, n1 = normales[max(0, i - 1)], normales[min(len(normales) - 1, i)]
        nx, ny = n0[0] + n1[0], n0[1] + n1[1]
        norme = math.hypot(nx, ny)
        f = demi / max(0.5, norme / 2)          # onglet borné au double de la largeur
        nx, ny = (nx / norme, ny / norme) if norme else n1
        gauche.append((pt[0] + nx * f, pt[1] + ny * f))
        droite.append((pt[0] - nx * f, pt[1] - ny * f))
    portee = 2 * max(large_debut, large_fin)
    bord = [*_sans_boucles(gauche, longueurs, portee), *(pointe_fin or ()),
            *reversed(_sans_boucles(droite, longueurs, portee)), *reversed(pointe_debut or ())]
    return [('M', *bord[0]), *(('L', *pt) for pt in bord[1:]), ('Z',)]


def _axe_effile(pts: list, style) -> list:
    """Ligne que suit la bande : paintBezierLine, paintCurvedLine ou paintLine de TaperedArrowShape."""
    bezier = valeur(style, 'bezier', 0) == 1
    if bezier or valeur(style, 'curved', 0) == 1:
        return points_de_courbe(pts, bezier)
    return _coins_arrondis(pts, max(-BORNE, min(BORNE, rayon_coins(style)))) if est_arrondie(style) else pts


def fleche_effilee(points: list, style, peinture: dict) -> list:
    """TaperedArrowShape.paintEdgeShape : la bande et les marqueurs fondus en un seul chemin, rempli
    et tracé, puis les autres marqueurs, remplis de la couleur de fond."""
    pts, ep, largeurs = list(points), peinture['epaisseur'], largeurs_effilees(style)
    (pointe_debut, m_debut), (pointe_fin, m_fin) = (
        _extremite_effilee(pts, style, source, ep, large) for source, large in zip((True, False), largeurs))
    cmds, separes = _bande(_axe_effile(pts, style), *largeurs, pointe_debut, pointe_fin), []
    for cote, marqueur in (('start', m_debut), ('end', m_fin)):
        if _fondu(style, cote):
            cmds += [c for f in marqueur for c in f.cmds]
        else:
            fond = couleur(style, cote + 'FillColor', peinture['fond'])
            separes += teindre(marqueur, peinture, peinture['trait'], fond)
    visible = cmds and (peinture['fond'] is not None or peinture['trait'] is not None)
    return [*([chemin(cmds, **peinture)] if visible else []), *separes]


# --- mermaidSankeyLink -------------------------------------------------------------------------

def largeur_sankey(style) -> float:
    """MermaidSankeyLinkShape.getEdgeWidth."""
    return max(1.0, borne(style, 'width', 10, BORNE))


def lien_sankey(points: list, style, peinture: dict) -> list:
    """MermaidSankeyLinkShape : ruban de largeur `width` autour de la cubique qui joint les deux
    extrémités par des tangentes horizontales, échantillonnée en PAS_SANKEY segments."""
    (x0, y0), (x1, y1) = points[0], points[-1]
    mx, demi, bords = (x0 + x1) / 2, largeur_sankey(style) / 2, ([], [])
    for i in range(PAS_SANKEY + 1):
        t = i / PAS_SANKEY
        u = 1 - t
        x = u * u * u * x0 + 3 * u * u * t * mx + 3 * u * t * t * mx + t * t * t * x1
        y = u * u * u * y0 + 3 * u * u * t * y0 + 3 * u * t * t * y1 + t * t * t * y1
        dx, dy = 3 * u * u * (mx - x0) + 3 * t * t * (x1 - mx), 6 * u * t * (y1 - y0)
        norme = math.hypot(dx, dy)
        if norme == 0:
            dx, dy, norme = 1.0, 0.0, 1.0
        nx, ny = -dy / norme * demi, dx / norme * demi
        bords[0].append((x + nx, y + ny))
        bords[1].append((x - nx, y - ny))
    return polygone([*bords[0], *reversed(bords[1])], style, peinture)

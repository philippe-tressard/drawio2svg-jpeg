# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0 AND LicenseRef-drawio-formes
"""Formes d'arête autres que le connecteur ordinaire : les valeurs de « shape » qu'une arête peut porter.

Port de draw.io 32.8 (© JGraph Holdings Ltd et draw.io AG, licence Apache 2.0) :
- mxgraph/src/shape/mxArrowConnector.js : paintEdgeShape, paintMarker, getCurvePoints,
  trimCurveForMarker, augmentBoundingBox (arrowConnector, base de link et de flexArrow) ;
- mxgraph/src/shape/mxArrow.js (arrow) ; mxgraph/src/util/mxUtils.js : relativeCcw ;
- mxgraph/src/shape/mxShape.js : augmentBoundingBox, getSvgBoundingBox ;
- js/grapheditor/Shapes.js : LinkShape, FlexArrowShape ; les formes dérivées de mxConnector (wire,
  filledEdge, pipe, taperedArrow, mermaidSankeyLink) sont dans formes_arete_connecteur ;
- shapes/mxArrows.js : wedgeArrow, wedgeArrowDashed, wedgeArrowDashed2 ; shapes/mxNetworks.js :
  comm_link_edge ; shapes/mxLeanMap.js : electronic_info_flow_edge, manual_info_flow_edge.

Interface :
- FORMES_ARETE[shape](points, style, peinture, routes=None) -> [Forme, …], dans l'ordre où draw.io
  peint. `points` : points absolus de l'arête, extrémités non raccourcies ; `peinture` : fond, trait,
  epaisseur et tirets lus du style (les autres clés passent telles quelles aux Formes) ; `routes` :
  ligne_arete.points_routes de l'arête, pour les formes qui peignent la ligne du connecteur ;
- marge(style, peinture=None) : débord de la forme autour de ses points (augmentBoundingBox) ;
- boite_svg(style, formes, peinture=None) : boîte exacte des formes que draw.io cadre sur leur tracé.
  Sans `peinture`, ces deux fonctions la relisent du style (formes.peinture).

Écarts avec la source :
- échelle 1 et translation nulle ; ombres non portées ; longueurs du style ramenées entre 0 et BORNE ;
- la limite d'onglet (1,42 sur le contour coudé d'un arrowConnector, 4 sur ses pointes repeintes)
  n'a pas de champ dans Forme : un coude aigu non arrondi garde sa pointe au lieu d'être abattu ;
- curved=1 d'un arrowConnector : pas d'échantillonnage calculé à l'échelle 1 (la source le règle
  sur le zoom de la vue) ;
- zigzag est une forme de sommet : sur une arête, draw.io ne peint rien (mxShape.paintEdgeShape vide).
"""
from __future__ import annotations

import math
from functools import partial
from typing import Callable, NamedTuple

from .formes import peinture as peinture_du_style
from .formes_arete_connecteur import (arete_remplie, connecteur, debord_connecteur, fil, fleche_effilee,
                                      largeur_sankey, largeurs_effilees, lien_sankey, points_de_courbe, points_peints,
                                      polygone, tuyau)
from .formes_outils import Canevas, borne, couleur, est_arrondie
from .scene import aplatir
from .styles import BORNE, valeur

FLECHE = 30         # mxConstants.ARROW_WIDTH et ARROW_SIZE (ARROW_SPACING vaut 0)
PAS_MAXIMAL = 10000     # mxShapeArrowsWedgeArrowDashed2.maxSteps


def _axe(pts: list, retrait: float = 0.0):
    """Extrémités de l'arête, chacune rapprochée de l'autre de `retrait` (part de leur écart) : (p0, pe,
    vecteur unitaire, distance) ; None si elles se confondent. Les points de passage sont ignorés."""
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    dx, dy = (x1 - x0) * (1 - 2 * retrait), (y1 - y0) * (1 - 2 * retrait)
    p0 = (x0 + (x1 - x0) * retrait, y0 + (y1 - y0) * retrait)
    dist = math.hypot(dx, dy)
    return (p0, (p0[0] + dx, p0[1] + dy), dx / dist, dy / dist, dist) if dist else None


# --- mxArrowConnector : arrowConnector, link, flexArrow ----------------------------------------

def _largeurs_connecteur(style, ep: float) -> tuple:
    """mxArrowConnector : getEdgeWidth, getStartArrowWidth, getEndArrowWidth."""
    return FLECHE / 3, FLECHE, FLECHE


def _largeurs_lien(style, ep: float) -> tuple:
    """LinkShape : seul le corps suit le style."""
    return borne(style, 'width', 4, BORNE) + max(0.0, ep - 1), FLECHE, FLECHE


def _largeurs_flexibles(style, ep: float) -> tuple:
    """FlexArrowShape : corps de largeur `width`, pointes qui le débordent de startWidth et endWidth."""
    arete = borne(style, 'width', 10, BORNE) + max(0.0, ep - 1)
    return arete, arete + borne(style, 'startWidth', 20, BORNE), arete + borne(style, 'endWidth', 20, BORNE)


def _sens(a, b, p) -> int:
    """Port de mxUtils.relativeCcw : côté du point p par rapport au segment [a, b] (−1, 0 ou 1)."""
    x2, y2, px, py = b[0] - a[0], b[1] - a[1], p[0] - a[0], p[1] - a[1]
    ccw = px * y2 - py * x2
    if ccw == 0:
        ccw = px * x2 + py * y2
        if ccw > 0:
            ccw = max(0.0, (px - x2) * x2 + (py - y2) * y2)
    return (ccw > 0) - (ccw < 0)


def _pas_de_courbe(troncon: tuple) -> int:
    """mxArrowConnector.getCurvePoints : un segment par 8 unités de ligne de contrôle, de 4 à 64."""
    p0, pc, pe = troncon
    return max(4, min(math.ceil((math.dist(p0, pc) + math.dist(pc, pe)) / 8), 64))


def _coupe(p0, p1, centre, rayon: float) -> tuple:
    """Point du segment [p0, p1] à la distance `rayon` du centre, cherché depuis p0 (cutPoint)."""
    dx, dy, fx, fy = p1[0] - p0[0], p1[1] - p0[1], p0[0] - centre[0], p0[1] - centre[1]
    a, b = dx * dx + dy * dy, 2 * (fx * dx + fy * dy)
    disc = b * b - 4 * a * (fx * fx + fy * fy - rayon * rayon)
    if a == 0 or disc < 0:
        return p0
    t = max(0.0, min(1.0, (-b - math.sqrt(disc)) / (2 * a)))
    return (p0[0] + t * dx, p0[1] + t * dy)


def _rogner(pts: list, distance: float, source: bool) -> list:
    """Port de trimCurveForMarker : la courbe s'arrête à `distance` de l'extrémité, qu'une corde rejoint
    (la pointe s'y peint droite)."""
    suite = pts if source else pts[::-1]        # de l'extrémité rognée vers l'intérieur
    pc = suite[0]
    for i in range(1, len(suite) - 1):
        if (suite[i][0] - pc[0]) ** 2 + (suite[i][1] - pc[1]) ** 2 >= distance * distance:
            rognee = [pc, _coupe(suite[i], suite[i - 1], pc, distance), *suite[i:]]
            return rognee if source else rognee[::-1]
    return pts


def _pointe(cv, pt, nx, ny, taille, largeur, arete, espace, deplacer: bool) -> None:
    """Port de paintMarker : pointe de sommet `pt`, (nx, ny) dirigé vers le corps de la flèche."""
    ox, oy = arete * ny / 2, -arete * nx / 2            # demi-largeur du corps
    ax, ay = largeur * ny / 2, -largeur * nx / 2        # demi-largeur des ailes
    bx, by = pt[0] + (espace + taille) * nx, pt[1] + (espace + taille) * ny     # base de la pointe
    (cv.aller if deplacer else cv.ligne)(bx - ox, by - oy)
    cv.ligne(bx - ax, by - ay)
    cv.ligne(pt[0] + espace * nx, pt[1] + espace * ny)
    cv.ligne(bx + ax, by + ay)
    cv.ligne(bx + ox, by + oy)


def _coude(cv, retour: list, b, sens: int, u, u1, bissectrice, arete, ep) -> None:
    """Coude du corps en b, de la direction u à la direction u1 : le côté sortant est peint, le côté
    rentrant mis de côté. `sens` (relativeCcw) n'est non nul que pour un coude arrondi."""
    (nx, ny), (nx1, ny1), (nx2, ny2) = u, u1, bissectrice
    tmp = max(math.sqrt(max(0.0, (nx * nx1 + ny * ny1 + 1) / 2)), 0.04)
    facteur = max(0.1, tmp, min(ep / 200 + 0.04, 0.35)) if sens else max(tmp, 0.06)
    ox, oy = ny2 * arete / 2 / facteur, -nx2 * arete / 2 / facteur
    sortant, rentrant = (b[0] + ox, b[1] + oy), (b[0] - ox, b[1] - oy)
    if sens == 0:
        cv.ligne(*sortant)
        retour.append((cv.ligne, *rentrant))
    elif sens == -1:
        cv.ligne(rentrant[0] + ny * arete, rentrant[1] - nx * arete)
        cv.quad(*sortant, rentrant[0] + ny1 * arete, rentrant[1] - nx1 * arete)
        retour.append((cv.ligne, *rentrant))
    else:
        cv.ligne(*sortant)
        retour.append((cv.quad, *rentrant, sortant[0] - ny * arete, sortant[1] + nx * arete))
        retour.append((cv.ligne, sortant[0] - ny1 * arete, sortant[1] + nx1 * arete))


def _about(cv, retour: list, pt, nx, ny, arete, avance, ouverte: bool, depart: bool) -> None:
    """Bout sans pointe, (nx, ny) étant le sens de parcours et `avance` le retrait du bout le long de
    ce sens (négatif à l'arrivée) : fermé par un trait, ou laissé ouvert (link)."""
    ox, oy = arete * ny / 2, -arete * nx / 2
    sortant = (pt[0] + ox + avance * nx, pt[1] + oy + avance * ny)
    rentrant = (pt[0] - ox + avance * nx, pt[1] - oy + avance * ny)
    if depart and not ouverte:
        cv.aller(*rentrant)
    (cv.aller if depart and ouverte else cv.ligne)(*sortant)
    if ouverte and depart:
        retour.append((cv.ligne, *rentrant))
    elif ouverte:           # le côté rentrant repart d'ici ; la source y revient après l'avoir peint
        cv.aller(*rentrant)
        retour.insert(0, (cv.aller, *rentrant))
    elif not depart:
        cv.ligne(*rentrant)


def _tetes(style, ep: float, pointes: list, ouverte: bool) -> list:
    """(taille, largeur) de la pointe de départ et de celle d'arrivée ; None là où il n'y en a pas."""
    return [None if ouverte or valeur(style, cote + 'Arrow') is None
            else (borne(style, cote + 'Size', FLECHE / 5, BORNE) * 3 + ep, large + ep)
            for cote, large in zip(('start', 'end'), pointes)]


def _ligne_du_corps(pts: list, style, tetes: list, espace: float) -> tuple:
    """Points que suit le corps, et s'il faut en arrondir les coudes. Avec curved=1 : la courbe
    échantillonnée, rognée là où une pointe se peint, et aucun arrondi."""
    if valeur(style, 'curved', 0) != 1 or len(pts) < 3:
        return pts, est_arrondie(style)
    pts = points_de_courbe(pts, pas=_pas_de_courbe)
    for tete, source in zip(tetes, (True, False)):
        if tete:
            pts = _rogner(pts, espace + tete[0], source)
    return pts, False


def _coudes(cv, retour: list, pts: list, depart: tuple, arrondie: bool, arete, ep) -> tuple:
    """Coudes du corps aux points de passage. Rend la direction du dernier tronçon coudé (celle de la
    pointe d'arrivée) et celle du dernier tronçon (celle d'un bout sans pointe)."""
    (nx, ny), (nx1, ny1) = depart, depart
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        dist1 = math.dist(b, c)
        if dist1 == 0:
            continue
        nx1, ny1 = (c[0] - b[0]) / dist1, (c[1] - b[1]) / dist1
        dist2 = math.hypot(nx + nx1, ny + ny1)
        if dist2 == 0:
            continue
        _coude(cv, retour, b, _sens(a, b, c) if arrondie else 0, (nx, ny), (nx1, ny1),
               ((nx + nx1) / dist2, (ny + ny1) / dist2), arete, ep)
        nx, ny = nx1, ny1
    return (nx, ny), (nx1, ny1)


def _fleche_connecteur(pts: list, style, p: dict, largeurs: Callable, ouverte: bool = False) -> list:
    """Port de mxArrowConnector.paintEdgeShape : corps de largeur constante le long des points, peint
    d'un seul chemin (un côté à l'aller, l'autre au retour), avec une pointe là où le style en veut."""
    ep, espace = p['epaisseur'], 0.0 if ouverte else p['epaisseur'] / 2
    arete, *pointes = largeurs(style, ep)
    tete_debut, tete_fin = tetes = _tetes(style, ep, pointes, ouverte)
    pts, arrondie = _ligne_du_corps(pts, style, tetes, espace)
    dist = math.dist(pts[0], pts[1])
    if dist == 0:
        return []
    depart = (pts[1][0] - pts[0][0]) / dist, (pts[1][1] - pts[0][1]) / dist
    cv, retour = Canevas(p, style), []      # `retour` : le côté rentrant, rejoué à l'envers (fns)
    if arrondie:
        cv.etat['jointure'] = 'round'
    if tete_debut:
        _pointe(cv, pts[0], *depart, *tete_debut, arete, espace, True)
    else:
        _about(cv, retour, pts[0], *depart, arete, espace, ouverte, True)
    (nx, ny), dernier = _coudes(cv, retour, pts, depart, arrondie, arete, ep)
    if tete_fin:
        _pointe(cv, pts[-1], -nx, -ny, *tete_fin, arete, espace, False)
    else:
        _about(cv, retour, pts[-1], *dernier, arete, -espace, ouverte, False)
    for operation, *xy in reversed(retour):
        operation(*xy)
    if ouverte:
        cv.tracer()
    else:
        cv.fermer()
        cv.remplir_tracer()
    if arrondie:
        cv.etat['jointure'] = 'miter'       # setLineJoin('flat') : valeur inconnue du SVG, donc l'onglet
    if len(pts) > 2:        # pointes repeintes au trait seul, sans la limite d'onglet du contour coudé
        for tete, sommet, (ux, uy) in ((tete_debut, pts[0], depart), (tete_fin, pts[-1], (-nx, -ny))):
            if tete:
                cv.debut()
                _pointe(cv, sommet, ux, uy, *tete, arete, espace, True)
                cv.tracer()
    return cv.formes


def _marge_connecteur(largeurs: Callable) -> Callable:
    """Port de mxArrowConnector.augmentBoundingBox : demi-largeur du corps, ou de la pointe la plus
    large que le style demande, plus une épaisseur de trait."""
    def marge(style, p: dict) -> float:
        arete, *pointes = largeurs(style, p['epaisseur'])
        demandees = (large for cote, large in zip(('start', 'end'), pointes)
                     if valeur(style, cote + 'Arrow') is not None)
        return max([arete, *demandees]) / 2 + p['epaisseur']
    return marge


# --- mxArrow et ses dérivées -------------------------------------------------------------------

def _marge_fleche(style, p: dict) -> float:
    """Port de mxArrow.augmentBoundingBox."""
    return max(FLECHE, borne(style, 'endSize', FLECHE, BORNE)) / 2 + p['epaisseur']


def _fleche(pts: list, style, p: dict) -> list:
    """Port de mxArrow.paintEdgeShape : flèche droite d'une extrémité à l'autre, de gabarit fixe."""
    axe = _axe(pts)
    if axe is None:
        return []
    (x0, y0), pe, nx, ny, dist = axe
    bx, by = (dist - FLECHE) * nx, (dist - FLECHE) * ny     # corps
    fx, fy = FLECHE * ny / 3, -FLECHE * nx / 3              # largeur du corps (« floor »)
    p1 = (x0 + fx / 2, y0 + fy / 2)
    p2 = (p1[0] + bx, p1[1] + by)
    p3 = (p2[0] + fx, p2[1] + fy)
    p5 = (p3[0] - 3 * fx, p3[1] - 3 * fy)
    return polygone([(x0 - fx / 2, y0 - fy / 2), p1, p2, p3, pe, p5, (p5[0] + fx, p5[1] + fy)], style, p)


def _coin(pts: list, style, p: dict) -> list:
    """mxShapeArrowsWedgeArrow : triangle plein, de base 2 × startWidth au départ, pointu à l'arrivée."""
    axe = _axe(pts)
    if axe is None:
        return []
    (x0, y0), pe, ux, uy, _ = axe
    nx, ny = ux * borne(style, 'startWidth', 20, BORNE), uy * borne(style, 'startWidth', 20, BORNE)
    return polygone([(x0 + ny, y0 - nx), (x0 - ny, y0 + nx), pe], style, p)


def _coin_hache(pts: list, style, p: dict, pas_fixe: int | None = None) -> list:
    """mxShapeArrowsWedgeArrowDashed (8 traits) et Dashed2 (un trait tous les stepSize) : traits en
    travers de l'arête, de plus en plus courts vers l'arrivée."""
    axe = _axe(pts)
    taille = borne(style, 'stepSize', 10, BORNE)
    pas = pas_fixe or (math.floor(min(axe[4] / taille, PAS_MAXIMAL)) if axe and taille > 0 else 0)
    if axe is None or pas == 0:
        return []
    (x, y), _, ux, uy, dist = axe
    nx, ny = ux * borne(style, 'startWidth', 20, BORNE), uy * borne(style, 'startWidth', 20, BORNE)
    cv = Canevas(p, style)
    for i in range(pas + 1):
        part = (pas - i * (0.98 if i == pas else 1)) / pas
        cv.segment(x + ny * part, y - nx * part, x - ny * part, y + nx * part)
        x, y = x + ux * dist / pas, y + uy * dist / pas
    cv.tracer()
    return cv.formes


def _lien_de_communication(pts: list, style, p: dict) -> list:
    """mxShapeNetworksCommLinkEdge : éclair plein entre les extrémités rapprochées de 5 %."""
    axe = _axe(pts, 0.05)
    if axe is None:
        return []
    (x0, y0), pe, nx, ny, dist = axe
    mx, my, ex, ey = x0 + nx * dist / 2, y0 + ny * dist / 2, nx * dist * 0.1, ny * dist * 0.1
    p1, p2 = (mx + ex / 3 - ey / 3, my + ey / 3 + ex / 3), (mx + ex + ey, my + ey - ex)
    p3, p4 = (mx - ex / 3 + ey / 3, my - ey / 3 - ex / 3), (mx - ex - ey, my - ey + ex)
    return polygone([(x0, y0), p2, p1, pe, p4, p3], style, p)


def _flux_lean(pts: list, style, p: dict, eclair: bool) -> list:
    """mxLeanElectronicInfoShape (ligne en éclair) et mxLeanManualInfoShape (ligne droite) : la ligne
    entre les extrémités rapprochées de 5 %, puis une pointe pleine de 10 sur 10 à l'arrivée."""
    axe = _axe(pts, 0.05)
    if axe is None:
        return []
    (x0, y0), pe, nx, ny, dist = axe
    cv = Canevas(p, style)
    cv.aller(x0, y0)
    if eclair:
        mx, my, ex, ey = x0 + nx * dist / 2, y0 + ny * dist / 2, nx * dist * 0.1, ny * dist * 0.1
        p1 = (mx - ex - ey / 3, my - ey + ex / 3)
        cv.ligne(mx + ex + ey / 3, my + ey - ex / 3)
        cv.ligne(*p1)
        _, _, nx, ny, _ = _axe([p1, pe])        # la pointe suit le dernier trait de l'éclair
    cv.ligne(*pe)
    cv.tracer()
    cv.fond(couleur(style, 'strokeColor', '#000000'))
    cv.debut()
    cv.aller(pe[0] - nx * 10 - ny * 5, pe[1] - ny * 10 + nx * 5)
    cv.ligne(*pe)
    cv.ligne(pe[0] - nx * 10 + ny * 5, pe[1] - ny * 10 - nx * 5)
    cv.remplir_tracer()
    return cv.formes


# --- Registre ----------------------------------------------------------------------------------

class _Forme(NamedTuple):
    peindre: Callable               # (points peints, style, peinture[, routes]) -> [Forme]
    marge: Callable                 # (style, peinture) -> débord propre à la forme, hors demi-trait
    routes: bool = False            # peint la ligne du connecteur : reçoit les points routés
    boite_svg: Callable = lambda style: False       # useSvgBoundingBox de la source


def _toujours(style) -> bool:
    return True


def _si_courbe(style) -> bool:
    """mxConnector.updateBoundingBox : un connecteur courbe se cadre sur son tracé."""
    return valeur(style, 'curved', 0) == 1


def _de_connecteur(largeurs: Callable, ouverte: bool = False) -> _Forme:
    return _Forme(partial(_fleche_connecteur, largeurs=largeurs, ouverte=ouverte), _marge_connecteur(largeurs),
                  boite_svg=_toujours)


def _marge_marqueurs(style, p: dict) -> float:
    return debord_connecteur(style)


CONNECTEUR = 'connector'    # forme d'une arête sans « shape », ou au nom inconnu (mxCellRenderer.defaultEdgeShape)
_FORMES = {
    CONNECTEUR: _Forme(connecteur, _marge_marqueurs, True, _si_courbe),
    'arrow': _Forme(_fleche, _marge_fleche),
    'arrowConnector': _de_connecteur(_largeurs_connecteur),
    'link': _de_connecteur(_largeurs_lien, ouverte=True),
    'flexArrow': _de_connecteur(_largeurs_flexibles),
    'wire': _Forme(fil, _marge_marqueurs, True, _si_courbe),
    'filledEdge': _Forme(arete_remplie, _marge_marqueurs, True, _si_courbe),
    'pipe': _Forme(tuyau, _marge_marqueurs, True, _si_courbe),
    'taperedArrow': _Forme(fleche_effilee, lambda s, p: debord_connecteur(s) + max(largeurs_effilees(s)),
                           boite_svg=_si_courbe),
    # La source ne fait déborder le ruban de Sankey qu'en hauteur : la marge, uniforme, majore en largeur.
    'mermaidSankeyLink': _Forme(lien_sankey, lambda s, p: largeur_sankey(s) / 2 + p['epaisseur'],
                                boite_svg=_si_courbe),
    'mxgraph.arrows2.wedgeArrow': _Forme(_coin, _marge_fleche, boite_svg=_toujours),
    'mxgraph.arrows2.wedgeArrowDashed': _Forme(partial(_coin_hache, pas_fixe=8), _marge_fleche, boite_svg=_toujours),
    'mxgraph.arrows2.wedgeArrowDashed2': _Forme(_coin_hache, _marge_fleche, boite_svg=_toujours),
    'mxgraph.networks.comm_link_edge': _Forme(_lien_de_communication, _marge_fleche),
    'mxgraph.lean_mapping.electronic_info_flow_edge': _Forme(partial(_flux_lean, eclair=True), _marge_fleche),
    'mxgraph.lean_mapping.manual_info_flow_edge': _Forme(partial(_flux_lean, eclair=False), _marge_fleche),
    'zigzag': _Forme(lambda pts, s, p: [], lambda s, p: 0.0),       # forme de sommet : rien sur une arête
}


def _bornee(peinture: dict | None, style) -> dict:
    """La peinture (celle du style si elle n'est pas donnée), son épaisseur ramenée entre 0 et BORNE
    (0 si elle n'est pas un nombre fini)."""
    p = peinture_du_style(style) if peinture is None else peinture
    ep = p['epaisseur']
    return dict(p, epaisseur=min(max(ep, 0.0), BORNE) if math.isfinite(ep) else 0.0)


def _adapter(forme: _Forme) -> Callable:
    """Fonction publique d'une forme : points peints (mxShape.getWaypoints), épaisseur bornée, et
    rien à peindre s'il reste moins de deux points (mxShape.paintShape)."""
    def peindre(points: list, style, peinture: dict, routes=None) -> list:
        pts, p = points_peints(points), _bornee(peinture, style)
        if len(pts) < 2:
            return []
        return forme.peindre(pts, style, p, routes) if forme.routes else forme.peindre(pts, style, p)
    return peindre


FORMES_ARETE = {nom: _adapter(forme) for nom, forme in _FORMES.items()}


def _demi_trait(p: dict) -> float:
    """mxShape.augmentBoundingBox : un trait déborde de la moitié de son épaisseur."""
    return p['epaisseur'] / 2 if p['trait'] is not None else 0.0


def marge(style, peinture: dict | None = None) -> float:
    """Débord de la forme autour de ses points, pour cadrer la page : augmentBoundingBox de la forme,
    demi-trait de mxShape.augmentBoundingBox compris. Pour les formes que `boite_svg` sait cadrer, ce
    n'est que le repli de la source."""
    forme, p = _FORMES.get(style.get('shape'), _FORMES[CONNECTEUR]), _bornee(peinture, style)
    return _demi_trait(p) + forme.marge(style, p)


def boite_svg(style, formes: list, peinture: dict | None = None) -> tuple | None:
    """Boîte (x0, y0, x1, y1) que draw.io retient pour une forme à useSvgBoundingBox : l'étendue de ce
    qui est peint, grossie d'un demi-trait (mxShape.getSvgBoundingBox). None si la forme se cadre par
    ses points et `marge`, ou si son tracé est plat (la source se replie alors de même)."""
    if not _FORMES.get(style.get('shape'), _FORMES[CONNECTEUR]).boite_svg(style):
        return None
    pts = [pt for f in formes for morceau, _ in aplatir(f.cmds) for pt in morceau]
    xs, ys = [pt[0] for pt in pts], [pt[1] for pt in pts]
    if not pts or max(xs) <= min(xs) or max(ys) <= min(ys):
        return None
    m = _demi_trait(_bornee(peinture, style))
    return (min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m)

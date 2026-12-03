# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Périmètres des sommets : point où une arête flottante touche le sommet, d'après draw.io.

Ce module porte les périmètres de js/grapheditor/Shapes.js et le périmètre des
rectangles arrondis de js/grapheditor/Graph.js ; ceux de mxPerimeter.js sont dans
`perimetres_base`. Port à l'échelle 1 (un pixel d'écran vaut 1).

Restent à la charge de l'appelant, comme dans mxGraphView.getPerimeterPoint : la marge
`perimeterSpacing` ajoutée à la boîte, le miroir de `suivant` puis du résultat pour
flipH / flipV, et le repli sur le centre de la boîte quand le périmètre renvoie None.
"""
from __future__ import annotations

import math

from .effets import ROTATION_DIRECTION, boite_dirigee, retournements
from .formes_outils import NUAGE_COURBES, NUAGE_DEPART, rayon_rectangle, retrait
from .geometrie_plane import intersection
from .perimetres_base import VERTICALES, ellipse, hexagone, losange, rectangle, triangle
from .scene import centre, tourner
from .styles import Style

PIXEL = 1.0                     # mxGraphView.getPixelSize
PAN_FIXE = 20                   # fixedSize des formes à pan coupé (parallélogramme, trapèze, chevron, hexagone)
RECTANGLES = ('rectangle', 'label', 'process', 'process2', 'internalStorage')
SEGMENTS_COURBE = 8             # découpage d'une courbe par Graph.getRoundedPolygonOutline


def _point_contour(pts: list, depart: tuple, point: tuple):
    """Intersection du contour et du segment [depart, point] la plus proche de `point` (mxUtils.getPerimeterPoint)."""
    meilleur, mini = None, None
    for a, b in zip(pts, pts[1:]):
        p = intersection(*a, *b, *depart, *point)
        if p is not None:
            d2 = (point[1] - p[1]) ** 2 + (point[0] - p[0]) ** 2
            if mini is None or mini > d2:
                meilleur, mini = p, d2
    return meilleur


def _sur_contour(b, pts: list, suivant, orthogonal: bool, plage=None):
    """Point où l'arête venant de `suivant` quitte le contour (getOutlinePerimeterPoint de Shapes.js).

    Orthogonale, l'arête reste sur l'horizontale ou la verticale de `suivant` ; `plage` est
    l'étendue où ces droites servent (la boîte par défaut).
    """
    x, y, w, h = plage if plage is not None else b
    cx, cy = centre(b)
    resultat = None
    if orthogonal:
        if suivant[0] < x or suivant[0] > x + w:
            resultat = _point_contour(pts, (cx, suivant[1]), suivant)
            if resultat is None:    # la droite ne coupe pas le contour avant le centre : on vise depuis l'autre bord
                resultat = _point_contour(pts, (x - 1 if suivant[0] > cx else x + w + 1, suivant[1]), suivant)
        else:
            resultat = _point_contour(pts, (suivant[0], cy), suivant)
            if resultat is None and (suivant[1] < y or suivant[1] > y + h):
                resultat = _point_contour(pts, (suivant[0], y - 1 if suivant[1] > cy else y + h + 1), suivant)
    return resultat if resultat is not None else _point_contour(pts, (cx, cy), suivant)


def _tourner(pts: list, direction: str, pivot: tuple) -> list:
    """Tourne les points autour du pivot de l'angle de la direction (mxUtils.getRotatedPoint)."""
    angle = ROTATION_DIRECTION.get(direction, 0.0)
    return [tourner(p, angle, pivot) for p in pts]


def _etendue(pts: list) -> tuple:
    """Boîte englobante d'un contour (Graph.getOutlineBounds)."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


def _centre(b, style, suivant, orthogonal: bool) -> tuple:
    """centerPerimeter."""
    return centre(b)


def _orthogonal(b, style, suivant, orthogonal: bool) -> tuple:
    """orthogonalPerimeter : rectangle toujours projeté à angle droit."""
    return rectangle(b, style, suivant, True)


def _contour_reel(b, style, suivant, orthogonal: bool) -> tuple:
    """outlinePerimeter : l'enveloppe de ce que la forme peint n'est pas connue ici ; la source se replie
    alors sur le rectangle."""
    return rectangle(b, style, suivant, orthogonal)


def _ecart_trait(style: Style, avant: bool, supplement: float = 0.0) -> float:
    """Écart à l'axe d'une ligne épaisse : son demi-trait moins un pixel, du côté de `suivant`."""
    ecart = (style.nb('strokeWidth', 1) or 1) / 2 - PIXEL + supplement
    return -(ecart + PIXEL) if avant else ecart


def _ligne_de_vie(b, style, suivant, orthogonal: bool) -> tuple:
    """lifelinePerimeter : sur la ligne verticale, sous la tête (et au-dessus du pied en miroir)."""
    x, y, w, h = b
    taille = style.nb('size', 40)       # UmlLifeline.prototype.size
    bas = y + h - (taille if style.nb('lifelineMirror', 0) == 1 else 0)
    cx = x + w / 2
    return (cx + _ecart_trait(style, suivant[0] < cx), min(bas, max(y + taille, suivant[1])))


def _epine(b, style, suivant, orthogonal: bool) -> tuple:
    """backbonePerimeter : sur la ligne médiane, verticale si la direction est north ou south."""
    x, y, w, h = b
    cx, cy = centre(b)
    supplement = style.nb('backboneSize') / 2 - PIXEL if 'backboneSize' in style else 0.0
    if style.get('direction') in VERTICALES:
        return (cx + _ecart_trait(style, suivant[0] < cx, supplement), min(y + h, max(y, suivant[1])))
    return (min(x + w, max(x, suivant[0])), cy + _ecart_trait(style, suivant[1] < cy, supplement))


def _contour_bulle(b, style: Style) -> list:
    """Contour à coins vifs de la bulle et de sa pointe, tourné selon la direction (getCalloutOutline)."""
    direction = style.get('direction', 'east')
    w, h = (b[3], b[2]) if direction in VERTICALES else (b[2], b[3])
    taille = max(0, min(h, style.nb('size', 30)))
    dx = w * max(0, min(1, style.nb('position', 0.5)))
    dx2 = w * max(0, min(1, style.nb('position2', 0.5)))
    base = max(0, min(w, style.nb('base', 20)))
    cx, cy = centre(b)
    pts = [(0, 0), (w, 0), (w, h - taille), (min(w, dx + base), h - taille), (dx2, h),
           (max(0, dx), h - taille), (0, h - taille), (0, 0)]
    return _tourner([(cx + px - w / 2, cy + py - h / 2) for px, py in pts], direction, (cx, cy))


def _bulle(b, style, suivant, orthogonal: bool) -> tuple:
    """calloutPerimeter : le corps de la bulle, ou sa pointe pour certaines arêtes orthogonales."""
    taille = max(0, min(b[3], style.nb('size', 30)))    # CalloutShape.prototype.size
    direction = style.get('direction', 'east')
    corps = boite_dirigee(b, (0, 0, 0, taille), direction, *retournements(style, croiser=False))
    pt = rectangle(corps, style, suivant, orthogonal)
    retournee = style.nb('flipH' if direction in VERTICALES else 'flipV', 0) == 1
    if orthogonal and not retournee:
        # Le contour avec la pointe ne sert que s'il garde l'arête droite et déplace vraiment le point.
        p = _sur_contour(b, _contour_bulle(b, style), suivant, orthogonal)
        if (p is not None and min(abs(p[0] - suivant[0]), abs(p[1] - suivant[1])) < 0.01
                and max(abs(p[0] - pt[0]), abs(p[1] - pt[1])) > 0.5):
            pt = p
    return pt


def _parallelogramme(b, style, suivant, orthogonal: bool):
    """parallelogramPerimeter."""
    x, y, w, h = b
    if style.get('direction', 'east') in VERTICALES:
        d = retrait(style, h, 0.2, PAN_FIXE)
        pts = [(x, y), (x + w, y + d), (x + w, y + h), (x, y + h - d), (x, y)]
    else:
        d = retrait(style, w, 0.2, PAN_FIXE, part_fixe=0.5)
        pts = [(x + d, y), (x + w, y), (x + w - d, y + h), (x, y + h), (x + d, y)]
    return _sur_contour(b, pts, suivant, orthogonal)


def _trapeze(b, style, suivant, orthogonal: bool):
    """trapezoidPerimeter."""
    x, y, w, h = b
    direction = style.get('direction', 'east')
    if direction == 'east':
        d = retrait(style, w, 0.2, PAN_FIXE, part_fixe=0.5)
        pts = [(x + d, y), (x + w - d, y), (x + w, y + h), (x, y + h), (x + d, y)]
    elif direction == 'west':
        d = retrait(style, w, 0.2, PAN_FIXE)
        pts = [(x, y), (x + w, y), (x + w - d, y + h), (x + d, y + h), (x, y)]
    elif direction == 'north':
        d = retrait(style, h, 0.2, PAN_FIXE)
        pts = [(x, y + d), (x + w, y), (x + w, y + h), (x, y + h - d), (x, y + d)]
    else:
        d = retrait(style, h, 0.2, PAN_FIXE)
        pts = [(x, y), (x + w, y + d), (x + w, y + h - d), (x, y + h), (x, y)]
    return _sur_contour(b, pts, suivant, orthogonal)


def _chevron(b, style, suivant, orthogonal: bool):
    """stepPerimeter."""
    x, y, w, h = b
    cx, cy = centre(b)
    direction = style.get('direction', 'east')
    d = retrait(style, w if direction in ('east', 'west') else h, 0.2, PAN_FIXE)
    if direction == 'east':
        pts = [(x, y), (x + w - d, y), (x + w, cy), (x + w - d, y + h), (x, y + h), (x + d, cy), (x, y)]
    elif direction == 'west':
        pts = [(x + d, y), (x + w, y), (x + w - d, cy), (x + w, y + h), (x + d, y + h), (x, cy), (x + d, y)]
    elif direction == 'north':
        pts = [(x, y + d), (cx, y), (x + w, y + d), (x + w, y + h), (cx, y + h - d), (x, y + h), (x, y + d)]
    else:
        pts = [(x, y), (cx, y + d), (x + w, y), (x + w, y + h - d), (cx, y + h), (x, y + h - d), (x, y)]
    return _sur_contour(b, pts, suivant, orthogonal)


def _hexagone2(b, style, suivant, orthogonal: bool):
    """hexagonPerimeter2 : hexagone dont `size` règle les pans."""
    x, y, w, h = b
    cx, cy = centre(b)
    if style.get('direction', 'east') in VERTICALES:
        d = retrait(style, h, 0.25, PAN_FIXE)
        pts = [(cx, y), (x + w, y + d), (x + w, y + h - d), (cx, y + h), (x, y + h - d), (x, y + d), (cx, y)]
    else:
        d = retrait(style, w, 0.25, PAN_FIXE)
        pts = [(x + d, y), (x + w - d, y), (x + w, cy), (x + w - d, y + h), (x + d, y + h), (x, cy), (x + d, y)]
    return _sur_contour(b, pts, suivant, orthogonal)


def _contour_nuage(b, style: Style):
    """Contour peint par mxCloud, courbes découpées en segments (Graph.getRoundedPolygonOutline)."""
    direction = style.get('direction', 'east')
    w, h = (b[3], b[2]) if direction in VERTICALES else (b[2], b[3])
    if w <= 0 or h <= 0:
        return None
    dernier = (NUAGE_DEPART[0] * w, NUAGE_DEPART[1] * h)
    trace = [dernier]
    for courbe in NUAGE_COURBES:
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = dernier, *[(fx * w, fy * h) for fx, fy in courbe]
        for j in range(1, SEGMENTS_COURBE + 1):
            t = j / SEGMENTS_COURBE
            u = 1 - t
            dernier = (u * u * u * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t * t * t * x3,
                       u * u * u * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t * t * t * y3)
            trace.append(dernier)
    cx, cy = centre(b)
    pts = _tourner([(cx + (px / w - 0.5) * w, cy + (py / h - 0.5) * h) for px, py in trace], direction, (cx, cy))
    return [*pts, pts[0]]


def _nuage(b, style, suivant, orthogonal: bool) -> tuple:
    """cloudPerimeter : le contour peint du nuage ; sans contour, la source se replie sur l'ellipse.

    Le contour n'est connu ici que pour shape=cloud (la source trace toute forme non gabarit).
    """
    pts = _contour_nuage(b, style) if style.get('shape') == 'cloud' else None
    pt = _sur_contour(b, pts, suivant, orthogonal, _etendue(pts)) if pts else None
    return pt if pt is not None else ellipse(b, style, suivant, orthogonal)


def _personne(b, style, suivant, orthogonal: bool):
    """mermaidPersonPerimeter : arc visible de la tête, raccordé au corps à coins arrondis."""
    x, y, w, h = b
    r = min(max(w * 0.23, 16), 56)              # MermaidPersonShape.getGeometry
    haut_corps = min(h, 2 * r - r * 0.27)
    br = max(0, min(w * 0.177, (h - haut_corps) * 0.45))
    haut = y + haut_corps
    cx, cy = x + w / 2, y + r
    pts = []

    def arc(acx, acy, rayon, debut, fin, n):    # angles en degrés, sens horaire à l'écran
        for i in range(n + 1):
            a = (debut + (fin - debut) * i / n) * math.pi / 180
            pts.append((acx + rayon * math.cos(a), acy + rayon * math.sin(a)))

    jonction = math.asin(max(-1, min(1, (haut - cy) / r))) * 180 / math.pi
    arc(cx, cy, r, 180 - jonction, 360 + jonction, 24)
    arc(x + w - br, haut + br, br, 270, 360, 6)
    arc(x + w - br, y + h - br, br, 0, 90, 6)
    arc(x + br, y + h - br, br, 90, 180, 6)
    arc(x + br, haut + br, br, 180, 270, 6)
    pts.append(pts[0])
    return _sur_contour(b, pts, suivant, orthogonal)


def _coins_arrondis(style: Style) -> bool:
    """Le sommet a-t-il un périmètre de rectangle arrondi ? (Graph.isRoundedPerimeter)"""
    return (style.get('shape', 'rectangle') in RECTANGLES and style.nb('roundedPerimeter', 0) == 1
            and style.nb('rounded', 0) == 1 and style.get('perimeter') != 'outlinePerimeter')


def _rectangle_arrondi(b, style, suivant, orthogonal: bool, marge: float = 0.0) -> tuple:
    """Rectangle dont les coins suivent l'arc peint (Graph.roundedRectanglePerimeter).

    Le rayon se calcule sur le sommet lui-même, puis s'écarte de la marge dont la boîte le déborde
    (Graph.getRoundedPerimeterRadius, getRoundedPerimeterArcSize).
    """
    x, y, w, h = b
    pt = rectangle(b, style, suivant, orthogonal)
    l0, h0 = w - 2 * marge, h - 2 * marge
    rayon = min(rayon_rectangle(style, l0, h0), l0 / 2, h0 / 2)
    rayon = max(0, rayon + marge) if rayon > 0 else 0
    x0, x1, y0, y1 = x + rayon, x + w - rayon, y + rayon, y + h - rayon
    if not (rayon > 0 and (pt[0] < x0 or pt[0] > x1) and (pt[1] < y0 or pt[1] > y1)):
        return pt       # hors des coins, le contour arrondi est celui du rectangle
    ax, ay = (x0 if pt[0] < x0 else x1), (y0 if pt[1] < y0 else y1)     # centre de l'arc du coin
    dx, dy = pt[0] - ax, pt[1] - ay
    if orthogonal and x <= suivant[0] <= x + w:
        return (pt[0], ay + (-1 if dy < 0 else 1) * math.sqrt(max(0, rayon * rayon - dx * dx)))
    if orthogonal and y <= suivant[1] <= y + h:
        return (ax + (-1 if dx < 0 else 1) * math.sqrt(max(0, rayon * rayon - dy * dy)), pt[1])
    # Sortie de la demi-droite issue du centre, passant par pt, hors du cercle de l'arc.
    cx, cy = centre(b)
    ux, uy, fx, fy = pt[0] - cx, pt[1] - cy, cx - ax, cy - ay
    p, q, s = ux * ux + uy * uy, fx * ux + fy * uy, fx * fx + fy * fy - rayon * rayon
    t = (-q + math.sqrt(max(0, q * q - p * s))) / p
    return (cx + ux * t, cy + uy * t)


# Valeur du style « perimeter » → fonction (noms enregistrés dans mxStyleRegistry).
PERIMETRES = {
    'rectanglePerimeter': rectangle, 'ellipsePerimeter': ellipse, 'rhombusPerimeter': losange,
    'trianglePerimeter': triangle, 'hexagonPerimeter': hexagone,
    'centerPerimeter': _centre, 'lifelinePerimeter': _ligne_de_vie, 'orthogonalPerimeter': _orthogonal,
    'backbonePerimeter': _epine, 'calloutPerimeter': _bulle, 'parallelogramPerimeter': _parallelogramme,
    'trapezoidPerimeter': _trapeze, 'stepPerimeter': _chevron, 'hexagonPerimeter2': _hexagone2,
    'cloudPerimeter': _nuage, 'outlinePerimeter': _contour_reel, 'mermaidPersonPerimeter': _personne,
}


def perimetre(nom: str | None, boite: tuple, style: Style, suivant: tuple, orthogonal: bool,
              marge: float = 0.0) -> tuple | None:
    """Point du périmètre visé depuis `suivant` : port de la fonction perimeter(bounds, vertex, next, orthogonal).

    `boite` = (x, y, largeur, hauteur) ; `style` = style du sommet (direction, size, arcSize…).
    Un nom absent ou inconnu donne le périmètre rectangulaire. None : la droite ne coupe pas
    le contour (par exemple `suivant` à l'intérieur) ; draw.io prend alors le centre de la boîte.
    `marge` : ce dont `boite` déborde le sommet de chaque côté (perimeterSpacing) ; seul le
    rectangle à coins arrondis en a besoin, pour son rayon.
    """
    if boite[2] <= 0 and boite[3] <= 0:     # draw.io n'interroge pas le périmètre d'une boîte vide
        return centre(boite)
    fonction = PERIMETRES.get(nom, rectangle)
    if fonction is rectangle and _coins_arrondis(style):
        return _rectangle_arrondi(boite, style, suivant, orthogonal, marge)
    return fonction(boite, style, suivant, orthogonal)

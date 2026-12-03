# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Périmètres de base de mxGraph, portés de mxgraph/src/view/mxPerimeter.js.

Port à l'échelle 1 et sans translation de la vue. Une boîte est (x, y, largeur,
hauteur), un point (x, y). Chaque périmètre a la signature de la source,
perimeter(bounds, vertex, next, orthogonal), le sommet étant réduit à son style ;
il renvoie un point, ou None quand la source renvoie null.
"""
from __future__ import annotations

import math

from .geometrie_plane import intersection
from .scene import arrondi, centre

PRECISION_ECRITE = 0.005    # demi-pas des coordonnées écrites (deux décimales, scene.nombre)
VERTICALES = ('north', 'south')


def rectangle(b, style, suivant, orthogonal: bool) -> tuple:
    """rectanglePerimeter (mxPerimeter.RectanglePerimeter) ; calcul inchangé depuis la version 1."""
    x, y, l, h = b
    cx, cy = centre(b)
    alpha = math.atan2(suivant[1] - cy, suivant[0] - cx)
    beta = math.pi / 2 - alpha
    t = math.atan2(h, l)
    if alpha < -math.pi + t or alpha > math.pi - t:
        px, py = x, cy - l * math.tan(alpha) / 2
    elif alpha < -t:
        px, py = cx - h * math.tan(beta) / 2, y
    elif alpha < t:
        px, py = x + l, cy + l * math.tan(alpha) / 2
    else:
        px, py = cx + h * math.tan(beta) / 2, y + h
    if orthogonal:
        if x <= suivant[0] <= x + l:
            px = suivant[0]
        elif y <= suivant[1] <= y + h:
            py = suivant[1]
        px = x if suivant[0] < x else (x + l if suivant[0] > x + l else px)
        py = y if suivant[1] < y else (y + h if suivant[1] > y + h else py)
    return (px, py)


def ellipse(b, style, suivant, orthogonal: bool):
    """ellipsePerimeter (mxPerimeter.EllipsePerimeter), dans la variante de la version 1.

    La source tronque d'abord la direction (dx, dy) à l'entier : la version 1, calée sur
    l'export de référence, coupe la droite exacte, et son point est conservé. Mais son
    équation de droite perd toute précision quand la visée est presque verticale : le
    même point est donc recalculé depuis le centre (formule de la source, sur la direction
    exacte), et il remplace celui de la version 1 quand les deux divergent.
    """
    x, y, l, h = b
    a, d = l / 2, h / 2
    cx, cy = centre(b)
    px, py = suivant
    dx, dy = px - cx, py - cy
    if dx == 0:
        return (px, py) if dy == 0 else (cx, cy + d * dy / abs(dy))
    if orthogonal and y <= py <= y + h and d:
        tx = math.sqrt(max(0.0, a * a * (1 - (py - cy) ** 2 / (d * d))))
        return (cx - tx if px <= x else cx + tx, py)
    if orthogonal and x <= px <= x + l and a:
        ty = math.sqrt(max(0.0, d * d * (1 - (px - cx) ** 2 / (a * a))))
        return (px, cy - ty if py <= y else cy + ty)
    norme = math.hypot(d * dx, a * dy)
    if norme == 0:      # ellipse aplatie visée dans son plan : aucun point (la version 1 échouait ici)
        return None
    t = a * d / norme
    stable = (cx + t * dx, cy + t * dy)
    pente = dy / dx
    ordonnee = cy - pente * cx
    e = a * a * pente * pente + d * d
    if e == 0:
        return stable
    f = -2 * cx * e
    g = a * a * pente * pente * cx * cx + d * d * cx * cx - a * a * d * d
    racine = math.sqrt(max(0.0, f * f - 4 * e * g))
    candidats = [((-f + racine) / (2 * e)), ((-f - racine) / (2 * e))]
    points = [(v, pente * v + ordonnee) for v in candidats]
    version_1 = min(points, key=lambda p: math.dist(p, suivant))
    # Écrit ainsi, le test écarte aussi un point non défini (NaN) de la version 1.
    return version_1 if math.dist(version_1, stable) <= PRECISION_ECRITE else stable


def losange(b, style, suivant, orthogonal: bool):
    """rhombusPerimeter (mxPerimeter.RhombusPerimeter)."""
    x, y, w, h = b
    cx, cy = x + w / 2, y + h / 2
    px, py = suivant
    if cx == px:        # la droite passe par un sommet du losange
        return (cx, y) if cy > py else (cx, y + h)
    if cy == py:
        return (x, cy) if cx > px else (x + w, cy)
    tx, ty = cx, cy
    if orthogonal:
        if x <= px <= x + w:
            tx = px
        elif y <= py <= y + h:
            ty = py
    # Côté du quadrant où se trouve `suivant`.
    return intersection(px, py, tx, ty, cx, y if py < cy else y + h, x if px < cx else x + w, cy)


def triangle(b, style, suivant, orthogonal: bool) -> tuple:
    """trianglePerimeter (mxPerimeter.TrianglePerimeter) : la pointe suit `direction`."""
    direction = style.get('direction')
    vertical = direction in VERTICALES
    x, y, w, h = b
    cx, cy = x + w / 2, y + h / 2
    px, py = suivant
    debut, coin, fin = (x, y), (x + w, cy), (x, y + h)
    if direction == 'north':
        debut, coin, fin = fin, (cx, y), (x + w, y + h)
    elif direction == 'south':
        coin, fin = (cx, y + h), (x + w, y)
    elif direction == 'west':
        debut, coin, fin = (x + w, y), (x, cy), (x + w, y + h)
    alpha = math.atan2(px - cx, py - cy) if vertical else math.atan2(py - cy, px - cx)
    t = math.atan2(w, h) if vertical else math.atan2(h, w)
    if direction in ('north', 'west'):
        base = -t < alpha < t
    else:
        base = alpha < -math.pi + t or alpha > math.pi - t

    resultat = None
    if base:
        if orthogonal and (debut[0] <= px <= fin[0] if vertical else debut[1] <= py <= fin[1]):
            resultat = (px, debut[1]) if vertical else (debut[0], py)
        elif direction == 'north':
            resultat = (x + w / 2 + h * math.tan(alpha) / 2, y + h)
        elif direction == 'south':
            resultat = (x + w / 2 - h * math.tan(alpha) / 2, y)
        elif direction == 'west':
            resultat = (x + w, y + h / 2 + w * math.tan(alpha) / 2)
        else:
            resultat = (x, y + h / 2 - w * math.tan(alpha) / 2)
    else:
        if orthogonal:      # la visée part du pied de `suivant` sur la base ou sur l'axe
            if y <= py <= y + h:
                cx, cy = (cx if vertical else (x + w if direction == 'west' else x)), py
            elif x <= px <= x + w:
                cx, cy = px, (cy if not vertical else (y + h if direction == 'north' else y))
        if (px <= x + w / 2) if vertical else (py <= y + h / 2):
            resultat = intersection(px, py, cx, cy, *debut, *coin)
        else:
            resultat = intersection(px, py, cx, cy, *coin, *fin)
    return resultat if resultat is not None else (cx, cy)


def _sans_bruit(v: float) -> float:
    """mxUtils.unscale à l'échelle 1 : coordonnée arrondie au millionième."""
    return arrondi(v * 1e6) / 1e6


def _cotes_hexagone(x, y, w, h, vertical: bool) -> dict:
    """Segments portant les six côtés, tels que la source les prolonge (parties entières comprises)."""
    e = math.floor
    if vertical:        # pointes en haut et en bas
        return {'gauche': ((x, y), (x, y + h)), 'droite': ((x + w, y), (x + w, y + h)),
                'haut-gauche': ((x - e(0.5 * w), y + e(0.5 * h)), (x + w, y - e(0.25 * h))),
                'bas-gauche': ((x - e(0.5 * w), y + e(0.5 * h)), (x + w, y + e(1.25 * h))),
                'haut-droite': ((x, y - e(0.25 * h)), (x + e(1.5 * w), y + e(0.5 * h))),
                'bas-droite': ((x + e(1.5 * w), y + e(0.5 * h)), (x, y + e(1.25 * h)))}
    return {'haut': ((x, y), (x + w, y)), 'bas': ((x, y + h), (x + w, y + h)),
            'haut-gauche': ((x - e(0.25 * w), y + h), (x + e(0.5 * w), y - e(0.5 * h))),
            'haut-droite': ((x + e(0.5 * w), y - e(0.5 * h)), (x + e(1.25 * w), y + h)),
            'bas-gauche': ((x - e(0.25 * w), y), (x + e(0.5 * w), y + e(1.5 * h))),
            'bas-droite': ((x + e(0.5 * w), y + e(1.5 * h)), (x + e(1.25 * w), y))}


def _hexagone_orthogonal(x, y, w, h, cx, cy, px, py, vertical: bool):
    """Sommet atteint (point) ou nom du côté visé, pour une arête orthogonale."""
    if vertical:
        if px == cx:
            if py <= y:
                return (cx, y)
            if py >= y + h:
                return (cx, y + h)
        elif px < x or px > x + w:
            bord = x if px < x else x + w
            if py == y + h / 4:
                return (bord, y + h / 4)
            if py == y + 3 * h / 4:
                return (bord, y + 3 * h / 4)
        elif px == x or px == x + w:
            if py < cy:
                return (px, y + h / 4)
            if py > cy:
                return (px, y + 3 * h / 4)
        if py == y:
            return (cx, y)
        if py == y + h:
            return (cx, y + h)
        if px == cx:
            return None
        cote = 'gauche' if px < cx else 'droite'
        if y + h / 4 < py < y + 3 * h / 4:
            return cote
        if py < y + h / 4:
            return 'haut-' + cote
        return 'bas-' + cote if py > y + 3 * h / 4 else None

    if py == cy:
        if px <= x:
            return (x, y + h / 2)
        if px >= x + w:
            return (x + w, y + h / 2)
    elif py < y or py > y + h:
        bord = y if py < y else y + h
        if px == x + w / 4:
            return (x + w / 4, bord)
        if px == x + 3 * w / 4:
            return (x + 3 * w / 4, bord)
    elif py == y:
        if px < cx:
            return (x + w / 4, y)
        if px > cx:
            return (x + 3 * w / 4, y)
    elif py == y + h:
        if px < cx:
            return (x + w / 4, y + h)
        if py > cy:     # tel quel dans la source (« py » et non « px ») : vrai dès que h > 0
            return (x + 3 * w / 4, y + h)
    if px == x:
        return (x, cy)
    if px == x + w:
        return (x + w, cy)
    if py == cy:
        return None
    cote = 'haut' if py < cy else 'bas'
    if x + w / 4 < px < x + 3 * w / 4:
        return cote
    if px < x + w / 4:
        return cote + '-gauche'
    return cote + '-droite' if px > x + 3 * w / 4 else None


def _hexagone_oblique(x, y, w, h, alpha: float, vertical: bool):
    """Sommet atteint (point) ou nom du côté visé, selon l'angle de la droite issue du centre."""
    pi, pi2, e = math.pi, math.pi / 2, math.floor
    if vertical:
        beta = math.atan2(h / 4, w / 2)
        sommets = ((beta, (x + w, y + e(0.25 * h))), (pi2, (x + e(0.5 * w), y)),
                   (pi - beta, (x, y + e(0.25 * h))), (-beta, (x + w, y + e(0.75 * h))),
                   (-pi2, (x + e(0.5 * w), y + h)), (-pi + beta, (x, y + e(0.75 * h))))
        secteurs = ((-beta, beta, 'droite'), (beta, pi2, 'haut-droite'), (pi2, pi - beta, 'haut-gauche'),
                    (-pi2, -beta, 'bas-droite'), (-pi + beta, -pi2, 'bas-gauche'))
        defaut = 'gauche' if (pi - beta < alpha <= pi or -pi <= alpha < -pi + beta) else None
    else:
        beta = math.atan2(h / 2, w / 4)
        sommets = ((beta, (x + e(0.75 * w), y)), (pi - beta, (x + e(0.25 * w), y)),
                   (pi, (x, y + e(0.5 * h))), (-pi, (x, y + e(0.5 * h))), (0, (x + w, y + e(0.5 * h))),
                   (-beta, (x + e(0.75 * w), y + h)), (-pi + beta, (x + e(0.25 * w), y + h)))
        secteurs = ((0, beta, 'haut-droite'), (beta, pi - beta, 'haut'), (pi - beta, pi, 'haut-gauche'),
                    (-beta, 0, 'bas-droite'), (-pi + beta, -beta, 'bas'), (-pi, -pi + beta, 'bas-gauche'))
        defaut = None
    for angle, sommet in sommets:
        if alpha == angle:
            return sommet
    for mini, maxi, cote in secteurs:
        if mini < alpha < maxi:
            return cote
    return defaut


def hexagone(b, style, suivant, orthogonal: bool) -> tuple:
    """hexagonPerimeter (mxPerimeter.HexagonPerimeter et getHexagonPerimeterPoint)."""
    x, y, w, h = (_sans_bruit(v) for v in b)
    px, py = _sans_bruit(suivant[0]), _sans_bruit(suivant[1])
    cx, cy = x + w / 2, y + h / 2
    vertical = style.get('direction', 'east') in VERTICALES
    # Dans les quatre coins extérieurs, l'arête orthogonale est traitée comme une oblique.
    if (px < x or px > x + w) and (py < y or py > y + h):
        orthogonal = False
    tx, ty = cx, cy
    if orthogonal:
        vise = _hexagone_orthogonal(x, y, w, h, cx, cy, px, py, vertical)
        if x <= px <= x + w:
            tx, ty = px, (y + h if py < cy else y)
        elif y <= py <= y + h:
            tx, ty = (x + w if px < cx else x), py
    else:
        vise = _hexagone_oblique(x, y, w, h, -math.atan2(py - cy, px - cx), vertical)
    if isinstance(vise, tuple):
        return vise
    resultat = None
    if vise is not None:    # sans côté visé, la source coupe un segment nul : aucun point
        p1, p2 = _cotes_hexagone(x, y, w, h, vertical)[vise]
        resultat = intersection(tx, ty, px, py, *p1, *p2)
    return resultat if resultat is not None else (cx, cy)

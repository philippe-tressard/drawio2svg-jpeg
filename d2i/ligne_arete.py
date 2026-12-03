# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Ligne d'une arête : droite, arrondie ou courbe, avec les sauts de ligne aux croisements.

Port de draw.io 32.8 (© JGraph Holdings Ltd et draw.io AG, licence Apache 2.0) :
- js/grapheditor/Graph.js : mxGraphView.updateLineJumps, updateCurveLineJumps, getLineJumpSegments,
  isLineJumpEdge, getLineJumpCurve ; Graph.getCurvePoints, getCurveSegments, getEdgeCurvePoints,
  edgeSupportsCurved ; mxConnector.paintLine, paintCutCurve, getLineJumpSize, isCurveTrimmed ;
- mxgraph/src/shape/mxPolyline.js : paintEdgeShape, paintLine, paintCurvedLine, paintBezierLine ;
- mxgraph/src/view/mxGraphView.js : updateEdgeBounds ;
- mxgraph/src/util/mxUtils.js : intersects, intersection, ptSegDistSq, ptLineDist, unscale.

Flux d'une arête affichée, les arêtes étant prises par un parcours en profondeur de l'arbre des cellules :
1. `points_routes(points absolus, style, precedentes)`, AVANT les marqueurs : draw.io calcule
   state.routedPoints sur state.absolutePoints, extrémités non raccourcies ;
2. les marqueurs raccourcissent les extrémités (mxConnector.createMarker) ;
3. `commandes_ligne(points raccourcis, style, routes)` : la ligne telle que mxSvgCanvas2D la reçoit.

Écarts avec la source, sans effet sur un diagramme ordinaire : échelle 1, translation nulle ; ni index
spatial (LineJumpIndex) ni bornes par tronçon (getLineJumpBounds), pures optimisations : le plafond
de travail compte 1 par arête antérieure, 4 par test de croisement, 100 par saut, et se vérifie après
chaque tronçon ; un nombre de style illisible ou non fini vaut son défaut, et tous sont bornés.
"""
from __future__ import annotations

import bisect
import math
from typing import NamedTuple

from .geometrie_plane import intersection
from .scene import arrondi, contour
from .styles import ARC_LIGNE, BORNE, un

SAUT_DEFAUT = 6             # Graph.defaultJumpSize
PAS_COURBE = 16             # Graph.curvePointSteps : points par tronçon de la courbe de saut
SEUIL = 0.5                 # tolérance des croisements, en unités de la page
# Graph.maxLineJumpTests : au-delà, les arêtes se peignent sans saut. draw.io fixe 150 millions ; ici
# 10 millions, soit quelque 2 000 arêtes à sauts sur une page : un essai coûte bien plus en Python, et
# le plafond de draw.io laisserait un fichier de 2 Mo occuper le programme près de deux minutes.
ESSAIS_MAX = 10_000_000
# Formes d'arête qui peignent une courbe (Graph.edgeSupportsCurved) ; None : forme par défaut.
FORMES_COURBES = frozenset({None, 'connector', 'filledEdge', 'wire', 'pipe', 'link', 'flexArrow', 'taperedArrow'})


class PointRoute(NamedTuple):
    """Point de state.routedPoints : point de passage, ou croisement à sauter."""
    x: float
    y: float
    saut: bool = False              # « type 1 » de draw.io
    segment: int | None = None      # tronçon de la courbe peinte où chercher le croisement


class Validees(list):
    """Arêtes déjà validées d'une page (validEdges) et travail déjà dépensé (lineJumpTests)."""
    essais = 0


def _taille_saut(style) -> float:
    """Port de mxConnector.getLineJumpSize : distance des bouts d'un saut au croisement."""
    return (math.trunc(style.nb('jumpSize', SAUT_DEFAUT)) - 2) / 2 + max(0.0, style.nb('strokeWidth', 1))


def _participe(style) -> bool:
    """Port de isLineJumpEdge : une arête courbe ne saute et n'est sautée qu'avec curveGeometry=1."""
    return not un(style, 'curved') or un(style, 'curveGeometry')


def _exploitables(points) -> bool:
    """Au moins deux points, tous finis et bornés."""
    return len(points) >= 2 and all(p is not None and abs(p[0]) < BORNE and abs(p[1]) < BORNE for p in points)


def _dist2(a, b) -> float:
    dx, dy = a[0] - b[0], a[1] - b[1]
    return dx * dx + dy * dy


def _dist(a, b) -> float:
    return math.sqrt(_dist2(a, b))


def _loin(a, b) -> bool:
    """Vrai si les deux points s'écartent de plus de la tolérance sur un axe au moins."""
    return abs(a[0] - b[0]) > SEUIL or abs(a[1] - b[1]) > SEUIL


def _distance2_segment(a, b, p) -> float:
    """Port de mxUtils.ptSegDistSq : carré de la distance du point p au segment [a, b]."""
    x2, y2, px, py = b[0] - a[0], b[1] - a[1], p[0] - a[0], p[1] - a[1]
    projete = 0.0
    if px * x2 + py * y2 > 0:
        px, py = x2 - px, y2 - py
        scalaire, norme2 = px * x2 + py * y2, x2 * x2 + y2 * y2
        if scalaire > 0:
            projete = scalaire * scalaire / norme2 if norme2 else math.inf
    return max(0.0, px * px + py * py - projete)


def _distance_droite(a, b, p) -> float:
    """Port de mxUtils.ptLineDist : distance du point p à la droite (a, b)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    norme = math.sqrt(dy * dy + dx * dx)
    return abs(dy * p[0] - dx * p[1] + b[0] * a[1] - b[1] * a[0]) / norme if norme else math.inf


def _boite(pts) -> tuple:
    """Port de updateEdgeBounds : bornes (x0, y0, x1, y1) des points, d'au moins 1 de côté."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), min(xs) + max(1, max(xs) - min(xs)), min(ys) + max(1, max(ys) - min(ys)))


def _se_coupent(a, b) -> bool:
    """Port de mxUtils.intersects : recouvrement strict de deux bornes (un simple contact ne suffit pas)."""
    return b[2] > a[0] and b[3] > a[1] and a[2] > b[0] and a[3] > b[1]


def segments_courbe(pts, bezier: bool) -> list:
    """Port de Graph.getCurveSegments : tronçons de Bézier (3 ou 4 points de contrôle) de la courbe peinte."""
    n = len(pts)
    if bezier and (n - 1) % 3 == 0:
        return [tuple(pts[i - 1:i + 3]) for i in range(1, n - 2, 3)]
    segs, debut = [], pts[0]
    for i in range(1, n - 2):
        milieu = ((pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2)
        segs.append((debut, pts[i], milieu))
        debut = milieu
    return [*segs, (debut, pts[n - 2], pts[n - 1])]


def floraison(seg, a: float, b: float, c: float = 0.0) -> tuple:
    """Forme polaire d'un tronçon (« blossom » de paintCutCurve) : (t, t, t) est le point de la courbe
    en t, et les floraisons de t0 et t1 sont les points de contrôle de la portion de t0 à t1."""
    if len(seg) == 3:
        poids = ((1 - a) * (1 - b), (1 - a) * b + a * (1 - b), a * b)
    else:
        poids = ((1 - a) * (1 - b) * (1 - c),
                 (1 - a) * (1 - b) * c + (1 - a) * b * (1 - c) + a * (1 - b) * (1 - c),
                 (1 - a) * b * c + a * (1 - b) * c + a * b * (1 - c), a * b * c)
    x = y = 0.0
    for w, p in zip(poids, seg):    # addition de gauche à droite comme la source ; sum() compenserait
        x += w * p[0]
        y += w * p[1]
    return (x, y)


def _courbe_de_saut(points, style) -> list | None:
    """Port de getLineJumpCurve et getCurvePoints : polyligne fine de la courbe si les sauts la suivent."""
    bezier = un(style, 'bezier')
    if (len(points) < 3 or not un(style, 'curveGeometry') or not (bezier or un(style, 'curved'))
            or style.get('shape') not in FORMES_COURBES):
        return None
    pas = [u / PAS_COURBE for u in range(1, PAS_COURBE + 1)]
    return [points[0], *(floraison(seg, u, u, u) for seg in segments_courbe(points, bezier) for u in pas)]


class _Courbe:
    """Courbe peinte. Une position est le rang d'un tronçon plus le paramètre dans ce tronçon."""

    def __init__(self, pts, bezier: bool):
        self.segs = segments_courbe(pts, bezier)
        self.fin = len(self.segs)

    def point(self, pos: float) -> tuple:
        i = min(math.floor(pos), self.fin - 1)
        return floraison(self.segs[i], pos - i, pos - i, pos - i)

    def position(self, pt, segment) -> float:
        """Position la plus proche du point, cherchée dans le tronçon donné et ses voisins."""
        premier, dernier = (0, self.fin) if segment is None else (max(0, segment - 1), min(self.fin, segment + 2))
        meilleure = min(range(premier * 32, dernier * 32 + 1), default=0,
                        key=lambda i: _dist(self.point(i / 32), pt)) / 32
        bas, haut = max(0, meilleure - 1 / 32), min(self.fin, meilleure + 1 / 32)
        for _ in range(24):
            m1, m2 = bas + (haut - bas) / 3, haut - (haut - bas) / 3
            bas, haut = (bas, m2) if _dist(self.point(m1), pt) < _dist(self.point(m2), pt) else (m1, haut)
        return (bas + haut) / 2

    def avancer(self, pos: float, longueur: float, sens: int):
        """Position à la distance donnée le long de la courbe, ou None si la courbe finit avant."""
        pas, precedent = sens / 64, self.point(pos)
        while longueur > 0:
            if not 0 <= pos + pas <= self.fin:
                return None
            pt = self.point(pos + pas)
            d = _dist(precedent, pt)
            if d >= longueur:
                return pos + pas * longueur / d
            longueur -= d
            pos, precedent = pos + pas, pt
        return pos

    def couper(self, pos: float, longueur: float, sens: int):
        """Première position à la distance donnée (à vol d'oiseau) du point en `pos`, ou None."""
        pt, bas, haut = self.point(pos), pos, pos
        while _dist(self.point(haut), pt) < longueur:
            bas, haut = haut, haut + sens / 16
            if not 0 <= haut <= self.fin:
                return None
        for _ in range(40):
            milieu = (bas + haut) / 2
            bas, haut = (milieu, haut) if _dist(self.point(milieu), pt) < longueur else (bas, milieu)
        return haut

    def portion(self, de: float, a: float) -> list:
        """Commandes de la courbe entre deux positions (« addCurve »)."""
        cmds = []
        for i in range(math.floor(de), min(self.fin, math.ceil(a))):
            t0, t1, seg = max(0, de - i), min(1, a - i), self.segs[i]
            if t1 > t0:
                degre = len(seg) - 1
                cmds.append(('Q' if degre == 2 else 'C', *(v for k in range(1, degre + 1)
                             for v in floraison(seg, *(t0,) * (degre - k), *(t1,) * k))))
        return cmds


def _route(p, saut: bool = False, segment: int | None = None) -> PointRoute:
    """Point routé, arrondi au millionième comme mxUtils.unscale."""
    return PointRoute(arrondi(p[0] * 1e6) / 1e6, arrondi(p[1] * 1e6) / 1e6, saut, segment)


def _troncons(pts, fusion: bool):
    """Tronçons (début, fin, point suivant, début du tronçon précédent) d'une polyligne. Avec `fusion`,
    un point de passage posé sur un tronçon droit (à moins d'une unité) est ignoré."""
    precedent, j, n = None, 0, len(pts)
    while j < n - 1:
        debut, fin = pts[j], pts[j + 1]
        while fusion and j < n - 2 and _distance2_segment(debut, pts[j + 2], fin) < 1:
            fin = pts[j + 2]
            j += 1
        yield debut, fin, (pts[j + 2] if j + 2 < n else None), precedent
        precedent = debut
        j += 1


def _proches(points, style, precedentes, couche, fusion: bool, compteur: Validees) -> list:
    """Tronçons de saut des arêtes validées que l'arête peut croiser (« near » de updateLineJumps) :
    bornes qui se coupent, pas de noJump=1 et, si jumpLayers=0, même couche."""
    boite = _boite(points)
    couche = couche if style.nb('jumpLayers', 1) == 0 else None
    proches = []
    for pts2, style2, *reste in precedentes:
        compteur.essais += 1
        if (_participe(style2) and _exploitables(pts2) and not un(style2, 'noJump')
                and _se_coupent(boite, _boite(pts2)) and (couche is None or reste[:1] == [couche])):
            courbe2 = _courbe_de_saut(pts2, style2)
            proches.append(list(_troncons(courbe2 or pts2, fusion and courbe2 is None)))
    return proches


def _croisements(p0, p1, proches: list, compteur: Validees):
    """Croisements du tronçon [p0, p1] avec ceux des arêtes proches : (rang de l'arête, tronçon, point)."""
    for rang, troncons in enumerate(proches):
        compteur.essais += 4 * len(troncons)
        for troncon in troncons:
            pt = intersection(*p0, *p1, *troncon[0], *troncon[1])
            if pt is not None:
                yield rang, troncon, pt


def _franchi(pt, p0, p1, troncon) -> bool:
    """Vrai si le croisement se saute : ni à un bout de [p0, p1], ni là où l'autre arête le longe."""
    p2, p3, suivant, precedent = troncon
    ecarts = [q is None or _distance_droite(p0, p1, q) > SEUIL for q in (precedent, p2, suivant, p3)]
    return _loin(pt, p0) and _loin(pt, p1) and (ecarts[0] or ecarts[1]) and (ecarts[2] or ecarts[3])


def _inserer(trouves: list, pt, d2: float) -> None:
    """Range le croisement par distance, après ses égaux, sauf s'il double un voisin (jointure, superposition)."""
    i = bisect.bisect_right(trouves, d2, key=lambda t: t[0])
    if (i == 0 or _loin(trouves[i - 1][1], pt)) and (i == len(trouves) or _loin(trouves[i][1], pt)):
        trouves.insert(i, (d2, pt))


def _sauts_droits(pts, proches: list, compteur: Validees) -> list | None:
    """Port de updateLineJumps : points de passage, alignés fusionnés, et croisements de chaque tronçon."""
    routes = []
    for p0, p1, _, _ in _troncons(pts, True):
        routes.append(_route(p0))
        trouves = []                # (distance² à p0, point), triés
        for _, troncon, pt in _croisements(p0, p1, proches, compteur):
            if _franchi(pt, p0, p1, troncon):
                _inserer(trouves, pt, _dist2(pt, p0))
        if compteur.essais > ESSAIS_MAX:
            return None
        routes += [_route(pt, True) for _, pt in trouves]
        compteur.essais += 100 * len(trouves)
    return [*routes, _route(pts[-1])]


def _sauts_courbes(courbe, proches: list, compteur: Validees) -> list:
    """Port de updateCurveLineJumps : bouts de la courbe et croisements rangés le long d'elle."""
    sauts = []                      # (position sur la polyligne, rang de l'arête croisée, point)
    for i, (p0, p1, _, _) in enumerate(_troncons(courbe, False)):
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        l2 = dx * dx + dy * dy
        for rang, _, pt in _croisements(p0, p1, proches, compteur):
            sauts.append((i + (((pt[0] - p0[0]) * dx + (pt[1] - p0[1]) * dy) / l2 if l2 > 0 else 0), rang, pt))
        if compteur.essais > ESSAIS_MAX:
            sauts = []
            break
    routes, dernier = [_route(courbe[0])], courbe[0]
    for position, _, pt in sorted(sauts, key=lambda s: s[:2]):
        if _loin(dernier, pt) and _loin(courbe[-1], pt):    # ni doublon, ni au bout de la courbe
            routes.append(_route(pt, True, math.floor(position / PAS_COURBE)))
            compteur.essais += 100
            dernier = pt
    return [*routes, _route(courbe[-1])]


def points_routes(points: list, style, precedentes: list, couche=None) -> list | None:
    """Port du calcul de state.routedPoints (mxGraphView.updateLineJumps et updateCurveLineJumps).

    points      points absolus [(x, y), …] de l'arête, extrémités NON raccourcies par les marqueurs ;
    precedentes arêtes affichées avant elle dans le parcours en profondeur des cellules : [(points, style)] ou
                [(points, style, couche)]. Toutes y vont, quel que soit leur jumpStyle : celles qui ne
                comptent pas (courbe sans curveGeometry, noJump=1) sont écartées ici. Une `Validees`
                tient le plafond ESSAIS_MAX pour la page ; une liste ordinaire, par appel ;
    couche      couche de l'arête, utile seulement si jumpLayers=0 (sauts limités à sa couche).

    Renvoie None si l'arête n'a pas de points routés (jumpStyle absent ou « none », courbe sans
    curveGeometry, plafond atteint) : elle se peint sur ses points. Sinon des `PointRoute`, même sans
    croisement (les points de passage alignés en ont disparu) ; ceux d'un croisement ont saut=True."""
    if style.get('jumpStyle', 'none') == 'none' or not _participe(style) or not _exploitables(points):
        return None
    compteur = precedentes if isinstance(precedentes, Validees) else Validees()
    courbe = _courbe_de_saut(points, style)
    epuise = compteur.essais > ESSAIS_MAX
    if epuise and courbe is None:
        return None
    proches = [] if epuise else _proches(points, style, precedentes, couche, courbe is None, compteur)
    return _sauts_droits(points, proches, compteur) if courbe is None else _sauts_courbes(courbe, proches, compteur)


def _polyligne(pts, arrondie: bool, rayon: float, deplacer: bool = True) -> list:
    """mxShape.addPoints ; sans déplacement initial, la polyligne prolonge le sous-chemin en cours."""
    cmds = contour(pts, arrondie, rayon)
    return cmds if deplacer else [('L', *cmds[0][1:]), *cmds[1:]]


def _saut(genre: str, p0, p1, n) -> list:
    """Commandes d'un saut de p0 à p1, n étant le demi-vecteur de p0 à p1 : le saut passe au-dessus
    d'une ligne horizontale, à droite d'une verticale. Tout genre inconnu se peint comme « gap »."""
    f = 1 if arrondi(n[0]) < 0 or (arrondi(n[0]) == 0 and arrondi(n[1]) <= 0) else -1
    f *= 1.3 if genre == 'arc' else 1
    ox, oy = -n[1] * f, n[0] * f
    if genre == 'sharp':
        return [('L', p0[0] + ox, p0[1] + oy), ('L', p1[0] + ox, p1[1] + oy), ('L', *p1)]
    if genre == 'line':
        return [('M', p0[0] - ox, p0[1] - oy), ('L', p0[0] + ox, p0[1] + oy),
                ('M', p1[0] + ox, p1[1] + oy), ('L', p1[0] - ox, p1[1] - oy), ('M', *p1)]
    if genre == 'arc':
        return [('C', p0[0] + ox, p0[1] + oy, p1[0] + ox, p1[1] + oy, *p1)]
    return [('M', *p1)]


def _ligne(pts, style, routes, arrondie: bool) -> list:
    """Port de mxConnector.paintLine, et de mxPolyline.paintLine faute de points routés."""
    rayon = max(0.0, style.nb('arcSize', ARC_LIGNE)) / 2
    if not routes:
        return contour(pts, arrondie, rayon)
    taille, genre = _taille_saut(style), style.get('jumpStyle', 'none')
    cmds, trace, deplacer, dernier, n, longueur = [], [], True, None, None, 0.0
    for i, r in enumerate(routes):
        pt = pts[0] if i == 0 else pts[-1] if i == len(routes) - 1 else (r.x, r.y)
        fait = False
        if dernier is not None and r.saut and i + 1 < len(routes):
            if n is None:
                longueur = _dist(pt, dernier)
                n = ((pt[0] - dernier[0]) * taille / longueur,
                     (pt[1] - dernier[1]) * taille / longueur) if longueur > 0 else None
            # Saut ignoré s'il touche le point routé suivant (extrémité non raccourcie) ou le dernier tracé.
            if longueur > 0 and min(_dist2(routes[i + 1], pt), _dist2(dernier, pt)) > taille * taille:
                p0, p1 = (pt[0] - n[0], pt[1] - n[1]), (pt[0] + n[0], pt[1] + n[1])
                cmds += _polyligne([*trace, p0], arrondie, rayon, deplacer) + _saut(genre, p0, p1, n)
                deplacer = genre not in ('sharp', 'line', 'arc')
                trace, fait = [p1], True
        else:
            n = None
        if not fait:
            trace.append(pt)
            dernier = pt
    return cmds + _polyligne(trace, arrondie, rayon, deplacer)


def _courbe(pts, style, routes, bezier: bool, extremites) -> list:
    """Port de paintCurvedLine, paintBezierLine et mxConnector.paintCutCurve : courbe entière, ou rognée
    au départ des marqueurs (trimCurve=1) et coupée à chaque saut."""
    genre = style.get('jumpStyle', 'none')
    sauts = [r for r in routes or () if r.saut and genre != 'none']
    if len(pts) < 3 and (sauts or bezier):      # deux points : droite, avec les sauts d'une droite
        return _ligne(pts, style, routes if sauts else None, False)
    courbe = _Courbe(pts, bezier)
    debut, fin = 0, courbe.fin
    if extremites is not None and len(pts) > 2 and un(style, 'trimCurve'):   # courbe d'avant les marqueurs
        entiere = _Courbe([extremites[0], *pts[1:-1], extremites[1]], bezier)
        de = entiere.couper(0, _dist(extremites[0], pts[0]), 1)
        a = entiere.couper(fin, _dist(extremites[1], pts[-1]), -1)
        if de is not None and a is not None and de < a:
            courbe, debut, fin = entiere, de, a
    cmds, courant, taille = [('M', *courbe.point(debut))], debut, _taille_saut(style)
    for r in sauts:
        pos = courbe.position(r, r.segment)
        de, a = courbe.avancer(pos, taille, -1), courbe.avancer(pos, taille, 1)
        # Saut ignoré s'il touche le saut précédent ou un bout de la courbe.
        if de is not None and a is not None and de > courant and a <= fin:
            p0, p1 = courbe.point(de), courbe.point(a)
            cmds += courbe.portion(courant, de) + _saut(genre, p0, p1, ((p1[0] - p0[0]) / 2, (p1[1] - p0[1]) / 2))
            courant = a
    return cmds + courbe.portion(courant, fin)


def commandes_ligne(points: list, style, routes: list | None = None, extremites: tuple | None = None) -> list:
    """Commandes de chemin de la ligne d'une arête, celles que mxSvgCanvas2D reçoit (port de
    mxPolyline.paintEdgeShape pour un mxConnector) : droite ou arrondie (rounded, arcSize), courbe
    (curved=1, bezier=1), avec les sauts de `routes` selon jumpStyle (arc, gap, sharp, line) et jumpSize.

    points      points peints [(x, y), …] : extrémités déjà raccourcies par les marqueurs ;
    routes      résultat de `points_routes` pour cette arête, ou None ;
    extremites  (début, fin) d'avant les marqueurs ; sans elles, trimCurve=1 est ignoré.

    Une seule liste, à plusieurs sous-chemins « M » pour gap et line ; vide si les points sont
    inexploitables (moins de deux, ou non finis)."""
    if not _exploitables(points):
        return []
    points = [(p[0], p[1]) for p in points]
    bezier = un(style, 'bezier')
    if bezier or un(style, 'curved'):
        return _courbe(points, style, routes, bezier, extremites)
    return _ligne(points, style, routes, un(style, 'rounded'))

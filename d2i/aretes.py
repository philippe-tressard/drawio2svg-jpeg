# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Arêtes : points absolus (attaches et routage), formes peintes, boîte occupée et point du libellé."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .attaches import point_fixe, point_flottant, port, sommet_vise
from .effets import opacites
from .formes import boite_utile, peinture
from .formes_arete import CONNECTEUR, FORMES_ARETE, boite_svg, marge
from .ligne_arete import points_routes
from .marqueurs import MARQUEURS
from .modele import Geometrie
from .routeurs import Extremite, est_orthogonale, router, sans_doublons
from .scene import arrondi, centre
from .styles import valeur


@dataclass
class TraceArete:
    formes: list
    points: list        # points absolus, extrémités non raccourcies
    boite: tuple        # (x0, y0, x1, y1) que l'arête occupe sur la page, marqueurs et trait compris


def _extremite(t) -> Extremite | None:
    if t is None:
        return None
    return Extremite(boite_utile(t), t.style, t.geo.x if t.geo is not None and t.geo.relatif else None)


def points_absolus(c, diag, journal) -> list | None:
    """Suite des points de l'arête dans le repère de la page (mxGraphView.updateEdgeState).

    None quand draw.io n'affiche pas l'arête : terminal absent ou masqué, extrémité sans point.
    """
    s, g = c.style, c.geo or Geometrie()
    ox, oy = c.origine

    def absolu(p):
        return (p[0] + ox, p[1] + oy) if p else None

    source, cible = sommet_vise(diag, c.source_id), sommet_vise(diag, c.cible_id)
    if (c.source_id and source is None) or (c.cible_id and cible is None):
        return None
    p0 = point_fixe(s, source, True) if source else absolu(g.source)
    pe = point_fixe(s, cible, False) if cible else absolu(g.cible)
    if (source is None and p0 is None) or (cible is None and pe is None):
        return None
    # Le port (sourcePort, targetPort) ne remplace le terminal que pour la route et pour le point flottant
    # (mxGraphView.getTerminalPort) : le point d'attache fixe et la boucle se jugent sur le terminal.
    port_source, port_cible = port(diag, s, True, source), port(diag, s, False, cible)
    en_boucle = source is not None and source is cible
    reperes = [absolu(p) for p in g.points]
    vue_source = _extremite(port_source)
    vue_cible = vue_source if port_cible is port_source else _extremite(port_cible)
    milieu = router(s, p0, pe, vue_source, vue_cible, reperes, grille=diag.grille, en_boucle=en_boucle)
    if milieu is None:
        journal.avertir(f'style d\'arête « {s.get("edgeStyle")} » non porté : segments droits par les points de passage')
        milieu = reperes
    pts = [p0, *milieu, pe]
    orthogonale = est_orthogonale(s)
    # Comme draw.io : l'arrivée d'abord, puis le départ, chacun visant le point voisin déjà connu.
    if pts[-1] is None:
        suivant = pts[-2] or centre(source.boite)
        pts[-1] = point_flottant(s, port_cible, suivant, False, orthogonale)
    if pts[0] is None:
        suivant = pts[1] or centre(cible.boite)
        pts[0] = point_flottant(s, port_source, suivant, True, orthogonale)
    return sans_doublons(pts, s, p0, pe, vue_source, vue_cible, reperes, en_boucle=en_boucle)


def couche(c) -> str:
    """Calque qui porte la cellule (mxGraph.getLayerForCell)."""
    while c.parent is not None and c.parent.parent is not None:
        c = c.parent
    return c.id


def tracer_arete(c, diag, journal, validees: list) -> TraceArete | None:
    """Formes d'une arête, ses points absolus et la boîte qu'elle occupe ; None si draw.io ne l'affiche pas.

    `validees` : arêtes déjà tracées de la page (ligne_arete.Validees), que celle-ci peut sauter.
    L'appelant y ajoute l'arête une fois ses enfants parcourus, comme mxGraphView.validateCellState.
    """
    s = c.style
    pts = points_absolus(c, diag, journal)
    if pts is None or len(pts) < 2 or any(p is None for p in pts):
        return None
    for cle in ('startArrow', 'endArrow'):
        nom = valeur(s, cle)
        if nom is not None and nom not in MARQUEURS:
            journal.avertir(f'marqueur « {nom} » non géré : extrémité laissée nue')
    p = peinture(s)
    routes = points_routes(pts, s, validees, couche(c))
    formes = FORMES_ARETE.get(s.get('shape'), FORMES_ARETE[CONNECTEUR])(pts, s, p, routes)
    a_fond, a_trait = opacites(s)
    for f in formes:
        f.opacite_fond *= a_fond
        f.opacite_trait *= a_trait
    boite = boite_svg(s, formes, p)
    if boite is None:       # la boîte des points, grossie de ce que la forme en déborde
        m, xs, ys = marge(s, p), [q[0] for q in pts], [q[1] for q in pts]
        boite = (min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m)
    return TraceArete(formes, pts, boite)


def point_libelle(pts: list, g: Geometrie | None) -> tuple:
    """Point d'ancrage du libellé sur l'arête (mxGraphView.updateEdgeLabelOffset et getPoint)."""
    dx_lib, dy_lib = (g.decalage if g and g.decalage else (0.0, 0.0))
    if g is not None and not g.relatif:     # milieu des deux extrémités
        return ((pts[0][0] + pts[-1][0]) / 2 + dx_lib, (pts[0][1] + pts[-1][1]) / 2 + dy_lib)
    segments = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    cible = arrondi(((g.x if g else 0.0) / 2 + 0.5) * sum(segments))
    parcouru, i = 0.0, 0
    while cible >= arrondi(parcouru + segments[i]) and i < len(segments) - 1:
        parcouru += segments[i]
        i += 1
    seg = segments[i]
    f = 0.0 if seg == 0 else (cible - parcouru) / seg
    (ax, ay), (bx, by) = pts[i], pts[i + 1]
    nx, ny = (0.0, 0.0) if seg == 0 else ((by - ay) / seg, (bx - ax) / seg)
    gy = g.y if g else 0.0
    return (ax + (bx - ax) * f + nx * gy + dx_lib, ay + (by - ay) * f - ny * gy + dy_lib)

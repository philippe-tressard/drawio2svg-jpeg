# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Transcription LITTÉRALE des fonctions de draw.io 32.8 portées par d2i/ligne_arete.py.

Sert d'oracle à l'essai différentiel (test_sauts_differentiel.py) : même découpage, mêmes boucles, mêmes
variables que la source JavaScript, sans aucune factorisation, y compris ce que le port n'a pas
repris (bornes par tronçon getLineJumpBounds / isLineJumpApart). Seul l'index spatial LineJumpIndex
est omis (getLineJumpEdges rend toutes les arêtes validées).

Ce fichier n'est PAS du code du projet : il est écrit à la main d'après la lecture de
  js/grapheditor/Graph.js (updateLineJumps, updateCurveLineJumps, getLineJumpSegments, paintLine,
  paintCutCurve, getCurvePoints, getCurveSegments…), mxgraph/src/shape/mxPolyline.js,
  mxgraph/src/shape/mxShape.js (addPoints), mxgraph/src/util/mxUtils.js, mxgraph/src/view/mxGraphView.js.

Trois modules : celui-ci (sémantique de JavaScript, état d'une arête, mxUtils, courbes de Graph.js),
`reference_sauts` (calcul des points routés) et `reference_peinture` (canevas et peinture du connecteur).
mxUtils.getValue, mxUtils.intersection et Graph.getCurvePoints viennent de `sources_communes`.
"""
from __future__ import annotations

import math
import re

from .sources_communes import getCurvePoints, getValue


# ---------------------------------------------------------------- sémantique JavaScript
def js_div(a, b):
    try:
        return a / b
    except ZeroDivisionError:
        if a != a or a == 0:
            return math.nan
        return math.inf if (a > 0) == (math.copysign(1, b) > 0) else -math.inf


def js_round(v):
    return math.floor(v + 0.5)


def js_number(v):
    if v is None:
        return math.nan
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return v
    v = v.strip()
    if v == '':
        return 0
    return float(v) if re.fullmatch(r'[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?', v, re.I) else math.nan


def js_eq(a, b):
    """Égalité lâche « == » entre nombres et chaînes."""
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    return js_number(a) == js_number(b)


def js_parse_int(v):
    if isinstance(v, (int, float)):
        return math.trunc(v) if math.isfinite(v) else math.nan
    m = re.match(r'\s*[-+]?\d+', v)
    return int(m.group()) if m else math.nan


def parse_style(texte: str) -> dict:
    """mxStylesheet.getCellStyle, réduit aux paires cle=valeur : « none » retire la clé, un nombre
    devient un nombre. Le style par défaut d'une arête de draw.io apporte shape=connector, rounded=1."""
    style = {'shape': 'connector', 'rounded': 1}
    for partie in texte.split(';'):
        if '=' in partie:
            cle, valeur = partie.split('=', 1)
            if valeur == 'none':
                style.pop(cle, None)
            elif re.fullmatch(r'[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?', valeur, re.I):
                style[cle] = float(valeur)
            else:
                style[cle] = valeur
    return style


class P:
    def __init__(self, x, y):
        self.x, self.y, self.type, self.segment = x, y, None, None

    def clone(self):
        return P(self.x, self.y)


class State:
    """mxCellState d'une arête : absolutePoints, style, bornes (mxGraphView.updateEdgeBounds)."""

    def __init__(self, points, style: dict, layer=None):
        self.absolutePoints = [P(x, y) for x, y in points]
        self.style, self.layer = style, layer
        self.routedPoints = None
        self.lineJumpCurve = None
        self.cache = {}
        pts = self.absolutePoints
        minX = maxX = pts[0].x
        minY = maxY = pts[0].y
        for tmp in pts[1:]:
            minX, minY, maxX, maxY = min(tmp.x, minX), min(tmp.y, minY), max(tmp.x, maxX), max(tmp.y, maxY)
        markerSize = 1      # this.scale
        self.x, self.y = minX, minY
        self.width, self.height = max(markerSize, maxX - minX), max(markerSize, maxY - minY)


class View:
    scale = 1

    def __init__(self):
        self.validEdges = []
        self.lineJumpTests = 0


# ---------------------------------------------------------------- mxUtils
def intersects(a, b):
    tw, th, rw, rh = a.width, a.height, b.width, b.height
    if rw <= 0 or rh <= 0 or tw <= 0 or th <= 0:
        return False
    tx, ty, rx, ry = a.x, a.y, b.x, b.y
    rw += rx
    rh += ry
    tw += tx
    th += ty
    return (rw < rx or rw > tx) and (rh < ry or rh > ty) and (tw < tx or tw > rx) and (th < ty or th > ry)


def unscale(value, scale, translate):
    return js_round((value / scale - translate) * 1e6) / 1e6


def pt_seg_dist_sq(x1, y1, x2, y2, px, py):
    x2 -= x1
    y2 -= y1
    px -= x1
    py -= y1
    dotprod = px * x2 + py * y2
    if dotprod <= 0.0:
        projlenSq = 0.0
    else:
        px = x2 - px
        py = y2 - py
        dotprod = px * x2 + py * y2
        if dotprod <= 0.0:
            projlenSq = 0.0
        else:
            projlenSq = js_div(dotprod * dotprod, x2 * x2 + y2 * y2)
    lenSq = px * px + py * py - projlenSq
    if lenSq < 0:
        lenSq = 0
    return lenSq


def pt_line_dist(x1, y1, x2, y2, px, py):
    return js_div(abs((y2 - y1) * px - (x2 - x1) * py + x2 * y1 - y2 * x1),
                  math.sqrt((y2 - y1) * (y2 - y1) + (x2 - x1) * (x2 - x1)))


# ---------------------------------------------------------------- Graph.js : courbes
def edge_supports_curved(style):
    shape = getValue(style, 'shape', None)
    return shape is None or shape in ('connector', 'filledEdge', 'wire', 'pipe', 'link', 'flexArrow', 'taperedArrow')


def get_edge_curve_points(state):
    pts, style = state.absolutePoints, state.style
    if (pts is not None and len(pts) > 2 and style is not None
            and (js_eq(style.get('curved'), 1) or js_eq(style.get('bezier'), 1)) and edge_supports_curved(style)):
        return getCurvePoints(pts, js_eq(style.get('bezier'), 1))
    return None


def get_curve_segments(pts, bezier):
    segs = []
    n = len(pts)
    if bezier and (n - 1) % 3 == 0:
        i = 1
        while i + 2 < n:
            segs.append([pts[i - 1], pts[i], pts[i + 1], pts[i + 2]])
            i += 3
    else:
        prev = pts[0]
        for i in range(1, n - 2):
            mid = P((pts[i].x + pts[i + 1].x) / 2, (pts[i].y + pts[i + 1].y) / 2)
            segs.append([prev, pts[i], mid])
            prev = mid
        segs.append([prev, pts[n - 2], pts[n - 1]])
    return segs

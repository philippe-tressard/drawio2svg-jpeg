# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Transcriptions que plusieurs témoins partagent : chacune n'est écrite qu'ici.

Sources (lues, jamais exécutées) : mxUtils.js (getValue, intersection), mxShape.js (getWaypoints),
Graph.js (getCurvePoints).
"""
from __future__ import annotations

CURVE_POINT_STEPS = 16      # Graph.curvePointSteps


def getValue(style, cle, defaut=None):
    """mxUtils.getValue."""
    v = style.get(cle)
    return defaut if v is None else v


def _couple(x, y) -> tuple:
    return (x, y)


def intersection(x0, y0, x1, y1, x2, y2, x3, y3, point=_couple):
    """mxUtils.intersection ; `point` construit le résultat (un couple, ou le point du témoin appelant).

    Dénominateur nul : JavaScript donne NaN ou l'infini, que les comparaisons rejettent, donc aucun point.
    """
    denom = ((y3 - y2) * (x1 - x0)) - ((x3 - x2) * (y1 - y0))
    nume_a = ((x3 - x2) * (y0 - y2)) - ((y3 - y2) * (x0 - x2))
    nume_b = ((x1 - x0) * (y0 - y2)) - ((y1 - y0) * (x0 - x2))
    if denom == 0:
        return None
    ua = nume_a / denom
    ub = nume_b / denom
    eps = 0.000001
    if ua >= -eps and ua <= 1.0 + eps and ub >= -eps and ub <= 1.0 + eps:
        return point(x0 + ua * (x1 - x0), y0 + ua * (y1 - y0))
    return None


def getWaypoints(points) -> list:
    """mxShape.getWaypoints, à l'échelle 1, sur des couples (x, y)."""
    result, s = [], 1
    if len(points) > 0:
        t = max(s, 1)
        p0 = points[0]
        result.append((p0[0] / s, p0[1] / s))
        for i in range(1, len(points)):
            pe = points[i]
            if abs(p0[0] - pe[0]) >= t or abs(p0[1] - pe[1]) >= t:
                result.append((pe[0] / s, pe[1] / s))
            p0 = pe
    return result


def getCurvePoints(pts, bezier):
    """Graph.getCurvePoints ; les points créés sont de la classe de ceux qui sont reçus."""
    n = len(pts)
    if n < 3:
        return pts
    steps = CURVE_POINT_STEPS
    Point = type(pts[0])
    result = [pts[0]]

    def quad(p0, pc, p1):
        for t in range(1, steps + 1):
            u = t / steps
            iu = 1 - u
            result.append(Point(iu * iu * p0.x + 2 * iu * u * pc.x + u * u * p1.x,
                                iu * iu * p0.y + 2 * iu * u * pc.y + u * u * p1.y))

    if bezier and (n - 1) % 3 == 0:
        i = 1
        while i + 2 < n:
            p0, c1, c2, p1 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
            for t in range(1, steps + 1):
                u = t / steps
                iu = 1 - u
                result.append(Point(
                    iu * iu * iu * p0.x + 3 * iu * iu * u * c1.x + 3 * iu * u * u * c2.x + u * u * u * p1.x,
                    iu * iu * iu * p0.y + 3 * iu * iu * u * c1.y + 3 * iu * u * u * c2.y + u * u * u * p1.y))
            i += 3
    else:
        prev = pts[0]
        for i in range(1, n - 2):
            mid = Point((pts[i].x + pts[i + 1].x) / 2, (pts[i].y + pts[i + 1].y) / 2)
            quad(prev, pts[i], mid)
            prev = mid
        quad(prev, pts[n - 2], pts[n - 1])
    return result

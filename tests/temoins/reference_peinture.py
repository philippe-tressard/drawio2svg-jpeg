# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Suite de `reference_javascript` : le canevas et la peinture du connecteur, transcrits de mxShape.js
(addPoints), de mxPolyline.js et de Graph.js (paintLine, paintCutCurve)."""
from __future__ import annotations

import math

from .reference_javascript import P, get_curve_segments, js_eq, js_number, js_parse_int, js_round
from .sources_communes import getValue

DEFAULT_JUMP_SIZE = 6
LINE_ARCSIZE = 20


class Canvas:
    """Enregistre les appels reçus par mxSvgCanvas2D."""

    def __init__(self):
        self.ops = []

    def begin(self):
        pass

    def stroke(self):
        pass

    def moveTo(self, x, y):
        self.ops.append(('M', x, y))

    def lineTo(self, x, y):
        self.ops.append(('L', x, y))

    def quadTo(self, x1, y1, x2, y2):
        self.ops.append(('Q', x1, y1, x2, y2))

    def curveTo(self, x1, y1, x2, y2, x3, y3):
        self.ops.append(('C', x1, y1, x2, y2, x3, y3))


def add_points(c, pts, rounded, arcSize, close, exclude, initialMove=None):
    """mxShape.addPoints, branche close=false (seule utilisée par les arêtes)."""
    if pts is not None and len(pts) > 0:
        initialMove = initialMove if initialMove is not None else True
        pe = pts[len(pts) - 1]
        pt = pts[0]
        i = 1
        if initialMove:
            c.moveTo(pt.x, pt.y)
        else:
            c.lineTo(pt.x, pt.y)
        while i < len(pts) - 1:
            tmp = pts[i % len(pts)]
            dx = pt.x - tmp.x
            dy = pt.y - tmp.y
            if rounded and (dx != 0 or dy != 0):
                dist = math.sqrt(dx * dx + dy * dy)
                nx1 = dx * min(arcSize, dist / 2) / dist
                ny1 = dy * min(arcSize, dist / 2) / dist
                x1 = tmp.x + nx1
                y1 = tmp.y + ny1
                c.lineTo(x1, y1)
                nxt = pts[(i + 1) % len(pts)]
                while i < len(pts) - 2 and js_round(nxt.x - tmp.x) == 0 and js_round(nxt.y - tmp.y) == 0:
                    nxt = pts[(i + 2) % len(pts)]
                    i += 1
                dx = nxt.x - tmp.x
                dy = nxt.y - tmp.y
                dist = max(1, math.sqrt(dx * dx + dy * dy))
                nx2 = dx * min(arcSize, dist / 2) / dist
                ny2 = dy * min(arcSize, dist / 2) / dist
                x2 = tmp.x + nx2
                y2 = tmp.y + ny2
                c.quadTo(tmp.x, tmp.y, x2, y2)
                tmp = P(x2, y2)
            else:
                c.lineTo(tmp.x, tmp.y)
            pt = tmp
            i += 1
        c.lineTo(pe.x, pe.y)


class Connector:
    """mxConnector avec les surcharges de Graph.js (paintLine, paintCurvedLine, paintBezierLine)."""

    def __init__(self, state, curveEnds=None):
        self.state, self.style = state, state.style
        self.strokewidth = js_number(getValue(self.style, 'strokeWidth', 1))
        self.isRounded = js_eq(getValue(self.style, 'rounded', False), 1)
        self.curveEnds = curveEnds

    def paintEdgeShape(self, c, pts):
        if js_eq(self.style.get('bezier'), 1):
            self.paintBezierLine(c, pts)
        elif js_eq(self.style.get('curved'), 1):
            self.paintCurvedLine(c, pts)
        else:
            self.paintLine(c, pts, self.isRounded)

    # mxPolyline
    def polylinePaintLine(self, c, pts, rounded):
        arcSize = js_number(getValue(self.style, 'arcSize', LINE_ARCSIZE)) / 2
        c.begin()
        add_points(c, pts, rounded, arcSize, False, None)
        c.stroke()

    def polylinePaintCurvedLine(self, c, pts):
        c.begin()
        pt = pts[0]
        n = len(pts)
        c.moveTo(pt.x, pt.y)
        for i in range(1, n - 2):
            p0 = pts[i]
            p1 = pts[i + 1]
            ix = (p0.x + p1.x) / 2
            iy = (p0.y + p1.y) / 2
            c.quadTo(p0.x, p0.y, ix, iy)
        p0 = pts[n - 2]
        p1 = pts[n - 1]
        c.quadTo(p0.x, p0.y, p1.x, p1.y)
        c.stroke()

    def polylinePaintBezierLine(self, c, pts):
        n = len(pts)
        if n < 2:
            return
        c.begin()
        c.moveTo(pts[0].x, pts[0].y)
        if n == 2:
            c.lineTo(pts[1].x, pts[1].y)
            c.stroke()
            return
        if (n - 1) % 3 == 0:
            i = 1
            while i + 2 < n:
                c.curveTo(pts[i].x, pts[i].y, pts[i + 1].x, pts[i + 1].y, pts[i + 2].x, pts[i + 2].y)
                i += 3
        else:
            for i in range(1, n - 2):
                p0 = pts[i]
                p1 = pts[i + 1]
                ix = (p0.x + p1.x) / 2
                iy = (p0.y + p1.y) / 2
                c.quadTo(p0.x, p0.y, ix, iy)
            c.quadTo(pts[n - 2].x, pts[n - 2].y, pts[n - 1].x, pts[n - 1].y)
        c.stroke()

    # Graph.js
    def paintCurvedLine(self, c, pts):
        if not self.paintCutCurve(c, pts, False):
            self.polylinePaintCurvedLine(c, pts)

    def paintBezierLine(self, c, pts):
        if not self.paintCutCurve(c, pts, True):
            self.polylinePaintBezierLine(c, pts)

    def isCurveTrimmed(self, pts):
        return (len(pts) > 2 and js_eq(getValue(self.style, 'trimCurve', '0'), '1')
                and (js_eq(getValue(self.style, 'curved', '0'), '1') or js_eq(getValue(self.style, 'bezier', '0'), '1')))

    def getLineJumpSize(self):
        sw = self.strokewidth
        return (js_parse_int(getValue(self.style, 'jumpSize', DEFAULT_JUMP_SIZE)) - 2) / 2 + sw

    def paintCutCurve(self, c, pts, bezier):
        rpts = self.state.routedPoints
        style = getValue(self.style, 'jumpStyle', 'none')
        trimmed = self.isCurveTrimmed(pts)
        hasJumps = False
        i = 0
        while rpts is not None and i < len(rpts) and not hasJumps:
            hasJumps = rpts[i].type == 1
            i += 1
        hasJumps = hasJumps and style != 'none'
        if (not hasJumps and not trimmed) or len(pts) < 2:
            return False
        elif len(pts) < 3:
            self.paintLine(c, pts, False)
            return True
        segs = get_curve_segments(pts, bezier)
        n = len(pts)

        def blossom(seg, t):
            x = 0
            y = 0
            if len(seg) == 3:
                w = [(1 - t[0]) * (1 - t[1]), (1 - t[0]) * t[1] + t[0] * (1 - t[1]), t[0] * t[1]]
            else:
                w = [(1 - t[0]) * (1 - t[1]) * (1 - t[2]),
                     (1 - t[0]) * (1 - t[1]) * t[2] + (1 - t[0]) * t[1] * (1 - t[2]) + t[0] * (1 - t[1]) * (1 - t[2]),
                     (1 - t[0]) * t[1] * t[2] + t[0] * (1 - t[1]) * t[2] + t[0] * t[1] * (1 - t[2]),
                     t[0] * t[1] * t[2]]
            for k in range(len(seg)):
                x += w[k] * seg[k].x
                y += w[k] * seg[k].y
            return P(x, y)

        def getPoint(pos):
            k = min(math.floor(pos), len(segs) - 1)
            t = pos - k
            return blossom(segs[k], [t, t, t])

        def dist(a, b):
            return math.sqrt((a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y))

        def getPosition(pt, segment):
            steps = 32
            best = 0
            bestDist = None
            first = max(0, segment - 1) if segment is not None else 0
            last = min(len(segs), segment + 2) if segment is not None else len(segs)
            k = first * steps
            while k <= last * steps:
                d = dist(getPoint(k / steps), pt)
                if bestDist is None or d < bestDist:
                    best = k / steps
                    bestDist = d
                k += 1
            lo = max(0, best - 1 / steps)
            hi = min(len(segs), best + 1 / steps)
            for _ in range(24):
                m1 = lo + (hi - lo) / 3
                m2 = hi - (hi - lo) / 3
                if dist(getPoint(m1), pt) < dist(getPoint(m2), pt):
                    hi = m2
                else:
                    lo = m1
            return (lo + hi) / 2

        def advance(pos, length, dir_):
            step = dir_ / 64
            prev = getPoint(pos)
            while length > 0:
                nxt = pos + step
                if nxt < 0 or nxt > len(segs):
                    return None
                pt = getPoint(nxt)
                d = dist(prev, pt)
                if d >= length:
                    return pos + step * length / d
                length -= d
                pos = nxt
                prev = pt
            return pos

        def addCurve(from_, to):
            k = math.floor(from_)
            while k < len(segs) and k < to:
                t0 = max(0, from_ - k)
                t1 = min(1, to - k)
                if t1 > t0:
                    seg = segs[k]
                    if len(seg) == 3:
                        cp = blossom(seg, [t0, t1])
                        pe = blossom(seg, [t1, t1])
                        c.quadTo(cp.x, cp.y, pe.x, pe.y)
                    else:
                        cp1 = blossom(seg, [t0, t0, t1])
                        cp2 = blossom(seg, [t0, t1, t1])
                        pe = blossom(seg, [t1, t1, t1])
                        c.curveTo(cp1.x, cp1.y, cp2.x, cp2.y, pe.x, pe.y)
                k += 1

        def cut(pos, length, dir_):
            pt = getPoint(pos)
            lo = pos
            hi = pos
            while hi is not None and dist(getPoint(hi), pt) < length:
                lo = hi
                hi = lo + dir_ / 16
                hi = hi if (hi >= 0 and hi <= len(segs)) else None
            k = 0
            while k < 40 and hi is not None:
                mid = (lo + hi) / 2
                if dist(getPoint(mid), pt) < length:
                    lo = mid
                else:
                    hi = mid
                k += 1
            return hi

        start = 0
        end = len(segs)
        if trimmed:
            curve = list(pts)
            curve[0] = self.curveEnds[0]
            curve[n - 1] = self.curveEnds[1]
            moved = segs
            segs = get_curve_segments(curve, bezier)
            start = cut(0, dist(curve[0], pts[0]), 1)
            end = cut(len(segs), dist(curve[n - 1], pts[n - 1]), -1)
            if start is None or end is None or start >= end:
                segs = moved
                start = 0
                end = len(segs)
        first = getPoint(start)
        current = start
        c.begin()
        c.moveTo(first.x, first.y)
        if hasJumps:
            size = self.getLineJumpSize()
            for rpt in rpts:
                if rpt.type == 1:
                    pos = getPosition(P(rpt.x, rpt.y), rpt.segment)
                    from_ = advance(pos, size, -1)
                    to = advance(pos, size, 1)
                    if from_ is not None and to is not None and from_ > current and to <= end:
                        addCurve(current, from_)
                        p0 = getPoint(from_)
                        p1 = getPoint(to)
                        nx = (p1.x - p0.x) / 2
                        ny = (p1.y - p0.y) / 2
                        f = 1 if (js_round(nx) < 0 or (js_round(nx) == 0 and js_round(ny) <= 0)) else -1
                        if style == 'sharp':
                            c.lineTo(p0.x - ny * f, p0.y + nx * f)
                            c.lineTo(p1.x - ny * f, p1.y + nx * f)
                            c.lineTo(p1.x, p1.y)
                        elif style == 'line':
                            c.moveTo(p0.x + ny * f, p0.y - nx * f)
                            c.lineTo(p0.x - ny * f, p0.y + nx * f)
                            c.moveTo(p1.x - ny * f, p1.y + nx * f)
                            c.lineTo(p1.x + ny * f, p1.y - nx * f)
                            c.moveTo(p1.x, p1.y)
                        elif style == 'arc':
                            f *= 1.3
                            c.curveTo(p0.x - ny * f, p0.y + nx * f, p1.x - ny * f, p1.y + nx * f, p1.x, p1.y)
                        else:
                            c.moveTo(p1.x, p1.y)
                        current = to
        addCurve(current, end)
        c.stroke()
        return True

    def paintLine(self, c, absPts, rounded):
        rp = self.state.routedPoints
        if rp is None or len(rp) == 0:
            self.polylinePaintLine(c, absPts, rounded)
            return
        arcSize = js_number(getValue(self.style, 'arcSize', LINE_ARCSIZE)) / 2
        size = self.getLineJumpSize()
        style = getValue(self.style, 'jumpStyle', 'none')
        moveTo = True
        last = None
        length = None
        pts = []
        n = None
        c.begin()
        for i in range(len(rp)):
            rpt = rp[i]
            pt = P(rpt.x, rpt.y)
            if i == 0:
                pt = absPts[0]
            elif i == len(rp) - 1:
                pt = absPts[len(absPts) - 1]
            done = False
            if last is not None and rpt.type == 1:
                nxt = rp[i + 1]
                dx = nxt.x - pt.x
                dy = nxt.y - pt.y
                dist = dx * dx + dy * dy
                if n is None:
                    n = P(pt.x - last.x, pt.y - last.y)
                    length = math.sqrt(n.x * n.x + n.y * n.y)
                    if length > 0:
                        n.x = n.x * size / length
                        n.y = n.y * size / length
                    else:
                        n = None
                if dist > size * size and length > 0:
                    dx = last.x - pt.x
                    dy = last.y - pt.y
                    dist = dx * dx + dy * dy
                    if dist > size * size:
                        p0 = P(pt.x - n.x, pt.y - n.y)
                        p1 = P(pt.x + n.x, pt.y + n.y)
                        pts.append(p0)
                        add_points(c, pts, rounded, arcSize, False, None, moveTo)
                        f = 1 if (js_round(n.x) < 0 or (js_round(n.x) == 0 and js_round(n.y) <= 0)) else -1
                        moveTo = False
                        if style == 'sharp':
                            c.lineTo(p0.x - n.y * f, p0.y + n.x * f)
                            c.lineTo(p1.x - n.y * f, p1.y + n.x * f)
                            c.lineTo(p1.x, p1.y)
                        elif style == 'line':
                            c.moveTo(p0.x + n.y * f, p0.y - n.x * f)
                            c.lineTo(p0.x - n.y * f, p0.y + n.x * f)
                            c.moveTo(p1.x - n.y * f, p1.y + n.x * f)
                            c.lineTo(p1.x + n.y * f, p1.y - n.x * f)
                            c.moveTo(p1.x, p1.y)
                        elif style == 'arc':
                            f *= 1.3
                            c.curveTo(p0.x - n.y * f, p0.y + n.x * f, p1.x - n.y * f, p1.y + n.x * f, p1.x, p1.y)
                        else:
                            c.moveTo(p1.x, p1.y)
                            moveTo = True
                        pts = [p1]
                        done = True
            else:
                n = None
            if not done:
                pts.append(pt)
                last = pt
        add_points(c, pts, rounded, arcSize, False, None, moveTo)
        c.stroke()

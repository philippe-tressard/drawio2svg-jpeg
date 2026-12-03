# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Transcription ligne à ligne, pour les essais, des formes d'arête de draw.io qui dérivent de mxConnector.

Témoin indépendant de `d2i.formes_arete_connecteur` : mxConnector.paintEdgeShape, createMarker et
augmentBoundingBox, WireShape, FilledEdge, PipeShape, TaperedArrowShape et MermaidSankeyLinkShape,
recopiés de mxConnector.js et de Shapes.js (lus, jamais exécutés) ; Graph.getCurvePoints et
mxUtils.intersection viennent de `sources_communes`.
Deux briques ne sont pas retranscrites ici, parce qu'elles ont leur propre témoin ou leur propre
auteur : les marqueurs (`sources_marqueurs`, `sources_marqueurs_er`) et la ligne du connecteur
(d2i.ligne_arete.commandes_ligne, appelée telle quelle par mxPolyline.paintEdgeShape ci-dessous).
"""
from __future__ import annotations

import math

from d2i.ligne_arete import commandes_ligne
from .sources_communes import getCurvePoints, getValue, intersection
from .sources_marqueurs import FABRIQUES, Point
from .sources_marqueurs_er import FABRIQUES_ER
from .temoin_fleches import getNumber

MARQUEURS = {**FABRIQUES, **FABRIQUES_ER}
DEFAULT_MARKERSIZE, LINE_ARCSIZE = 6, 20


def clone(pts):
    return [p.clone() for p in pts]


class Connector:
    """mxConnector, sur un mxPolyline dont la ligne vient de d2i.ligne_arete."""

    def __init__(self, style, style_d2i, fill, stroke, strokewidth, routes=None):
        self.style, self.style_d2i, self.fill, self.stroke, self.strokewidth = style, style_d2i, fill, stroke, strokewidth
        self.routes, self.isDashed, self.bouts = routes, getValue(style, 'dashed', False) == 1, None
        self.isRounded = getValue(style, 'rounded', False) == 1

    def polyline_paintEdgeShape(self, c, pts):
        """mxPolyline.paintEdgeShape : paintLine, paintCurvedLine ou paintBezierLine."""
        prev = c.pointerEventsValue
        c.pointerEventsValue = 'stroke'
        self.paintLine(c, pts)
        c.pointerEventsValue = prev

    def paintLine(self, c, pts):
        c.begin()
        c.courant[1].extend(commandes_ligne([(p.x, p.y) for p in pts], self.style_d2i, self.routes, self.bouts))
        c.stroke()

    def createMarker(self, c, pts, source):
        result = None
        n = len(pts)
        type = getValue(self.style, 'startArrow' if source else 'endArrow')
        p0 = pts[1] if source else pts[n - 2]
        pe = pts[0] if source else pts[n - 1]
        if type is not None and p0 is not None and pe is not None:
            dx = pe.x - p0.x
            dy = pe.y - p0.y
            dist = math.sqrt(dx * dx + dy * dy)
            unitX = dx / dist
            unitY = dy / dist
            size = getNumber(self.style, 'startSize' if source else 'endSize', DEFAULT_MARKERSIZE)
            filled = self.style.get('startFill' if source else 'endFill') != 0
            funct = MARQUEURS.get(type)     # mxMarker.createMarker
            forme = {'style': self.style}      # les marqueurs transcrits lisent shape['style']
            result = funct(c, forme, type, pe, unitX, unitY, size, source, self.strokewidth, filled) if funct else None
        return result

    def paintEdgeShape(self, c, pts):
        if self.bouts is None:      # mxConnector.createMarker de Graph.js garde les bouts d'origine (trimCurve)
            self.bouts = ((pts[0].x, pts[0].y), (pts[-1].x, pts[-1].y))
        sourceMarker = self.createMarker(c, pts, True)
        targetMarker = self.createMarker(c, pts, False)
        self.polyline_paintEdgeShape(c, pts)
        c.setShadow(False)
        c.setDashed(False)
        startStroke = None
        if sourceMarker is not None:
            c.setFillColor(getValue(self.style, 'startFillColor', self.stroke))
            startStroke = getValue(self.style, 'startStrokeColor', None)
            if startStroke is not None:
                c.setStrokeColor(startStroke)
            sourceMarker()
        if targetMarker is not None:
            c.setFillColor(getValue(self.style, 'endFillColor', self.stroke))
            endStroke = getValue(self.style, 'endStrokeColor', None)
            if endStroke is not None:
                c.setStrokeColor(endStroke)
            elif startStroke is not None:
                c.setStrokeColor(self.stroke)
            targetMarker()

    def augmentBoundingBox(self):
        """Débord total : mxShape.augmentBoundingBox, puis celui de mxConnector."""
        size = 0
        if getValue(self.style, 'startArrow', 'none') != 'none':
            size = getNumber(self.style, 'startSize', DEFAULT_MARKERSIZE) + 1
        if getValue(self.style, 'endArrow', 'none') != 'none':
            size = max(size, getNumber(self.style, 'endSize', DEFAULT_MARKERSIZE)) + 1
        return (self.strokewidth / 2 if self.stroke is not None else 0) + size


class WireShape(Connector):
    def paintEdgeShape(self, c, pts):
        self.bouts = ((pts[0].x, pts[0].y), (pts[-1].x, pts[-1].y))
        sourceMarker = self.createMarker(c, pts, True)
        targetMarker = self.createMarker(c, pts, False)
        c.setDashed(False)
        self.polyline_paintEdgeShape(c, pts)
        if self.isDashed is not None:
            c.setDashed(self.isDashed, getValue(self.style, 'fixDash', False) == 1)
        c.setShadow(False)
        c.setStrokeColor(self.fill)
        self.polyline_paintEdgeShape(c, pts)
        c.setStrokeColor(self.stroke)
        c.setFillColor(self.stroke)
        c.setDashed(False)
        if sourceMarker is not None:
            sourceMarker()
        if targetMarker is not None:
            targetMarker()


class FilledEdge(Connector):
    def paintEdgeShape(self, c, pts):
        temp = clone(pts)
        dashed = c.state.dashed
        fixDash = c.state.fixDash
        Connector.paintEdgeShape(self, c, temp)
        if c.state.strokeWidth >= 3:
            fillClr = getValue(self.style, 'fillColor', None)
            if fillClr is not None:
                c.setStrokeColor(fillClr)
                c.setStrokeWidth(c.state.strokeWidth - 2)
                c.setDashed(dashed, fixDash)
                Connector.paintEdgeShape(self, c, pts)


class PipeShape(Connector):
    defaultWidth = 4

    def getEdgeWidth(self):
        return max(0, getNumber(self.style, 'width', self.defaultWidth))

    def paintEdgeShape(self, c, pts):
        temp = clone(pts)
        dashed = c.state.dashed
        fixDash = c.state.fixDash
        width = self.getEdgeWidth()
        c.setStrokeWidth(width + 2 * self.strokewidth)
        c.setDashed(False)
        Connector.paintEdgeShape(self, c, temp)
        fillClr = getValue(self.style, 'fillColor', None)
        if fillClr is not None:
            c.setStrokeWidth(width)
            c.setStrokeColor(fillClr)
            c.setDashed(dashed, fixDash)
            Connector.paintEdgeShape(self, c, pts)


class TaperedArrowShape(Connector):
    defaultStartWidth, defaultEndWidth, maxLoopPoints = 12, 2, 1000
    outlineHeads = {'classic': 2, 'block': 2, 'classicThin': 3, 'blockThin': 3}
    mergedMarkers = ['classic', 'classicThin', 'block', 'blockThin', 'diamond', 'diamondThin', 'doubleBlock', 'box']

    def getStartWidth(self):
        return max(0, getNumber(self.style, 'startWidth', self.defaultStartWidth))

    def getEndWidth(self):
        return max(0, getNumber(self.style, 'endWidth', self.defaultEndWidth))

    def augmentBoundingBox(self):
        return Connector.augmentBoundingBox(self) + max(self.getStartWidth(), self.getEndWidth())

    def paintLine(self, c, pts):
        """mxPolyline.paintEdgeShape puis paintBezierLine, paintCurvedLine ou paintLine de la forme."""
        if self.style.get('bezier') == 1:
            self.paintTaperedLine(c, getCurvePoints(pts, True))
        elif self.style.get('curved') == 1:
            self.paintTaperedLine(c, getCurvePoints(pts, False))
        else:
            if self.isRounded:
                arcSize = getValue(self.style, 'arcSize', LINE_ARCSIZE) / 2
                pts = self.getRoundedPoints(pts, arcSize)
            self.paintTaperedLine(c, pts)

    def getRoundedPoints(self, pts, arcSize):
        n = len(pts)
        if n < 3:
            return pts
        steps = 8
        result = [pts[0]]
        pt = pts[0]
        i = 1
        while i < n - 1:
            tmp = pts[i]
            dx = pt.x - tmp.x
            dy = pt.y - tmp.y
            if dx == 0 and dy == 0:
                i += 1
                continue
            dist = math.sqrt(dx * dx + dy * dy)
            p1 = Point(tmp.x + dx * min(arcSize, dist / 2) / dist, tmp.y + dy * min(arcSize, dist / 2) / dist)
            result.append(p1)
            next = pts[i + 1]
            while i < n - 2 and math.floor(next.x - tmp.x + 0.5) == 0 and math.floor(next.y - tmp.y + 0.5) == 0:
                next = pts[i + 2]
                i += 1
            dx = next.x - tmp.x
            dy = next.y - tmp.y
            dist = max(1, math.sqrt(dx * dx + dy * dy))
            p2 = Point(tmp.x + dx * min(arcSize, dist / 2) / dist, tmp.y + dy * min(arcSize, dist / 2) / dist)
            for t in range(1, steps + 1):
                u = t / steps
                iu = 1 - u
                result.append(Point(iu * iu * p1.x + 2 * iu * u * tmp.x + u * u * p2.x,
                                    iu * iu * p1.y + 2 * iu * u * tmp.y + u * u * p2.y))
            pt = p2
            i += 1
        result.append(pts[n - 1])
        return result

    def paintTaperedLine(self, c, pts):
        p = []
        for i in range(len(pts)):
            if pts[i] is not None and (len(p) == 0 or pts[i].x != p[len(p) - 1].x or pts[i].y != p[len(p) - 1].y):
                p.append(pts[i])
        if len(p) < 2:
            return
        normals = []
        lengths = [0]
        for i in range(1, len(p)):
            dx = p[i].x - p[i - 1].x
            dy = p[i].y - p[i - 1].y
            dist = math.sqrt(dx * dx + dy * dy)
            normals.append(Point(-dy / dist, dx / dist))
            lengths.append(lengths[i - 1] + dist)
        total = lengths[len(lengths) - 1]
        sw = self.getStartWidth()
        ew = self.getEndWidth()
        left = []
        right = []
        for i in range(len(p)):
            w = (sw + (ew - sw) * lengths[i] / total) / 2
            n0 = normals[max(0, i - 1)]
            n1 = normals[min(len(normals) - 1, i)]
            nx = n0.x + n1.x
            ny = n0.y + n1.y
            nl = math.sqrt(nx * nx + ny * ny)
            cos = 0 if nl == 0 else nl / 2
            f = w / max(0.5, cos)
            nx = n1.x if nl == 0 else nx / nl
            ny = n1.y if nl == 0 else ny / nl
            left.append(Point(p[i].x + nx * f, p[i].y + ny * f))
            right.append(Point(p[i].x - nx * f, p[i].y - ny * f))
        span = 2 * max(sw, ew)
        left = self.removeLoops(left, lengths, span)
        right = self.removeLoops(right, lengths, span)
        c.begin()
        c.moveTo(left[0].x, left[0].y)
        for i in range(1, len(left)):
            c.lineTo(left[i].x, left[i].y)
        endHead = self.heads[1] if self.heads is not None else None
        startHead = self.heads[0] if self.heads is not None else None
        if endHead is not None:
            c.lineTo(endHead['cl'].x, endHead['cl'].y)
            c.lineTo(endHead['tip'].x, endHead['tip'].y)
            c.lineTo(endHead['cr'].x, endHead['cr'].y)
        for i in range(len(right) - 1, -1, -1):
            c.lineTo(right[i].x, right[i].y)
        if startHead is not None:
            c.lineTo(startHead['cr'].x, startHead['cr'].y)
            c.lineTo(startHead['tip'].x, startHead['tip'].y)
            c.lineTo(startHead['cl'].x, startHead['cl'].y)
        c.close()
        self.bandPainted = True

    def createMarker(self, c, pts, source):
        result = None
        n = len(pts)
        type = getValue(self.style, 'startArrow' if source else 'endArrow')
        p0 = pts[1] if source else pts[n - 2]
        pe = pts[0] if source else pts[n - 1]
        if type is not None and p0 is not None and pe is not None:
            dx = pe.x - p0.x
            dy = pe.y - p0.y
            dist = math.sqrt(dx * dx + dy * dy)
            if dist > 0:
                ux = dx / dist
                uy = dy / dist
                w = self.getStartWidth() if source else self.getEndWidth()
                wf = self.outlineHeads.get(type) if self.isMergedMarker(source) else None
                size = getNumber(self.style, 'startSize' if source else 'endSize', DEFAULT_MARKERSIZE)
                if wf is not None:
                    size += w * wf / 2
                    sw = self.strokewidth
                    endOffsetX = ux * sw * 1.118
                    endOffsetY = uy * sw * 1.118
                    unitX = ux * (size + sw)
                    unitY = uy * (size + sw)
                    tip = Point(pe.x - endOffsetX, pe.y - endOffsetY)
                    f = 3 / 4 if type in ('classic', 'classicThin') else 1
                    pe.x += -unitX * f - endOffsetX
                    pe.y += -unitY * f - endOffsetY
                    c1 = Point(tip.x - unitX - unitY / wf, tip.y - unitY + unitX / wf)
                    c2 = Point(tip.x + unitY / wf - unitX, tip.y - unitY - unitX / wf)
                    self.heads[0 if source else 1] = ({'cl': c2, 'tip': tip, 'cr': c1} if source
                                                      else {'cl': c1, 'tip': tip, 'cr': c2})
                else:
                    filled = self.style.get('startFill' if source else 'endFill') != 0
                    funct = MARQUEURS.get(type)
                    forme = {'style': self.style}
                    result = funct(c, forme, type, pe, ux, uy, size + w, source, self.strokewidth, filled) if funct else None
        return result

    def removeLoops(self, pts, lengths, span):
        n = len(pts)
        cur = pts[0]
        result = [cur]
        i = 0
        while i < n - 1:
            ip = None
            j = i + 2
            while j < n - 1 and j < i + 2 + self.maxLoopPoints and lengths[j] - lengths[i + 1] <= span:
                j += 1
            j -= 1
            while j >= i + 2 and ip is None:
                ip = intersection(cur.x, cur.y, pts[i + 1].x, pts[i + 1].y, pts[j].x, pts[j].y, pts[j + 1].x, pts[j + 1].y, Point)
                j -= 1
            if ip is not None:
                cur = ip
                i = j + 1
            else:
                cur = pts[i + 1]
                i += 1
            result.append(cur)
        return result

    def isMergedMarker(self, source):
        return (getValue(self.style, 'startArrow' if source else 'endArrow', None) in self.mergedMarkers
                and getValue(self.style, 'startFill' if source else 'endFill', 1) != 0
                and getValue(self.style, 'startFillColor' if source else 'endFillColor', None) is None)

    def paintEdgeShape(self, c, pts):
        self.heads = [None, None]
        sourceMarker = self.createMarker(c, pts, True)
        targetMarker = self.createMarker(c, pts, False)
        merged = []
        separate = []
        if sourceMarker is not None:
            (merged if self.isMergedMarker(True) else separate).append({'paint': sourceMarker, 'source': True})
        if targetMarker is not None:
            (merged if self.isMergedMarker(False) else separate).append({'paint': targetMarker, 'source': False})
        prev = c.pointerEventsValue
        c.pointerEventsValue = 'all'
        self.bandPainted = False
        self.polyline_paintEdgeShape(c, pts)
        c.pointerEventsValue = 'all'
        if len(merged) > 0:
            if not self.bandPainted:
                c.begin()
                self.bandPainted = True
            c.begin = c.fill = c.stroke = c.fillAndStroke = lambda: None      # les marqueurs s'ajoutent au chemin
            try:
                for m in merged:
                    m['paint']()
            finally:
                del c.begin, c.fill, c.stroke, c.fillAndStroke
        if self.bandPainted:
            c.fillAndStroke()
        c.pointerEventsValue = prev
        if len(separate) > 0:
            c.setShadow(False)
            c.setDashed(False)
            for s in separate:
                c.setFillColor(getValue(self.style, 'startFillColor' if s['source'] else 'endFillColor', self.fill))
                s['paint']()


class MermaidSankeyLinkShape(Connector):
    defaultWidth = 10

    def getEdgeWidth(self):
        return max(1, getNumber(self.style, 'width', self.defaultWidth))

    def augmentBoundingBox(self):
        """La source ne grossit la boîte qu'en hauteur ; la valeur rendue est ce débord vertical."""
        return (self.strokewidth / 2 if self.stroke is not None else 0) + self.getEdgeWidth() / 2 + self.strokewidth

    def paintEdgeShape(self, c, pts):
        p0 = pts[0]
        pe = pts[len(pts) - 1]
        x0, y0 = p0.x, p0.y
        x1, y1 = pe.x, pe.y
        mx = (x0 + x1) / 2
        hw = self.getEdgeWidth() / 2
        n = 32
        side1 = []
        side2 = []
        for i in range(n + 1):
            t = i / n
            u = 1 - t
            x = u * u * u * x0 + 3 * u * u * t * mx + 3 * u * t * t * mx + t * t * t * x1
            y = u * u * u * y0 + 3 * u * u * t * y0 + 3 * u * t * t * y1 + t * t * t * y1
            dx = 3 * u * u * (mx - x0) + 3 * t * t * (x1 - mx)
            dy = 6 * u * t * (y1 - y0)
            longueur = math.sqrt(dx * dx + dy * dy)
            if longueur == 0:
                dx = 1
                dy = 0
                longueur = 1
            nx = -dy / longueur * hw
            ny = dx / longueur * hw
            side1.append(Point(x + nx, y + ny))
            side2.append(Point(x - nx, y - ny))
        c.begin()
        c.moveTo(side1[0].x, side1[0].y)
        for i in range(1, n + 1):
            c.lineTo(side1[i].x, side1[i].y)
        for i in range(n, -1, -1):
            c.lineTo(side2[i].x, side2[i].y)
        c.close()
        c.fillAndStroke()

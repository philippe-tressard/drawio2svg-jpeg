# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Transcription ligne à ligne, pour les essais, des formes d'arête de draw.io qui dérivent de
mxArrowConnector et de mxArrow.

Chaque fonction recopie la méthode JavaScript de même nom (mêmes variables, même ordre des
opérations, `fns` compris) sur une toile qui enregistre ce qui est peint et dans quel état. Elle
sert de témoin indépendant de `d2i.formes_arete`, qui écrit les mêmes tracés sous forme factorisée.
Sources (lues, jamais exécutées) : mxArrowConnector.js, mxArrow.js, mxUtils.js (relativeCcw),
Shapes.js (LinkShape, FlexArrowShape). Les formes du dossier shapes/ de draw.io (mxArrows.js,
mxNetworks.js, mxLeanMap.js) sont dans `temoin_fleches_formes`.
"""
from __future__ import annotations

import math
from types import SimpleNamespace

from .sources_communes import getValue
from .sources_marqueurs import Point, Toile

ARROW_SPACING, ARROW_WIDTH, ARROW_SIZE = 0, 30, 30


def style_js(style) -> dict:
    """mxStylesheet.getCellStyle : « none » efface la clé, une valeur numérique devient un nombre."""
    resultat = {}
    for cle, v in style.items():
        if v == 'none':
            continue
        try:
            resultat[cle] = float(v)
        except ValueError:
            resultat[cle] = v
    return resultat


def getNumber(style, cle, defaut):
    v = style.get(cle)
    return float((defaut or 0) if v is None else v)


class ToileEtat(Toile):
    """Toile des marqueurs, qui retient en plus l'état du canevas à chaque peinture."""

    def __init__(self, fond, trait, epaisseur, pointille):
        super().__init__(fond)
        self.state = SimpleNamespace(strokeWidth=epaisseur, dashed=pointille, fixDash=False)
        self.trait, self.lineJoin, self.miterLimit, self.pointerEventsValue = trait, 'miter', 10, 'all'
        self.begin()

    def setStrokeColor(self, couleur):
        self.trait = None if couleur == 'none' else couleur

    def setStrokeWidth(self, v):
        self.state.strokeWidth = v

    def setDashed(self, v, fixDash=False):
        self.state.dashed, self.state.fixDash = v, fixDash

    def setLineJoin(self, v):
        self.lineJoin = v

    def setMiterLimit(self, v):
        self.miterLimit = v

    def setShadow(self, v):
        pass

    def end(self):
        pass

    def curveTo(self, x1, y1, x2, y2, x3, y3):
        self.courant[1].append(('C', x1, y1, x2, y2, x3, y3))

    def _noter(self, fond):
        nature, contenu = self.courant
        self.formes.append(SimpleNamespace(
            nature=nature, contenu=list(contenu) if nature == 'chemin' else contenu, fond=fond, trait=self.trait,
            epaisseur=self.state.strokeWidth, pointille=self.state.dashed, jointure=self.lineJoin,
            limite=self.miterLimit, evenements=self.pointerEventsValue))

    def stroke(self):
        self._noter(None)

    def fillAndStroke(self):
        self._noter(self.fond)


def relativeCcw(x1, y1, x2, y2, px, py):
    x2 -= x1
    y2 -= y1
    px -= x1
    py -= y1
    ccw = px * y2 - py * x2
    if ccw == 0.0:
        ccw = px * x2 + py * y2
        if ccw > 0.0:
            px -= x2
            py -= y2
            ccw = px * x2 + py * y2
            if ccw < 0.0:
                ccw = 0.0
    return -1 if ccw < 0.0 else (1 if ccw > 0.0 else 0)


class ArrowConnector:
    """mxArrowConnector."""
    defaultWidth = None

    def __init__(self, style, strokewidth):
        self.style, self.strokewidth, self.scale, self.outline, self.inModelUnits = style, strokewidth, 1, False, False
        self.isRounded = getValue(style, 'rounded', False) == 1
        self.arrowSpacing = ARROW_SPACING
        self.startSize = getNumber(style, 'startSize', ARROW_SIZE / 5) * 3
        self.endSize = getNumber(style, 'endSize', ARROW_SIZE / 5) * 3

    def getStartArrowWidth(self):
        return ARROW_WIDTH

    def getEndArrowWidth(self):
        return ARROW_WIDTH

    def getEdgeWidth(self):
        return ARROW_WIDTH / 3

    def isOpenEnded(self):
        return False

    def isMarkerStart(self):
        return getValue(self.style, 'startArrow', 'none') != 'none'

    def isMarkerEnd(self):
        return getValue(self.style, 'endArrow', 'none') != 'none'

    def isArrowRounded(self):
        return self.isRounded

    def isCurved(self):
        return self.style.get('curved') == 1

    def augmentBoundingBox(self, stroke):
        """Débord total : mxShape.augmentBoundingBox, puis celui de mxArrowConnector."""
        w = self.getEdgeWidth()
        if self.isMarkerStart():
            w = max(w, self.getStartArrowWidth())
        if self.isMarkerEnd():
            w = max(w, self.getEndArrowWidth())
        return (self.strokewidth / 2 if stroke is not None else 0) + (w / 2 + self.strokewidth) * self.scale

    def getCurvePoints(self, pts):
        result = [pts[0]]
        n = len(pts)
        p0 = pts[0]
        s = max(self.scale, 4) if self.inModelUnits else self.scale
        for i in range(1, n - 1):
            pc = pts[i]
            pe = Point((pts[i].x + pts[i + 1].x) / 2, (pts[i].y + pts[i + 1].y) / 2) if i < n - 2 else pts[i + 1]
            dx0 = pc.x - p0.x
            dy0 = pc.y - p0.y
            dx1 = pe.x - pc.x
            dy1 = pe.y - pc.y
            longueur = (math.sqrt(dx0 * dx0 + dy0 * dy0) + math.sqrt(dx1 * dx1 + dy1 * dy1)) * s
            steps = max(4, min(math.ceil(longueur / 8), 64))
            for j in range(1, steps + 1):
                u = j / steps
                iu = 1 - u
                result.append(Point(iu * iu * p0.x + 2 * iu * u * pc.x + u * u * pe.x,
                                    iu * iu * p0.y + 2 * iu * u * pc.y + u * u * pe.y))
            p0 = pe
        return result

    def trimCurveForMarker(self, pts, dist, source):
        n = len(pts)
        pc = pts[0] if source else pts[n - 1]

        def cutPoint(p0, p1):
            dx = p1.x - p0.x
            dy = p1.y - p0.y
            fx = p0.x - pc.x
            fy = p0.y - pc.y
            a = dx * dx + dy * dy
            b = 2 * (fx * dx + fy * dy)
            c = fx * fx + fy * fy - dist * dist
            disc = b * b - 4 * a * c
            if a == 0 or disc < 0:
                return p0
            t = max(0, min(1, (-b - math.sqrt(disc)) / (2 * a)))
            return Point(p0.x + t * dx, p0.y + t * dy)

        if source:
            for i in range(1, n - 1):
                dx = pts[i].x - pc.x
                dy = pts[i].y - pc.y
                if dx * dx + dy * dy >= dist * dist:
                    return [pc, cutPoint(pts[i], pts[i - 1])] + pts[i:]
        else:
            for i in range(n - 2, 0, -1):
                dx = pts[i].x - pc.x
                dy = pts[i].y - pc.y
                if dx * dx + dy * dy >= dist * dist:
                    result = pts[0:i + 1]
                    result.append(cutPoint(pts[i], pts[i + 1]))
                    result.append(pc)
                    return result
        return pts

    def paintMarker(self, c, ptX, ptY, nx, ny, size, arrowWidth, edgeWidth, spacing, initialMove):
        widthArrowRatio = edgeWidth / arrowWidth
        orthx = edgeWidth * ny / 2
        orthy = -edgeWidth * nx / 2
        spaceX = (spacing + size) * nx
        spaceY = (spacing + size) * ny
        if initialMove:
            c.moveTo(ptX - orthx + spaceX, ptY - orthy + spaceY)
        else:
            c.lineTo(ptX - orthx + spaceX, ptY - orthy + spaceY)
        c.lineTo(ptX - orthx / widthArrowRatio + spaceX, ptY - orthy / widthArrowRatio + spaceY)
        c.lineTo(ptX + spacing * nx, ptY + spacing * ny)
        c.lineTo(ptX + orthx / widthArrowRatio + spaceX, ptY + orthy / widthArrowRatio + spaceY)
        c.lineTo(ptX + orthx + spaceX, ptY + orthy + spaceY)

    def paintEdgeShape(self, c, pts):
        isCurved = self.isCurved() and len(pts) > 2
        if isCurved:
            pts = self.getCurvePoints(pts)
        strokeWidth = self.strokewidth
        startWidth = self.getStartArrowWidth() + strokeWidth
        endWidth = self.getEndArrowWidth() + strokeWidth
        edgeWidth = self.getEdgeWidth()
        openEnded = self.isOpenEnded()
        markerStart = self.isMarkerStart()
        markerEnd = self.isMarkerEnd()
        spacing = 0 if openEnded else self.arrowSpacing + strokeWidth / 2
        startSize = self.startSize + strokeWidth
        endSize = self.endSize + strokeWidth
        isRounded = not isCurved and self.isArrowRounded()
        if isCurved and not openEnded:
            if markerStart:
                pts = self.trimCurveForMarker(pts, spacing + startSize, True)
            if markerEnd:
                pts = self.trimCurveForMarker(pts, spacing + endSize, False)
        pe = pts[len(pts) - 1]
        dx = pts[1].x - pts[0].x
        dy = pts[1].y - pts[0].y
        dist = math.sqrt(dx * dx + dy * dy)
        if dist == 0:
            return
        nx = dx / dist
        nx1 = nx
        ny = dy / dist
        ny1 = ny
        orthx = edgeWidth * ny
        orthy = -edgeWidth * nx
        fns = []
        if isRounded:
            c.setLineJoin('round')
        elif len(pts) > 2:
            c.setMiterLimit(1.42)
        c.begin()
        startNx = nx
        startNy = ny
        if markerStart and not openEnded:
            self.paintMarker(c, pts[0].x, pts[0].y, nx, ny, startSize, startWidth, edgeWidth, spacing, True)
        else:
            outStartX = pts[0].x + orthx / 2 + spacing * nx
            outStartY = pts[0].y + orthy / 2 + spacing * ny
            inEndX = pts[0].x - orthx / 2 + spacing * nx
            inEndY = pts[0].y - orthy / 2 + spacing * ny
            if openEnded:
                c.moveTo(outStartX, outStartY)
                fns.append(lambda: c.lineTo(inEndX, inEndY))
            else:
                c.moveTo(inEndX, inEndY)
                c.lineTo(outStartX, outStartY)
        for i in range(len(pts) - 2):
            pos = relativeCcw(pts[i].x, pts[i].y, pts[i + 1].x, pts[i + 1].y, pts[i + 2].x, pts[i + 2].y)
            dx1 = pts[i + 2].x - pts[i + 1].x
            dy1 = pts[i + 2].y - pts[i + 1].y
            dist1 = math.sqrt(dx1 * dx1 + dy1 * dy1)
            if dist1 != 0:
                nx1 = dx1 / dist1
                ny1 = dy1 / dist1
                tmp1 = nx * nx1 + ny * ny1
                tmp = max(math.sqrt((tmp1 + 1) / 2), 0.04)
                nx2 = nx + nx1
                ny2 = ny + ny1
                dist2 = math.sqrt(nx2 * nx2 + ny2 * ny2)
                if dist2 != 0:
                    nx2 = nx2 / dist2
                    ny2 = ny2 / dist2
                    strokeWidthFactor = max(tmp, min(self.strokewidth / 200 + 0.04, 0.35))
                    angleFactor = max(0.1, strokeWidthFactor) if (pos != 0 and isRounded) else max(tmp, 0.06)
                    outX = pts[i + 1].x + ny2 * edgeWidth / 2 / angleFactor
                    outY = pts[i + 1].y - nx2 * edgeWidth / 2 / angleFactor
                    inX = pts[i + 1].x - ny2 * edgeWidth / 2 / angleFactor
                    inY = pts[i + 1].y + nx2 * edgeWidth / 2 / angleFactor
                    if pos == 0 or not isRounded:
                        c.lineTo(outX, outY)
                        fns.append(lambda x=inX, y=inY: c.lineTo(x, y))
                    elif pos == -1:
                        c1x = inX + ny * edgeWidth
                        c1y = inY - nx * edgeWidth
                        c2x = inX + ny1 * edgeWidth
                        c2y = inY - nx1 * edgeWidth
                        c.lineTo(c1x, c1y)
                        c.quadTo(outX, outY, c2x, c2y)
                        fns.append(lambda x=inX, y=inY: c.lineTo(x, y))
                    else:
                        c.lineTo(outX, outY)
                        c1x = outX - ny * edgeWidth
                        c1y = outY + nx * edgeWidth
                        c2x = outX - ny1 * edgeWidth
                        c2y = outY + nx1 * edgeWidth
                        fns.append(lambda x=inX, y=inY, a=c1x, b=c1y: c.quadTo(x, y, a, b))
                        fns.append(lambda a=c2x, b=c2y: c.lineTo(a, b))
                    nx = nx1
                    ny = ny1
        orthx = edgeWidth * ny1
        orthy = -edgeWidth * nx1
        if markerEnd and not openEnded:
            self.paintMarker(c, pe.x, pe.y, -nx, -ny, endSize, endWidth, edgeWidth, spacing, False)
        else:
            c.lineTo(pe.x - spacing * nx1 + orthx / 2, pe.y - spacing * ny1 + orthy / 2)
            inStartX = pe.x - spacing * nx1 - orthx / 2
            inStartY = pe.y - spacing * ny1 - orthy / 2
            if not openEnded:
                c.lineTo(inStartX, inStartY)
            else:
                c.moveTo(inStartX, inStartY)
                fns.insert(0, lambda: c.moveTo(inStartX, inStartY))
        for i in range(len(fns) - 1, -1, -1):
            fns[i]()
        if openEnded:
            c.end()
            c.stroke()
        else:
            c.close()
            c.fillAndStroke()
        c.setShadow(False)
        c.setMiterLimit(4)
        if isRounded:
            c.setLineJoin('flat')
        if len(pts) > 2:
            c.setMiterLimit(4)
            if markerStart and not openEnded:
                c.begin()
                self.paintMarker(c, pts[0].x, pts[0].y, startNx, startNy, startSize, startWidth, edgeWidth, spacing, True)
                c.stroke()
                c.end()
            if markerEnd and not openEnded:
                c.begin()
                self.paintMarker(c, pe.x, pe.y, -nx, -ny, endSize, endWidth, edgeWidth, spacing, True)
                c.stroke()
                c.end()


class LinkShape(ArrowConnector):
    defaultWidth = 4

    def isOpenEnded(self):
        return True

    def getEdgeWidth(self):
        return getNumber(self.style, 'width', self.defaultWidth) + max(0, self.strokewidth - 1)


class FlexArrowShape(ArrowConnector):
    defaultWidth, defaultArrowWidth = 10, 20

    def getStartArrowWidth(self):
        return self.getEdgeWidth() + getNumber(self.style, 'startWidth', self.defaultArrowWidth)

    def getEndArrowWidth(self):
        return self.getEdgeWidth() + getNumber(self.style, 'endWidth', self.defaultArrowWidth)

    def getEdgeWidth(self):
        return getNumber(self.style, 'width', self.defaultWidth) + max(0, self.strokewidth - 1)


def mxArrow(shape, c, pts):
    """mxArrow.paintEdgeShape."""
    spacing = ARROW_SPACING
    width = ARROW_WIDTH
    arrow = ARROW_SIZE
    p0 = pts[0]
    pe = pts[len(pts) - 1]
    dx = pe.x - p0.x
    dy = pe.y - p0.y
    dist = math.sqrt(dx * dx + dy * dy)
    length = dist - 2 * spacing - arrow
    nx = dx / dist
    ny = dy / dist
    basex = length * nx
    basey = length * ny
    floorx = width * ny / 3
    floory = -width * nx / 3
    p0x = p0.x - floorx / 2 + spacing * nx
    p0y = p0.y - floory / 2 + spacing * ny
    p1x = p0x + floorx
    p1y = p0y + floory
    p2x = p1x + basex
    p2y = p1y + basey
    p3x = p2x + floorx
    p3y = p2y + floory
    p5x = p3x - 3 * floorx
    p5y = p3y - 3 * floory
    c.begin()
    c.moveTo(p0x, p0y)
    c.lineTo(p1x, p1y)
    c.lineTo(p2x, p2y)
    c.lineTo(p3x, p3y)
    c.lineTo(pe.x - spacing * nx, pe.y - spacing * ny)
    c.lineTo(p5x, p5y)
    c.lineTo(p5x + floorx, p5y + floory)
    c.close()
    c.fillAndStroke()




def debord_mxArrow(style, strokewidth, stroke) -> float:
    """mxShape.augmentBoundingBox, puis mxArrow.augmentBoundingBox (arrowWidth 30, endSize du style)."""
    w = max(ARROW_WIDTH, getNumber(style, 'endSize', ARROW_SIZE))
    return (strokewidth / 2 if stroke is not None else 0) + w / 2 + strokewidth

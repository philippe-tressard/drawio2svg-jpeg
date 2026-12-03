# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Transcription ligne à ligne, pour les essais, des marqueurs de draw.io.

Chaque fonction recopie la fabrique JavaScript de même nom (mêmes variables, même ordre
des opérations) sur une toile qui enregistre ce qui est peint. Elle sert de témoin
indépendant de `d2i.marqueurs`, qui écrit les mêmes tracés sous forme factorisée.
Sources : mxMarker.js et Shapes.js (lus, jamais exécutés) ; les marqueurs de mxER.js et de
mxSysML.js sont dans `sources_marqueurs_er`.
"""
from __future__ import annotations

from d2i.scene import arc_en_courbes


class Point:
    def __init__(self, x, y):
        self.x, self.y = x, y

    def clone(self):
        return Point(self.x, self.y)


class Toile:
    """Enregistre les formes peintes : (nature, commandes ou paramètres, fond)."""

    def __init__(self, fond):
        self.fond, self.formes, self.courant, self.dernier = fond, [], None, None

    def begin(self):
        self.courant = ('chemin', [])

    def moveTo(self, x, y):
        self.courant[1].append(('M', x, y))
        self.dernier = (x, y)

    def lineTo(self, x, y):
        self.courant[1].append(('L', x, y))
        self.dernier = (x, y)

    def quadTo(self, x1, y1, x2, y2):
        self.courant[1].append(('Q', x1, y1, x2, y2))
        self.dernier = (x2, y2)

    def arcTo(self, rx, ry, angle, grand, sens, x, y):
        self.courant[1].extend(arc_en_courbes(*self.dernier, rx, ry, angle, grand, sens, x, y))
        self.dernier = (x, y)

    def close(self):
        self.courant[1].append(('Z',))

    def ellipse(self, x, y, w, h):
        self.courant = ('ellipse', (x + w / 2, y + h / 2, w / 2, h / 2))

    def setFillColor(self, couleur):
        self.fond = None if couleur == 'none' else couleur

    def stroke(self):
        self.formes.append((self.courant[0], self.courant[1], None))

    def fillAndStroke(self):
        self.formes.append((self.courant[0], self.courant[1], self.fond))

    def peindre(self, filled):      # « if (filled) fillAndStroke() else stroke() »
        self.fillAndStroke() if filled else self.stroke()


def createArrow(widthFactor):
    def fabrique(canvas, shape, type, pe, unitX, unitY, size, source, sw, filled):
        endOffsetX = unitX * sw * 1.118
        endOffsetY = unitY * sw * 1.118
        unitX = unitX * (size + sw)
        unitY = unitY * (size + sw)
        pt = pe.clone()
        pt.x -= endOffsetX
        pt.y -= endOffsetY
        f = 1 if (type != 'classic' and type != 'classicThin') else 3 / 4
        pe.x += -unitX * f - endOffsetX
        pe.y += -unitY * f - endOffsetY

        def dessin():
            canvas.begin()
            canvas.moveTo(pt.x, pt.y)
            canvas.lineTo(pt.x - unitX - unitY / widthFactor, pt.y - unitY + unitX / widthFactor)
            if type == 'classic' or type == 'classicThin':
                canvas.lineTo(pt.x - unitX * 3 / 4, pt.y - unitY * 3 / 4)
            canvas.lineTo(pt.x + unitY / widthFactor - unitX, pt.y - unitY - unitX / widthFactor)
            canvas.close()
            canvas.peindre(filled)
        return dessin
    return fabrique


def createOpenArrow(widthFactor):
    def fabrique(canvas, shape, type, pe, unitX, unitY, size, source, sw, filled):
        endOffsetX = unitX * sw * 1.118
        endOffsetY = unitY * sw * 1.118
        unitX = unitX * (size + sw)
        unitY = unitY * (size + sw)
        pt = pe.clone()
        pt.x -= endOffsetX
        pt.y -= endOffsetY
        pe.x += -endOffsetX * 2
        pe.y += -endOffsetY * 2

        def dessin():
            canvas.begin()
            canvas.moveTo(pt.x - unitX - unitY / widthFactor, pt.y - unitY + unitX / widthFactor)
            canvas.lineTo(pt.x, pt.y)
            canvas.lineTo(pt.x + unitY / widthFactor - unitX, pt.y - unitY - unitX / widthFactor)
            canvas.stroke()
        return dessin
    return fabrique


def oval(canvas, shape, type, pe, unitX, unitY, size, source, sw, filled):
    a = size / 2
    pt = pe.clone()
    pe.x -= unitX * a
    pe.y -= unitY * a

    def dessin():
        canvas.ellipse(pt.x - a, pt.y - a, size, size)
        canvas.peindre(filled)
    return dessin


def baseDash(canvas, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)

    def dessin():
        canvas.begin()
        canvas.moveTo(pe.x - ny / 2, pe.y + nx / 2)
        canvas.lineTo(pe.x + ny / 2, pe.y - nx / 2)
        canvas.stroke()
    return dessin


def doubleBlock(canvas, shape, type, pe, unitX, unitY, size, source, sw, filled):
    widthFactor = 2
    endOffsetX = unitX * sw * 1.118
    endOffsetY = unitY * sw * 1.118
    unitX = unitX * (size + sw)
    unitY = unitY * (size + sw)
    pt = pe.clone()
    pt.x -= endOffsetX
    pt.y -= endOffsetY
    f = 1 if (type != 'classic' and type != 'classicThin') else 3 / 4
    pe.x += -unitX * f * 2 - endOffsetX
    pe.y += -unitY * f * 2 - endOffsetY

    def dessin():
        canvas.begin()
        canvas.moveTo(pt.x, pt.y)
        canvas.lineTo(pt.x - unitX - unitY / widthFactor, pt.y - unitY + unitX / widthFactor)
        canvas.lineTo(pt.x + unitY / widthFactor - unitX, pt.y - unitY - unitX / widthFactor)
        canvas.close()
        canvas.moveTo(pt.x - unitX, pt.y - unitY)
        canvas.lineTo(pt.x - 2 * unitX - 0.5 * unitY, pt.y + 0.5 * unitX - 2 * unitY)
        canvas.lineTo(pt.x - 2 * unitX + 0.5 * unitY, pt.y - 0.5 * unitX - 2 * unitY)
        canvas.close()
        canvas.peindre(filled)
    return dessin


def diamond(canvas, shape, type, pe, unitX, unitY, size, source, sw, filled):
    swFactor = 0.7071 if type == 'diamond' else 0.9862
    endOffsetX = unitX * sw * swFactor
    endOffsetY = unitY * sw * swFactor
    unitX = unitX * (size + sw)
    unitY = unitY * (size + sw)
    pt = pe.clone()
    pt.x -= endOffsetX
    pt.y -= endOffsetY
    pe.x += -unitX - endOffsetX
    pe.y += -unitY - endOffsetY
    tk = 2 if type == 'diamond' else 3.4

    def dessin():
        canvas.begin()
        canvas.moveTo(pt.x, pt.y)
        canvas.lineTo(pt.x - unitX / 2 - unitY / tk, pt.y + unitX / tk - unitY / 2)
        canvas.lineTo(pt.x - unitX, pt.y - unitY)
        canvas.lineTo(pt.x - unitX / 2 + unitY / tk, pt.y - unitY / 2 - unitX / tk)
        canvas.close()
        canvas.peindre(filled)
    return dessin


def manyOptional(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)
    a = size / 2
    px = pe.x
    py = pe.y
    pe.x -= 2 * nx - unitX * sw / 2
    pe.y -= 2 * ny - unitY * sw / 2

    def dessin():
        c.begin()
        c.ellipse(px - 1.5 * nx - a, py - 1.5 * ny - a, 2 * a, 2 * a)
        c.peindre(filled)
        c.begin()
        c.moveTo(px, py)
        c.lineTo(px - nx, py - ny)
        c.moveTo(px + ny / 2, py - nx / 2)
        c.lineTo(px - nx, py - ny)
        c.lineTo(px - ny / 2, py + nx / 2)
        c.stroke()
    return dessin


def dash(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)

    def dessin():
        c.begin()
        c.moveTo(pe.x - nx / 2 - ny / 2, pe.y - ny / 2 + nx / 2)
        c.lineTo(pe.x + ny / 2 - 3 * nx / 2, pe.y - 3 * ny / 2 - nx / 2)
        c.stroke()
    return dessin


def box(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)
    px = pe.x + nx / 2
    py = pe.y + ny / 2
    pe.x -= nx
    pe.y -= ny

    def dessin():
        c.begin()
        c.moveTo(px - nx / 2 - ny / 2, py - ny / 2 + nx / 2)
        c.lineTo(px - nx / 2 + ny / 2, py - ny / 2 - nx / 2)
        c.lineTo(px + ny / 2 - 3 * nx / 2, py - 3 * ny / 2 - nx / 2)
        c.lineTo(px - ny / 2 - 3 * nx / 2, py - 3 * ny / 2 + nx / 2)
        c.close()
        c.peindre(filled)
    return dessin


def cross(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)

    def dessin():
        c.begin()
        c.moveTo(pe.x - nx / 2 - ny / 2, pe.y - ny / 2 + nx / 2)
        c.lineTo(pe.x + ny / 2 - 3 * nx / 2, pe.y - 3 * ny / 2 - nx / 2)
        c.moveTo(pe.x - nx / 2 + ny / 2, pe.y - ny / 2 - nx / 2)
        c.lineTo(pe.x - ny / 2 - 3 * nx / 2, pe.y - 3 * ny / 2 + nx / 2)
        c.stroke()
    return dessin


def circleMarker(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    a = size / 2    # noqa: F841 (inutilisé dans la source aussi)
    size = size + sw
    pt = pe.clone()
    pe.x -= unitX * (2 * size + sw)
    pe.y -= unitY * (2 * size + sw)
    unitX = unitX * (size + sw)
    unitY = unitY * (size + sw)

    def dessin():
        c.ellipse(pt.x - unitX - size, pt.y - unitY - size, 2 * size, 2 * size)
        c.peindre(filled)
    return dessin


def circlePlus(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    pt = pe.clone()
    fn = circleMarker(c, shape, type, pe, unitX, unitY, size, source, sw, filled)
    nx = unitX * (size + 2 * sw)
    ny = unitY * (size + 2 * sw)

    def dessin():
        fn()
        c.begin()
        c.moveTo(pt.x - unitX * (sw), pt.y - unitY * (sw))
        c.lineTo(pt.x - 2 * nx + unitX * (sw), pt.y - 2 * ny + unitY * (sw))
        c.moveTo(pt.x - nx - ny + unitY * sw, pt.y - ny + nx - unitX * sw)
        c.lineTo(pt.x + ny - nx - unitY * sw, pt.y - ny - nx + unitX * sw)
        c.stroke()
    return dessin


def halfCircle(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)
    pt = pe.clone()
    pe.x -= nx
    pe.y -= ny

    def dessin():
        c.begin()
        c.moveTo(pt.x - ny, pt.y + nx)
        c.quadTo(pe.x - ny, pe.y + nx, pe.x, pe.y)
        c.quadTo(pe.x + ny, pe.y - nx, pt.x + ny, pt.y - nx)
        c.stroke()
    return dessin


def async_(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    endOffsetX = unitX * sw * 1.118
    endOffsetY = unitY * sw * 1.118
    unitX = unitX * (size + sw)
    unitY = unitY * (size + sw)
    pt = pe.clone()
    pt.x -= endOffsetX
    pt.y -= endOffsetY
    f = 1
    pe.x += -unitX * f - endOffsetX
    pe.y += -unitY * f - endOffsetY

    def dessin():
        c.begin()
        c.moveTo(pt.x, pt.y)
        if source:
            c.lineTo(pt.x - unitX - unitY / 2, pt.y - unitY + unitX / 2)
        else:
            c.lineTo(pt.x + unitY / 2 - unitX, pt.y - unitY - unitX / 2)
        c.lineTo(pt.x - unitX, pt.y - unitY)
        c.close()
        c.peindre(filled)
    return dessin


def createOpenAsyncArrow(widthFactor):
    def fabrique(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
        unitX = unitX * (size + sw)
        unitY = unitY * (size + sw)
        pt = pe.clone()

        def dessin():
            c.begin()
            c.moveTo(pt.x, pt.y)
            if source:
                c.lineTo(pt.x - unitX - unitY / widthFactor, pt.y - unitY + unitX / widthFactor)
            else:
                c.lineTo(pt.x + unitY / widthFactor - unitX, pt.y - unitY - unitX / widthFactor)
            c.stroke()
        return dessin
    return fabrique


def mermaidExtension(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    wf = 17 / 6
    unitX = unitX * (size + sw)
    unitY = unitY * (size + sw)
    pt = pe.clone()
    pe.x -= unitX
    pe.y -= unitY

    def dessin():
        c.begin()
        c.moveTo(pt.x, pt.y)
        c.lineTo(pt.x - unitX - unitY / wf, pt.y - unitY + unitX / wf)
        c.lineTo(pt.x - unitX + unitY / wf, pt.y - unitY - unitX / wf)
        c.close()
        c.peindre(filled)
    return dessin


def mermaidDiamond(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    wf = 17 / 6
    unitX = unitX * (size + sw)
    unitY = unitY * (size + sw)
    pt = pe.clone()
    pe.x -= unitX
    pe.y -= unitY

    def dessin():
        c.begin()
        c.moveTo(pt.x, pt.y)
        c.lineTo(pt.x - unitX / 2 - unitY / wf, pt.y - unitY / 2 + unitX / wf)
        c.lineTo(pt.x - unitX, pt.y - unitY)
        c.lineTo(pt.x - unitX / 2 + unitY / wf, pt.y - unitY / 2 - unitX / wf)
        c.close()
        c.peindre(filled)
    return dessin


FABRIQUES = {
    'classic': createArrow(2), 'classicThin': createArrow(3), 'block': createArrow(2), 'blockThin': createArrow(3),
    'open': createOpenArrow(2), 'openThin': createOpenArrow(3), 'oval': oval, 'baseDash': baseDash,
    'doubleBlock': doubleBlock, 'diamond': diamond, 'diamondThin': diamond, 'manyOptional': manyOptional,
    'dash': dash, 'box': box, 'cross': cross, 'circle': circleMarker, 'circlePlus': circlePlus,
    'halfCircle': halfCircle, 'async': async_, 'openAsync': createOpenAsyncArrow(2),
    'mermaidExtension': mermaidExtension, 'mermaidDiamond': mermaidDiamond,
}


def peindre(fabrique, nom, pe, ux, uy, taille, ep, plein, couleur, source, style=None):
    """Applique une fabrique transcrite : (extrémité raccourcie, formes peintes).

    Comme mxConnector.paintEdgeShape, la toile a pour fond la couleur du trait avant le marqueur.
    """
    toile, point = Toile(couleur), Point(*pe)
    forme = {'style': {'strokeColor': couleur} if style is None else style}
    fabrique(toile, forme, nom, point, ux, uy, taille, source, ep, plein)()
    return (point.x, point.y), toile.formes

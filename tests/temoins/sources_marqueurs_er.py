# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0 AND LicenseRef-drawio-formes
"""Suite de `sources_marqueurs` : transcription des marqueurs de mxER.js et de mxSysML.js."""
from __future__ import annotations

from .sources_communes import getValue


def ERone(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)

    def dessin():
        c.begin()
        c.moveTo(pe.x - nx / 2 - ny / 2, pe.y - ny / 2 + nx / 2)
        c.lineTo(pe.x - nx / 2 + ny / 2, pe.y - ny / 2 - nx / 2)
        c.stroke()
    return dessin


def ERmandOne(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)

    def dessin():
        c.begin()
        c.moveTo(pe.x - nx / 2 - ny / 2, pe.y - ny / 2 + nx / 2)
        c.lineTo(pe.x - nx / 2 + ny / 2, pe.y - ny / 2 - nx / 2)
        c.moveTo(pe.x - nx - ny / 2, pe.y - ny + nx / 2)
        c.lineTo(pe.x - nx + ny / 2, pe.y - ny - nx / 2)
        c.stroke()
    return dessin


def ERmany(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)

    def dessin():
        c.begin()
        c.moveTo(pe.x + ny / 2, pe.y - nx / 2)
        c.lineTo(pe.x - nx, pe.y - ny)
        c.lineTo(pe.x - ny / 2, pe.y + nx / 2)
        c.stroke()
    return dessin


def ERoneToMany(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)

    def dessin():
        c.begin()
        c.moveTo(pe.x - nx - ny / 2, pe.y - ny + nx / 2)
        c.lineTo(pe.x - nx + ny / 2, pe.y - ny - nx / 2)
        c.moveTo(pe.x + ny / 2, pe.y - nx / 2)
        c.lineTo(pe.x - nx, pe.y - ny)
        c.lineTo(pe.x - ny / 2, pe.y + nx / 2)
        c.stroke()
    return dessin


def ERzeroToMany(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)
    a = size / 2
    px = pe.x
    py = pe.y
    if not filled:
        pe.x -= 2 * nx - unitX * sw / 2
        pe.y -= 2 * ny - unitY * sw / 2

    def dessin():
        c.begin()
        c.ellipse(px - 1.5 * nx - a, py - 1.5 * ny - a, 2 * a, 2 * a)
        if filled:
            oldColor = getValue(shape['style'], 'strokeColor', '#666666')
            c.setFillColor('#ffffff')
            c.fillAndStroke()
            c.setFillColor(oldColor)
        else:
            c.stroke()
        c.begin()
        c.moveTo(px + ny / 2, py - nx / 2)
        c.lineTo(px - nx, py - ny)
        c.lineTo(px - ny / 2, py + nx / 2)
        if not filled:
            c.moveTo(px - nx, py - ny)
            c.lineTo(px, py)
        c.stroke()
    return dessin


def ERzeroToOne(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)
    a = size / 2
    px = pe.x
    py = pe.y
    if not filled:
        pe.x -= 2 * nx - unitX * sw / 2
        pe.y -= 2 * ny - unitY * sw / 2

    def dessin():
        c.begin()
        c.ellipse(px - 1.5 * nx - a, py - 1.5 * ny - a, 2 * a, 2 * a)
        if filled:
            oldColor = getValue(shape['style'], 'strokeColor', '#666666')
            c.setFillColor('#ffffff')
            c.fillAndStroke()
            c.setFillColor(oldColor)
        else:
            c.stroke()
        c.begin()
        c.moveTo(px - nx / 2 - ny / 2, py - ny / 2 + nx / 2)
        c.lineTo(px - nx / 2 + ny / 2, py - ny / 2 - nx / 2)
        if not filled:
            c.moveTo(px - nx - unitX * sw / 2, py - ny - unitY * sw / 2)
            c.lineTo(px, py)
        c.stroke()
    return dessin


def sysMLPackCont(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)
    a = size / 2

    def dessin():
        c.begin()
        c.moveTo(pe.x - nx / 2 - ny / 2, pe.y - ny / 2 + nx / 2)
        c.lineTo(pe.x - nx / 2 + ny / 2, pe.y - ny / 2 - nx / 2)
        c.stroke()
        c.ellipse(pe.x - 0.5 * nx - a, pe.y - 0.5 * ny - a, 2 * a, 2 * a)
        c.stroke()
    return dessin


def sysMLReqInt(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)
    a = size / 2

    def dessin():
        fillColor = getValue(shape['style'], 'fillColor', 'none')
        c.setFillColor(fillColor)
        c.ellipse(pe.x - 0.5 * nx - a, pe.y - 0.5 * ny - a, 2 * a, 2 * a)
        c.fillAndStroke()
    return dessin


def sysMLProvInt(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)
    a = size / 2

    def dessin():
        fillColor = getValue(shape['style'], 'fillColor', 'none')
        c.setFillColor(fillColor)
        c.begin()
        c.moveTo(pe.x - ny / 2, pe.y + nx / 2)
        c.arcTo(a, a, 0, 0, 1, pe.x + ny / 2, pe.y - nx / 2)
        c.fillAndStroke()
    return dessin


def sysMLx(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)

    def dessin():
        c.begin()
        c.moveTo(pe.x - nx / 2 - ny / 2, pe.y - ny / 2 + nx / 2)
        c.lineTo(pe.x + nx / 2 + ny / 2, pe.y + ny / 2 - nx / 2)
        c.moveTo(pe.x + nx / 2 - ny / 2, pe.y + ny / 2 + nx / 2)
        c.lineTo(pe.x - nx / 2 + ny / 2, pe.y - ny / 2 - nx / 2)
        c.stroke()
    return dessin


def sysMLLost(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)
    a = size / 2

    def dessin():
        c.begin()
        c.moveTo(pe.x - 1.5 * nx - ny / 2, pe.y - 1.5 * ny + nx / 2)
        c.lineTo(pe.x - nx / 2, pe.y - ny / 2)
        c.lineTo(pe.x - 1.5 * nx + ny / 2, pe.y - 1.5 * ny - nx / 2)
        c.stroke()
        c.ellipse(pe.x - 0.5 * nx - a, pe.y - 0.5 * ny - a, 2 * a, 2 * a)
        strokeColor = getValue(shape['style'], 'strokeColor', '#000000')
        c.setFillColor(strokeColor)
        c.fillAndStroke()
    return dessin


def sysMLFound(c, shape, type, pe, unitX, unitY, size, source, sw, filled):
    nx = unitX * (size + sw + 1)
    ny = unitY * (size + sw + 1)
    a = size / 2

    def dessin():
        c.ellipse(pe.x - 0.5 * nx - a, pe.y - 0.5 * ny - a, 2 * a, 2 * a)
        strokeColor = getValue(shape['style'], 'strokeColor', '#000000')
        c.setFillColor(strokeColor)
        c.fillAndStroke()
    return dessin


FABRIQUES_ER = {
    'ERone': ERone, 'ERmandOne': ERmandOne, 'ERmany': ERmany, 'ERoneToMany': ERoneToMany,
    'ERzeroToMany': ERzeroToMany, 'ERzeroToOne': ERzeroToOne,
    'sysMLPackCont': sysMLPackCont, 'sysMLReqInt': sysMLReqInt, 'sysMLProvInt': sysMLProvInt,
    'sysMLx': sysMLx, 'sysMLLost': sysMLLost, 'sysMLFound': sysMLFound,
}

# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Transcription ligne à ligne, pour les essais, de deux périmètres de mxPerimeter.js.

`d2i.perimetres_base` réorganise l'hexagone (côtés nommés, tables d'angles) et resserre le
triangle : ces copies gardent les branches de la source telles quelles et servent de témoin.
Sources lues, jamais exécutées. Échelle 1, translation nulle.
"""
from __future__ import annotations

import math

from .sources_communes import intersection

PI, PI2 = math.pi, math.pi / 2
FLOOR = math.floor


def unscale(value):     # mxUtils.unscale(value, 1, 0) ; Math.round arrondit la demie vers le haut
    return math.floor(value * 1e6 + 0.5) / 1e6


def HexagonPerimeter(bounds, style, next_, orthogonal):
    x, y, w, h = (unscale(v) for v in bounds)
    px, py = unscale(next_[0]), unscale(next_[1])
    cx = x + w / 2
    cy = y + h / 2
    dx = px - cx
    dy = py - cy
    alpha = -math.atan2(dy, dx)
    direction = style.get('direction', 'east')
    vertical = direction == 'north' or direction == 'south'
    a = (0, 0)
    b = (0, 0)

    if (px < x) and (py < y) or (px < x) and (py > y + h) or (px > x + w) and (py < y) or (px > x + w) and (py > y + h):
        orthogonal = False

    if orthogonal:
        if vertical:
            if px == cx:
                if py <= y:
                    return (cx, y)
                elif py >= y + h:
                    return (cx, y + h)
            elif px < x:
                if py == y + h / 4:
                    return (x, y + h / 4)
                elif py == y + 3 * h / 4:
                    return (x, y + 3 * h / 4)
            elif px > x + w:
                if py == y + h / 4:
                    return (x + w, y + h / 4)
                elif py == y + 3 * h / 4:
                    return (x + w, y + 3 * h / 4)
            elif px == x:
                if py < cy:
                    return (x, y + h / 4)
                elif py > cy:
                    return (x, y + 3 * h / 4)
            elif px == x + w:
                if py < cy:
                    return (x + w, y + h / 4)
                elif py > cy:
                    return (x + w, y + 3 * h / 4)
            if py == y:
                return (cx, y)
            elif py == y + h:
                return (cx, y + h)

            if px < cx:
                if (py > y + h / 4) and (py < y + 3 * h / 4):
                    a = (x, y)
                    b = (x, y + h)
                elif py < y + h / 4:
                    a = (x - FLOOR(0.5 * w), y + FLOOR(0.5 * h))
                    b = (x + w, y - FLOOR(0.25 * h))
                elif py > y + 3 * h / 4:
                    a = (x - FLOOR(0.5 * w), y + FLOOR(0.5 * h))
                    b = (x + w, y + FLOOR(1.25 * h))
            elif px > cx:
                if (py > y + h / 4) and (py < y + 3 * h / 4):
                    a = (x + w, y)
                    b = (x + w, y + h)
                elif py < y + h / 4:
                    a = (x, y - FLOOR(0.25 * h))
                    b = (x + FLOOR(1.5 * w), y + FLOOR(0.5 * h))
                elif py > y + 3 * h / 4:
                    a = (x + FLOOR(1.5 * w), y + FLOOR(0.5 * h))
                    b = (x, y + FLOOR(1.25 * h))
        else:
            if py == cy:
                if px <= x:
                    return (x, y + h / 2)
                elif px >= x + w:
                    return (x + w, y + h / 2)
            elif py < y:
                if px == x + w / 4:
                    return (x + w / 4, y)
                elif px == x + 3 * w / 4:
                    return (x + 3 * w / 4, y)
            elif py > y + h:
                if px == x + w / 4:
                    return (x + w / 4, y + h)
                elif px == x + 3 * w / 4:
                    return (x + 3 * w / 4, y + h)
            elif py == y:
                if px < cx:
                    return (x + w / 4, y)
                elif px > cx:
                    return (x + 3 * w / 4, y)
            elif py == y + h:
                if px < cx:
                    return (x + w / 4, y + h)
                elif py > cy:
                    return (x + 3 * w / 4, y + h)
            if px == x:
                return (x, cy)
            elif px == x + w:
                return (x + w, cy)

            if py < cy:
                if (px > x + w / 4) and (px < x + 3 * w / 4):
                    a = (x, y)
                    b = (x + w, y)
                elif px < x + w / 4:
                    a = (x - FLOOR(0.25 * w), y + h)
                    b = (x + FLOOR(0.5 * w), y - FLOOR(0.5 * h))
                elif px > x + 3 * w / 4:
                    a = (x + FLOOR(0.5 * w), y - FLOOR(0.5 * h))
                    b = (x + FLOOR(1.25 * w), y + h)
            elif py > cy:
                if (px > x + w / 4) and (px < x + 3 * w / 4):
                    a = (x, y + h)
                    b = (x + w, y + h)
                elif px < x + w / 4:
                    a = (x - FLOOR(0.25 * w), y)
                    b = (x + FLOOR(0.5 * w), y + FLOOR(1.5 * h))
                elif px > x + 3 * w / 4:
                    a = (x + FLOOR(0.5 * w), y + FLOOR(1.5 * h))
                    b = (x + FLOOR(1.25 * w), y)

        tx = cx
        ty = cy
        if px >= x and px <= x + w:
            tx = px
            if py < cy:
                ty = y + h
            else:
                ty = y
        elif py >= y and py <= y + h:
            ty = py
            if px < cx:
                tx = x + w
            else:
                tx = x
        result = intersection(tx, ty, px, py, a[0], a[1], b[0], b[1])
    else:
        if vertical:
            beta = math.atan2(h / 4, w / 2)
            if alpha == beta:
                return (x + w, y + FLOOR(0.25 * h))
            elif alpha == PI2:
                return (x + FLOOR(0.5 * w), y)
            elif alpha == (PI - beta):
                return (x, y + FLOOR(0.25 * h))
            elif alpha == -beta:
                return (x + w, y + FLOOR(0.75 * h))
            elif alpha == (-PI2):
                return (x + FLOOR(0.5 * w), y + h)
            elif alpha == (-PI + beta):
                return (x, y + FLOOR(0.75 * h))

            if (alpha < beta) and (alpha > -beta):
                a = (x + w, y)
                b = (x + w, y + h)
            elif (alpha > beta) and (alpha < PI2):
                a = (x, y - FLOOR(0.25 * h))
                b = (x + FLOOR(1.5 * w), y + FLOOR(0.5 * h))
            elif (alpha > PI2) and (alpha < (PI - beta)):
                a = (x - FLOOR(0.5 * w), y + FLOOR(0.5 * h))
                b = (x + w, y - FLOOR(0.25 * h))
            elif ((alpha > (PI - beta)) and (alpha <= PI)) or ((alpha < (-PI + beta)) and (alpha >= -PI)):
                a = (x, y)
                b = (x, y + h)
            elif (alpha < -beta) and (alpha > -PI2):
                a = (x + FLOOR(1.5 * w), y + FLOOR(0.5 * h))
                b = (x, y + FLOOR(1.25 * h))
            elif (alpha < -PI2) and (alpha > (-PI + beta)):
                a = (x - FLOOR(0.5 * w), y + FLOOR(0.5 * h))
                b = (x + w, y + FLOOR(1.25 * h))
        else:
            beta = math.atan2(h / 2, w / 4)
            if alpha == beta:
                return (x + FLOOR(0.75 * w), y)
            elif alpha == (PI - beta):
                return (x + FLOOR(0.25 * w), y)
            elif (alpha == PI) or (alpha == -PI):
                return (x, y + FLOOR(0.5 * h))
            elif alpha == 0:
                return (x + w, y + FLOOR(0.5 * h))
            elif alpha == -beta:
                return (x + FLOOR(0.75 * w), y + h)
            elif alpha == (-PI + beta):
                return (x + FLOOR(0.25 * w), y + h)

            if (alpha > 0) and (alpha < beta):
                a = (x + FLOOR(0.5 * w), y - FLOOR(0.5 * h))
                b = (x + FLOOR(1.25 * w), y + h)
            elif (alpha > beta) and (alpha < (PI - beta)):
                a = (x, y)
                b = (x + w, y)
            elif (alpha > (PI - beta)) and (alpha < PI):
                a = (x - FLOOR(0.25 * w), y + h)
                b = (x + FLOOR(0.5 * w), y - FLOOR(0.5 * h))
            elif (alpha < 0) and (alpha > -beta):
                a = (x + FLOOR(0.5 * w), y + FLOOR(1.5 * h))
                b = (x + FLOOR(1.25 * w), y)
            elif (alpha < -beta) and (alpha > (-PI + beta)):
                a = (x, y + h)
                b = (x + w, y + h)
            elif (alpha < (-PI + beta)) and (alpha > -PI):
                a = (x - FLOOR(0.25 * w), y)
                b = (x + FLOOR(0.5 * w), y + FLOOR(1.5 * h))
        result = intersection(cx, cy, px, py, a[0], a[1], b[0], b[1])

    if result is None:
        return (cx, cy)
    return result


def TrianglePerimeter(bounds, style, next_, orthogonal):
    direction = style.get('direction')
    vertical = direction == 'north' or direction == 'south'
    x, y, w, h = bounds
    nx, ny = next_
    cx = x + w / 2
    cy = y + h / 2
    start = (x, y)
    corner = (x + w, cy)
    end = (x, y + h)
    if direction == 'north':
        start = end
        corner = (cx, y)
        end = (x + w, y + h)
    elif direction == 'south':
        corner = (cx, y + h)
        end = (x + w, y)
    elif direction == 'west':
        start = (x + w, y)
        corner = (x, cy)
        end = (x + w, y + h)
    dx = nx - cx
    dy = ny - cy
    alpha = math.atan2(dx, dy) if vertical else math.atan2(dy, dx)
    t = math.atan2(w, h) if vertical else math.atan2(h, w)
    base = False
    if direction == 'north' or direction == 'west':
        base = alpha > -t and alpha < t
    else:
        base = alpha < -PI + t or alpha > PI - t
    result = None
    if base:
        if orthogonal and ((vertical and nx >= start[0] and nx <= end[0]) or
                           (not vertical and ny >= start[1] and ny <= end[1])):
            if vertical:
                result = (nx, start[1])
            else:
                result = (start[0], ny)
        else:
            if direction == 'north':
                result = (x + w / 2 + h * math.tan(alpha) / 2, y + h)
            elif direction == 'south':
                result = (x + w / 2 - h * math.tan(alpha) / 2, y)
            elif direction == 'west':
                result = (x + w, y + h / 2 + w * math.tan(alpha) / 2)
            else:
                result = (x, y + h / 2 - w * math.tan(alpha) / 2)
    else:
        if orthogonal:
            ptx, pty = cx, cy
            if ny >= y and ny <= y + h:
                ptx = cx if vertical else ((x + w) if direction == 'west' else x)
                pty = ny
            elif nx >= x and nx <= x + w:
                ptx = nx
                pty = cy if not vertical else ((y + h) if direction == 'north' else y)
            dx = nx - ptx
            dy = ny - pty
            cx = ptx
            cy = pty
        if (vertical and nx <= x + w / 2) or (not vertical and ny <= y + h / 2):
            result = intersection(nx, ny, cx, cy, start[0], start[1], corner[0], corner[1])
        else:
            result = intersection(nx, ny, cx, cy, corner[0], corner[1], end[0], end[1])
    if result is None:
        result = (cx, cy)
    return result

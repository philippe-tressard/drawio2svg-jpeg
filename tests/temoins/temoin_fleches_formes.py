# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0 AND LicenseRef-drawio-formes
"""Suite de `temoin_fleches` : transcription des formes d'arête du dossier shapes/ de draw.io.

mxShapeArrowsWedgeArrow et ses variantes en tirets (mxArrows.js), mxShapeNetworksCommLinkEdge
(mxNetworks.js), les deux flux d'information de mxLeanMap.js. Sources lues, jamais exécutées.
"""
from __future__ import annotations

import math

from .sources_communes import getValue


def wedgeArrow(shape, c, pts):
    """mxShapeArrowsWedgeArrow.paintEdgeShape."""
    sw = max(0, float(getValue(shape.style, 'startWidth', 20)))
    p0 = pts[0]
    pe = pts[len(pts) - 1]
    dx = pe.x - p0.x
    dy = pe.y - p0.y
    dist = math.sqrt(dx * dx + dy * dy)
    nx = dx * sw / dist
    ny = dy * sw / dist
    c.begin()
    c.moveTo(p0.x + ny, p0.y - nx)
    c.lineTo(p0.x - ny, p0.y + nx)
    c.lineTo(pe.x, pe.y)
    c.close()
    c.fillAndStroke()


def wedgeArrowDashed(shape, c, pts, steps=8):
    """mxShapeArrowsWedgeArrowDashed.paintEdgeShape ; Dashed2 calcule `steps` (voir wedgeArrowDashed2)."""
    startWidth = max(0, float(getValue(shape.style, 'startWidth', 20)))
    p0 = pts[0]
    pe = pts[len(pts) - 1]
    dx = pe.x - p0.x
    dy = pe.y - p0.y
    dist = math.sqrt(dx * dx + dy * dy)
    nx = dx * startWidth / dist
    ny = dy * startWidth / dist
    pcx = p0.x
    pcy = p0.y
    c.begin()
    for i in range(steps + 1):
        cnx = nx * (steps - i) / steps
        cny = ny * (steps - i) / steps
        if i == steps:
            cnx = nx * (steps - i * 0.98) / steps
            cny = ny * (steps - i * 0.98) / steps
        px1 = pcx + cny
        py1 = pcy - cnx
        px2 = pcx - cny
        py2 = pcy + cnx
        c.moveTo(px1, py1)
        c.lineTo(px2, py2)
        pcx = pcx + dx / steps
        pcy = pcy + dy / steps
    c.stroke()


def wedgeArrowDashed2(shape, c, pts):
    """mxShapeArrowsWedgeArrowDashed2.paintEdgeShape : même boucle, pas calculé (maxSteps = 10000)."""
    stepSize = max(0, float(getValue(shape.style, 'stepSize', 10)))
    p0 = pts[0]
    pe = pts[len(pts) - 1]
    dist = math.sqrt((pe.x - p0.x) ** 2 + (pe.y - p0.y) ** 2)
    steps = min(math.floor(dist / stepSize), 10000) if stepSize > 0 else 0
    if steps > 0:       # steps = 0 : la source divise par zéro et n'écrit que des NaN, rien n'est visible
        wedgeArrowDashed(shape, c, pts, steps)


def _raccourcir(p0, pe):
    """Début commun de comm_link_edge et des deux formes lean : extrémités rapprochées de 5 %."""
    dx = pe.x - p0.x
    dy = pe.y - p0.y
    p0.x = p0.x + dx * 0.05
    p0.y = p0.y + dy * 0.05
    pe.x = pe.x - dx * 0.05
    pe.y = pe.y - dy * 0.05


def commLinkEdge(shape, c, pts):
    """mxShapeNetworksCommLinkEdge.paintEdgeShape."""
    p0 = pts[0]
    pe = pts[len(pts) - 1]
    _raccourcir(p0, pe)
    dx = pe.x - p0.x
    dy = pe.y - p0.y
    dist = math.sqrt(dx * dx + dy * dy)
    nx = dx / dist
    ny = dy / dist
    midX = p0.x + dx * 0.5
    midY = p0.y + dy * 0.5
    p1x = midX + nx * dist / 3 * 0.1 - ny / 3 * dist * 0.1
    p1y = midY + ny * dist / 3 * 0.1 + nx / 3 * dist * 0.1
    p2x = midX + nx * dist * 0.1 + ny * dist * 0.1
    p2y = midY + ny * dist * 0.1 - nx * dist * 0.1
    p3x = midX - nx * dist / 3 * 0.1 + ny / 3 * dist * 0.1
    p3y = midY - ny * dist / 3 * 0.1 - nx / 3 * dist * 0.1
    p4x = midX - nx * dist * 0.1 - ny * dist * 0.1
    p4y = midY - ny * dist * 0.1 + nx * dist * 0.1
    c.begin()
    c.moveTo(p0.x, p0.y)
    c.lineTo(p2x, p2y)
    c.lineTo(p1x, p1y)
    c.lineTo(pe.x, pe.y)
    c.lineTo(p4x, p4y)
    c.lineTo(p3x, p3y)
    c.close()
    c.fillAndStroke()


def _pointe_lean(shape, c, pe, nx, ny):
    c.setFillColor(getValue(shape.style, 'strokeColor', '#000000'))
    c.begin()
    c.moveTo(pe.x - nx * 10 - ny * 5, pe.y - ny * 10 + nx * 5)
    c.lineTo(pe.x, pe.y)
    c.lineTo(pe.x - nx * 10 + ny * 5, pe.y - ny * 10 - nx * 5)
    c.fillAndStroke()


def leanElectronicInfo(shape, c, pts):
    """mxLeanElectronicInfoShape.paintEdgeShape."""
    p0 = pts[0]
    pe = pts[len(pts) - 1]
    _raccourcir(p0, pe)
    dx = pe.x - p0.x
    dy = pe.y - p0.y
    dist = math.sqrt(dx * dx + dy * dy)
    nx = dx / dist
    ny = dy / dist
    midX = p0.x + dx * 0.5
    midY = p0.y + dy * 0.5
    p1x = midX - nx * dist * 0.1 - ny / 3 * dist * 0.1
    p1y = midY - ny * dist * 0.1 + nx / 3 * dist * 0.1
    p4x = midX + nx * dist * 0.1 + ny / 3 * dist * 0.1
    p4y = midY + ny * dist * 0.1 - nx / 3 * dist * 0.1
    c.begin()
    c.moveTo(p0.x, p0.y)
    c.lineTo(p4x, p4y)
    c.lineTo(p1x, p1y)
    c.lineTo(pe.x, pe.y)
    c.stroke()
    dx = pe.x - p1x
    dy = pe.y - p1y
    dist = math.sqrt(dx * dx + dy * dy)
    _pointe_lean(shape, c, pe, dx / dist, dy / dist)


def leanManualInfo(shape, c, pts):
    """mxLeanManualInfoShape.paintEdgeShape."""
    p0 = pts[0]
    pe = pts[len(pts) - 1]
    _raccourcir(p0, pe)
    dx = pe.x - p0.x
    dy = pe.y - p0.y
    dist = math.sqrt(dx * dx + dy * dy)
    c.begin()
    c.moveTo(p0.x, p0.y)
    c.lineTo(pe.x, pe.y)
    c.stroke()
    _pointe_lean(shape, c, pe, dx / dist, dy / dist)

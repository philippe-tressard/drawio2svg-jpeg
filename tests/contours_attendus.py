# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Contours attendus des périmètres, construits à la main pour `test_perimetres`.

Rien ici ne vient de `d2i.perimetres` : chaque forme est décrite « vers l'est », centrée,
puis tournée par quarts de tour exacts selon la direction (south = 90° horaire, west = 180°,
north = 270°), ce qui est la convention de dessin de draw.io. Seules des constantes viennent de la
source : les courbes du nuage (mxCloud.js) et les proportions de la personne de mermaid (Shapes.js).
"""
from __future__ import annotations

import math

VERTICALES = ('north', 'south')
QUARTS = {'east': lambda u, v: (u, v), 'south': lambda u, v: (-v, u),
          'west': lambda u, v: (-u, -v), 'north': lambda u, v: (v, -u)}
# Courbes du nuage (mxCloud), en parts de la largeur et de la hauteur.
NUAGE = ((0.25, 0.25), (0.05, 0.25), (0, 0.5), (0.16, 0.55), (0, 0.66), (0.18, 0.9), (0.31, 0.8),
         (0.4, 1), (0.7, 1), (0.8, 0.8), (1, 0.8), (1, 0.6), (0.875, 0.5), (1, 0.3), (0.8, 0.1),
         (0.625, 0.2), (0.5, 0.05), (0.3, 0.05), (0.25, 0.25))


def demi_tailles(boite, direction):
    """Demi-largeur et demi-hauteur de la forme avant rotation."""
    return (boite[3] / 2, boite[2] / 2) if direction in VERTICALES else (boite[2] / 2, boite[3] / 2)


def poser(points, boite, direction) -> list:
    """Place dans la boîte des points centrés décrits vers l'est."""
    cx, cy = boite[0] + boite[2] / 2, boite[1] + boite[3] / 2
    return [(cx + p[0], cy + p[1]) for p in (QUARTS[direction](u, v) for u, v in points)]


def retrait(style, etendue, relatif, fixe=20.0):
    """Longueur du pan coupé d'après le style (size, fixedSize)."""
    if style.get('fixedSize') == '1':
        return min(etendue, float(style.get('size', fixe)))
    return etendue * float(style.get('size', relatif))


def rectangle(boite, style, direction):
    a, b = boite[2] / 2, boite[3] / 2
    return poser([(-a, -b), (a, -b), (a, b), (-a, b)], boite, 'east')


def triangle(boite, style, direction):
    a, b = demi_tailles(boite, direction)
    return poser([(-a, -b), (a, 0), (-a, b)], boite, direction)


def losange(boite, style, direction):
    a, b = boite[2] / 2, boite[3] / 2
    return poser([(0, -b), (a, 0), (0, b), (-a, 0)], boite, 'east')


def hexagone(boite, style, direction):
    a, b = demi_tailles(boite, direction)
    return poser([(-a / 2, -b), (a / 2, -b), (a, 0), (a / 2, b), (-a / 2, b), (-a, 0)], boite, direction)


def parallelogramme(boite, style, direction):
    a, b = demi_tailles(boite, direction)
    d = retrait(style, 2 * a, 0.2)
    return poser([(-a + d, -b), (a, -b), (a - d, b), (-a, b)], boite, direction)


def trapeze(boite, style, direction):
    a, b = demi_tailles(boite, direction)
    d = retrait(style, 2 * a, 0.2)
    return poser([(-a + d, -b), (a - d, -b), (a, b), (-a, b)], boite, direction)


def chevron(boite, style, direction):
    a, b = demi_tailles(boite, direction)
    d = retrait(style, 2 * a, 0.2)
    return poser([(-a, -b), (a - d, -b), (a, 0), (a - d, b), (-a, b), (-a + d, 0)], boite, direction)


def hexagone2(boite, style, direction):
    a, b = demi_tailles(boite, direction)
    d = retrait(style, 2 * a, 0.25)
    return poser([(-a + d, -b), (a - d, -b), (a, 0), (a - d, b), (-a + d, b), (-a, 0)], boite, direction)


def bulle(boite, style, direction):
    """Bulle avec sa pointe (en bas vers l'est) : taille 30, base 20, positions 0,5 par défaut."""
    a, b = demi_tailles(boite, direction)
    s, base = float(style.get('size', 30)), float(style.get('base', 20))
    dx, dx2 = 2 * a * float(style.get('position', 0.5)), 2 * a * float(style.get('position2', 0.5))
    return poser([(-a, -b), (a, -b), (a, b - s), (min(2 * a, dx + base) - a, b - s), (dx2 - a, b),
                  (dx - a, b - s), (-a, b - s)], boite, direction)


def corps_bulle(boite, style, direction):
    """Corps rectangulaire de la bulle, sans la pointe."""
    a, b = demi_tailles(boite, direction)
    s = float(style.get('size', 30))
    return poser([(-a, -b), (a, -b), (a, b - s), (-a, b - s)], boite, direction)


def corps_bulle_retourne(boite, style, direction):
    """Corps de la bulle retournée en travers de sa direction : la pointe est passée de l'autre côté."""
    a, b = demi_tailles(boite, direction)
    s = float(style.get('size', 30))
    return poser([(-a, -b + s), (a, -b + s), (a, b), (-a, b)], boite, direction)


def nuage(boite, style, direction, pas: int = 200):
    """Nuage : courbes de Bézier échantillonnées finement (le périmètre n'en garde que 8 segments)."""
    a, b = demi_tailles(boite, direction)
    pts = []
    for k in range(0, len(NUAGE) - 1, 3):
        p0, p1, p2, p3 = NUAGE[k:k + 4]
        for j in range(pas):
            t = j / pas
            u = 1 - t
            fx = u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0]
            fy = u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]
            pts.append((fx * 2 * a - a, fy * 2 * b - b))
    return poser(pts, boite, direction)


def distance_segment(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    longueur2 = dx * dx + dy * dy
    t = 0.0 if longueur2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / longueur2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def distance_polygone(p, polygone) -> float:
    """Distance d'un point au bord d'un polygone fermé."""
    return min(distance_segment(p, a, b) for a, b in zip(polygone, polygone[1:] + polygone[:1]))


def dans_polygone(p, polygone) -> bool:
    """Le point est-il strictement à l'intérieur ? (règle pair-impair)"""
    dedans = False
    for (x1, y1), (x2, y2) in zip(polygone, polygone[1:] + polygone[:1]):
        if (y1 > p[1]) != (y2 > p[1]) and p[0] < x1 + (p[1] - y1) * (x2 - x1) / (y2 - y1):
            dedans = not dedans
    return dedans


def distance_ellipse(p, boite) -> float:
    """Écart du point à l'ellipse inscrite, mesuré le long du rayon issu du centre."""
    a, b = boite[2] / 2, boite[3] / 2
    dx, dy = p[0] - boite[0] - a, p[1] - boite[1] - b
    rho = math.hypot(dx / a, dy / b)
    return abs(rho - 1) * math.hypot(dx, dy) / rho if rho else min(a, b)


def ecart_rectangle_arrondi(p, boite, rayon) -> float:
    """Distance signée du point au bord d'un rectangle à coins arrondis (négative à l'intérieur)."""
    a, b = boite[2] / 2, boite[3] / 2
    qx, qy = abs(p[0] - boite[0] - a) - (a - rayon), abs(p[1] - boite[1] - b) - (b - rayon)
    return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - rayon


def ecarts_personne(p, boite) -> tuple:
    """Personne de mermaid : distances signées au cercle de la tête et au corps à coins arrondis."""
    x, y, w, h = boite
    r = min(max(w * 0.23, 16), 56)
    haut = min(h, 2 * r - r * 0.27)
    coin = max(0, min(w * 0.177, (h - haut) * 0.45))
    return (math.hypot(p[0] - (x + w / 2), p[1] - (y + r)) - r,
            ecart_rectangle_arrondi(p, (x, y + haut, w, h - haut), coin))

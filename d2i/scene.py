# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Primitives de dessin communes aux deux sorties (SVG et JPEG).

La scène est calculée une seule fois à partir du modèle ; les deux écrivains
ne font que la parcourir. Aucune géométrie n'est recalculée côté sortie.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

KAPPA = 0.5522847498  # quart de cercle approché par une courbe de Bézier cubique


def arrondi(v: float) -> int:
    """Arrondi de JavaScript (Math.round) : la demie monte toujours."""
    return math.floor(v + 0.5)


def part_alignement(align: str) -> float:
    """Part de la largeur située à gauche du point de référence : 0, 0,5 ou 1."""
    return {'left': 0.0, 'right': 1.0}.get(align, 0.5)


def part_verticale(valign: str) -> float:
    """Part de la hauteur située au-dessus du point de référence : 0, 0,5 ou 1."""
    return {'top': 0.0, 'bottom': 1.0}.get(valign, 0.5)


def quart_antihoraire(p: tuple, centre: tuple) -> tuple:
    """Image de p par un quart de tour antihoraire (à l'écran) autour de `centre`."""
    return (centre[0] + (p[1] - centre[1]), centre[1] - (p[0] - centre[0]))


def centre(boite: tuple) -> tuple:
    return (boite[0] + boite[2] / 2, boite[1] + boite[3] / 2)


def transposee(boite: tuple) -> tuple:
    """Boîte (x, y, l, h) tournée d'un quart de tour autour de son centre."""
    x, y, l, h = boite
    t = (l - h) / 2
    return (x + t, y - t, h, l)


def nombre(v: float) -> str:
    """Deux décimales au plus, sans zéro inutile (comme mxSvgCanvas2D.format)."""
    d = Decimal(float(v)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    s = format(d, 'f')
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


class Couleur(str):
    """Couleur claire (la chaîne elle-même) et, si elle suit le thème, sa variante sombre."""
    sombre: str | None = None

    def __new__(cls, claire: str, sombre: str | None = None):
        c = super().__new__(cls, claire)
        c.sombre = sombre
        return c

    def lower(self) -> 'Couleur':
        return Couleur(super().lower(), self.sombre)


@dataclass(frozen=True)
class Police:
    famille: str
    taille: float
    gras: bool = False
    italique: bool = False


@dataclass(frozen=True)
class Transformation:
    """Rotation (degrés, sens horaire à l'écran) et retournements autour de (cx, cy).

    Même convention que mxSvgCanvas2D.rotate : la forme est tournée, puis retournée.
    """
    rotation: float = 0.0
    retourne_h: bool = False
    retourne_v: bool = False
    cx: float = 0.0
    cy: float = 0.0

    def angle_ecrit(self) -> float:
        """Angle de l'attribut rotate() du SVG : deux retournements valent un demi-tour."""
        if self.retourne_h and self.retourne_v:
            return self.rotation + 180
        return -self.rotation if self.retourne_h != self.retourne_v else self.rotation

    def matrice(self) -> tuple:
        m = rotation_autour(self.angle_ecrit(), self.cx, self.cy)
        if self.retourne_h != self.retourne_v:
            sx, sy = (-1.0, 1.0) if self.retourne_h else (1.0, -1.0)
            m = produit((sx, 0.0, 0.0, sy, self.cx * (1 - sx), self.cy * (1 - sy)), m)
        return m


@dataclass(frozen=True)
class Degrade:
    """Fond dégradé : linéaire de (x1, y1) à (x2, y2), ou radial de centre (x1, y1) si `rayon`."""
    x1: float
    y1: float
    x2: float
    y2: float
    arrets: tuple                   # ((position de 0 à 1, couleur, opacité de 0 à 1), …)
    rayon: float | None = None
    direction: str | None = None    # dégradé de style draw.io : south, north, east, west ou radial
    rayon_y: float | None = None    # dégradé radial elliptique : rayon vertical, s'il diffère de `rayon`


# Axe d'un dégradé de style draw.io : (x1, y1, x2, y2) en parts de la boîte de la forme remplie.
AXES_DEGRADE = {'south': (0, 0, 0, 1), 'east': (0, 0, 1, 0), 'north': (0, 1, 0, 0), 'west': (1, 0, 0, 0)}


def degrade_de_boite(boite: tuple, arrets: tuple, direction: str | None) -> Degrade:
    """Dégradé de style draw.io sur la boîte (x0, y0, x1, y1) de la forme qu'il remplit."""
    x0, y0, x1, y1 = boite
    l, h = x1 - x0, y1 - y0
    if direction == 'radial':
        return Degrade(x0 + l / 2, y0 + h / 2, 0.0, 0.0, arrets, l / 2, 'radial', h / 2)
    direction = direction if direction in AXES_DEGRADE else 'south'
    a, b, c, d = AXES_DEGRADE[direction]
    return Degrade(x0 + a * l, y0 + b * h, x0 + c * l, y0 + d * h, arrets, direction=direction)


@dataclass
class Forme:
    """Chemin rempli et/ou tracé. `nature` garde la balise SVG d'origine."""
    cmds: list
    fond: str | None = None
    trait: str | None = None
    epaisseur: float = 1.0
    tirets: tuple | None = None
    nature: str = 'chemin'      # 'chemin', 'rect' ou 'ellipse'
    params: tuple = ()          # rect : (x, y, l, h, rayon) ; ellipse : (cx, cy, rx, ry)
    opacite_fond: float = 1.0
    opacite_trait: float = 1.0
    degrade: Degrade | None = None      # remplace `fond`, qui reste la couleur de repli
    bout: str = 'butt'                  # extrémités du trait : butt, round ou square
    jointure: str = 'miter'             # coins du trait : miter, round ou bevel
    regle: str = 'nonzero'              # règle de remplissage : nonzero ou evenodd
    evenements: str = 'all'             # attribut pointer-events du SVG : all ou stroke
    transformation: Transformation | None = None


@dataclass
class ImageScene:
    x: float
    y: float
    l: float
    h: float
    donnees: bytes
    mime: str
    proportions: bool           # True : conserver le rapport largeur/hauteur
    opacite: float = 1.0
    transformation: Transformation | None = None


@dataclass
class Fragment:
    x: float
    texte: str
    police: Police
    couleur: str
    souligne: bool
    largeur: float


@dataclass
class Ligne:
    fragments: list
    largeur: float
    montee: float
    descente: float
    base: float = 0.0           # ordonnée absolue de la ligne de base


@dataclass
class Bloc:
    lignes: list
    largeur: float
    hauteur: float
    x: float = 0.0              # coin haut-gauche absolu (repère non tourné)
    y: float = 0.0


@dataclass
class Libelle:
    """Libellé d'une cellule : ancre draw.io + mise en page calculée (`bloc`)."""
    x: float
    y: float
    align: str                  # left | center | right
    valign: str                 # top | middle | bottom
    police: Police
    couleur: str
    souligne: bool = False
    html: str | None = None     # XHTML assaini ; None pour un libellé en texte brut
    lignes_brutes: list | None = None
    largeur_css: int | None = None   # largeur du conteneur du texte ; None : 1 px, sans césure
    sans_cesure: bool = False   # conteneur large, mais texte d'un seul trait
    largeur_texte: float = 0.0
    hauteur: float = 0.0        # hauteur de la zone du texte, pour les modes de débordement
    debord: str | None = None   # overflow du style : hidden | fill | width | block ; None : visible
    dx_css: float = 0.0         # de l'ancre au coin du conteneur
    dy_css: float = 0.0
    fond: str | None = None
    bordure: str | None = None  # labelBorderColor
    rotation: float = 0.0       # degrés, autour de (x, y)
    repli: str = ''             # texte de secours hors navigateur
    opacite: float = 1.0
    bloc: Bloc | None = None
    rognure: tuple | None = None    # (x0, y0, x1, y1) hors duquel le texte est coupé

    @property
    def cesure(self) -> bool:
        return self.largeur_css is not None and not self.sans_cesure

    @property
    def marge_gauche(self) -> int:
        return arrondi(self.x + self.dx_css)

    @property
    def haut(self) -> int:
        return arrondi(self.y + self.dy_css)


@dataclass
class Groupe:
    id: str | None = None
    elements: list = field(default_factory=list)
    lien: str | None = None
    zone: tuple | None = None   # boîte cliquable d'une cellule liée, (x, y, l, h)
    ombre: bool = False


# Matrice affine (a, b, c, d, e, f) du SVG : x' = a·x + c·y + e et y' = b·x + d·y + f.
IDENTITE = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def produit(m: tuple, n: tuple) -> tuple:
    """Matrice de « n, puis m »."""
    a, b, c, d, e, f = m
    g, h, i, j, k, l = n
    return (a * g + c * h, b * g + d * h, a * i + c * j, b * i + d * j, a * k + c * l + e, b * k + d * l + f)


# Quarts de tour exacts : (cosinus, sinus) sans arrondi trigonométrique.
_QUARTS = {0: (1.0, 0.0), 90: (0.0, 1.0), 180: (-1.0, 0.0), 270: (0.0, -1.0)}


def rotation_autour(degres: float, cx: float, cy: float) -> tuple:
    """Matrice de la rotation de `degres` autour de (cx, cy), sens horaire à l'écran."""
    cos, sin = _QUARTS.get(degres % 360) or (math.cos(math.radians(degres)), math.sin(math.radians(degres)))
    return (cos, sin, -sin, cos, cx - cos * cx + sin * cy, cy - sin * cx - cos * cy)


def tourner(p: tuple, degres: float, pivot: tuple) -> tuple:
    """mxUtils.getRotatedPoint."""
    return appliquer(rotation_autour(degres, *pivot), p) if degres else p


def appliquer(m: tuple, p: tuple) -> tuple:
    return (m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5])


def transformer_affine(cmds, m: tuple) -> list:
    """Applique une matrice affine à tous les points d'un chemin."""
    return [(c[0], *[v for i in range(1, len(c), 2) for v in appliquer(m, (c[i], c[i + 1]))]) for c in cmds]


def chemin(cmds, **peinture) -> Forme:
    return Forme(list(cmds), **peinture)


def rect(x, y, l, h, rayon=0.0, **peinture) -> Forme:
    r = max(0.0, min(rayon, l / 2, h / 2))
    if r <= 0:
        cmds = [('M', x, y), ('L', x + l, y), ('L', x + l, y + h), ('L', x, y + h), ('Z',)]
    else:
        k = r * (1 - KAPPA)
        cmds = [('M', x + r, y), ('L', x + l - r, y),
                ('C', x + l - k, y, x + l, y + k, x + l, y + r), ('L', x + l, y + h - r),
                ('C', x + l, y + h - k, x + l - k, y + h, x + l - r, y + h), ('L', x + r, y + h),
                ('C', x + k, y + h, x, y + h - k, x, y + h - r), ('L', x, y + r),
                ('C', x, y + k, x + k, y, x + r, y), ('Z',)]
    return Forme(cmds, nature='rect', params=(x, y, l, h, r), **peinture)


def ellipse(cx, cy, rx, ry, **peinture) -> Forme:
    kx, ky = rx * KAPPA, ry * KAPPA
    cmds = [('M', cx + rx, cy),
            ('C', cx + rx, cy + ky, cx + kx, cy + ry, cx, cy + ry),
            ('C', cx - kx, cy + ry, cx - rx, cy + ky, cx - rx, cy),
            ('C', cx - rx, cy - ky, cx - kx, cy - ry, cx, cy - ry),
            ('C', cx + kx, cy - ry, cx + rx, cy - ky, cx + rx, cy), ('Z',)]
    return Forme(cmds, nature='ellipse', params=(cx, cy, rx, ry), **peinture)


def contour(pts: list, arrondi_: bool = False, rayon: float = 0.0, ferme: bool = False, exclus=()) -> list:
    """Polyligne ou polygone, coins arrondis par une quadratique (port de mxShape.addPoints)."""
    if not pts:
        return []
    dernier = pts[-1]
    if ferme and arrondi_:      # départ au milieu du côté de fermeture
        pts = [((dernier[0] + pts[0][0]) / 2, (dernier[1] + pts[0][1]) / 2), *pts]
    n = len(pts)
    cmds, pt, i = [('M', *pts[0])], pts[0], 1
    while i < (n if ferme else n - 1):
        tmp = pts[i % n]
        dx, dy = pt[0] - tmp[0], pt[1] - tmp[1]
        if arrondi_ and (dx or dy) and (i - 1) not in exclus:
            dist = math.hypot(dx, dy)
            cmds.append(('L', tmp[0] + dx * min(rayon, dist / 2) / dist, tmp[1] + dy * min(rayon, dist / 2) / dist))
            suivant = pts[(i + 1) % n]
            while i < n - 2 and arrondi(suivant[0] - tmp[0]) == 0 and arrondi(suivant[1] - tmp[1]) == 0:
                suivant = pts[(i + 2) % n]
                i += 1
            dx, dy = suivant[0] - tmp[0], suivant[1] - tmp[1]
            dist = max(1.0, math.hypot(dx, dy))
            fin = (tmp[0] + dx * min(rayon, dist / 2) / dist, tmp[1] + dy * min(rayon, dist / 2) / dist)
            cmds.append(('Q', tmp[0], tmp[1], *fin))
            tmp = fin
        else:
            cmds.append(('L', *tmp))
        pt = tmp
        i += 1
    cmds.append(('Z',) if ferme else ('L', *dernier))
    return cmds


def arc_en_courbes(x0, y0, r1, r2, angle, grand_arc, sens, x, y) -> list:
    """Arc elliptique du SVG, de (x0, y0) à (x, y), en commandes C (port de mxUtils.arcToCurves)."""
    x -= x0
    y -= y0
    if x == 0 and y == 0:
        return []
    if r1 == 0 or r2 == 0:
        return [('L', x + x0, y + y0)]
    r1, r2 = abs(r1), abs(r2)
    cpsi, spsi = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    rxd, ryd = cpsi * -x / 2 + spsi * -y / 2, -spsi * -x / 2 + cpsi * -y / 2
    rxdd, rydd, r1x, r2y = rxd * rxd, ryd * ryd, r1 * r1, r2 * r2
    lamda = rxdd / r1x + rydd / r2y
    if lamda > 1:
        r1, r2, sds = math.sqrt(lamda) * r1, math.sqrt(lamda) * r2, 0.0
    else:
        signe = -1 if bool(grand_arc) == bool(sens) else 1
        sds = signe * math.sqrt(max(0.0, (r1x * r2y - r1x * rydd - r2y * rxdd) / (r1x * rydd + r2y * rxdd)))
    txd, tyd = sds * r1 * ryd / r2, -sds * r2 * rxd / r1
    tx, ty = cpsi * txd - spsi * tyd + x / 2, spsi * txd + cpsi * tyd + y / 2
    depart = math.atan2((ryd - tyd) / r2, (rxd - txd) / r1)
    s1 = depart if depart >= 0 else 2 * math.pi + depart
    rad = math.atan2((-ryd - tyd) / r2, (-rxd - txd) / r1) - depart
    dr = rad if rad >= 0 else 2 * math.pi + rad
    if not sens and dr > 0:
        dr -= 2 * math.pi
    elif sens and dr < 0:
        dr += 2 * math.pi
    seg = math.ceil(abs(dr * 2 / math.pi))
    if seg == 0:
        return [('L', x + x0, y + y0)]
    segr = dr / seg
    t = 8 / 3 * math.sin(segr / 4) ** 2 / math.sin(segr / 2)
    cr1, cr2, sr1, sr2 = cpsi * r1, cpsi * r2, spsi * r1, spsi * r2
    mc, ms = math.cos(s1), math.sin(s1)
    x2, y2 = -t * (cr1 * ms + sr2 * mc), -t * (sr1 * ms - cr2 * mc)
    cmds = []
    for _ in range(seg):
        s1 += segr
        mc, ms = math.cos(s1), math.sin(s1)
        x3, y3 = cr1 * mc - sr2 * ms + tx, sr1 * mc + cr2 * ms + ty
        dx, dy = -t * (cr1 * ms + sr2 * mc), -t * (sr1 * ms - cr2 * mc)
        cmds.append(('C', x2 + x0, y2 + y0, x3 - dx + x0, y3 - dy + y0, x3 + x0, y3 + y0))
        x2, y2 = x3 + dx, y3 + dy
    return cmds


def texte_d(cmds) -> str:
    """Attribut `d` d'un chemin SVG."""
    return ' '.join(' '.join([c[0]] + [nombre(v) for v in c[1:]]) for c in cmds)


_ARITE = {'M': 2, 'L': 2, 'Q': 4, 'C': 6, 'Z': 0}


def analyser_d(d: str) -> list:
    """Lit un attribut `d` en commandes absolues M, L, Q, C, Z."""
    cmds, jetons, i = [], re.findall(r'[MLQCZ]|-?\d+(?:\.\d+)?(?:e-?\d+)?', d), 0
    while i < len(jetons):
        op = jetons[i]
        n = _ARITE[op]
        cmds.append((op, *[float(v) for v in jetons[i + 1:i + 1 + n]]))
        i += 1 + n
    return cmds


def transformer(cmds, fx, fy) -> list:
    """Applique fx aux abscisses et fy aux ordonnées."""
    sortie = []
    for c in cmds:
        v = c[1:]
        sortie.append((c[0], *[fx(v[i]) if i % 2 == 0 else fy(v[i]) for i in range(len(v))]))
    return sortie


def _courbe(points, n):
    """Points d'une courbe de Bézier (quadratique ou cubique), origine exclue."""
    sortie = []
    for i in range(1, n + 1):
        t = i / n
        pts = list(points)
        while len(pts) > 1:
            pts = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for a, b in zip(pts, pts[1:])]
        sortie.append(pts[0])
    return sortie


def aplatir(cmds, pas=1.5) -> list:
    """Découpe un chemin en polylignes : liste de (points, fermé)."""
    sous, pts, debut, cur = [], [], None, None
    for c in cmds:
        op = c[0]
        if op == 'M':
            if len(pts) > 1:
                sous.append((pts, False))
            cur = debut = (c[1], c[2])
            pts = [cur]
            continue
        if op == 'Z':
            if len(pts) > 1:
                sous.append((pts, True))
            pts, cur = [], debut
            continue
        if not pts and cur is not None:
            pts = [cur]
        if op == 'L':
            cur = (c[1], c[2])
            pts.append(cur)
        else:
            ctrl = [cur] + [(c[i], c[i + 1]) for i in range(1, len(c), 2)]
            longueur = sum(math.dist(a, b) for a, b in zip(ctrl, ctrl[1:]))
            pts.extend(_courbe(ctrl, max(2, min(64, math.ceil(longueur / pas)))))
            cur = ctrl[-1]
    if len(pts) > 1:
        sous.append((pts, False))
    return sous


def etendue(cmds):
    """Boîte englobante (x0, y0, x1, y1) des points de contrôle, ou None."""
    xs = [c[i] for c in cmds for i in range(1, len(c), 2)]
    ys = [c[i] for c in cmds for i in range(2, len(c), 2)]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None

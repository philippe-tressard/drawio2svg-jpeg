# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Géométrie des SVG embarqués : nombres, chemins, transformations, formes de base, cadrage.

Fonctions pures, d'une chaîne d'attribut vers les commandes absolues ou les matrices de `d2i.scene`,
puis découpe d'un tracé à un rectangle. Aucune ne lit de fichier ; une valeur illisible lève ValueError,
que l'appelant traduit en avertissement.
"""
from __future__ import annotations

import math
import re
from bisect import bisect_left, bisect_right

from .geometrie_plane import aire
from .scene import IDENTITE, arc_en_courbes, ellipse, produit, rect, rotation_autour, transformer_affine

# Aucun chiffre ne peut être lu par deux branches : le temps de lecture reste linéaire sur une entrée hostile.
_MOTIF_NOMBRE = r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?'
_NOMBRE = re.compile(r'[\s,]*(' + _MOTIF_NOMBRE + ')')      # « 1.5.5 » se lit 1.5 puis .5
_DRAPEAU = re.compile(r'[\s,]*([01])')                      # drapeau d'arc : un seul caractère, souvent collé
_LETTRE = re.compile(r'[\s,]*([MmLlHhVvCcSsQqTtAaZz])')
_FIN = re.compile(r'[\s,]*$')
_LONGUEUR = re.compile(r'\s*(' + _MOTIF_NOMBRE + r')\s*([a-zA-Z%]*)\s*$')
_FONCTION = re.compile(r'[\s,]*([A-Za-z]+)\s*\(([^()]*)\)')

_UNITES = {'': 1.0, 'px': 1.0, 'pt': 4 / 3, 'pc': 16.0, 'mm': 96 / 25.4, 'cm': 96 / 2.54, 'in': 96.0}
LONGUEUR_MAX = 64       # une longueur plus longue n'en est pas une, et sa lecture coûterait cher
REFERENCE_EXTERNE = 'référence externe ignorée'     # l'avertissement d'une référence qui sort du document
_ARITE = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'C': 6, 'S': 4, 'Q': 4, 'T': 2, 'A': 7, 'Z': 0}


class Refus(Exception):
    """Le document est refusé en entier ; le message en donne la raison."""


def nombres(texte: str) -> tuple:
    """(liste des nombres, True si la chaîne ne contient rien d'autre)."""
    valeurs, pos = [], 0
    while True:
        m = _NOMBRE.match(texte, pos)
        if not m:
            return valeurs, bool(_FIN.match(texte, pos))
        valeurs.append(float(m.group(1)))
        pos = m.end()


def longueur(texte: str, reference: float | None = None) -> float:
    """Longueur en unités utilisateur ; un pourcentage se rapporte à `reference`."""
    m = _LONGUEUR.match(texte) if len(texte) <= LONGUEUR_MAX else None
    if not m:
        raise ValueError(texte[:LONGUEUR_MAX])
    valeur, unite = float(m.group(1)), m.group(2).lower()
    if unite == '%' and reference is not None:
        return valeur * reference / 100
    if unite not in _UNITES:
        raise ValueError(texte)
    return valeur * _UNITES[unite]


def essayer(lecteur, brut: str, defaut, nom: str = '', avertir=None):
    """`lecteur(brut)`, ou `defaut` si la valeur est illisible — en le signalant si `avertir` est fourni."""
    try:
        return lecteur(brut)
    except ValueError:
        if avertir:
            avertir(f'valeur illisible ignorée : {nom}=« {brut.strip()[:LONGUEUR_MAX]} »')
        return defaut


def references(vue: tuple) -> tuple:
    """Ce à quoi se rapporte un pourcentage dans une vue (largeur, hauteur) : en x, en y, pour un rayon."""
    return vue[0], vue[1], math.hypot(vue[0], vue[1]) / math.sqrt(2)


def part(texte: str) -> float:
    """Opacité ou position d'arrêt : nombre ou pourcentage, ramené entre 0 et 1."""
    return min(1.0, max(0.0, longueur(texte, 1.0)))


def lire_chemin(d: str, plafond: int) -> tuple:
    """(commandes absolues M, L, Q, C, Z ; True si `d` a été lu jusqu'au bout).

    Comme un navigateur, on garde ce qui précède la première erreur.
    Lève `Refus` au-delà de `plafond` commandes.
    """
    cmds, pos, op = [], 0, None
    x = y = debut_x = debut_y = 0.0
    reflet = None           # (famille, x, y) : dernier point de contrôle, pour S et T
    ferme = False           # la commande précédente est un Z
    while not _FIN.match(d, pos):
        m = _LETTRE.match(d, pos)
        if m:
            op, pos = m.group(1), m.end()
        elif op is None or op in 'Zz':
            return cmds, False
        elif op in 'Mm':    # les paires qui suivent un déplacement sont des lignes
            op = 'L' if op == 'M' else 'l'
        lettre = op.upper()
        v = []
        for rang in range(_ARITE[lettre]):
            m = (_DRAPEAU if lettre == 'A' and rang in (3, 4) else _NOMBRE).match(d, pos)
            if not m:
                return cmds, False
            v.append(float(m.group(1)))
            pos = m.end()
        if not cmds and lettre != 'M':
            return cmds, False
        if len(cmds) >= plafond:
            raise Refus('trop de segments dans les chemins du SVG')
        if lettre == 'Z':
            cmds.append(('Z',))
            x, y, reflet, ferme = debut_x, debut_y, None, True
            continue
        if ferme and lettre != 'M':
            # Après Z, le tracé repart du début du sous-chemin : on l'écrit, le moteur n'a pas à le deviner.
            cmds.append(('M', debut_x, debut_y))
        ferme = False
        bx, by = (x, y) if op.islower() else (0.0, 0.0)
        if lettre == 'H':
            lettre, v = 'L', [v[0], y - by]
        elif lettre == 'V':
            lettre, v = 'L', [x - bx, v[0]]
        if lettre == 'A':
            fin = (bx + v[5], by + v[6])
            try:
                cmds.extend(arc_en_courbes(x, y, v[0], v[1], v[2], v[3], v[4], *fin))
            except (ArithmeticError, ValueError):       # rayons ou coordonnées démesurés
                return cmds, False
            x, y, reflet = fin[0], fin[1], None
            continue
        pts = [(bx + v[i], by + v[i + 1]) for i in range(0, len(v), 2)]
        if lettre in 'ST':
            famille = 'C' if lettre == 'S' else 'Q'
            # Le contrôle manquant est le symétrique du précédent, s'il vient d'une courbe de même famille.
            pts.insert(0, (2 * x - reflet[1], 2 * y - reflet[2]) if reflet and reflet[0] == famille else (x, y))
            lettre = famille
        if lettre == 'M':
            debut_x, debut_y = pts[0]
        cmds.append((lettre, *[c for p in pts for c in p]))
        reflet = (lettre, *pts[-2]) if lettre in 'CQ' else None
        x, y = pts[-1]
    return cmds, True


def _elementaire(nom: str, v: list) -> tuple:
    n = len(v)
    if nom == 'matrix' and n == 6:
        return tuple(v)
    if nom == 'translate' and n in (1, 2):
        return (1.0, 0.0, 0.0, 1.0, v[0], v[1] if n == 2 else 0.0)
    if nom == 'scale' and n in (1, 2):
        return (v[0], 0.0, 0.0, v[-1], 0.0, 0.0)
    if nom == 'rotate' and n in (1, 3):
        return rotation_autour(v[0], *(v[1:] or (0.0, 0.0)))
    if nom in ('skewX', 'skewY') and n == 1:
        t = math.tan(math.radians(v[0]))
        return (1.0, 0.0, t, 1.0, 0.0, 0.0) if nom == 'skewX' else (1.0, t, 0.0, 1.0, 0.0, 0.0)
    raise ValueError(nom)


def lire_transformation(texte: str) -> tuple:
    """Matrice d'un attribut `transform` : la première fonction écrite s'applique en dernier."""
    m, pos = IDENTITE, 0
    while True:
        f = _FONCTION.match(texte, pos)
        if not f:
            break
        v, complet = nombres(f.group(2))
        if not complet:
            raise ValueError(texte)
        m, pos = produit(m, _elementaire(f.group(1), v)), f.end()
    if not _FIN.match(texte, pos):
        raise ValueError(texte)
    return m


def cadrage(vue: tuple, cadre: tuple, mode: str = 'xMidYMid meet') -> tuple:
    """Matrice qui place le rectangle `vue` (x, y, l, h) dans `cadre`, selon un `preserveAspectRatio`."""
    vx, vy, vl, vh = vue
    x, y, l, h = cadre
    mots = [m for m in mode.split() if m != 'defer'] or ['xMidYMid']
    ex, ey = l / vl, h / vh
    if mots[0] != 'none':
        ex = ey = max(ex, ey) if mots[1:] == ['slice'] else min(ex, ey)
    parts = {'Min': 0.0, 'Mid': 0.5, 'Max': 1.0}
    px, py = parts.get(mots[0][1:4], 0.5), parts.get(mots[0][5:8], 0.5)
    return (ex, 0.0, 0.0, ey, x - vx * ex + (l - vl * ex) * px, y - vy * ey + (h - vh * ey) * py)


def rogner_fond(sous: list, cadre: tuple) -> list:
    """Surface que couvrent les contours `sous` (ceux d'`aplatir`) dans le rectangle `cadre` = (x0, y0, x1, y1).

    Chaque contour est recoupé par un bord du cadre après l'autre : ce qui en sortait longe désormais le
    bord, si bien que le nombre de tours autour d'un point intérieur, donc la règle de remplissage, reste le même.
    """
    cmds, infime = [], 0.5e-9 * (cadre[2] - cadre[0]) * (cadre[3] - cadre[1])
    for pts, _ in sous:
        for axe, borne, sens in ((0, cadre[0], 1), (1, cadre[1], 1), (0, cadre[2], -1), (1, cadre[3], -1)):
            entree, pts = pts, []
            for a, b in zip(entree, entree[1:] + entree[:1]):
                da, db = sens * (a[axe] - borne), sens * (b[axe] - borne)
                if da >= 0:
                    pts.append(a)
                if (da < 0) != (db < 0):
                    t = da / (da - db)
                    pts.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        # Un contour qui ne faisait que toucher le cadre s'y réduit à une ligne : sans surface, il n'a rien à remplir.
        if abs(aire(pts)) > infime:
            cmds += [('L' if rang else 'M', *p) for rang, p in enumerate(pts)] + [('Z',)]
    return cmds


def rogner_trait(sous: list, cadre: tuple, periode: float = 0.0) -> list:
    """Part des lignes `sous` qui passe dans le rectangle `cadre`, en lignes ouvertes : un trait ne longe pas le cadre.

    Un morceau de trait en tirets commence à un multiple de `periode` le long de sa ligne : ses tirets
    tombent ainsi où ils tombaient.
    """
    cmds = []
    for pts, ferme in sous:
        if ferme and len(pts) > 2 and pts[-1] == pts[0]:
            pts = pts[:-1]          # le contour revenait déjà à son départ : le refermer deux fois y gâte le coin
        ligne = pts + pts[:1] if ferme else pts
        abscisses = [0.0]           # distance de chaque sommet au début de la ligne, le long d'elle
        for a, b in zip(ligne, ligne[1:]):
            abscisses.append(abscisses[-1] + math.dist(a, b))
        gardes = []                 # [début, fin] de chaque morceau gardé, en abscisses
        for rang, (a, b) in enumerate(zip(ligne, ligne[1:])):
            t0, t1 = 0.0, 1.0       # part du segment à l'intérieur : chaque bord la réduit
            for axe in (0, 1):
                d = b[axe] - a[axe]
                for ecart, pente in ((a[axe] - cadre[axe], d), (cadre[axe + 2] - a[axe], -d)):
                    if pente > 0:
                        t0 = max(t0, -ecart / pente)
                    elif pente < 0:
                        t1 = min(t1, -ecart / pente)
                    elif ecart < 0:
                        t1 = -1.0
            if t0 > t1:
                continue
            s, corde = abscisses[rang], abscisses[rang + 1] - abscisses[rang]
            s0, s1 = s + t0 * corde, (s + t1 * corde if t1 < 1 else abscisses[rang + 1])
            if periode > 0:
                s0 -= math.fmod(s0, periode)
            if gardes and s0 <= gardes[-1][1]:
                gardes[-1][1] = max(gardes[-1][1], s1)
            else:
                gardes.append([s0, s1])

        def point(s: float) -> tuple:
            rang = bisect_right(abscisses, s)
            if rang >= len(ligne):
                return ligne[-1]
            a, b = ligne[rang - 1], ligne[rang]
            t = (s - abscisses[rang - 1]) / (abscisses[rang] - abscisses[rang - 1])
            return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])) if t else a

        if ferme and gardes == [[0.0, abscisses[-1]]]:      # contour resté entier : il se referme, avec son coin
            cmds += [('L' if rang else 'M', *p) for rang, p in enumerate(pts)] + [('Z',)]
            continue
        morceaux = [[point(s0)] + ligne[bisect_right(abscisses, s0):bisect_left(abscisses, s1)] + [point(s1)]
                    for s0, s1 in gardes]
        if ferme and not periode and len(gardes) > 1 and gardes[0][0] == 0.0 and gardes[-1][1] == abscisses[-1]:
            # Le contour passe par son point de départ sans s'y arrêter : ses deux bouts font une seule ligne, coin compris.
            morceaux[0] = morceaux.pop() + morceaux[0][1:]
        for morceau in morceaux:
            cmds += [('L' if rang else 'M', *p) for rang, p in enumerate(morceau)]
    return cmds


def geometrie(balise: str, attributs: dict, mesure, plafond: int) -> tuple:
    """(commandes d'une forme dans son repère, True si sa géométrie a été lue sans erreur).

    `mesure(nom, axe, defaut)` lit un attribut de longueur ; l'axe (0 horizontal, 1 vertical,
    2 rayon) dit à quoi se rapporte un pourcentage.
    """
    if balise == 'path':
        return lire_chemin(attributs.get('d', ''), plafond)
    if balise == 'rect':
        x, y, l, h = mesure('x', 0, 0.0), mesure('y', 1, 0.0), mesure('width', 0, 0.0), mesure('height', 1, 0.0)
        rx, ry = mesure('rx', 0, None), mesure('ry', 1, None)
        if l <= 0 or h <= 0:
            return [], True
        rx, ry = (ry if rx is None else rx), (rx if ry is None else ry)
        rx, ry = min(max(rx or 0.0, 0.0), l / 2), min(max(ry or 0.0, 0.0), h / 2)
        if rx <= 0 or ry <= 0:
            return rect(x, y, l, h).cmds, True
        # Coins elliptiques : `rect` ne connaît que les coins ronds, on le dessine dans un repère où ils le sont.
        k = rx / ry
        return transformer_affine(rect(x, y * k, l, h * k, rx).cmds, (1.0, 0.0, 0.0, 1 / k, 0.0, 0.0)), True
    if balise in ('circle', 'ellipse'):
        rx, ry = (mesure('r', 2, 0.0),) * 2 if balise == 'circle' else (mesure('rx', 0, 0.0), mesure('ry', 1, 0.0))
        if rx <= 0 or ry <= 0:
            return [], True
        return ellipse(mesure('cx', 0, 0.0), mesure('cy', 1, 0.0), rx, ry).cmds, True
    if balise == 'line':
        return [('M', mesure('x1', 0, 0.0), mesure('y1', 1, 0.0)), ('L', mesure('x2', 0, 0.0), mesure('y2', 1, 0.0))], True
    v, complet = nombres(attributs.get('points', ''))       # polyline ou polygon
    if len(v) // 2 > plafond:
        raise Refus('trop de segments dans les chemins du SVG')
    cmds = [('L' if i else 'M', v[i], v[i + 1]) for i in range(0, len(v) - 1, 2)]
    if balise == 'polygon' and cmds:
        cmds.append(('Z',))
    return cmds, complet and len(v) % 2 == 0

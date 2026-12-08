# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Tracé matriciel des formes avec Pillow : remplissage, trait, tirets, dégradés.

Pillow ne lisse pas ses polygones : tout est dessiné sur une toile agrandie que
l'appelant réduit ensuite par moyenne. Repère : comme le viewBox « -0.5 -0.5 … »
de draw.io, l'unité u tombe au pixel u + 0,5.
"""
from __future__ import annotations

import math

from PIL import Image, ImageChops, ImageDraw

from .geometrie_plane import aire
from .scene import Degrade, Forme, aplatir, appliquer, arrondi

PERIODES_MAX = 100_000          # répétitions du motif de tirets le long d'un tracé
CORPS_MIN, CORPS_MAX = 0.5, 16384   # tailles de police dessinées, en pixels de la toile
PAS_COURBE = 0.5                # longueur des segments d'une courbe aplatie, en unités
LIMITE_ONGLET = 10.0            # stroke-miterlimit des exports de draw.io
COUDE_MINIMAL = 0.25            # sinus de l'angle sous lequel un coin arrondi suffit
NIVEAUX = 254                   # étendue utile des rampes de Pillow, lues entre deux pixels
DEPARTAGE = 1e-6                # décalage de lecture d'une rampe, en niveaux (voir tuile_degrade)


def decouper(pts: list, motif: tuple) -> list:
    """Découpe une polyligne en tirets ; `motif` alterne longueurs pleines et vides."""
    if not motif or any(v <= 0 for v in motif):
        return [pts]
    motif = motif * 2 if len(motif) % 2 else motif
    # Un motif infime devant le tracé ne se distingue plus d'un trait plein, et le découper n'en finirait pas.
    if sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) > PERIODES_MAX * sum(motif):
        return [pts]
    morceaux, courant, rang, reste, plein = [], [pts[0]], 0, motif[0], True
    for a, b in zip(pts, pts[1:]):
        longueur, pos = math.dist(a, b), 0.0
        while longueur - pos > reste:
            pos += reste
            p = (a[0] + (b[0] - a[0]) * pos / longueur, a[1] + (b[1] - a[1]) * pos / longueur)
            if plein:
                morceaux.append(courant + [p])
            courant = [p]
            plein = not plein
            rang = (rang + 1) % len(motif)
            reste = motif[rang]
        reste -= longueur - pos
        if plein:
            courant.append(b)
    if plein and len(courant) > 1:
        morceaux.append(courant)
    return morceaux


class _Dessin(ImageDraw.ImageDraw):
    """Dessin dont les traits et les secteurs tombent au pixel entier INFÉRIEUR.

    Pillow tronque vers zéro, y compris les coordonnées qu'il calcule lui-même pour arrondir les
    coins d'un trait épais : au-dessus ou à gauche de l'image, ils se décaleraient d'un pixel, et
    une bande ne se raccorderait pas à la suivante."""

    def line(self, xy, *args, **kwargs) -> None:
        super().line(_au_plancher(xy), *args, **kwargs)

    def pieslice(self, xy, *args, **kwargs) -> None:
        super().pieslice(_au_plancher(xy), *args, **kwargs)


def _au_plancher(pts) -> list:
    return [(math.floor(x), math.floor(y)) for x, y in pts]


class Peintre:
    """Dessine sur une image dont le coin est décalé de (dx, dy) pixels dans la toile.

    Les encres `fond` et `trait` sont des valeurs de l'image visée : un triplet RVB
    pour la toile, 255 pour un masque.
    """

    def __init__(self, image, k: float, dx: float = 0.0, dy: float = 0.0):
        self.image, self.k, self.dx, self.dy = image, k, dx, dy
        self.dessin = _Dessin(image)

    def bord(self, x: float, y: float) -> tuple:
        """Coordonnée continue : 0 est le bord gauche du premier pixel."""
        return ((x + 0.5) * self.k - self.dx, (y + 0.5) * self.k - self.dy)

    def _contours(self, f: Forme) -> list:
        """Contours de la forme, aplatis et transformés, en pixels de la toile ENTIÈRE (0 est le centre
        de son premier pixel) : liste de (points, fermé). Tirets, onglets et bouts s'y calculent, pour
        qu'un tracé ne dépende ni de la bande ni du calque qui le dessine."""
        m = f.transformation.matrice() if f.transformation else None
        return [([((x + 0.5) * self.k - 0.5, (y + 0.5) * self.k - 0.5)
                  for x, y in (appliquer(m, p) if m else p for p in pts)], ferme)
                for pts, ferme in aplatir(f.cmds, PAS_COURBE)]

    def polylignes(self, f: Forme) -> list:
        """Les mêmes contours, en pixels de cette image."""
        return [([(x - self.dx, y - self.dy) for x, y in pts], ferme) for pts, ferme in self._contours(f)]

    def _pixels(self, pts) -> list:
        """Pixels de cette image où tombent des points de la toile entière, à l'entier inférieur.

        Le décalage entier se retranche APRÈS l'arrondi : le même point donne le même pixel de l'image
        finale dans toutes les bandes. Pillow, lui, tronque vers zéro : une forme qui dépasse en haut ou
        à gauche s'y dessinerait décalée."""
        ex, ey = math.floor(self.dx), math.floor(self.dy)
        return [(x - ex, y - ey) for x, y in _au_plancher((x - (self.dx - ex), y - (self.dy - ey)) for x, y in pts)]

    def forme(self, f: Forme, fond, trait) -> None:
        sous = self._contours(f)
        if fond is not None:
            self._remplir([pts for pts, _ in sous if len(pts) > 2], fond, f.regle)
        if trait is not None:
            self._tracer(sous, f, trait)

    def _remplir(self, polygones: list, fond, regle: str) -> None:
        if len(polygones) == 1:
            self.dessin.polygon(self._pixels(polygones[0]), fill=fond)
            return
        if not polygones:
            return
        # Plusieurs contours : un masque applique la règle de remplissage du SVG.
        pixels = [self._pixels(pts) for pts in polygones]
        xs = [p[0] for pts in pixels for p in pts]
        ys = [p[1] for pts in pixels for p in pts]
        x0, y0 = min(xs), min(ys)
        taille = (max(xs) - x0 + 1, max(ys) - y0 + 1)
        couches = []
        for pts, entiers in zip(polygones, pixels):
            couche = Image.new('L', taille, 0)
            ImageDraw.Draw(couche).polygon([(x - x0, y - y0) for x, y in entiers], fill=1)
            couches.append((couche, aire(pts) >= 0))
        if regle == 'evenodd':          # pair-impair : parité du nombre de contours
            total = Image.new('L', taille, 0)
            for couche, _ in couches:
                total = ImageChops.add(total, couche)
            masque = total.point(lambda v: 255 if v % 2 else 0)
        else:                           # non nul : les contours de sens opposés se retranchent
            sens = [Image.new('L', taille, 0), Image.new('L', taille, 0)]
            for couche, direct in couches:
                sens[direct] = ImageChops.add(sens[direct], couche)
            masque = ImageChops.difference(*sens).point(lambda v: 255 if v else 0)
        self.image.paste(fond, (x0, y0), masque)

    def _tracer(self, sous: list, f: Forme, trait) -> None:
        largeur = max(1, round(f.epaisseur * self.k))
        tirets = tuple(v * self.k for v in f.tirets) if f.tirets else None
        for pts, ferme in sous:
            if tirets:
                morceaux = decouper(pts + [pts[0]] if ferme else pts, tirets)
            else:
                # Un contour fermé repasse par son deuxième point : le coin de fermeture est joint.
                morceaux = [pts + [pts[0]] + pts[1:2] if ferme else pts]
            for morceau in morceaux:
                self.dessin.line(self._pixels(morceau), fill=trait, width=largeur, joint='curve')
                if f.jointure == 'miter':
                    self._onglets(morceau, trait, largeur / 2)
                if f.bout != 'butt' and (tirets or not ferme):
                    self._bouts(morceau, f.bout, trait, largeur)

    def _onglets(self, pts: list, trait, demi: float) -> None:
        """Coins pointus du SVG (jonction en onglet) : Pillow ne sait faire que des coins arrondis."""
        for a, s, b in zip(pts, pts[1:], pts[2:]):
            ux, uy, vx, vy = s[0] - a[0], s[1] - a[1], b[0] - s[0], b[1] - s[1]
            lu, lv = math.hypot(ux, uy), math.hypot(vx, vy)
            if not lu or not lv:
                continue
            ux, uy, vx, vy = ux / lu, uy / lu, vx / lv, vy / lv
            sinus, cosinus = ux * vy - uy * vx, ux * vx + uy * vy
            # Pointe de l'onglet à demi / cos(φ/2) du sommet ; au-delà de la limite, le SVG l'abat.
            if abs(sinus) < COUDE_MINIMAL or (1 + cosinus) / 2 < 1 / LIMITE_ONGLET ** 2:
                continue
            g = -demi if sinus > 0 else demi        # côté extérieur du virage
            p1 = (s[0] - g * uy, s[1] + g * ux)
            p2 = (s[0] - g * vy, s[1] + g * vx)
            pointe = (s[0] - g * (uy + vy) / (1 + cosinus), s[1] + g * (ux + vx) / (1 + cosinus))
            self.dessin.polygon(self._pixels([s, p1, pointe, p2]), fill=trait)

    def _bouts(self, pts: list, bout: str, trait, largeur: int) -> None:
        """Extrémités rondes ou carrées : Pillow coupe ses traits au ras du dernier point."""
        demi = largeur / 2
        for fin, avant in ((pts[0], pts[1]), (pts[-1], pts[-2])):
            if bout == 'round':
                self.dessin.ellipse(self._pixels([(fin[0] - demi, fin[1] - demi), (fin[0] + demi, fin[1] + demi)]), fill=trait)
                continue
            longueur = math.dist(fin, avant)
            if longueur:
                ux, uy = (fin[0] - avant[0]) / longueur, (fin[1] - avant[1]) / longueur
                self.dessin.line(self._pixels([fin, (fin[0] + ux * demi, fin[1] + uy * demi)]), fill=trait, width=largeur)

    def bloc(self, bloc, fond, mesureur, couleur, bordure=None) -> None:
        """Texte déjà mis en page, à l'endroit ; `couleur` traduit une couleur de la scène en encre."""
        if (fond is not None or bordure is not None) and bloc.lignes:
            x0, y0 = self.bord(bloc.x, bloc.y)
            x1, y1 = self.bord(bloc.x + bloc.largeur, bloc.y + bloc.hauteur)
            self.dessin.rectangle([arrondi(x0), arrondi(y0), arrondi(x1) - 1, arrondi(y1) - 1], fill=fond,
                                  outline=bordure, width=max(1, round(self.k)))
        for ligne in bloc.lignes:
            for f in ligne.fragments:
                if not CORPS_MIN <= f.police.taille * self.k <= CORPS_MAX:
                    continue            # invisible, ou démesuré pour le moteur de polices
                police = mesureur.charger(f.police, f.police.taille * self.k)
                x, y = self.bord(f.x, ligne.base)
                self.dessin.text((x, y), f.texte, font=police, fill=couleur(f.couleur), anchor='ls')
                if f.souligne:
                    ep = max(1, round(f.police.taille * self.k / 14))
                    ys = y + f.police.taille * self.k * 0.12
                    self.dessin.line([(x, ys), (x + f.largeur * self.k, ys)], fill=couleur(f.couleur), width=ep)


def _table(arrets: tuple, t_bas: float, t_haut: float, rvb) -> list:
    """Quatre tables de 256 valeurs (R, V, B, opacité) : la couleur du dégradé pour chaque niveau."""
    points = [(p, (*rvb(c), round(a * 255))) for p, c, a in sorted(arrets, key=lambda arret: arret[0])]
    tables = [[], [], [], []]
    for niveau in range(256):
        t = t_bas + (t_haut - t_bas) * min(niveau, NIVEAUX) / NIVEAUX
        avant = max((pt for pt in points if pt[0] <= t), key=lambda pt: pt[0], default=points[0])
        apres = min((pt for pt in points if pt[0] >= t), key=lambda pt: pt[0], default=points[-1])
        part = 0.0 if apres[0] == avant[0] else (t - avant[0]) / (apres[0] - avant[0])
        for canal in range(4):
            tables[canal].append(round(avant[1][canal] + (apres[1][canal] - avant[1][canal]) * part))
    return tables


def tuile_degrade(taille: tuple, d: Degrade, vers_pixel, rvb, etendue: tuple | None = None):
    """Image RVBA de `taille` pixels remplie du dégradé ; `vers_pixel` place un point de la scène dans la tuile.

    `etendue` : (x0, y0, x1, y1) de la forme entière dans le repère de la tuile, quand celle-ci n'en
    montre qu'une partie ; la rampe se règle dessus, pour ne pas dépendre de la partie montrée.

    Pillow TRONQUE le niveau qu'il lit dans la rampe. Or ce niveau tombe souvent sur un entier exact
    (le milieu d'un dégradé de hauteur impaire vaut 127) : selon la tuile, donc selon la bande, l'erreur
    d'arrondi du calcul le faisait basculer d'un cran. DEPARTAGE l'écarte de l'entier, toujours du même côté.
    """
    largeur, hauteur = taille
    x0, y0, x1, y1 = etendue or (0, 0, largeur, hauteur)
    coins = [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]
    (x1, y1), (x2, y2) = vers_pixel(d.x1, d.y1), vers_pixel(d.x2, d.y2)
    if d.rayon is None:
        dx, dy = x2 - x1, y2 - y1
        norme = dx * dx + dy * dy or 1.0
        valeurs = [((x - x1) * dx + (y - y1) * dy) / norme for x, y in coins]
        t_bas, t_haut = min(0.0, *valeurs), max(1.0, *valeurs)
        e = NIVEAUX / (t_haut - t_bas) / norme  # niveau de gris = rang de la ligne lue dans la rampe
        niveaux = Image.linear_gradient('L').transform(
            taille, Image.AFFINE,
            (0, 0, 128, e * dx, e * dy, 0.5 + DEPARTAGE - e * (x1 * dx + y1 * dy) - NIVEAUX * t_bas / (t_haut - t_bas)),
            resample=Image.BILINEAR)
    else:
        # Axes de l'ellipse du dégradé, en pixels ; (u, v) = position dans le cercle unité.
        ax, ay = vers_pixel(d.x1 + d.rayon, d.y1)
        bx, by = vers_pixel(d.x1, d.y1 + (d.rayon_y or d.rayon))
        ax, ay, bx, by = ax - x1, ay - y1, bx - x1, by - y1
        det = ax * by - ay * bx or 1e-9
        ua, ub, va, vb = by / det, -bx / det, -ay / det, ax / det
        t_haut = max(1.0, *(math.hypot(ua * (x - x1) + ub * (y - y1), va * (x - x1) + vb * (y - y1)) for x, y in coins))
        e = NIVEAUX / math.sqrt(2) / t_haut     # la rampe radiale de Pillow vaut √2 × la distance au centre
        niveaux = Image.radial_gradient('L').transform(
            taille, Image.AFFINE,
            (e * ua, e * ub, 128.5 + DEPARTAGE - e * (ua * x1 + ub * y1),
             e * va, e * vb, 128.5 + DEPARTAGE - e * (va * x1 + vb * y1)),
            resample=Image.BILINEAR)
        t_bas = 0.0
    return Image.merge('RGBA', [niveaux.point(table) for table in _table(d.arrets, t_bas, t_haut, rvb)])

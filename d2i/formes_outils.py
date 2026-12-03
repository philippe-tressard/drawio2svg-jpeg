# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Outils de portage des formes de draw.io : lectures de style, canevas de dessin, peintres hérités.

Les formes de draw.io dessinent sur un canevas (mxAbstractCanvas2D). `Canevas` en reproduit les
opérations et produit des `Forme` : une forme portée se relit alors ligne à ligne contre sa source.
"""
from __future__ import annotations

import math

from .scene import arc_en_courbes, chemin, contour, degrade_de_boite, ellipse, rect
from .styles import ARC_LIGNE, FACTEUR_ARRONDI, valeur

# mxCloud.redrawPath, en parts de la largeur et de la hauteur : départ puis six courbes cubiques.
NUAGE_DEPART = (0.25, 0.25)
NUAGE_COURBES = (((0.05, 0.25), (0, 0.5), (0.16, 0.55)), ((0, 0.66), (0.18, 0.9), (0.31, 0.8)),
                 ((0.4, 1), (0.7, 1), (0.8, 0.8)), ((1, 0.8), (1, 0.6), (0.875, 0.5)),
                 ((1, 0.3), (0.8, 0.1), (0.625, 0.2)), ((0.5, 0.05), (0.3, 0.05), (0.25, 0.25)))



def couleur(s, cle, defaut=None):
    """Couleur lue par mxUtils.getValue : absente ou « none », elle vaut `defaut`."""
    if s.get(cle) in (None, 'none'):
        return defaut
    c = s.couleur(cle, defaut)
    return c.lower() if c else c


def est_arrondie(s) -> bool:
    """mxShape.isRounded."""
    return valeur(s, 'rounded', 0) == 1


def rayon_coins(s) -> float:
    """Rayon des coins d'un contour arrondi par mxShape.addPoints."""
    return s.nb('arcSize', ARC_LIGNE) / 2


def arrondi_relatif(s, l, h) -> float:
    """Rayon d'un rectangle arrondi quand arcSize est un pourcentage du petit côté."""
    f = s.nb('arcSize', FACTEUR_ARRONDI * 100) / 100
    return min(l * f, h * f)


def rayon_rectangle(s, l, h) -> float:
    """mxShape.getArcSize."""
    if valeur(s, 'absoluteArcSize', 0) == 1:
        return min(l / 2, h / 2, s.nb('arcSize', ARC_LIGNE) / 2)
    return arrondi_relatif(s, l, h)


def borne(s, cle, defaut, maximum=1.0) -> float:
    """Style numérique ramené entre 0 et `maximum`."""
    return max(0.0, min(maximum, s.nb(cle, defaut)))


def retrait(s, l, relatif, fixe, part_fixe=1.0, part_relative=1.0) -> float:
    """Style « size » des polygones : absolu si fixedSize, sinon part de la largeur."""
    if valeur(s, 'fixedSize', 0) != 0:
        return borne(s, 'size', fixe, l * part_fixe)
    return l * borne(s, 'size', relatif, part_relative)


class Canevas:
    """Canevas de draw.io réduit aux opérations qu'emploient les formes.

    Chaque remplissage ou tracé ajoute une Forme à `formes`. La translation et la peinture
    (fond, trait, épaisseur, tirets…) persistent d'une Forme à la suivante, comme dans la source.
    `p` reste la peinture de la cellule : this.fill, this.stroke et this.strokewidth.
    """

    def __init__(self, p: dict, style):
        self.p = p
        self.etat = dict(p)
        self.formes = []
        self.dx = self.dy = 0.0
        self._style = style
        self._pointille = p.get('tirets') is not None
        self._motif_fixe = valeur(style, 'fixDash', 0) == 1
        self._tirets_a_jour = True
        self.debut()

    # -- chemin ------------------------------------------------------------------------------
    def translater(self, dx, dy):
        self.dx += dx
        self.dy += dy

    def debut(self):
        """c.begin : nouveau chemin ; le point courant revient à l'origine."""
        self._cmds, self._x, self._y, self._noeud = [], 0.0, 0.0, None

    def _op(self, op, *xy):
        self._cmds.append((op, *[v + (self.dy if i % 2 else self.dx) for i, v in enumerate(xy)]))
        if xy:
            self._x, self._y = xy[-2], xy[-1]

    def aller(self, x, y):
        self._op('M', x, y)

    def ligne(self, x, y):
        self._op('L', x, y)

    def quad(self, x1, y1, x, y):
        self._op('Q', x1, y1, x, y)

    def courbe(self, x1, y1, x2, y2, x, y):
        self._op('C', x1, y1, x2, y2, x, y)

    def fermer(self):
        self._op('Z')

    def arc(self, rx, ry, angle, grand, sens, x, y):
        """c.arcTo : arc elliptique depuis le point courant."""
        for cmd in arc_en_courbes(self._x, self._y, rx, ry, angle, grand, sens, x, y):
            self._op(*cmd)

    def segment(self, x1, y1, x2, y2):
        self.aller(x1, y1)
        self.ligne(x2, y2)

    def points(self, pts, arrondi_=False, rayon=0.0, ferme=False, exclus=()):
        """mxShape.addPoints."""
        for cmd in contour(pts, arrondi_, rayon, ferme, exclus):
            self._op(*cmd)

    def rect(self, x, y, l, h, rayon=0.0):
        """c.rect et c.roundrect."""
        x, y = x + self.dx, y + self.dy
        self._noeud = lambda k: rect(x, y, l, h, rayon, **k)

    def ellipse(self, x, y, l, h):
        cx, cy = x + self.dx + l / 2, y + self.dy + h / 2
        self._noeud = lambda k: ellipse(cx, cy, l / 2, h / 2, **k)

    # -- peinture ----------------------------------------------------------------------------
    def fond(self, teinte):
        self.etat['fond'] = None if teinte in (None, 'none') else teinte.lower()

    def trait(self, teinte):
        self.etat['trait'] = None if teinte in (None, 'none') else teinte.lower()

    def epaisseur(self, v):
        self.etat['epaisseur'] = v
        self._tirets_a_jour = False

    def pointille(self, actif):
        """c.setDashed(valeur) : le motif suit alors l'épaisseur du trait."""
        self._pointille, self._motif_fixe, self._tirets_a_jour = bool(actif), False, False

    def opacite_fond(self, v):
        self.etat['opacite_fond'] = v

    def bout(self, v):
        self.etat['bout'] = 'butt' if v == 'flat' else v

    def _tirets(self):
        if not self._pointille:
            return None
        return self._style.tirets(1.0 if self._motif_fixe else self.etat['epaisseur'])

    def _peindre(self, rempli, trace):
        k = dict(self.etat)
        if not self._tirets_a_jour:
            k['tirets'] = self._tirets()
        if not rempli:
            k['fond'] = None
        if not trace:
            k['trait'] = None
        # Comme mxSvgCanvas2D.addNode : ni chemin vide, ni nœud sans fond ni trait.
        if k['fond'] is None and k['trait'] is None:
            return
        if self._noeud is not None:
            self.formes.append(self._noeud(k))
        elif self._cmds:
            self.formes.append(chemin(self._cmds, **k))

    def remplir_tracer(self):
        self._peindre(True, True)

    def remplir(self):
        self._peindre(True, False)

    def tracer(self):
        self._peindre(False, True)

    def filet(self, x1, y1, x2, y2):
        """Segment tracé seul : begin, moveTo, lineTo, stroke."""
        self.debut()
        self.segment(x1, y1, x2, y2)
        self.tracer()


# -- adaptateurs : du paintVertexShape de la source à l'interface des formes -----------------

def forme(peindre):
    """Adapte `peindre(cv, s, x, y, l, h)`, port d'un paintVertexShape."""
    def dessiner(c, b, p, journal):
        cv = Canevas(p, c.style)
        peindre(cv, c.style, *b)
        return cv.formes
    return dessiner


def acteur(tracer):
    """mxActor.paintVertexShape : un contour `tracer(cv, s, l, h)`, rempli et tracé."""
    def peindre(cv, s, x, y, l, h):
        cv.translater(x, y)
        tracer(cv, s, l, h)
        cv.remplir_tracer()
    return forme(peindre)


def cylindre(tracer):
    """mxCylinder.paintVertexShape : `tracer(cv, s, l, h, avant)` donne l'arrière-plan, rempli
    et tracé, puis l'avant-plan, tracé seul."""
    def peindre(cv, s, x, y, l, h):
        cv.translater(x, y)
        tracer(cv, s, l, h, False)
        cv.remplir_tracer()
        cv.debut()
        tracer(cv, s, l, h, True)
        cv.tracer()
    return forme(peindre)


def contour_arrondissable(cv, s, pts, ferme=True, exclus=()):
    """Contour dont les coins s'arrondissent si rounded=1, sauf ceux d'indice exclu."""
    cv.points(pts, est_arrondie(s), rayon_coins(s), ferme, exclus)


def polygone(sommets, arrondissable=True):
    """Acteur polygonal : `sommets(s, l, h)` rend les points du contour."""
    def tracer(cv, s, l, h):
        if arrondissable:
            contour_arrondissable(cv, s, sommets(s, l, h))
        else:
            cv.points(sommets(s, l, h), ferme=True)
    return acteur(tracer)


# -- peintres hérités : mxRectangleShape, mxEllipse, mxRhombus ------------------------------

def fond_rectangle(cv, s, x, y, l, h):
    """mxRectangleShape.paintBackground."""
    cv.rect(x, y, l, h, rayon_rectangle(s, l, h) if est_arrondie(s) else 0.0)
    cv.remplir_tracer()


VERRE = ((0.0, '#ffffff', 0.9), (1.0, '#ffffff', 0.1))     # voile de mxShape.paintGlassEffect


def verre(cv, s, x, y, l, h):
    """mxShape.paintGlassEffect : voile blanc qui s'estompe, sur le haut d'une forme remplie."""
    if valeur(s, 'glass', 0) != 1 or cv.p['fond'] is None:
        return
    ep = cv.p['epaisseur']
    d = math.ceil(ep / 2)
    x, y = x + cv.dx, y + cv.dy
    gauche, droite, haut, bas = x - d, x + l + d, y - d, y + h * 0.4
    creux = ('Q', x + l * 0.5, y + h * 0.7, droite, bas)
    if est_arrondie(s):
        arc = rayon_rectangle(s, l + ep, h + ep) + 2 * d
        cmds = [('M', gauche + arc, haut), ('Q', gauche, haut, gauche, haut + arc), ('L', gauche, bas), creux,
                ('L', droite, haut + arc), ('Q', droite, haut, droite - arc, haut), ('Z',)]
    else:
        cmds = [('M', gauche, haut), ('L', gauche, bas), creux, ('L', droite, haut), ('Z',)]
    # Le dégradé couvre la boîte du tracé, dont le creux descend à 0,55 h.
    cv.formes.append(chemin(cmds, fond=VERRE[0][1], degrade=degrade_de_boite((gauche, haut, droite, y + h * 0.55),
                                                                           VERRE, 'south')))


def avant_plan_rectangle(cv, s, x, y, l, h):
    """mxRectangleShape.paintForeground : pied (footerSize), puis effet verre."""
    _pied_rectangle(cv, s, x, y, l, h)
    verre(cv, s, x, y, l, h)


def _pied_rectangle(cv, s, x, y, l, h):
    pied = min(h, max(0.0, s.nb('footerSize', 0)))
    if pied <= 0:
        return
    teinte = couleur(s, 'footerColor', cv.p['trait'])
    r = rayon_rectangle(s, l, h) if est_arrondie(s) else 0.0
    rr = min(l / 2, r)
    if teinte is not None:
        cv.fond(teinte)
        cv.trait(teinte)
    cv.debut()
    if pied >= r:
        cv.aller(x, y + h - pied)
        cv.ligne(x, y + h - r)
        cv.quad(x, y + h, x + rr, y + h)
        cv.ligne(x + l - rr, y + h)
        cv.quad(x + l, y + h, x + l, y + h - r)
        cv.ligne(x + l, y + h - pied)
    else:       # pied pris dans les coins : on suit la bordure depuis son intersection
        t = 1 - math.sqrt(pied / r)
        px, bx = rr * t * t, rr * t
        cv.aller(x + px, y + h - pied)
        cv.quad(x + bx, y + h, x + rr, y + h)
        cv.ligne(x + l - rr, y + h)
        cv.quad(x + l - bx, y + h, x + l - px, y + h - pied)
    cv.fermer()
    if teinte is not None:
        cv.remplir_tracer()
    else:
        cv.tracer()


def fond_ellipse(cv, s, x, y, l, h):
    """mxEllipse.paintVertexShape : ellipse, puis disque central (centerRadius). Sans effet verre."""
    cv.ellipse(x, y, l, h)
    cv.remplir_tracer()
    r = min(max(0.0, s.nb('centerRadius', 0)), l / 2, h / 2)
    teinte = couleur(s, 'centerColor', cv.p['trait'])
    if r > 0 and teinte is not None:
        cv.fond(teinte)
        cv.ellipse(x + l / 2 - r, y + h / 2 - r, 2 * r, 2 * r)
        if valeur(s, 'centerStroke', 0) == 1 and cv.p['trait'] is not None:
            cv.trait(cv.p['trait'])
            cv.remplir_tracer()
        else:
            cv.remplir()


def sommets_losange(x, y, l, h) -> list:
    return [(x + l / 2, y), (x + l, y + h / 2), (x + l / 2, y + h), (x, y + h / 2)]


def fond_losange(cv, s, x, y, l, h):
    """mxRhombus.paintVertexShape, avec le double contour (double=1) de Shapes.js. Sans effet verre."""
    marges = [0.0]
    if valeur(s, 'double') == 1:
        marges.append(max(2, cv.p['epaisseur'] + 1) * 2 + s.nb('margin', 0))
    for m in marges:
        if m == 0 or (l - 2 * m > 0 and h - 2 * m > 0):
            cv.debut()
            contour_arrondissable(cv, s, sommets_losange(x + m, y + m, l - 2 * m, h - 2 * m))
            cv.remplir_tracer()


# -- contours courbes (addCurvedPath de Shapes.js) -------------------------------------------

@forme
def _rectangle(cv, s, x, y, l, h):
    fond_rectangle(cv, s, x, y, l, h)
    avant_plan_rectangle(cv, s, x, y, l, h)


# Les trois formes élémentaires de mxGraph : le registre des sommets (formes.py) et les formes qui en
# incluent d'autres (formes_diverses.py) prennent les mêmes.
ELEMENTAIRES = {'rectangle': _rectangle, 'ellipse': forme(fond_ellipse), 'rhombus': forme(fond_losange)}


def _polaire(q, u, v) -> tuple:
    """Forme polaire d'une quadratique : son point en t si u = v = t, sinon le point de contrôle
    de sa partie comprise entre u et v."""
    a, b = (1 - u) * (1 - v), u * (1 - v) + v * (1 - u)
    return (a * q['p0'][0] + b * q['c'][0] + u * v * q['p1'][0],
            a * q['p0'][1] + b * q['c'][1] + u * v * q['p1'][1])


def contour_courbe(cv, s, x0, y0, segments):
    """Contour fermé partant de (x0, y0), fait de droites (x, y) et de quadratiques (cx, cy, x, y).

    Si rounded=1, les coins entre segments de tangentes non parallèles sont remplacés par une
    cubique qui garde ces tangentes ; l'arrondi est borné à la moitié de chaque segment.
    """
    rayon = rayon_coins(s)
    if not est_arrondie(s) or not rayon > 0:
        cv.aller(x0, y0)
        for sg in segments:
            (cv.ligne if len(sg) == 2 else cv.quad)(*sg)
        cv.fermer()
        return
    if tuple(segments[-1][-2:]) != (x0, y0):
        segments = [*segments, (x0, y0)]
    # Tout devient quadratique : une droite a son point de contrôle en son milieu.
    courbes, p = [], (x0, y0)
    for sg in segments:
        pe, droite = (sg[-2], sg[-1]), len(sg) == 2
        courbes.append({'p0': p, 'p1': pe, 'droite': droite, 'coin': False, 't0': 0.0, 't1': 0.0,
                        'c': ((p[0] + pe[0]) / 2, (p[1] + pe[1]) / 2) if droite else (sg[0], sg[1])})
        p = pe
    n = len(courbes)
    for i, q0 in enumerate(courbes):        # coins, et paramètres où ils sont coupés
        q1 = courbes[(i + 1) % n]
        dx0, dy0 = q0['p1'][0] - q0['c'][0], q0['p1'][1] - q0['c'][1]
        dx1, dy1 = q1['c'][0] - q1['p0'][0], q1['c'][1] - q1['p0'][1]
        d0, d1 = math.sqrt(dx0 * dx0 + dy0 * dy0), math.sqrt(dx1 * dx1 + dy1 * dy1)
        if abs(dx0 * dy1 - dy0 * dx1) > 1e-6 * d0 * d1:
            q0['coin'] = True
            q0['t1'] = min(0.5, rayon / max(1, 2 * d0))
            q1['t0'] = min(0.5, rayon / max(1, 2 * d1))
    cv.aller(*_polaire(courbes[0], courbes[0]['t0'], courbes[0]['t0']))
    for i, q0 in enumerate(courbes):
        t = 1 - q0['t1']
        pe = _polaire(q0, t, t)
        if q0['droite']:
            cv.ligne(*pe)
        else:
            cv.quad(*_polaire(q0, q0['t0'], t), *pe)
        if q0['coin']:
            q1 = courbes[(i + 1) % n]
            pn = _polaire(q1, q1['t0'], q1['t0'])
            c0, c1 = _polaire(q0, t, 1), _polaire(q1, 0, q1['t0'])
            cv.courbe(pe[0] + (c0[0] - pe[0]) * 4 / 3, pe[1] + (c0[1] - pe[1]) * 4 / 3,
                      pn[0] + (c1[0] - pn[0]) * 4 / 3, pn[1] + (c1[1] - pn[1]) * 4 / 3, *pn)
    cv.fermer()

# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Formes diverses de Shapes.js (accolade, cote, rectangle partiel, sourire…) et formes composées
d'autres formes : ext (double cadre et symboles) et umlLifeline (tête de participant)."""
from __future__ import annotations

from . import formes_base, formes_flux, formes_uml, formes_volumes
from .formes_outils import (ELEMENTAIRES, Canevas, acteur, avant_plan_rectangle, borne, contour_arrondissable,
                            couleur, fond_rectangle, forme, rayon_rectangle, valeur)

COULEUR_TRAITS_SOURIRE = '#666666'      # SmileyFaceShape.prototype.featureColor


@acteur
def _accolade(cv, s, l, h):
    cv.fond(None)
    t = l * borne(s, 'size', 0.5)
    contour_arrondissable(cv, s, [(l, 0), (t, 0), (t, h / 2), (0, h / 2), (t, h / 2), (t, h), (l, h)],
                          ferme=False)


@forme
def _cote(cv, s, x, y, l, h):
    """dimension : deux traits de rappel et une ligne de cote à deux flèches."""
    e = cv.p['epaisseur'] / 2
    fleche = 10 + 2 * e
    cy = y + h - fleche / 2
    for bord, sens in ((x, 1), (x + l, -1)):
        cv.segment(bord, y, bord, y + h)
        cv.segment(bord + sens * e, cy, bord + sens * (e + fleche), cy - fleche / 2)
        cv.segment(bord + sens * e, cy, bord + sens * (e + fleche), cy + fleche / 2)
        if sens > 0:
            cv.segment(x + e, cy, x + l - e, cy)
    cv.tracer()


@forme
def _rectangle_partiel(cv, s, x, y, l, h):
    """partialRectangle : fond plein, côtés tracés selon top, right, bottom et left."""
    cv.trait(None)
    cv.rect(x, y, l, h)
    cv.remplir()
    cv.trait(cv.p['trait'])
    cv.bout('square')
    cotes = [valeur(s, cle, 1) == 1 for cle in ('top', 'right', 'bottom', 'left')]
    coins = [(x + l, y), (x + l, y + h), (x, y + h), (x, y)]
    cv.debut()
    cv.aller(x, y)
    for i, (visible, coin) in enumerate(zip(cotes, coins)):
        if visible:
            cv.ligne(*coin)
        elif i < 3:
            cv.aller(*coin)
    if any(cotes):      # sans côté, la source écrit un chemin sans aucun trait
        cv.tracer()


@forme
def _transparent(cv, s, x, y, l, h):
    """transparent : rectangle sans fond ni trait, qui ne sert qu'à capter les clics."""
    cv.fond(None)
    cv.rect(x, y, l, h)
    cv.remplir()


@forme
def _point_de_passage(cv, s, x, y, l, h):
    """waypoint : pastille de la couleur du trait (le rectangle de capture des clics est omis)."""
    cv.fond(cv.p['trait'])
    t = max(0.0, s.nb('size', 6) - 2) + 2 * cv.p['epaisseur']
    cv.ellipse(x + (l - t) * 0.5, y + (h - t) * 0.5, t, t)
    cv.remplir()


@forme
def _sourire(cv, s, x, y, l, h):
    humeur = valeur(s, 'smileyType', 'happy')
    teinte = couleur(s, 'smileyFeatureColor', COULEUR_TRAITS_SOURIRE)
    cv.translater(x, y)
    r = min(l, h) / 2
    cv.ellipse(l / 2 - r, h / 2 - r, r * 2, r * 2)
    cv.remplir_tracer()
    u = min(l, h) / 30
    cx, cy = l / 2, h / 2
    cv.fond(teinte)
    cv.trait(teinte)
    cv.epaisseur(2 * u)
    for cote in (-1, 1):                                # yeux
        cv.ellipse(cx + cote * 5 * u - 1.5 * u, cy - 5 * u - 1.5 * u, 3 * u, 3 * u)
        cv.remplir_tracer()
    cv.epaisseur(1 * u)
    cv.fond('#000000')
    if humeur in ('happy', 'sad'):                      # bouche : croissant plein
        sens, my = (1, cy + 2 * u) if humeur == 'happy' else (-1, cy + 7 * u)
        cv.debut()
        cv.aller(cx + sens * 7.5 * u, my)
        cv.arc(7.5 * u, 7.5 * u, 0, 1, 1, cx - sens * 7.5 * u, my)
        cv.ligne(cx - sens * 6.818 * u, my)
        cv.arc(6.818 * u, 6.818 * u, 0, 1, 0, cx + sens * 6.818 * u, my)
        cv.fermer()
        cv.remplir_tracer()
    else:
        cv.filet(cx - 5 * u, cy + 7 * u, cx + 5 * u, cy + 7 * u)


_SIMPLES = {'curlyBracket': _accolade, 'dimension': _cote, 'partialRectangle': _rectangle_partiel,
            'transparent': _transparent, 'waypoint': _point_de_passage, 'smileyFace': _sourire}

# Formes qu'une autre forme peut inclure (symboles de ext, participant de umlLifeline). Rectangle,
# ellipse et losange n'y figurent que pour cet usage : leur forme de sommet est dans formes.py.
_INCLUSES = {**ELEMENTAIRES,
             **formes_base.FORMES, **formes_volumes.FORMES, **formes_flux.FORMES, **formes_uml.FORMES,
             **_SIMPLES}


def _etendue(c, b, p, journal):
    """ext : rectangle, double cadre (double=1) et symboles symbol0, symbol1…

    Un symbole est dessiné avec la peinture et le style de la cellule ; la source, elle, le peint
    sans fond, trait ni arrondi propres (objet nu). Seules les formes de `_INCLUSES` sont connues.
    """
    x, y, l, h = b
    s = c.style
    cv = Canevas(p, s)
    fond_rectangle(cv, s, x, y, l, h)
    if valeur(s, 'double') == 1:
        marge = max(2, p['epaisseur'] + 1) + s.nb('margin', 0)
        x, y, l, h = x + marge, y + marge, l - 2 * marge, h - 2 * marge
        if l > 0 and h > 0:
            fond_rectangle(cv, s, x, y, l, h)
    cv.pointille(False)
    peinture = dict(p, tirets=None)
    n = 0
    while f'symbol{n}' in s:
        prefixe = f'symbol{n}'
        dessiner = _INCLUSES.get(s[prefixe])
        if dessiner is None:
            journal.avertir(f'ext : symbole « {s[prefixe]} » non rendu (cellule {c.id})')
        else:
            largeur, hauteur = s.nb(prefixe + 'Width', 0), s.nb(prefixe + 'Height', 0)
            ecart = s.nb(prefixe + 'Spacing', 0)
            ecart_v = s.nb(prefixe + 'VSpacing', 0) or ecart
            if valeur(s, prefixe + 'ArcSpacing') is not None:
                arc = rayon_rectangle(s, l + p['epaisseur'], h + p['epaisseur']) * s.nb(prefixe + 'ArcSpacing', 0)
                ecart, ecart_v = ecart + arc, ecart_v + arc
            alignement, vertical = s.get(prefixe + 'Align'), s.get(prefixe + 'VerticalAlign')
            x2 = x + {'center': (l - largeur) / 2, 'right': l - largeur - ecart}.get(alignement, ecart)
            y2 = y + {'middle': (h - hauteur) / 2, 'bottom': h - hauteur - ecart_v}.get(vertical, ecart_v)
            cv.formes += dessiner(c, (x2, y2, largeur, hauteur), peinture, journal)
        n += 1
    avant_plan_rectangle(cv, s, x, y, l, h)     # comme la source : dans le cadre intérieur si double
    return cv.formes


def _ligne_de_vie(c, b, p, journal):
    """umlLifeline : tête (rectangle ou forme « participant »), répétée au pied si lifelineMirror,
    puis ligne de vie. La copie du libellé au pied n'est pas rendue."""
    x, y, l, h = b
    s = c.style
    cv = Canevas(p, s)
    miroir = valeur(s, 'lifelineMirror', 0) == 1
    tete = borne(s, 'size', 40, h / 2 if miroir else h)
    boites = [(x, y, l, tete)] + ([(x, y + h - tete, l, tete)] if miroir else [])
    participant = valeur(s, 'participant')
    if participant is None:
        for boite in boites:
            fond_rectangle(cv, s, *boite)
    elif participant in _INCLUSES:
        for boite in boites:
            cv.formes += _INCLUSES[participant](c, boite, p, journal)
    elif participant != 'umlLifeline':
        journal.avertir(f'umlLifeline : participant « {participant} » non rendu (cellule {c.id})')
    fin = h - tete if miroir else h
    if tete < fin:
        cv.pointille(valeur(s, 'lifelineDashed', 1) == 1)
        teinte = couleur(s, 'lifelineColor')
        if teinte is not None:
            cv.trait(teinte)
        cv.filet(x + l / 2, y + tete, x + l / 2, y + fin)
    if participant is None:
        avant_plan_rectangle(cv, s, x, y, l, min(h, tete))
        if miroir:
            avant_plan_rectangle(cv, s, x, y + h - tete, l, tete)
    if miroir:
        journal.avertir(f'umlLifeline : libellé non répété au pied (lifelineMirror, cellule {c.id})')
    return cv.formes


FORMES = {**_SIMPLES, 'ext': _etendue, 'umlLifeline': _ligne_de_vie}

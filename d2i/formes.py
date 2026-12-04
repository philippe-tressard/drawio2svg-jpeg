# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0 AND LicenseRef-drawio-formes
"""Formes des sommets : registre des formes portées, image, enveloppe, gabarits, et leur habillage."""
from __future__ import annotations

import base64
import binascii

from . import formes_base, formes_couloir, formes_diverses, formes_flux, formes_uml, formes_volumes
from .effets import boite_de_dessin, habiller
from .formes_outils import ELEMENTAIRES, Canevas, avant_plan_rectangle, fond_rectangle
from .gabarits import bibliotheque
from .modele import sans_pourcents, tranches
from .scene import Forme, Groupe, ImageScene, chemin, rect
from .styles import Style

COTE_IMAGE = 24         # mxConstants.DEFAULT_IMAGESIZE : image d'une étiquette
COTE_ICONE_AWS = 25     # côté de l'icône d'un groupe AWS, en haut à gauche (défaut de grIconSize)
MIME_IMAGE = {'svg': 'image/svg+xml', 'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg',
              'gif': 'image/gif'}     # type d'une image de la bibliothèque, d'après son extension


def _minuscule(couleur: str | None) -> str | None:
    return couleur.lower() if couleur else None


def peinture(s: Style) -> dict:
    """Remplissage, trait, épaisseur et tirets communs à toutes les formes."""
    ep = s.nb('strokeWidth', 1)
    return {'fond': _minuscule(s.couleur('fillColor')), 'trait': _minuscule(s.couleur('strokeColor')),
            'epaisseur': ep, 'tirets': s.tirets(ep) if s.vrai('dashed') else None,
            'bout': {'round': 'round', 'square': 'square'}.get(s.get('linecap'), 'butt'),
            'jointure': {'round': 'round', 'bevel': 'bevel'}.get(s.get('linejoin'), 'miter')}


def donnees_image(uri: str) -> tuple:
    """(octets, type MIME) d'une URI data: de draw.io (« ;base64 » y est sous-entendu)."""
    entete, _, corps = uri.partition(',')
    mime = entete[5:].split(';')[0].lower()
    try:
        if '%' in corps:        # par morceaux : d'un bloc, le décodage coûterait vingt fois la taille de l'image
            corps = b''.join(sans_pourcents(tranches(corps.encode('utf-8'))))
        return base64.b64decode(corps, validate=True), mime
    except (binascii.Error, ValueError):
        return None, mime


def _source_image(c, journal) -> tuple:
    """(octets, type MIME) de l'image du style, embarquée ou tirée de la bibliothèque ; (None, None) sinon."""
    source = c.style.get('image', '')
    donnees = mime = None
    if source.startswith('data:image/'):
        donnees, mime = donnees_image(source)
        if not donnees:
            journal.avertir(f'image embarquée illisible (cellule {c.id})')
    elif source.startswith('img/'):
        # Image fournie par draw.io : lue dans la copie locale de sa bibliothèque, jamais sur le réseau.
        donnees, mime = bibliotheque().fichier(source), MIME_IMAGE.get(source.rpartition('.')[2].lower())
        if not (donnees and mime):
            journal.avertir(f'image absente de la bibliothèque, ou de type inconnu : {source[:80]}')
    elif source:
        # Ni lecture de fichier local ni accès réseau : une image externe n'est jamais chargée.
        journal.avertir(f'image externe non reprise : {source[:80]}')
    return (donnees, mime) if donnees and mime else (None, None)


def _image(c, b, p, journal):
    x, y, l, h = b
    s = c.style
    formes = []
    arriere, bord = s.couleur('imageBackground'), s.couleur('imageBorder')
    if arriere:
        formes.append(rect(x, y, l, h, fond=arriere.lower()))
    donnees, mime = _source_image(c, journal)
    if donnees:
        formes.append(ImageScene(x, y, l, h, donnees, mime, s.get('imageAspect', '1') != '0'))
    if bord:
        formes.append(rect(x, y, l, h, trait=bord.lower()))
    return formes


def _etiquette(c, b, p, journal):
    """mxLabel : rectangle, image du style calée dans la boîte (imageAlign, imageVerticalAlign), avant-plan."""
    x, y, l, h = b
    s = c.style
    cv = Canevas(p, s)
    fond_rectangle(cv, s, x, y, l, h)
    donnees, mime = _source_image(c, journal)
    if donnees:
        large, haut = s.nb('imageWidth', COTE_IMAGE), s.nb('imageHeight', COTE_IMAGE)
        marge = s.nb('spacing', 2) + 5
        ix = x + {'center': (l - large) / 2, 'right': l - large - marge}.get(s.get('imageAlign'), marge)
        iy = y + {'top': marge, 'bottom': h - haut - marge}.get(s.get('imageVerticalAlign'), (h - haut) / 2)
        cv.formes.append(ImageScene(ix, iy, large, haut, donnees, mime, False))
    if s.get('indicatorShape') or s.get('indicatorImage'):
        journal.avertir('indicateur d\'étiquette (indicatorShape, indicatorImage) non rendu')
    avant_plan_rectangle(cv, s, x, y, l, h)
    return cv.formes


def _enveloppe(c, b, p, journal):
    x, y, l, h = b
    return [chemin([('M', x, y), ('L', x + l, y), ('L', x + l, y + h), ('L', x, y + h), ('Z',)], **p),
            chemin([('M', x, y), ('L', x + l / 2, y + h / 2), ('L', x + l, y)], **dict(p, fond=None))]


def _fleche(c, b, p, journal):
    """mxgraph.arrows2.arrow : flèche pleine avec encoche à la base."""
    x, y, l, h = b
    s = c.style
    dy = h * 0.5 * max(0.0, min(1.0, s.nb('dy', 0.6)))
    dx = max(0.0, min(l, s.nb('dx', 40)))
    encoche = max(0.0, min(l, s.nb('notch', 0)))
    return [chemin([('M', x, y + dy), ('L', x + l - dx, y + dy), ('L', x + l - dx, y),
                    ('L', x + l, y + h / 2), ('L', x + l - dx, y + h), ('L', x + l - dx, y + h - dy),
                    ('L', x, y + h - dy), ('L', x + encoche, y + h / 2), ('Z',)], **p)]


def _groupe_aws(c, b, p, journal):
    """mxgraph.aws4.group : cadre, puis gabarit `grIcon` rempli à la couleur du trait.

    Port de mxShapeAws4Group.paintVertexShape (shapes/mxAWS4.js).
    """
    x, y, l, h = b
    s = c.style
    cadre = p if s.nb('grStroke', 1) == 1 else dict(p, trait=None)
    formes = [chemin([('M', x, y), ('L', x + l, y), ('L', x + l, y + h), ('L', x, y + h), ('Z',)], **cadre)]
    nom = s.get('grIcon', '')
    icone = bibliotheque().gabarit(nom)
    if icone is None:
        if nom:
            journal.avertir(f'icône de groupe « {nom} » absente de la bibliothèque de gabarits')
        return formes
    cote = s.nb('grIconSize', COTE_ICONE_AWS)
    # Comme draw.io, l'icône se calcule à l'origine puis se translate : ses arcs y gagnent les mêmes arrondis.
    dessin = icone.dessiner((0.0, 0.0, cote, cote), s,
                            dict(p, fond=_minuscule(s.couleur('strokeColor', '#000000')), trait=None), (x, y))
    # draw.io remplit l'icône avec l'opacité du TRAIT ; `habiller` multipliera par celle du fond.
    opacite_fond = s.nb('fillOpacity', 100)
    for f in dessin if opacite_fond else ():
        if isinstance(f, Forme):
            f.opacite_fond *= s.nb('strokeOpacity', 100) / opacite_fond
    return formes + dessin


FORMES = {**formes_base.FORMES, **formes_volumes.FORMES, **formes_flux.FORMES, **formes_uml.FORMES,
          **formes_diverses.FORMES, **formes_couloir.FORMES,
          **ELEMENTAIRES, 'label': _etiquette,
          'image': _image, 'message': _enveloppe,
          'mxgraph.arrows2.arrow': _fleche, 'mxgraph.aws4.group': _groupe_aws}


def est_gabarit(s) -> bool:
    """La forme du style est-elle tirée d'une bibliothèque de gabarits ?"""
    nom = s.get('shape', 'rectangle')
    return nom not in FORMES and bibliotheque().gabarit(nom) is not None


def boite_utile(c) -> tuple:
    """Boîte réellement occupée par la forme : celle de la cellule."""
    return c.boite


def dessiner_sommet(c, journal) -> list:
    """Éléments de scène de la forme d'un sommet (sans son libellé)."""
    s = c.style
    nom = s.get('shape', 'rectangle')
    p = peinture(s)
    gabarit = est_gabarit(s)
    boite = boite_de_dessin(c, gabarit)
    if nom in FORMES:
        formes = FORMES[nom](c, boite, p, journal)
    elif gabarit:
        formes = bibliotheque().gabarit(nom).dessiner(boite, s, p)
    else:
        journal.avertir(f'forme « {nom} » inconnue : rectangle à la place')
        formes = ELEMENTAIRES['rectangle'](c, boite, p, journal)
    # Un élément sans fond ni trait (groupe, par exemple) n'est pas écrit.
    formes = [f for f in formes if not isinstance(f, Forme) or f.fond or f.trait]
    habiller(c, formes, gabarit)
    signalements = bibliotheque().signalements
    while signalements:             # ce que la bibliothèque n'a pas pu lire ou rendre
        journal.avertir(signalements.pop(0))
    if formes and s.vrai('shadow'):
        return [Groupe(elements=formes, ombre=True)]
    return formes

# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Comparaison de deux images matricielles de même taille (Pillow).

Deux moteurs de rendu différents ne donnent jamais les mêmes pixels : lissage et
tracé des lettres diffèrent. On mesure donc deux choses, sur les seuls pixels
« encrés » (non blancs dans l'une ou l'autre image, sinon le fond gonfle le score) :
- l'écart strict, pixel à pixel ;
- l'écart à 1 px près : un pixel est « expliqué » si sa valeur tient dans la plage
  des 9 pixels voisins de l'autre image. Ce qui reste est une vraie différence de
  dessin (forme absente, déplacée, d'une autre couleur), pas du lissage.
Une part globale noie un défaut local (un bloc entier manquant pèse 1 à 2 % de
l'image) : on relève donc aussi le pavé le plus touché.
"""
from __future__ import annotations

from PIL import Image, ImageChops, ImageFilter, ImageStat

SEUIL_BLANC = 250       # en dessous, sur un canal au moins, le pixel est encré
SEUIL_VISIBLE = 32      # écart de niveau (sur 255) au-delà duquel une différence se voit
PAVE = 48               # côté, en pixels, des pavés du critère local


def _maximum(image):
    """Canal le plus fort de chaque pixel."""
    r, g, b = image.split()
    return ImageChops.lighter(ImageChops.lighter(r, g), b)


def _encre(image):
    r, g, b = image.split()
    return ImageChops.darker(ImageChops.darker(r, g), b).point(lambda v: 255 if v < SEUIL_BLANC else 0)


def _inexplique(a, b):
    """Part de `a` qui sort de la plage des voisins de `b`, canal par canal."""
    au_dessus = ImageChops.subtract(a, b.filter(ImageFilter.MaxFilter(3)))
    en_dessous = ImageChops.subtract(b.filter(ImageFilter.MinFilter(3)), a)
    return _maximum(ImageChops.lighter(au_dessus, en_dessous))


def _part(masque, zone, compte: float) -> float:
    """Part des pixels de `zone` allumés dans `masque`."""
    return ImageStat.Stat(masque, zone).sum[0] / 255 / compte if compte else 0.0


def _pire_pave(masque) -> tuple:
    """Part de pixels allumés du pavé le plus touché, et son coin haut gauche."""
    reduit = masque.reduce(PAVE)        # moyenne par pavé, bords incomplets compris
    valeurs = reduit.tobytes()
    rang = max(range(len(valeurs)), key=valeurs.__getitem__)
    return valeurs[rang] / 255, (rang % reduit.width * PAVE, rang // reduit.width * PAVE)


def mesurer(a, b) -> dict:
    """Écarts entre deux images RVB de même taille."""
    zone = ImageChops.lighter(_encre(a), _encre(b))
    compte = ImageStat.Stat(zone).sum[0] / 255
    strict = _maximum(ImageChops.difference(a, b))
    tolerant = ImageChops.lighter(_inexplique(a, b), _inexplique(b, a))
    visible = tolerant.point(lambda v: 255 if v > SEUIL_VISIBLE else 0)
    return {
        'pixels': a.width * a.height, 'pixels_encres': int(compte),
        'ecart_moyen_global': ImageStat.Stat(strict).mean[0],
        'ecart_moyen_encre': ImageStat.Stat(strict, zone).mean[0] if compte else 0.0,
        'part_stricte': _part(strict.point(lambda v: 255 if v > SEUIL_VISIBLE else 0), zone, compte),
        'part_inexpliquee': _part(visible, zone, compte),
        'pire_pave': _pire_pave(visible),
        'carte': visible,
    }


def comparer_jpeg(obtenu: str, reference: str, carte: str | None = None) -> dict:
    """Mesures, ou {'inconnu': raison} quand la comparaison ne peut pas se faire."""
    try:
        a, b = (Image.open(chemin, formats=('JPEG', 'PNG')).convert('RGB') for chemin in (reference, obtenu))
    except OSError as e:
        return {'inconnu': f'image illisible : {e}'}
    if a.size != b.size:
        return {'inconnu': f'tailles différentes : référence {a.size[0]} × {a.size[1]}, '
                           f'obtenu {b.size[0]} × {b.size[1]}'}
    mesures = mesurer(a, b)
    # Repère : ce que donnerait une page blanche, c'est-à-dire aucun dessin du tout.
    mesures['repere_page_blanche'] = mesurer(a, Image.new('RGB', a.size, (255, 255, 255)))['part_inexpliquee']
    if carte:
        fond = a.convert('L').point(lambda v: 160 + v * 95 // 255).convert('RGB')
        fond.paste(Image.new('RGB', a.size, (220, 0, 0)), mask=mesures['carte'])
        fond.save(carte)
    del mesures['carte']
    return mesures

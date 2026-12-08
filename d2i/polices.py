# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Polices locales : résolution d'une famille en fichier, mesures et chargement.

Seule dépendance : Pillow (FreeType embarqué). Les polices sont celles du poste.
draw.io demande « Helvetica » ; sous Windows (d'où viennent ses exports usuels),
c'est Arial qui est servie : Arial est donc essayée en premier.
"""
from __future__ import annotations

import os

from PIL import ImageFont

from .scene import Police

DOSSIERS = ['/System/Library/Fonts/Supplemental', '/System/Library/Fonts', '/Library/Fonts',
            os.path.expanduser('~/Library/Fonts'), '/usr/share/fonts', '/usr/local/share/fonts',
            os.path.expanduser('~/.fonts'), os.path.expanduser('~/.local/share/fonts'),
            os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts')]
if os.environ.get('LOCALAPPDATA'):      # polices installées pour l'utilisateur seul, sous Windows
    DOSSIERS.append(os.path.join(os.environ['LOCALAPPDATA'], 'Microsoft', 'Windows', 'Fonts'))

# Candidats par famille générique et par (gras, italique), du plus fidèle au moins fidèle.
GENERIQUES = {
    'sans': {(False, False): ['arial.ttf', 'liberationsans-regular.ttf', 'dejavusans.ttf', 'helvetica.ttc'],
             (True, False): ['arial bold.ttf', 'arialbd.ttf', 'liberationsans-bold.ttf', 'dejavusans-bold.ttf'],
             (False, True): ['arial italic.ttf', 'ariali.ttf', 'liberationsans-italic.ttf', 'dejavusans-oblique.ttf'],
             (True, True): ['arial bold italic.ttf', 'arialbi.ttf', 'liberationsans-bolditalic.ttf',
                            'dejavusans-boldoblique.ttf']},
    'mono': {(False, False): ['courier new.ttf', 'cour.ttf', 'liberationmono-regular.ttf', 'dejavusansmono.ttf'],
             (True, False): ['courier new bold.ttf', 'courbd.ttf', 'liberationmono-bold.ttf',
                             'dejavusansmono-bold.ttf'],
             (False, True): ['courier new italic.ttf', 'couri.ttf', 'liberationmono-italic.ttf',
                             'dejavusansmono-oblique.ttf'],
             (True, True): ['courier new bold italic.ttf', 'courbi.ttf', 'liberationmono-bolditalic.ttf',
                            'dejavusansmono-boldoblique.ttf']},
    'serif': {(False, False): ['times new roman.ttf', 'times.ttf', 'liberationserif-regular.ttf', 'dejavuserif.ttf'],
              (True, False): ['times new roman bold.ttf', 'timesbd.ttf', 'liberationserif-bold.ttf',
                              'dejavuserif-bold.ttf'],
              (False, True): ['times new roman italic.ttf', 'timesi.ttf', 'liberationserif-italic.ttf',
                              'dejavuserif-italic.ttf'],
              (True, True): ['times new roman bold italic.ttf', 'timesbi.ttf', 'liberationserif-bolditalic.ttf',
                             'dejavuserif-bolditalic.ttf']},
}
_SUFFIXES = {(False, False): ['{n}.ttf'], (True, False): ['{n} bold.ttf', '{n}bd.ttf'],
             (False, True): ['{n} italic.ttf', '{n}i.ttf'], (True, True): ['{n} bold italic.ttf', '{n}bi.ttf']}


def _generique(famille: str) -> str:
    f = famille.lower()
    if any(m in f for m in ('courier', 'mono', 'consolas')):
        return 'mono'
    if 'sans' not in f and any(m in f for m in ('times', 'serif', 'georgia', 'garamond')):
        return 'serif'
    return 'sans'


class Mesureur:
    """Mesure le texte en unités du diagramme, indépendamment de l'échelle de rendu."""

    REFERENCE = 200     # taille de mesure : les avances sont ensuite mises à l'échelle

    def __init__(self):
        self._index = None
        self._fichiers = {}
        self._chargees = {}
        self.substitutions = {}     # (famille, gras, italique) → fichier réellement utilisé

    def _trouver(self, noms) -> str | None:
        if self._index is None:
            self._index = {}
            for dossier in DOSSIERS:
                for racine, _, fichiers in os.walk(dossier):
                    for f in fichiers:
                        if f.lower().endswith(('.ttf', '.otf', '.ttc')):
                            self._index.setdefault(f.lower(), os.path.join(racine, f))
        return next((self._index[n] for n in noms if n in self._index), None)

    def fichier(self, police: Police) -> str | None:
        """Fichier de police pour cette famille et ce style ; None = police de secours de Pillow."""
        cle = (police.famille, police.gras, police.italique)
        if cle not in self._fichiers:
            style = (police.gras, police.italique)
            table = GENERIQUES[_generique(police.famille)]
            exacts = [s.format(n=police.famille.lower()) for s in _SUFFIXES[style]]
            # À défaut du style demandé, le romain de la même famille plutôt qu'une autre famille.
            trouve = self._trouver(exacts + table[style]) or self._trouver(table[(False, False)])
            self._fichiers[cle] = trouve
            self.substitutions[cle] = os.path.basename(trouve) if trouve else 'police de secours Pillow'
        return self._fichiers[cle]

    def charger(self, police: Police, taille_px: float):
        """Police Pillow à la taille demandée (en pixels de rendu)."""
        chemin = self.fichier(police)
        cle = (chemin, round(taille_px * 8))
        if cle not in self._chargees:
            self._chargees[cle] = (ImageFont.truetype(chemin, taille_px) if chemin
                                   else ImageFont.load_default(taille_px))
        return self._chargees[cle]

    def largeur(self, texte: str, police: Police) -> float:
        ref = self.charger(police, self.REFERENCE)
        return ref.getlength(texte) * police.taille / self.REFERENCE

    def metriques(self, police: Police) -> tuple:
        """(ascendante, descendante) en unités du diagramme."""
        asc, desc = self.charger(police, self.REFERENCE).getmetrics()
        k = police.taille / self.REFERENCE
        return asc * k, desc * k

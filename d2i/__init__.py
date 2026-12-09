# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Conversion locale d'un fichier draw.io en SVG et en JPEG (aucun service tiers).

Depuis un autre programme : `d2i.lire`, `d2i.lire_tout` et `d2i.convertir` — voir `d2i.conversion`.
"""

__version__ = '1.2.0'

from .conversion import ErreurSortie, Page, PageEcrite, Resultat, convertir, lire, lire_tout  # noqa: E402
from .modele import ErreurLecture  # noqa: E402

__all__ = ['ErreurLecture', 'ErreurSortie', 'Page', 'PageEcrite', 'Resultat', 'convertir', 'lire', 'lire_tout',
           '__version__']

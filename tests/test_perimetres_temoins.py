# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Périmètres : hexagonPerimeter et trianglePerimeter face à la transcription de leur source."""
from __future__ import annotations

import random

from commun import Bilan, CasDeTest
from temoins.sources_perimetres import HexagonPerimeter, TrianglePerimeter

from d2i.perimetres import perimetre
from d2i.styles import Style

TEMOINS = {'hexagonPerimeter': HexagonPerimeter, 'trianglePerimeter': TrianglePerimeter}
STYLES = ({}, {'direction': 'east'}, {'direction': 'south'}, {'direction': 'west'}, {'direction': 'north'})


def points_remarquables(boite) -> list:
    """Points qui tombent sur les cas particuliers de la source : axes, bords, quarts, sommets, rayons des sommets."""
    x, y, w, h = boite
    abscisses = [x - 50, x, x + w / 4, x + w / 2, x + 3 * w / 4, x + w, x + w + 50]
    ordonnees = [y - 50, y, y + h / 4, y + h / 2, y + 3 * h / 4, y + h, y + h + 50]
    pts = [(px, py) for px in abscisses for py in ordonnees]
    cx, cy = x + w / 2, y + h / 2
    for k in (0.5, 1, 2, 4):    # demi-droites issues du centre passant par les sommets des deux hexagones
        for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            pts += [(cx + sx * k * w / 4, cy + sy * k * h / 2), (cx + sx * k * w / 2, cy + sy * k * h / 4)]
    return pts


def comparer(bilan, alea, tirages: int) -> None:
    boites = [(40.0, 60.0, 160.0, 80.0), (0.0, 0.0, 80.0, 200.0), (10.0, 10.0, 100.0, 100.0), (3.0, 5.0, 37.0, 51.0),
              (-37.5, 12.25, 123.4, 77.7), (5.0, 7.0, 0.0, 30.0), (5.0, 7.0, 40.0, 0.0)]
    cas = [(b, p) for b in boites for p in points_remarquables(b)]
    for i in range(tirages):
        if i % 2:
            b = (alea.uniform(-300, 900), alea.uniform(-300, 900), alea.uniform(0.5, 400), alea.uniform(0.5, 400))
            cas.append((b, (alea.uniform(-600, 1500), alea.uniform(-600, 1500))))
        else:
            b = (float(alea.randint(-300, 900)), float(alea.randint(-300, 900)),
                 float(alea.randint(1, 400)), float(alea.randint(1, 400)))
            cas.append((b, (float(alea.randint(-600, 1500)), float(alea.randint(-600, 1500)))))
            cas.append((b, (b[0] + alea.randint(-2, 6) * b[2] / 4, b[1] + alea.randint(-2, 6) * b[3] / 4)))
    for nom, temoin in TEMOINS.items():
        for boite, suivant in cas:
            for style in STYLES:
                for orthogonal in (False, True):
                    attendu = temoin(boite, style, suivant, orthogonal)
                    obtenu = perimetre(nom, boite, Style(style), suivant, orthogonal)
                    bilan.verifier(obtenu is not None and abs(obtenu[0] - attendu[0]) <= 1e-9
                                   and abs(obtenu[1] - attendu[1]) <= 1e-9,
                                   f'{nom} {style} boîte={boite} suivant={suivant} orth={orthogonal} : {obtenu} ≠ {attendu}')


class PerimetresFaceAuxTemoins(CasDeTest):

    def test_hexagone_et_triangle(self):
        bilan = Bilan('Hexagone et triangle face à la transcription des sources')
        comparer(bilan, random.Random(20261203), 3000)
        self.conclure(bilan, au_moins=100_000)

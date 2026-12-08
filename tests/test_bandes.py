# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Le rendu matriciel par bandes doit donner, au pixel près, l'image rendue d'un seul tenant.

Chaque galerie de `exemples/` est rendue entière, puis par bandes de plus en plus fines : à
l'échelle 1, jusqu'à une rangée de pixels par bande (plus fin que n'importe quel trait) ; à
l'échelle 1,9, non entière, par bandes de 7 rangées (plus fines que les traits de 4 à 6 unités des
galeries) et de 64. Aucun écart n'est toléré, pas même d'un niveau sur 255.
"""
from __future__ import annotations

from commun import EXEMPLES, CasDeTest
from PIL import ImageChops

from d2i import sortie_jpeg
from d2i.composition import composer_scene
from d2i.modele import charger_tout
from d2i.polices import Mesureur

RANGEES_PAR_ECHELLE = {1.0: (1, 7, 64, 333), 1.9: (7, 64)}
GALERIES = sorted(EXEMPLES.glob('*.drawio'))


class RenduParBandes(CasDeTest):

    def comparer(self, chemin, echelle: float) -> None:
        mesureur = Mesureur()
        diagrammes = charger_tout(str(chemin))
        self.assertTrue(diagrammes, f'{chemin.name} : aucune page')
        for rang, diagramme in enumerate(diagrammes):
            scene = composer_scene(diagramme, mesureur)
            entiere = sortie_jpeg.rendre(scene, mesureur, echelle, 10 ** 12)
            self.assertLess(entiere.convert('L').getextrema()[0], 128, f'{chemin.name} page {rang} : image sans trait')
            for rangees in RANGEES_PAR_ECHELLE[echelle]:
                with self.subTest(page=rang, rangees=rangees):
                    # Une bande de `rangees` rangées de l'image : autant de pixels de la toile suréchantillonnée.
                    bandes = sortie_jpeg.rendre(scene, mesureur, echelle,
                                                rangees * entiere.width * sortie_jpeg.SURECHANTILLONNAGE ** 2)
                    self.assertEqual(bandes.size, entiere.size)
                    histogramme = ImageChops.difference(entiere, bandes).convert('L').histogram()
                    pire = max(niveau for niveau, nombre in enumerate(histogramme) if nombre)
                    self.assertEqual(pire, 0, f'{chemin.name} page {rang} {entiere.size}, échelle {echelle}, bandes de '
                                     f'{rangees} rangée(s) : {sum(histogramme[1:])} pixel(s) à {pire} niveau(x) près')

    def test_galeries_presentes(self):
        """Les tests de comparaison sont fabriqués à partir des galeries : sans galerie, rien ne serait vérifié."""
        self.assertGreaterEqual(len(GALERIES), 4, f'galeries attendues dans {EXEMPLES.name}/')


def _essai(chemin, echelle: float):
    return lambda self: self.comparer(chemin, echelle)


for _chemin in GALERIES:
    for _echelle in RANGEES_PAR_ECHELLE:
        setattr(RenduParBandes, f'test_{_chemin.stem}_echelle_{str(_echelle).replace(".", "_")}', _essai(_chemin, _echelle))

# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Lecture de SVG écrits à la main : avertissements de `complet.svg`, placement dans la boîte et
découpe des fonds qui débordent.

Ce sont les vérifications de l'essai d'origine qui ne demandent aucun moteur de rendu. Sa
comparaison pixel à pixel avec le rendu de WebKit (QuickLook, macOS seulement) n'est pas portée.
"""
from __future__ import annotations

from commun import DONNEES, Bilan, CasDeTest

from d2i.image_svg import lire_svg

COTE = 600
ATTENDUS_COMPLET = {
    'élément <foreignObject> ignoré',                           # la branche écartée du <switch>
    'opacité d’ensemble approchée : appliquée à chaque fond et à chaque trait',     # exacte ici : rien ne se recouvre
    'peinture introuvable ou non gérée : #absent',              # la couleur de repli est bien prise
}

# Placement dans la boîte : le même dessin sous plusieurs racines, lu avec puis sans proportions.
CORPS = ('<rect width="10" height="10" fill="#cfd8dc"/><circle cx="5" cy="5" r="4" fill="#e53935"/>'
         '<path d="M1 1L9 1L5 9z" fill="#1e88e5" fill-opacity=".7"/><rect x="-3" y="2" width="3" height="2" fill="#43a047"/>')
VARIANTES = [       # (nom, attributs de la racine, le dessin sort-il de la boîte : avec proportions, sans)
    ('viewBox et dimensions de mêmes proportions', 'width="100" height="100" viewBox="0 0 10 10"', False, True),
    ('proportions du viewBox et des dimensions différentes', 'width="100" height="50" viewBox="0 0 10 10"', False, False),
    ('les mêmes, alignées xMinYMin', 'width="100" height="50" viewBox="0 0 10 10" preserveAspectRatio="xMinYMin meet"', True, True),
    ('preserveAspectRatio="none" sur la racine', 'viewBox="0 0 10 10" preserveAspectRatio="none"', True, True),
    ('viewBox seul', 'viewBox="0 0 10 10"', False, True),
    ('dimensions sans viewBox', 'width="20" height="10"', True, True),
    ('xMaxYMid slice', 'width="40" height="10" viewBox="0 0 10 10" preserveAspectRatio="xMaxYMid slice"', True, True),
    ('ni viewBox ni dimensions', '', True, True),
]
BL, BH, PAS = 260, 64, 72

# Débordement : dans la boîte tout est gardé ; dehors, les fonds sont découpés, les traits dépassent.
INTERNE = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
           '<rect x="-30" y="-30" width="80" height="80" fill="#eceff1"/>'
           '<circle cx="19" cy="6" r="6" fill="#ffca28" stroke="#e65100" stroke-width="1.5"/>'
           '<path d="M-8 14 L6 8 L30 26" fill="none" stroke="#1565c0" stroke-width="3" stroke-linejoin="round"/>'
           '<path fill-rule="evenodd" fill="#2e7d32" fill-opacity=".6" d="M-500 12H7V500H-500z M2 14h3v3h-3z"/>'
           '<path d="M10 -4 V40" stroke="#6a1b9a" stroke-width="1" stroke-dasharray="2 1"/>'
           '<path d="M3 3h4v4h-4z M900 900h5v5h-5z" fill="#d50000"/>'
           # contour fermé qui part de l'intérieur et sort plus loin : son coin de départ doit rester un coin
           '<path d="M12 15H40V18H12Z" fill="none" stroke="#000" stroke-width="2"/></svg>')
BOITE = (200, 200, 200, 200)


class LectureDeSvg(CasDeTest):

    def test_avertissements_de_complet(self):
        formes, avertissements = lire_svg((DONNEES / 'complet.svg').read_bytes(), (0, 0, COTE, COTE))
        self.assertTrue(formes)
        self.assertEqual(set(avertissements), ATTENDUS_COMPLET)

    def test_debordement_signale_selon_le_placement(self):
        bilan = Bilan('Placement dans la boîte')
        for i, (nom, attributs, *deborde) in enumerate(VARIANTES):
            interne = f'<svg xmlns="http://www.w3.org/2000/svg" {attributs}>{CORPS}</svg>'
            for j, proportions in enumerate((True, False)):
                formes, avertissements = lire_svg(interne.encode(), (10 + j * 300, 10 + i * PAS, BL, BH), proportions)
                signale = any('déborde' in a for a in avertissements)
                bilan.verifier(signale == deborde[j], f'{nom}, proportions={proportions} : débordement '
                               f'{"signalé" if signale else "non signalé"}, {len(formes)} formes')
        self.conclure(bilan, au_moins=16)

    def test_fonds_decoupes_a_la_boite(self):
        formes, avertissements = lire_svg(INTERNE.encode(), BOITE)
        xs = [v for f in formes if f.fond for c in f.cmds for v in c[1::2]]
        ys = [v for f in formes if f.fond for c in f.cmds for v in c[2::2]]
        self.assertTrue(xs and ys, 'aucun fond lu')
        self.assertGreaterEqual(min(xs), BOITE[0])
        self.assertGreaterEqual(min(ys), BOITE[1])
        self.assertLessEqual(max(xs), BOITE[0] + BOITE[2])
        self.assertLessEqual(max(ys), BOITE[1] + BOITE[3])
        self.assertTrue(any('déborde' in a for a in avertissements), avertissements)

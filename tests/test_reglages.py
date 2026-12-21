# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Une valeur, un exemplaire (standards/02 §1) : les réglages par défaut, les bornes et les messages que
plusieurs fichiers recopiaient se lisent d'un seul endroit. Chaque essai compare les lieux qui les
emploient à cet exemplaire : un défaut modifié d'un côté seulement échoue ici.
"""
from __future__ import annotations

import contextlib
import importlib.util
import inspect
import io
import os
import sys
import unittest
from unittest import mock

from commun import RACINE, CasDeTest

import drawio2img
import drawio2img_service
from d2i import conversion, gabarits, peinture_svg, sortie_jpeg, sortie_svg

REGLAGES = {'texte': 'TEXTE_DEFAUT', 'theme': 'THEME_DEFAUT', 'echelle': 'ECHELLE_DEFAUT', 'qualite': 'QUALITE_DEFAUT'}


class DefautsDesReglages(CasDeTest):

    def attendu(self, nom: str):
        return getattr(conversion, REGLAGES[nom])

    def test_les_defauts_sont_admis(self):
        self.assertIn(conversion.TEXTE_DEFAUT, conversion.TEXTES)
        self.assertIn(conversion.THEME_DEFAUT, conversion.THEMES)
        self.assertTrue(1 <= conversion.QUALITE_DEFAUT <= conversion.QUALITE_MAX)
        conversion.verifier_reglages()      # sans argument : ses propres défauts sont admis

    def test_les_signatures_de_la_bibliotheque(self):
        for fonction in (conversion.verifier_reglages, conversion.convertir, conversion.Page.svg, conversion.Page.jpeg):
            for nom, parametre in inspect.signature(fonction).parameters.items():
                if nom in REGLAGES:
                    self.assertEqual(parametre.default, self.attendu(nom), f'{fonction.__qualname__}({nom})')

    def test_les_ecrivains_ne_portent_pas_de_defaut(self):
        """Ils reçoivent leur réglage de la conversion : un défaut de plus serait un exemplaire de plus."""
        for fonction in (sortie_jpeg.encoder_jpeg, sortie_jpeg.rendre, sortie_svg.texte_svg):
            for nom in REGLAGES:
                if nom in inspect.signature(fonction).parameters:
                    self.assertIs(inspect.signature(fonction).parameters[nom].default, inspect.Parameter.empty,
                                  f'{fonction.__qualname__}({nom})')

    def sortie_aide(self) -> tuple:
        with mock.patch.object(sys, 'argv', ['drawio2img', 'x.drawio']):
            args = drawio2img._arguments()
        sortie = io.StringIO()
        sans_couleur = {k: v for k, v in os.environ.items() if k != 'FORCE_COLOR'} | {'NO_COLOR': '1'}    # Python 3.14 colorise l'aide
        with mock.patch.object(sys, 'argv', ['drawio2img', '--help']), mock.patch.dict(os.environ, sans_couleur, clear=True), \
                contextlib.redirect_stdout(sortie), self.assertRaises(SystemExit):
            drawio2img._arguments()
        return args, ' '.join(sortie.getvalue().split())

    def test_la_commande(self):
        args, aide = self.sortie_aide()
        for nom in REGLAGES:
            self.assertEqual(getattr(args, nom), self.attendu(nom), nom)
        self.assertIn(f'de 1 à {conversion.QUALITE_MAX} (défaut : {conversion.QUALITE_DEFAUT})', aide)

    def test_le_service(self):
        for nom in REGLAGES:
            self.assertEqual(drawio2img_service.PARAMETRES[nom][2], self.attendu(nom), nom)

    def test_la_taille_maximale_du_telechargement_est_celle_que_le_convertisseur_lit(self):
        """`outils/` ne dépend pas de `d2i` à dessein (il s'exécute avant l'installation) : l'égalité se teste."""
        spec = importlib.util.spec_from_file_location('telecharger_bibliotheque', RACINE / 'outils' / 'telecharger_bibliotheque.py')
        outil = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(outil)
        self.assertEqual(outil.TAILLE_MAX, gabarits.TAILLE_MAX_FICHIER)


class TablesEtMessages(CasDeTest):

    def test_proprietes_svg_une_seule_table(self):
        self.assertEqual(set(peinture_svg.INITIAL), set(peinture_svg._LECTEURS))
        self.assertEqual(set(peinture_svg.INITIAL), set(peinture_svg.PROPRIETES_LUES))

    def test_un_message_un_exemplaire(self):
        message = 'référence externe ignorée'
        ecrit = {f.name: f.read_text(encoding='utf-8').count(message) for f in (RACINE / 'd2i').glob('*.py')}
        self.assertEqual({nom: n for nom, n in ecrit.items() if n}, {'chemin_svg.py': 1})


if __name__ == '__main__':
    unittest.main()

# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: MIT
"""L'usage en bibliothèque (`import d2i`), les emballages lus et le filet de sécurité.

Ce que ces tests tiennent : un programme appelant reçoit des valeurs et des exceptions, jamais un
affichage ni un arrêt ; l'exemple du README s'exécute tel qu'il est écrit ; le fichier d'entrée
n'est jamais écrasé ; un défaut du programme sur une cellule ou un écrivain laisse les autres
sorties, se dit, et rend la sortie « incomplète » — sauf en mode strict, où il remonte.
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
import threading
import unittest
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from unittest import mock

from commun import EXEMPLES, RACINE, CasDeTest, lancer_python

import d2i
from d2i import composition, conversion

EFFETS = EXEMPLES / 'effets.drawio'
SANS_STRICT = {k: v for k, v in os.environ.items() if k != composition.VARIABLE_STRICTE}


def _bloc_png(nature: bytes, valeur: bytes) -> bytes:
    return len(valeur).to_bytes(4, 'big') + nature + valeur + zlib.crc32(nature + valeur).to_bytes(4, 'big')


def png_porteur(xml: str, comprime: bool) -> bytes:
    """Un PNG réduit à ce que draw.io y lit : sa signature, puis le bloc de texte qui porte le diagramme."""
    texte = urllib.parse.quote(xml, safe='').encode('ascii')
    bloc = _bloc_png(b'zTXt', b'mxfile\0\0' + zlib.compress(texte)) if comprime else _bloc_png(b'tEXt', b'mxfile\0' + texte)
    return b'\x89PNG\r\n\x1a\n' + bloc + _bloc_png(b'IDAT', b'') + _bloc_png(b'IEND', b'')


def diagramme_imbrique(niveaux: int) -> bytes:
    """Des conteneurs emboîtés les uns dans les autres : la profondeur que la pile ordinaire ne tient pas."""
    cellules = ''.join(f'<mxCell id="n{i}" value="" style="rounded=0;" vertex="1" parent="{"1" if i == 0 else f"n{i - 1}"}">'
                       f'<mxGeometry x="1" y="1" width="{2 * (niveaux - i) + 40}" height="{2 * (niveaux - i) + 40}" as="geometry"/></mxCell>'
                       for i in range(niveaux))
    return (f'<mxfile><diagram name="P"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>{cellules}'
            '</root></mxGraphModel></diagram></mxfile>').encode('utf-8')


class EnBibliotheque(CasDeTest):
    def test_une_page_rend_svg_image_et_jpeg(self):
        page = d2i.lire(EFFETS)
        racine = ET.fromstring(page.svg())
        self.assertEqual(racine.tag.rpartition('}')[2], 'svg')
        self.assertEqual(racine.get('width'), f'{page.largeur}px')
        self.assertEqual(page.image().size, (page.largeur, page.hauteur))
        self.assertEqual(page.image(2).size, (2 * page.largeur, 2 * page.hauteur))
        self.assertEqual(page.jpeg()[:3], b'\xff\xd8\xff')
        self.assertEqual(page.erreurs, [])
        self.assertIn('<text', page.svg(texte='natif'))

    def test_le_contenu_vaut_le_chemin(self):
        self.assertEqual(d2i.lire(EFFETS.read_bytes(), nom='effets.drawio').svg(), d2i.lire(EFFETS).svg())

    def test_toutes_les_pages(self):
        pages = d2i.lire_tout(EFFETS)
        self.assertEqual([p.nom for p in pages], [d2i.lire(EFFETS).nom])

    def test_les_emballages_de_drawio_se_lisent(self):
        xml, attendu = EFFETS.read_text(encoding='utf-8'), d2i.lire(EFFETS).svg()
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" content="{html.escape(xml, quote=True)}"><rect/></svg>'
        for nom, contenu in (('texte.drawio.png', png_porteur(xml, False)), ('comprime.drawio.png', png_porteur(xml, True)),
                             ('export.drawio.svg', svg.encode('utf-8'))):
            with self.subTest(nom):
                self.assertEqual(d2i.lire(contenu, nom='effets.drawio').svg(), attendu)

    def test_une_entree_illisible_leve_une_erreur_qui_dit_quoi(self):
        dossier = self.dossier_temporaire()
        cas = (('absent.drawio', None, 'introuvable'), ('vide.drawio', b'', 'vide'),
               ('texte.drawio', b'pas du xml', 'XML illisible'), ('autre.xml', b'<a><b/></a>', 'aucun diagramme'),
               ('nue.png', b'\x89PNG\r\n\x1a\n' + _bloc_png(b'IDAT', b''), 'sans diagramme'),
               ('nue.svg', b'<svg xmlns="http://www.w3.org/2000/svg"/>', 'sans diagramme'))
        for nom, contenu, fragment in cas:
            with self.subTest(nom):
                if contenu is not None:
                    (dossier / nom).write_bytes(contenu)
                with self.assertRaises(d2i.ErreurLecture) as leve:
                    d2i.lire(dossier / nom)
                self.assertIn(fragment, str(leve.exception))
                self.assertIn(nom, str(leve.exception))
        with self.assertRaises(d2i.ErreurLecture) as leve:
            d2i.lire(dossier)
        self.assertIn('dossier', str(leve.exception))
        with self.assertRaises(d2i.ErreurLecture) as leve:
            d2i.lire(EFFETS, 2)
        self.assertIn('page 2 absente', str(leve.exception))

    def test_un_reglage_refuse_leve_valueerror(self):
        dossier = self.dossier_temporaire()
        for reglage in ({'page': 0}, {'page': True}, {'echelle': 0}, {'echelle': float('nan')}, {'echelle': 17},
                        {'qualite': 0}, {'qualite': 96}, {'qualite': 92.5}, {'formats': 'png'}, {'formats': ''},
                        {'texte': 'x'}, {'theme': 'sombre'}, {'bibliotheque': dossier / 'absente'}):
            with self.subTest(reglage):
                with self.assertRaises(ValueError):
                    d2i.convertir(EFFETS, dossier / 'sortie', **reglage)
        self.assertFalse((dossier / 'sortie').exists(), 'un réglage refusé ne doit rien écrire')

    def test_convertir_ecrit_et_rend_compte(self):
        dossier = self.dossier_temporaire()
        vues = []
        resultat = d2i.convertir(EFFETS, dossier, suivi=vues.append)
        self.assertTrue(resultat.complet)
        self.assertEqual([os.path.basename(f) for f in resultat.pages[0].fichiers], ['effets.svg', 'effets.jpg'])
        self.assertEqual(vues, resultat.pages)
        rapport = json.loads((dossier / 'effets.rapport.json').read_text(encoding='utf-8'))
        self.assertEqual(rapport, resultat.en_dict())
        self.assertEqual(rapport['pages'][0]['produits'], ['effets.svg', 'effets.jpg'])
        self.assertEqual(rapport['pages'][0]['erreurs'], [])

    def test_le_fichier_d_entree_n_est_jamais_ecrase(self):
        dossier = self.dossier_temporaire()
        xml = EFFETS.read_text(encoding='utf-8')
        emballe = f'<svg xmlns="http://www.w3.org/2000/svg" content="{html.escape(xml, quote=True)}"/>'.encode('utf-8')
        # Un export « .drawio.svg » : la sortie prend un autre nom.
        (dossier / 'schema.drawio.svg').write_bytes(emballe)
        resultat = d2i.convertir(dossier / 'schema.drawio.svg', dossier, formats='svg')
        self.assertTrue(resultat.complet)
        self.assertEqual((dossier / 'schema.drawio.svg').read_bytes(), emballe)
        self.assertTrue((dossier / 'schema.svg').is_file())
        # Le même contenu nommé « plan.svg » : la sortie porterait le nom de l'entrée, elle est refusée.
        (dossier / 'plan.svg').write_bytes(emballe)
        resultat = d2i.convertir(dossier / 'plan.svg', dossier, formats='svg')
        self.assertFalse(resultat.complet)
        self.assertIn('fichier d\'entrée', resultat.pages[0].erreurs[0])
        self.assertEqual((dossier / 'plan.svg').read_bytes(), emballe)

    def test_l_exemple_du_readme_s_execute(self):
        lisezmoi = (RACINE / 'README.md').read_text(encoding='utf-8')
        blocs = re.findall(r'```python\n(.*?)```', lisezmoi, re.S)
        self.assertTrue(blocs, 'le README ne montre plus d\'exemple Python')
        dossier = self.dossier_temporaire()
        (dossier / 'schema.drawio').write_bytes(EFFETS.read_bytes())
        for rang, bloc in enumerate(blocs, 1):
            with self.subTest(bloc=rang):
                r = lancer_python('-c', bloc, dossier=dossier)
                self.assertEqual(r.returncode, 0, r.stderr)


class FiletDeSecurite(CasDeTest):
    """Un défaut du programme ne doit ni emporter la page, ni passer inaperçu."""

    def _sommet_fautif(self):
        d_origine = composition.dessiner_sommet

        def dessiner(c, journal):
            if c.id == self.fautive:
                raise RuntimeError('défaut simulé')
            return d_origine(c, journal)
        return mock.patch.object(composition, 'dessiner_sommet', dessiner)

    def setUp(self):
        sommets = [c.id for c in d2i.lire(EFFETS)._diagramme.par_id.values() if c.sommet and c.boite and c.visible]
        self.assertGreater(len(sommets), 3)
        self.fautive, self.saine = sommets[1], sommets[2]

    def test_une_cellule_fautive_laisse_les_autres_et_se_dit(self):
        dossier = self.dossier_temporaire()
        with mock.patch.dict(os.environ, SANS_STRICT, clear=True), self._sommet_fautif():
            resultat = d2i.convertir(EFFETS, dossier)
        page = resultat.pages[0]
        self.assertFalse(resultat.complet)
        self.assertEqual(len(page.erreurs), 1)
        self.assertIn(self.fautive, page.erreurs[0])
        self.assertIn('défaut simulé', page.erreurs[0])
        svg = (dossier / 'effets.svg').read_text(encoding='utf-8')
        self.assertIn(f'data-cell-id="{self.saine}"', svg)
        self.assertEqual(len(page.fichiers), 2)

    def test_en_mode_strict_le_defaut_remonte(self):
        with mock.patch.dict(os.environ, {composition.VARIABLE_STRICTE: '1'}), self._sommet_fautif():
            with self.assertRaises(RuntimeError):
                d2i.lire(EFFETS).svg()

    def test_un_ecrivain_fautif_laisse_l_autre_sortie(self):
        dossier = self.dossier_temporaire()
        with mock.patch.dict(os.environ, SANS_STRICT, clear=True), \
                mock.patch.object(conversion, 'texte_svg', side_effect=RuntimeError('défaut simulé')):
            resultat = d2i.convertir(EFFETS, dossier)
        self.assertFalse(resultat.complet)
        self.assertEqual([os.path.basename(f) for f in resultat.pages[0].fichiers], ['effets.jpg'])
        self.assertIn('svg non produit', resultat.pages[0].erreurs[0])

    def test_les_reglages_du_processus_sont_rendus(self):
        limite, pile = sys.getrecursionlimit(), threading.stack_size()
        page = d2i.lire(diagramme_imbrique(conversion.PROFONDEUR_ORDINAIRE + 150))
        self.assertGreater(page._diagramme.profondeur, conversion.PROFONDEUR_ORDINAIRE)
        self.assertIn('<svg', page.svg())
        self.assertEqual((sys.getrecursionlimit(), threading.stack_size()), (limite, pile))

    def test_la_commande_ne_montre_jamais_de_trace(self):
        """Une erreur interne de la commande : un message, le code 3, pas de trace d'exécution."""
        lanceur = ('import sys, d2i.conversion as c, drawio2img\n'
                   'def casse(*a, **k): raise RuntimeError("défaut simulé")\n'
                   'drawio2img.convertir = casse\n'
                   'sys.argv = ["drawio2img", sys.argv[1]]\n'
                   'sys.exit(drawio2img.main())\n')
        r = lancer_python('-c', lanceur, str(EFFETS), strict=False)
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertIn('ERREUR interne', r.stderr)
        self.assertNotIn('Traceback', r.stderr)


if __name__ == '__main__':
    unittest.main()

# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Tous les gabarits de la bibliothèque de draw.io : décodage de chaque fichier du lot, dessin de
chaque gabarit dans une boîte 100 × 60, puis traversée de la chaîne complète (un seul .drawio qui
les contient tous, converti en SVG et en JPEG par le convertisseur lancé comme un utilisateur).

Ces tests demandent la bibliothèque de draw.io, qui n'est pas versionnée.
"""
from __future__ import annotations

import json
import math
from xml.sax.saxutils import quoteattr

from commun import CasDeTest, lancer_convertisseur, racine_svg
from gabarits_hostiles import BOITE, STYLE
from PIL import Image

from d2i import gabarits, scene
from d2i.formes import FORMES, peinture
from d2i.gabarits_lot import formes_nommees

VARIANTES = ('', 'rotation=30;', 'direction=north;', 'flipH=1;', 'shadow=1;', 'gradientColor=#7ea6e0;',
             'opacity=50;fillOpacity=40;', 'dashed=1;strokeWidth=3;', 'direction=south;flipV=1;rotation=200;',
             'pointerEvents=1;fixDash=1;dashed=1;', 'fillColor=none;', 'strokeColor=none;')
# Le lot de draw.io compte plus de 200 fichiers et de 9 000 gabarits : bien en dessous, il n'est pas lu.
DECLARATIONS_AU_MOINS, GABARITS_AU_MOINS = 100, 5000


def nombres_finis(element) -> None:
    """Lève ValueError si un élément dessiné porte un nombre non fini."""
    if isinstance(element, scene.Forme):
        d = scene.texte_d(element.cmds)
        valeurs = [v for c in element.cmds for v in c[1:]] + list(element.params) + [
            element.epaisseur, element.opacite_fond, element.opacite_trait, *(element.tirets or ())]
        if not all(map(math.isfinite, valeurs)) or 'nan' in d.lower() or 'inf' in d.lower():
            raise ValueError(f'nombre non fini dans {d[:60]}')
    elif not all(map(math.isfinite, (element.x, element.y, element.rotation, element.police.taille, element.opacite))):
        raise ValueError('libellé aux nombres non finis')


class TousLesGabarits(CasDeTest):

    def setUp(self):
        self.exiger_bibliotheque()
        self.addCleanup(gabarits.choisir_dossier, None)
        gabarits.choisir_dossier(None)
        self.bibliotheque = gabarits.bibliotheque()
        self.lot = self.bibliotheque._lot

    def noms(self) -> tuple:
        """({nom de gabarit: fichier du lot qui le déclare}, fichiers dont le décodage échoue)."""
        noms, echecs = {}, []
        for fichier in self.lot.fichiers():
            try:
                for nom, _ in formes_nommees(self.lot.arbre(fichier)):
                    noms.setdefault(nom, fichier)
            except Exception as e:                  # le test compte TOUT ce qui échoue
                echecs.append((fichier, repr(e)))
        return noms, echecs

    def test_decodage_et_dessin(self):
        noms, echecs_decodage = self.noms()
        self.assertEqual(echecs_decodage, [], 'fichiers du lot dont le décodage échoue')
        self.assertGreaterEqual(len(self.lot.fichiers()), DECLARATIONS_AU_MOINS)
        self.assertGreaterEqual(len(noms), GABARITS_AU_MOINS)
        # Chaque nom doit se retrouver par le chemin normal (getStencil) : sinon il est inaccessible à un diagramme.
        introuvables = [n for n in noms if self.bibliotheque.gabarit(n) is None]
        self.assertEqual(introuvables[:20], [], f'{len(introuvables)} noms que gabarit() ne retrouve pas')
        p, echecs, vides, elements_dessines = peinture(STYLE), [], [], 0
        for nom in noms:
            try:
                elements = self.bibliotheque.gabarit(nom).dessiner(BOITE, STYLE, p)
                for element in elements:
                    nombres_finis(element)
                elements_dessines += len(elements)
                if not elements:
                    vides.append(nom)
            except Exception as e:
                echecs.append((nom, repr(e)[:120]))
        self.assertEqual(echecs[:20], [], f'{len(echecs)} gabarits dont le dessin échoue')
        self.assertEqual(vides[:20], [], f'{len(vides)} gabarits sans aucun élément visible')
        self.assertGreaterEqual(elements_dessines, len(noms))
        self.assertEqual(self.bibliotheque.signalements[:20], [], 'signalements de la bibliothèque')
        doubles = sorted(n for n in FORMES if n in noms)
        self.assertEqual(doubles, [], 'formes portées à la main qui existent aussi comme gabarit')

    def test_chaine_complete(self):
        """Tous les gabarits dans un seul .drawio : dessin, habillage, écrivains SVG et JPEG."""
        noms = sorted(self.noms()[0])
        self.assertGreaterEqual(len(noms), GABARITS_AU_MOINS)
        cellules = []
        for i, nom in enumerate(noms):
            style = f'shape={nom};fillColor=#dae8fc;strokeColor=#6c8ebf;' + VARIANTES[i % len(VARIANTES)]
            cellules.append(f'<mxCell id="g{i}" value="" style={quoteattr(style)} vertex="1" parent="1"><mxGeometry '
                            f'x="{(i % 100) * 60}" y="{(i // 100) * 45}" width="50" height="30" as="geometry"/></mxCell>')
        dossier = self.dossier_temporaire()
        (dossier / 'tous.drawio').write_text(
            '<mxfile><diagram name="Tous" id="t"><mxGraphModel dx="0" dy="0" grid="0" page="0"><root><mxCell id="0"/>'
            '<mxCell id="1" parent="0"/>' + ''.join(cellules) + '</root></mxGraphModel></diagram></mxfile>',
            encoding='utf-8', newline='\n')
        resultat = lancer_convertisseur(str(dossier / 'tous.drawio'), '-o', str(dossier / 'sortie'), delai=600)
        self.assertEqual(resultat.returncode, 0, resultat.stdout[-2000:] + resultat.stderr[-2000:])
        rapport = json.loads((dossier / 'sortie' / 'tous.rapport.json').read_text(encoding='utf-8'))
        self.assertEqual([(page['produits'], page['avertissements']) for page in rapport['pages']],
                         [(['tous.svg', 'tous.jpg'], [])])
        traces = sum(1 for e in racine_svg(dossier / 'sortie' / 'tous.svg').iter()
                     if e.tag.rsplit('}', 1)[-1] in ('path', 'ellipse', 'rect'))
        self.assertGreaterEqual(traces, len(noms))
        with Image.open(dossier / 'sortie' / 'tous.jpg') as image:
            self.assertEqual(image.size, (rapport['pages'][0]['largeur'], rapport['pages'][0]['hauteur']))
            self.assertLess(image.convert('L').getextrema()[0], 128, 'image sans aucun trait sombre')

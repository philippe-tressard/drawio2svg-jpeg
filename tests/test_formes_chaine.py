# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Chaîne complète : toutes les formes de sommet, par défaut, arrondies, dans leurs variantes puis
tournées, retournées, ombrées et dégradées, écrites dans un .drawio et converties en SVG et en JPEG
par les modules du projet (dans un dossier temporaire).
"""
from __future__ import annotations

from xml.sax.saxutils import quoteattr

from commun import CasDeTest, racine_svg
from formes_communes import CAS_PARTICULIERS, HAUTEUR, LARGEUR, TOUTES, VARIANTES
from PIL import Image

from d2i import composition, formes, modele, polices, sortie_jpeg, sortie_svg


def ecrire_drawio(cas, fichier):
    """Un sommet par (forme, style), en grille, libellé sous la forme."""
    cellules = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    for i, (nom, style) in enumerate(cas):
        x, y = 40 + (i % 10) * 180, 40 + (i // 10) * 150
        complet = f'shape={nom};whiteSpace=wrap;html=1;verticalLabelPosition=bottom;verticalAlign=top;{style}'
        cellules.append(f'<mxCell id="c{i}" value={quoteattr(nom)} style={quoteattr(complet)} vertex="1" parent="1">'
                        f'<mxGeometry x="{x}" y="{y}" width="{LARGEUR}" height="{HAUTEUR}" as="geometry"/></mxCell>')
    with open(fichier, 'w', encoding='utf-8', newline='\n') as f:
        f.write('<mxfile><diagram name="formes"><mxGraphModel><root>\n' + '\n'.join(cellules)
                + '\n</root></mxGraphModel></diagram></mxfile>\n')


def convertir(cas, base, mesureur):
    """Passe les cas par la chaîne ; renvoie (étape en échec ou None, détail, avertissements)."""
    ecrire_drawio(cas, f'{base}.drawio')
    etape = 'composition'
    try:
        sc = composition.composer_scene(modele.charger(f'{base}.drawio'), mesureur)
        etape = 'écriture du SVG'
        with open(f'{base}.svg', 'w', encoding='utf-8', newline='\n') as f:
            f.write(sortie_svg.texte_svg(sc, 'natif' if mesureur else 'drawio', 'clair'))
        racine = racine_svg(f'{base}.svg')
        nb = sum(1 for e in racine.iter() if e.tag.endswith('}path') or e.tag.endswith('}ellipse')
                 or e.tag.endswith('}rect'))
        if nb < len(cas):
            return etape, f'{nb} tracés pour {len(cas)} sommets', sc.journal.avertissements
        etape = 'écriture du JPEG'
        sortie_jpeg.encoder_jpeg(sortie_jpeg.rendre(sc, mesureur, 1.0), f'{base}.jpg', 92)
        with Image.open(f'{base}.jpg') as image:
            extremes = image.convert('L').getextrema()
        if extremes[0] > 128:
            return etape, f'image sans trait sombre (niveaux {extremes})', sc.journal.avertissements
    except Exception as e:
        return etape, f'{type(e).__name__} : {e}', []
    return None, '', sc.journal.avertissements


def cas_de_la_chaine() -> list:
    cas = [(nom, variante) for nom in TOUTES for variante in VARIANTES]
    cas += [(nom, style) for nom, *styles in CAS_PARTICULIERS for style in styles]
    cas += [(nom, 'rotation=30;flipH=1;shadow=1;opacity=60;gradientColor=#ff8080;dashed=1;direction=south')
            for nom in TOUTES]
    return cas


class ChaineDesFormes(CasDeTest):

    def test_drawio_vers_svg_et_jpeg(self):
        dossier, mesureur, cas = self.dossier_temporaire(), polices.Mesureur(), cas_de_la_chaine()
        self.assertEqual(len(cas), 3 * len(TOUTES) + 2 * len(CAS_PARTICULIERS))
        self.assertGreaterEqual(len(cas), 286)
        registre = dict(formes.FORMES)
        formes.FORMES.update(TOUTES)
        try:
            etape, detail, _ = convertir(cas, str(dossier / 'formes'), mesureur)
            fautifs = []
            if etape is not None:           # recherche des cas fautifs, un par un
                for un in cas:
                    etape_un, detail_un, _ = convertir([un], str(dossier / 'isole'), mesureur)
                    if etape_un is not None:
                        fautifs.append(f'{un[0]} [{un[1]}] — {etape_un} : {detail_un}')
        finally:
            formes.FORMES.clear()
            formes.FORMES.update(registre)
        self.assertIsNone(etape, f'chaîne complète, {etape} : {detail}\n  ' + '\n  '.join(fautifs[:15]))

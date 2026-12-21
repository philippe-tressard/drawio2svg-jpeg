# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Une image embarquée se décode et se met à la taille UNE fois par rendu : sa répétition dans le
diagramme, et son passage dans chaque bande d'une grande image, n'y ajoutent rien. Le résultat reste
octet pour octet celui d'un rendu sans cache.
"""
from __future__ import annotations

import base64
import io
import unittest
from unittest import mock

from PIL import Image

import d2i
from commun import CasDeTest
from d2i import sortie_jpeg

K = sortie_jpeg.SURECHANTILLONNAGE      # les images se mettent à la taille de la toile suréchantillonnée


def png_en_degrade(largeur: int = 120, hauteur: int = 90) -> str:
    image = Image.new('RGB', (largeur, hauteur))
    image.putdata([((i * 5) % 256, (i // largeur * 7) % 256, 90) for i in range(largeur * hauteur)])
    tampon = io.BytesIO()
    image.save(tampon, 'PNG')
    return base64.b64encode(tampon.getvalue()).decode()


def diagramme(images) -> bytes:
    """Un diagramme d'images : chaque élément de `images` est (données base64, largeur, hauteur, opacité)."""
    cellules = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    for i, (donnees, largeur, hauteur, opacite) in enumerate(images):
        cellules.append(
            f'<mxCell id="c{i}" value="" style="shape=image;image=data:image/png,{donnees};imageAspect=0;'
            f'opacity={opacite};" vertex="1" parent="1">'
            f'<mxGeometry x="{(i % 4) * 90}" y="{(i // 4) * 80}" width="{largeur}" height="{hauteur}" as="geometry"/></mxCell>')
    xml = '<mxfile><diagram name="p"><mxGraphModel><root>' + ''.join(cellules) + '</root></mxGraphModel></diagram></mxfile>'
    return xml.encode()


class ImagesEmbarquees(CasDeTest):

    def mises_a_la_taille(self, octets: bytes, **rendu) -> tuple:
        """(nombre de mises à la taille, JPEG) d'un rendu."""
        page = d2i.lire(octets, nom='x.drawio')
        original = Image.Image.resize
        appels = []

        def compter(self_, taille, resample=None, *args, **kwargs):
            if resample == Image.LANCZOS and self_.mode == 'RGBA':     # Pillow se rappelle en RGBa : un seul des deux appels compte
                appels.append(tuple(taille))
            return original(self_, taille, resample, *args, **kwargs)

        with mock.patch.object(Image.Image, 'resize', compter):
            image = sortie_jpeg.rendre(page.scene, d2i.conversion._mesureur(), 1.0, **rendu)
        tampon = io.BytesIO()
        sortie_jpeg.encoder_jpeg(image, tampon, 92)
        return appels, tampon.getvalue()

    def test_une_image_repetee_n_est_mise_a_la_taille_qu_une_fois(self):
        donnees = png_en_degrade()
        appels, _ = self.mises_a_la_taille(diagramme([(donnees, 80, 60, 100)] * 12))
        self.assertEqual(appels, [(80 * K, 60 * K)])

    def test_une_taille_differente_est_une_autre_entree(self):
        donnees = png_en_degrade()
        appels, _ = self.mises_a_la_taille(diagramme([(donnees, 80, 60, 100)] * 3 + [(donnees, 40, 30, 100)] * 3))
        self.assertEqual(sorted(appels), [(40 * K, 30 * K), (80 * K, 60 * K)])

    def test_deux_images_differentes_ne_se_confondent_pas(self):
        appels, _ = self.mises_a_la_taille(diagramme([(png_en_degrade(), 80, 60, 100), (png_en_degrade(121, 90), 80, 60, 100)]))
        self.assertEqual(len(appels), 2)

    def test_le_passage_par_bandes_ne_decode_pas_chaque_bande(self):
        octets = diagramme([(png_en_degrade(), 80, 60, 100)] * 8)
        appels, _ = self.mises_a_la_taille(octets, pixels_bande=1)
        self.assertEqual(appels, [(80 * K, 60 * K)])

    def test_le_resultat_est_celui_d_un_rendu_sans_cache(self):
        """Une image translucide ne gâte pas l'entrée du cache que ses voisines opaques relisent."""
        donnees = png_en_degrade()
        octets = diagramme([(donnees, 80, 60, 100), (donnees, 80, 60, 40), (donnees, 80, 60, 100), (donnees, 80, 60, 40)])
        _, avec = self.mises_a_la_taille(octets)
        with mock.patch.object(sortie_jpeg, 'CACHE_IMAGES_OCTETS', 0):
            appels, sans = self.mises_a_la_taille(octets)
        self.assertEqual(len(appels), 4)        # sans cache, chaque occurrence est traitée
        self.assertEqual(avec, sans)


if __name__ == '__main__':
    unittest.main()

# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Bornes de la lecture : ce qu'un petit fichier peut faire décompresser, analyser et décoder.

Un fichier de quelques kilo-octets ne doit pas coûter des gigaoctets : la décompression et l'analyse
avancent par morceaux, sur un budget commun à toutes les pages ; une image embarquée n'est décodée
que si son format est de la liste et sa taille sous le plafond. La lecture par morceaux est d'abord
vérifiée pour ce qu'elle doit rester : la même lecture.
"""
from __future__ import annotations

import base64
import io
import urllib.parse
import zlib
from unittest import mock

from commun import CasDeTest, png_porteur

import d2i
from d2i import composition, ligne_arete, modele, sortie_jpeg

CELLULE = ('<mxCell id="{i}" value="Reçu à 100% — été €" style="rounded=1;html=1;" vertex="1" parent="1">'
           '<mxGeometry x="{x}" y="10" width="120" height="40" as="geometry"/></mxCell>')


def modele_xml(cellules: int = 3, extra: str = '') -> str:
    corps = ''.join(CELLULE.format(i=f'c{i}', x=140 * i) for i in range(cellules))
    return f'<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>{corps}{extra}</root></mxGraphModel>'


def comprime(xml: str) -> str:
    """Le texte d'un <diagram> compressé, comme draw.io l'écrit : encodage d'URL, deflate brut, base64."""
    moteur = zlib.compressobj(9, zlib.DEFLATED, -15)
    return base64.b64encode(moteur.compress(urllib.parse.quote(xml, safe='').encode('ascii')) + moteur.flush()).decode('ascii')


def fichier(*diagrammes: str) -> bytes:
    return ('<mxfile>' + ''.join(f'<diagram name="P{i}">{d}</diagram>' for i, d in enumerate(diagrammes, 1))
            + '</mxfile>').encode('utf-8')


def image_embarquee(octets: bytes, mime: str = 'image/png') -> bytes:
    cellule = (f'<mxCell id="i" value="" style="shape=image;image=data:{mime},{base64.b64encode(octets).decode("ascii")};" '
               'vertex="1" parent="1"><mxGeometry width="40" height="40" as="geometry"/></mxCell>')
    return fichier(modele_xml(1, cellule))


def png(cote: int) -> bytes:
    from PIL import Image
    tampon = io.BytesIO()
    Image.new('1', (cote, cote), 0).save(tampon, 'PNG')       # tout noir : dessinée, elle se voit
    return tampon.getvalue()


class LectureParMorceaux(CasDeTest):

    def test_un_diagramme_compresse_se_lit_comme_en_clair(self):
        """Quelle que soit la taille des morceaux — un « %XX » ou un caractère accentué coupé en deux compris."""
        xml = modele_xml()
        attendu = d2i.lire(fichier(xml), nom='essai').svg()
        self.assertIn('Reçu à 100% — été €', attendu)
        for morceau in (1, 2, 3, 7, 1 << 20):
            with self.subTest(morceau), mock.patch.object(modele, 'MORCEAU', morceau):
                self.assertEqual(d2i.lire(fichier(comprime(xml)), nom='essai').svg(), attendu)
                self.assertEqual(d2i.lire(png_porteur(fichier(xml).decode('utf-8'), True), nom='essai').svg(), attendu)

    def test_le_decodage_d_url_par_morceaux_vaut_celui_d_urllib(self):
        textes = (b'', b'%', b'%4', b'%41', b'a%41b%C3%A9%', b'100%%20', b'%zz%2', b'%%%', b'%C3', b'%C3%A9' * 50 + b'%2',
                  bytes(range(256)) * 3, urllib.parse.quote('é€😀 % 100%' * 40).encode('ascii'))
        for morceau in (1, 2, 3, 5, 64):
            with mock.patch.object(modele, 'MORCEAU', morceau):
                for texte in textes:
                    with self.subTest(morceau=morceau, texte=texte[:12]):
                        self.assertEqual(b''.join(modele.sans_pourcents(modele.tranches(texte))),
                                         urllib.parse.unquote_to_bytes(texte))


class BudgetDeLecture(CasDeTest):

    def test_une_bombe_de_decompression_est_refusee(self):
        """300 Ko qui en valent 70 millions une fois décompressés : refusés en chemin, pas après."""
        moteur = zlib.compressobj(9, zlib.DEFLATED, -15)
        bombe = base64.b64encode(moteur.compress(b'%20' * (modele.TAILLE_MAX_XML // 3 + 2 ** 20)) + moteur.flush()).decode('ascii')
        self.assertLess(len(bombe), 2 ** 20)
        with self.assertRaisesRegex(d2i.ErreurLecture, 'bombe : contenu de plus de 64 Mo une fois décompressé'):
            d2i.lire(fichier(bombe), nom='bombe')

    def test_le_budget_est_commun_a_toutes_les_pages(self):
        page = comprime(modele_xml(40))                 # environ 12 000 octets une fois décompressée
        with mock.patch.object(modele, 'TAILLE_MAX_XML', 20_000):
            self.assertEqual(d2i.lire(fichier(page, page, page), 3, nom='essai').nom, 'P3')     # une page : dans le budget
            with self.assertRaisesRegex(d2i.ErreurLecture, 'essai : contenu de plus de'):
                d2i.lire_tout(fichier(page, page, page), nom='essai')

    def test_une_image_encodee_en_url_se_lit_par_morceaux(self):
        attendu = d2i.lire(image_embarquee(png(8))).image().tobytes()
        encodee = fichier(modele_xml(1, '<mxCell id="i" value="" style="shape=image;image=data:image/png,'
                                        + urllib.parse.quote(base64.b64encode(png(8)).decode('ascii'), safe='')
                                        + ';" vertex="1" parent="1"><mxGeometry width="40" height="40" as="geometry"/></mxCell>'))
        for morceau in (1, 5, 1 << 20):
            with self.subTest(morceau), mock.patch.object(modele, 'MORCEAU', morceau):
                page = d2i.lire(encodee)
                self.assertEqual((page.image().tobytes(), page.avertissements), (attendu, []))

    def test_les_balises_se_comptent_pendant_l_analyse(self):
        for nom, contenu in (('clair', modele_xml(40)), ('compressé', comprime(modele_xml(40)))):
            with self.subTest(nom):
                self.assertEqual(len(d2i.lire_tout(fichier(contenu))), 1)
                with mock.patch.object(modele, 'BALISES_MAX', 60), self.assertRaisesRegex(d2i.ErreurLecture, 'plus de 60 balises XML'):
                    d2i.lire(fichier(contenu))

    def test_une_page_illisible_ne_coute_que_si_on_la_lit(self):
        contenu = fichier(modele_xml(), 'ceci+n+est+pas+un+diagramme')
        self.assertEqual(d2i.lire(contenu, 1).nom, 'P1')
        for lecture in (lambda: d2i.lire(contenu, 2, nom='essai'), lambda: d2i.lire_tout(contenu, nom='essai')):
            with self.assertRaisesRegex(d2i.ErreurLecture, 'essai : diagramme compressé illisible'):
                lecture()


class BudgetDeTexte(CasDeTest):

    def test_au_dela_du_budget_de_la_page_les_libelles_sont_omis_et_cela_se_dit(self):
        """La mise en page coûte par caractère : une page n'en met en page qu'un nombre borné."""
        libelle, contenu = 'Reçu à 100% — été €', fichier(modele_xml(3))
        tous = d2i.lire(contenu)
        self.assertEqual((tous.svg('natif').count('Reçu'), tous.avertissements), (3, []))
        with mock.patch.object(composition, 'TEXTE_MAX', len(libelle) + 5):
            page = d2i.lire(contenu)
            self.assertEqual(page.svg('natif').count('Reçu'), 1)
            self.assertEqual(page.avertissements, [f'plus de {len(libelle) + 5} caractères de libellés sur la page : '
                                                   '2 libellé(s) non rendu(s), dont celui de la cellule c1'])
            self.assertEqual(page.erreurs, [])


class PlafondDesSauts(CasDeTest):

    def test_au_dela_du_plafond_les_aretes_se_peignent_sans_saut_et_cela_se_dit(self):
        aretes = ''.join(f'<mxCell id="e{i}" style="jumpStyle=arc;" edge="1" parent="1"><mxGeometry relative="1" as="geometry">'
                         f'<mxPoint x="{40 * i}" y="0" as="sourcePoint"/><mxPoint x="{200 - 40 * i}" y="200" as="targetPoint"/>'
                         '</mxGeometry></mxCell>' for i in range(6))
        contenu = fichier(modele_xml(0, aretes))
        complet = d2i.lire(contenu)
        self.assertEqual(complet.avertissements, [])
        with mock.patch.object(ligne_arete, 'ESSAIS_MAX', 5):
            page = d2i.lire(contenu)
            self.assertNotEqual(page.svg(), complet.svg())          # des sauts ont disparu
            self.assertEqual(page.avertissements, ['plus de 5 essais de croisement sur la page : les arêtes suivantes '
                                                   'sont peintes sans saut de ligne'])


class ImagesEmbarquees(CasDeTest):

    def test_une_image_trop_grande_n_est_pas_decodee(self):
        cote, dans_l_image = 512, (20, 5)
        self.assertEqual(d2i.lire(image_embarquee(png(cote))).image().getpixel(dans_l_image), (0, 0, 0))
        with mock.patch.object(sortie_jpeg, 'PIXELS_IMAGE_MAX', cote * cote - 1):
            page = d2i.lire(image_embarquee(png(cote)))
            self.assertEqual(page.image().getpixel(dans_l_image), (255, 255, 255))
            self.assertEqual([a for a in page.avertissements if 'non dessinée' in a],
                             [f'image image/png non dessinée dans le JPEG : {cote} × {cote} pixels, plus de 0 millions'])

    def test_seuls_les_formats_de_la_liste_sont_ouverts(self):
        """Pillow reconnaît seul un format : le type déclaré ne protège de rien."""
        from PIL import Image
        ppm = b'P6 2 2 255\n' + bytes(12)
        self.assertEqual(Image.open(io.BytesIO(ppm)).format, 'PPM')         # sans la liste, il s'ouvrirait
        for mime in ('image/png', 'image/x-portable-pixmap', 'image/' + 'x' * 200):
            with self.subTest(mime[:30]):
                page = d2i.lire(image_embarquee(ppm, mime))
                page.image()
                self.assertEqual([a for a in page.avertissements if 'non dessinée' in a],
                                 [f'image {mime[:40]} non dessinée dans le JPEG : contenu illisible, ou d\'un autre format '
                                  'que PNG, JPEG, GIF, WEBP, BMP'])
        self.assertEqual([a for a in d2i.lire(image_embarquee(png(8))).avertissements if 'non dessinée' in a], [])

# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Rendu matriciel de la scène avec Pillow, puis écriture en JPEG.

Le tracé lui-même est dans `peinture_matricielle` ; ici, le parcours de la scène
et ce qui se compose par calque : opacités, dégradés, ombres, images, libellés tournés.
"""
from __future__ import annotations

import hashlib
import io
import math
import warnings
from collections import OrderedDict

from PIL import Image, ImageColor, ImageFilter

from .image_svg import lire_svg
from .peinture_matricielle import CORPS_MAX, Peintre, tuile_degrade
from .scene import Forme, Groupe, ImageScene, Libelle, appliquer, arrondi, quart_antihoraire, rotation_autour
from .styles import OMBRE_DECALAGE, OMBRE_OPACITE, OMBRE_RAYON

SURECHANTILLONNAGE = 3
CHROMA_4_2_0 = 2        # sous-échantillonnage des couleurs de l'export JPEG de draw.io (Chromium)
MARGE_OMBRE = 8.0
MARGE_TEXTE = 3.0
PIXELS_BANDE = 40_000_000       # toile suréchantillonnée d'une bande : une grande image se rend par bandes
COTE_MAX = 65535                # plus grand côté qu'un fichier JPEG peut décrire
PIXELS_MAX = 400_000_000        # plus grande image rendue : 3 octets par pixel en mémoire, soit 1,2 Go
PIXELS_IMAGE_MAX = 25_000_000   # plus grande image embarquée décodée : 4 octets par pixel, soit 100 Mo
# Les seuls décodeurs offerts à une image embarquée. Pillow reconnaît seul le format d'un contenu, quel
# que soit le type qu'il déclare : sans cette liste, il ouvrirait aussi de l'EPS, qui lance Ghostscript.
FORMATS_IMAGE = ('PNG', 'JPEG', 'GIF', 'WEBP', 'BMP')
CACHE_IMAGES_OCTETS = 128 * 2 ** 20    # images embarquées gardées à la taille du rendu, 4 octets par pixel ; 0 : aucun cache


class _CacheImages:
    """Images embarquées décodées et mises à la taille de la toile, pour la durée d'UN rendu : la même image à
    la même taille n'est traitée qu'une fois, qu'elle revienne dans le diagramme ou dans chaque bande. Au-delà
    du budget d'octets, la plus anciennement servie est oubliée."""

    def __init__(self, budget: int):
        self.budget, self.octets, self._entrees = budget, 0, OrderedDict()

    def obtenir(self, cle, produire):
        if cle in self._entrees:
            self._entrees.move_to_end(cle)
            return self._entrees[cle]
        image = produire()
        poids = image.width * image.height * 4
        if poids <= self.budget:
            self._entrees[cle] = image
            self.octets += poids
            while self.octets > self.budget:
                ancienne = self._entrees.popitem(last=False)[1]
                self.octets -= ancienne.width * ancienne.height * 4
        return image


def _attenuer(masque, opacite: float):
    return masque if opacite >= 1 else masque.point(lambda v: round(v * max(0.0, opacite)))


class _Rendu:
    def __init__(self, scene, mesureur, k: float, taille: tuple, fond: str, haut: int = 0, cache: _CacheImages | None = None):
        """Toile de `taille` pixels dont la première rangée est la rangée `haut` de l'image entière ;
        `cache` est celui du rendu entier, que toutes ses bandes se partagent."""
        self.journal, self.mesureur, self.k = scene.journal, mesureur, k
        self.cache = cache if cache is not None else _CacheImages(CACHE_IMAGES_OCTETS)
        self._couleurs = {}
        self.image = Image.new('RGB', taille, self.couleur(fond))
        self.peintre = Peintre(self.image, k, 0, haut)

    def _calque(self, image, x0: int, y0: int) -> Peintre:
        """Peintre d'un calque dont le coin est le pixel (x0, y0) de la toile."""
        return Peintre(image, self.k, self.peintre.dx + x0, self.peintre.dy + y0)

    def couleur(self, texte: str | None):
        if texte is None:
            return None
        if texte not in self._couleurs:
            try:
                self._couleurs[texte] = ImageColor.getrgb(texte)[:3]
            except ValueError:
                self.journal.avertir(f'couleur « {texte} » non reconnue : noir à la place')
                self._couleurs[texte] = (0, 0, 0)
        return self._couleurs[texte]

    def elements(self, elements: list) -> None:
        for e in elements:
            if isinstance(e, Groupe):
                if e.ombre:
                    self.ombre([f for f in e.elements if isinstance(f, Forme)])
                self.elements(e.elements)
            elif isinstance(e, Forme):
                self.forme(e)
            elif isinstance(e, ImageScene):
                self.image_embarquee(e)
            elif isinstance(e, Libelle) and e.bloc is not None:
                self.libelle(e)

    # ── zones de la toile ──────────────────────────────────────────────────
    def _zone(self, x0, y0, x1, y1) -> tuple | None:
        """Boîte de pixels entiers couvrant une zone exprimée en unités, bornée à la toile."""
        (a, b), (c, d) = self.peintre.bord(x0, y0), self.peintre.bord(x1, y1)
        zone = (max(0, math.floor(a)), max(0, math.floor(b)),
                min(self.image.width, math.ceil(c)), min(self.image.height, math.ceil(d)))
        return zone if zone[2] > zone[0] and zone[3] > zone[1] else None

    def _etendue_formes(self, formes: list, marge: float) -> tuple | None:
        """Pixels couverts par les formes telles qu'elles sont dessinées (transformation comprise), où qu'ils soient."""
        pts = [p for f in formes for sous, _ in self.peintre.polylignes(f) for p in sous]
        if not pts:
            return None
        m = max([marge] + [f.epaisseur for f in formes if f.trait]) * self.k + 2
        return (math.floor(min(p[0] for p in pts) - m), math.floor(min(p[1] for p in pts) - m),
                math.ceil(max(p[0] for p in pts) + m), math.ceil(max(p[1] for p in pts) + m))

    def _sur_la_toile(self, e: tuple | None) -> tuple | None:
        """Part d'une étendue de pixels qui tombe sur la toile."""
        if e is None:
            return None
        zone = (max(0, e[0]), max(0, e[1]), min(self.image.width, e[2]), min(self.image.height, e[3]))
        return zone if zone[2] > zone[0] and zone[3] > zone[1] else None

    # ── formes ─────────────────────────────────────────────────────────────
    def forme(self, f: Forme) -> None:
        fond, trait = self.couleur(f.fond), self.couleur(f.trait)
        if f.degrade is None and f.opacite_fond >= 1 and f.opacite_trait >= 1:
            self.peintre.forme(f, fond, trait)      # cas courant : directement sur la toile
            return
        e = self._etendue_formes([f], 0.0)
        zone = self._sur_la_toile(e)
        if zone is None:
            return
        x0, y0, x1, y1 = zone
        for encre, opacite, degrade, parts in ((fond, f.opacite_fond, f.degrade, (255, None)),
                                               (trait, f.opacite_trait, None, (None, 255))):
            if (encre is None and degrade is None) or opacite <= 0:
                continue
            masque = Image.new('L', (x1 - x0, y1 - y0), 0)
            calque = self._calque(masque, x0, y0)
            calque.forme(f, *parts)
            if degrade is None:
                self.image.paste(encre, (x0, y0), _attenuer(masque, opacite))
                continue
            m = f.transformation.matrice() if f.transformation else None
            tuile = tuile_degrade(masque.size, degrade,
                                  lambda x, y: calque.bord(*(appliquer(m, (x, y)) if m else (x, y))), self.couleur,
                                  (e[0] - x0, e[1] - y0, e[2] - x0, e[3] - y0))
            visible = Image.composite(tuile.getchannel('A'), Image.new('L', masque.size, 0), masque)
            self.image.paste(tuile.convert('RGB'), (x0, y0), _attenuer(visible, opacite))

    def ombre(self, formes: list) -> None:
        zone = self._sur_la_toile(self._etendue_formes(formes, MARGE_OMBRE))
        if zone is None:
            return
        x0, y0, x1, y1 = zone
        masque = Image.new('L', (x1 - x0, y1 - y0), 0)
        peintre = self._calque(masque, x0, y0)
        for f in formes:
            peintre.forme(f, 255 if f.fond or f.degrade else None, 255 if f.trait else None)
        masque = masque.filter(ImageFilter.GaussianBlur(OMBRE_RAYON / 2 * self.k)).point(lambda v: int(v * OMBRE_OPACITE))
        self.image.paste((0, 0, 0), (x0 + round(OMBRE_DECALAGE[0] * self.k), y0 + round(OMBRE_DECALAGE[1] * self.k)), masque)

    # ── images ─────────────────────────────────────────────────────────────
    def _image_vectorielle(self, e: ImageScene) -> None:
        """Image SVG : lue en formes, dessinées à sa place avec sa transformation et son opacité."""
        formes, remarques = lire_svg(e.donnees, (e.x, e.y, e.l, e.h), e.proportions)
        for remarque in remarques:
            self.journal.avertir(f'image SVG : {remarque}')
        for f in formes:
            f.transformation = e.transformation
            f.opacite_fond *= e.opacite
            f.opacite_trait *= e.opacite
            self.forme(f)

    def image_embarquee(self, e: ImageScene) -> None:
        if e.mime == 'image/svg+xml':
            self._image_vectorielle(e)
            return
        Image.init()
        raison = None               # un texte à nous : celui de Pillow cite une adresse mémoire, qui change à chaque fois
        try:
            with warnings.catch_warnings():     # la taille se juge ci-dessous : pas d'avertissement de Pillow sur la console
                warnings.simplefilter('ignore', Image.DecompressionBombWarning)
                source = Image.open(io.BytesIO(e.donnees), formats=[f for f in FORMATS_IMAGE if f in Image.OPEN])
            if source.width * source.height > PIXELS_IMAGE_MAX:
                raison = f'{source.width} × {source.height} pixels, plus de {PIXELS_IMAGE_MAX // 10 ** 6} millions'
            else:
                x, y, l, h = e.x, e.y, e.l, e.h
                if e.proportions:           # ajustée dans la boîte et centrée, sans déformation
                    f = min(l / source.width, h / source.height)
                    x, y, l, h = x + (l - source.width * f) / 2, y + (h - source.height * f) / 2, source.width * f, source.height * f
                taille = (max(1, round(l * self.k)), max(1, round(h * self.k)))
                # Décodée et mise à la taille une fois par rendu : la même image revient dans le diagramme, et dans chaque bande.
                source = self.cache.obtenir((hashlib.sha1(e.donnees).digest(), taille),
                                            lambda: source.convert('RGBA').resize(taille, Image.LANCZOS))
        except Image.DecompressionBombError:
            raison = f'plus de {PIXELS_IMAGE_MAX // 10 ** 6} millions de pixels'
        except (OSError, ValueError):
            raison = f'contenu illisible, ou d\'un autre format que {", ".join(FORMATS_IMAGE)}'
        if raison:
            self.journal.avertir(f'image {e.mime[:40]} non dessinée dans le JPEG : {raison}')
            return
        if e.opacite < 1:
            source = source.copy()          # l'entrée du cache sert encore : on n'y touche pas
            source.putalpha(_attenuer(source.getchannel('A'), e.opacite))
        if e.transformation is None:
            px, py = self.peintre.bord(x, y)
            self.image.paste(source, (arrondi(px), arrondi(py)), source)
        else:
            self._plaquer(source, e.transformation.matrice(), (x, y, l, h))

    def _plaquer(self, source, m: tuple, boite: tuple) -> None:
        """Pose `source`, étirée sur `boite` (en unités) puis transformée par `m`, sur la toile."""
        x, y, l, h = boite
        coins = [appliquer(m, p) for p in ((x, y), (x + l, y), (x, y + h), (x + l, y + h))]
        etendue = (min(p[0] for p in coins), min(p[1] for p in coins), max(p[0] for p in coins), max(p[1] for p in coins))
        if self._zone(*etendue) is None or not l or not h:
            return
        # La tuile couvre toute l'image posée, et son coin se compte en pixels de la toile ENTIÈRE : elle
        # est la même dans toutes les bandes. Pillow tronque ses interpolations ; calculée depuis le coin
        # d'une bande, la moindre différence d'arrondi y coûterait un niveau.
        x0, y0 = (math.floor((v + 0.5) * self.k) for v in etendue[:2])
        x1, y1 = (math.ceil((v + 0.5) * self.k) for v in etendue[2:])
        a, b, c, d, e, f = m
        det = a * d - b * c
        if not det:
            return
        # Pillow veut l'application inverse : du pixel de la toile vers le pixel de la source.
        k, fx, fy = self.k, source.width / l, source.height / h
        ia, ic, ib, id_ = d / det, -c / det, -b / det, a / det
        ox, oy = x0 / k - 0.5, y0 / k - 0.5     # unités au coin de la tuile
        ux, uy = ia * (ox - e) + ic * (oy - f), ib * (ox - e) + id_ * (oy - f)
        coefficients = (fx * ia / k, fx * ic / k, fx * (ux - x), fy * ib / k, fy * id_ / k, fy * (uy - y))
        tuile = source.transform((x1 - x0, y1 - y0), Image.AFFINE, coefficients, resample=Image.BICUBIC)
        self.image.paste(tuile, (x0 - arrondi(self.peintre.dx), y0 - arrondi(self.peintre.dy)), tuile)

    # ── libellés ───────────────────────────────────────────────────────────
    def _ecrire(self, peintre: Peintre, lib: Libelle) -> None:
        peintre.bloc(lib.bloc, self.couleur(lib.fond), self.mesureur, self.couleur, self.couleur(lib.bordure))

    def _emprise(self, lib: Libelle) -> tuple:
        """(x0, y0, x1, y1) où le libellé s'écrit, avant rotation : sa rognure, sinon son bloc et une marge."""
        b = lib.bloc
        return lib.rognure or (b.x - MARGE_TEXTE, b.y - MARGE_TEXTE,
                               b.x + b.largeur + MARGE_TEXTE, b.y + b.hauteur + MARGE_TEXTE)

    def libelle(self, lib: Libelle) -> None:
        if lib.opacite <= 0:
            return
        if any(f.police.taille * self.k > CORPS_MAX for ligne in lib.bloc.lignes for f in ligne.fragments):
            self.journal.avertir(f'texte de plus de {CORPS_MAX / self.k:.0f} unités de haut : non dessiné dans le JPEG')
        if lib.rotation == 0 and lib.opacite >= 1:
            if lib.rognure is None:
                self._ecrire(self.peintre, lib)
            else:
                self._libelle_rogne(lib)
        elif lib.rotation == -90 and lib.opacite >= 1 and lib.rognure is None:
            self._libelle_quart(lib)
        else:
            self._libelle_calque(lib)

    def _libelle_rogne(self, lib: Libelle) -> None:
        """Texte coupé à sa rognure : écrit sur le morceau de toile qu'elle couvre, puis remis en place."""
        zone = self._zone(*lib.rognure)
        if zone is None:
            return
        morceau = self.image.crop(zone)
        self._ecrire(self._calque(morceau, *zone[:2]), lib)
        self.image.paste(morceau, zone[:2])

    def _libelle_quart(self, lib: Libelle) -> None:
        """Quart de tour : on redresse la zone de la toile, on y écrit à l'endroit, on la remet en place."""
        ancre = (lib.x, lib.y)
        x0, y0, x1, y1 = self._emprise(lib)
        coins = [quart_antihoraire(p, ancre) for p in ((x0, y0), (x1, y1))]
        zone = self._zone(min(p[0] for p in coins), min(p[1] for p in coins),
                          max(p[0] for p in coins), max(p[1] for p in coins))
        if zone is None:
            return
        x0, y0, x1, y1 = zone
        redressee = self.image.crop(zone).transpose(Image.Transpose.ROTATE_270)
        ax, ay = self.peintre.bord(*ancre)
        self._ecrire(Peintre(redressee, self.k, ax + self.peintre.dx + ay - y1, ay + self.peintre.dy - ax + x0), lib)
        self.image.paste(redressee.transpose(Image.Transpose.ROTATE_90), (x0, y0))

    def _libelle_calque(self, lib: Libelle) -> None:
        """Angle quelconque, texte translucide ou rogné : le bloc est écrit à part, puis tourné et fondu."""
        x0, y0, x1, y1 = self._emprise(lib)
        taille = (max(1, math.ceil((x1 - x0) * self.k)), max(1, math.ceil((y1 - y0) * self.k)))
        dx, dy = (x0 + 0.5) * self.k, (y0 + 0.5) * self.k
        # Les couleurs d'un côté, la couverture de l'autre : le lissage des lettres ne ternit pas l'encre.
        encres = Image.new('RGB', taille, self.couleur(lib.couleur) or (0, 0, 0))
        self._ecrire(Peintre(encres, self.k, dx, dy), lib)
        couverture = Image.new('L', taille, 0)
        plein = 255 if lib.fond else None
        Peintre(couverture, self.k, dx, dy).bloc(lib.bloc, plein, self.mesureur, lambda _: 255, 255 if lib.bordure else None)
        encres.putalpha(_attenuer(couverture, lib.opacite))
        self._plaquer(encres, rotation_autour(lib.rotation, lib.x, lib.y), (x0, y0, taille[0] / self.k, taille[1] / self.k))


def rendre(scene, mesureur, echelle: float, pixels_bande: int = PIXELS_BANDE):
    """Image Pillow de la scène, à `echelle` pixels par unité du diagramme.

    La toile est suréchantillonnée ; au-delà de `pixels_bande`, elle se rend par bandes horizontales
    qui se recouvrent, puis s'assemblent : la mémoire de travail ne dépend plus de la hauteur.
    """
    fond, s = scene.fond or '#ffffff', SURECHANTILLONNAGE
    largeur, hauteur = max(1, round(scene.largeur * echelle)), max(1, round(scene.hauteur * echelle))
    if max(largeur, hauteur) > COTE_MAX:
        raise ValueError(f'image de {largeur} × {hauteur} pixels : un JPEG ne dépasse pas {COTE_MAX} pixels de côté, '
                         'réduire l\'échelle')
    if largeur * hauteur > PIXELS_MAX:
        raise ValueError(f'image de {largeur} × {hauteur} pixels : plus de {PIXELS_MAX // 10 ** 6} millions de pixels, '
                         'réduire l\'échelle')
    k = largeur * s / scene.largeur

    cache = _CacheImages(CACHE_IMAGES_OCTETS)

    def bande(y0: int, y1: int):
        rendu = _Rendu(scene, mesureur, k, (largeur * s, (y1 - y0) * s), fond, y0 * s, cache)
        rendu.elements([scene.racine])
        return rendu.image.reduce(s)

    pas = max(1, pixels_bande // (largeur * s * s))     # rangées de l'image rendues d'un coup
    marge = math.ceil(MARGE_OMBRE * k / s)              # rangées en trop de part et d'autre : le flou d'une ombre
    try:
        if pas >= hauteur:
            return bande(0, hauteur)
        image = Image.new('RGB', (largeur, hauteur))
        for haut in range(0, hauteur, pas):
            bas = min(hauteur, haut + pas)
            y0 = max(0, haut - marge)
            image.paste(bande(y0, min(hauteur, bas + marge)).crop((0, haut - y0, largeur, bas - y0)), (0, haut))
        return image
    except MemoryError:
        raise ValueError(f'mémoire insuffisante pour une image de {largeur} × {hauteur} pixels : réduire l\'échelle') from None


def encoder_jpeg(image, cible, qualite: int) -> None:
    """Écrit l'image en JPEG dans `cible` : un chemin, ou un fichier binaire ouvert."""
    image.save(cible, 'JPEG', quality=qualite, subsampling=CHROMA_4_2_0, optimize=True)

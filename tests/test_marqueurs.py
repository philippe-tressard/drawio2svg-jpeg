# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Marqueurs d'arête : chaque marqueur face à la transcription de sa source, contrôles généraux et galerie SVG."""
from __future__ import annotations

import functools
import math
import random

from commun import Bilan, CasDeTest, proches, racine_svg
from temoins.sources_marqueurs import FABRIQUES, peindre
from temoins.sources_marqueurs_er import FABRIQUES_ER

from d2i import marqueurs
from d2i.scene import Forme, texte_d

TOLERANCE = 1e-9
TIRAGES = 60
TEMOINS = {**FABRIQUES, **FABRIQUES_ER}


def memes_formes(formes: list, temoins: list, couleur, ep) -> str | None:
    """Première différence entre les formes du module et celles de la transcription, ou None."""
    if len(formes) != len(temoins):
        return f'{len(formes)} formes au lieu de {len(temoins)}'
    for i, (forme, (nature, contenu, fond)) in enumerate(zip(formes, temoins)):
        if forme.nature != nature:
            return f'forme {i} : nature {forme.nature} ≠ {nature}'
        if nature == 'ellipse':
            if not proches(forme.params, contenu, TOLERANCE):
                return f'forme {i} : ellipse {forme.params} ≠ {contenu}'
        elif len(forme.cmds) != len(contenu) or not all(proches(a, b, TOLERANCE) for a, b in zip(forme.cmds, contenu)):
            return f'forme {i} : chemin {texte_d(forme.cmds)} ≠ {texte_d(contenu)}'
        if forme.fond != fond or forme.trait != couleur or forme.epaisseur != ep or forme.tirets is not None:
            return f'forme {i} : peinture (fond {forme.fond} ≠ {fond}, trait {forme.trait}, épaisseur {forme.epaisseur})'
    return None


def tirage(alea, i):
    angle = alea.uniform(0, 2 * math.pi)
    if i % 4 == 0:
        pe = (float(alea.randint(-200, 900)), float(alea.randint(-200, 900)))
        angle = alea.choice((0, 0.5, 1, 1.5)) * math.pi
        taille, ep = float(alea.choice((0, 3, 6, 8, 17))), float(alea.choice((1, 2, 4)))
    else:
        pe = (alea.uniform(-200, 900), alea.uniform(-200, 900))
        taille, ep = alea.uniform(0, 30), alea.uniform(0.1, 8)
    return pe, math.cos(angle), math.sin(angle), taille, ep


def face_aux_sources(bilan, alea, tirages: int):
    """Le module donne le même arrêt et les mêmes formes que la source transcrite."""
    bilan.verifier(set(TEMOINS) == set(marqueurs.MARQUEURS),
                   f'marqueurs sans témoin ou non portés : {sorted(set(TEMOINS) ^ set(marqueurs.MARQUEURS))}')
    for nom, fabrique in TEMOINS.items():
        for i in range(tirages):
            pe, ux, uy, taille, ep = tirage(alea, i)
            for plein in (True, False):
                for source in (False, True):
                    cas = f'{nom} pe={pe} u=({ux:.4f}, {uy:.4f}) taille={taille} ep={ep} plein={plein} source={source}'
                    obtenu = marqueurs.creer_marqueur(nom, pe, ux, uy, taille, ep, plein, '#123456', source=source)
                    arret, formes = peindre(fabrique, nom, pe, ux, uy, taille, ep, plein, '#123456', source)
                    bilan.verifier(proches(obtenu[0], arret, TOLERANCE), f'{cas} : arrêt {obtenu[0]} ≠ {arret}')
                    ecart = memes_formes(obtenu[1], formes, '#123456', ep)
                    bilan.verifier(ecart is None, f'{cas} : {ecart}')


def controles_generaux(bilan, alea, tirages: int):
    """Aucune exception, au moins une forme, coordonnées finies, arrêt en retrait et proche de l'extrémité."""
    for nom in marqueurs.MARQUEURS:
        for i in range(tirages):
            pe, ux, uy, taille, ep = tirage(alea, i)
            for plein in (True, False):
                for source in (False, True):
                    cas = f'{nom} pe={pe} taille={taille} ep={ep} plein={plein} source={source}'
                    try:
                        arret, formes = marqueurs.creer_marqueur(nom, pe, ux, uy, taille, ep, plein, '#000000', source)
                    except Exception as erreur:     # noqa: BLE001 (l'essai doit tout attraper)
                        bilan.verifier(False, f'{cas} : exception {erreur!r}')
                        continue
                    bilan.verifier(len(formes) >= 1 and all(isinstance(f, Forme) for f in formes), f'{cas} : formes')
                    rayon = 2 * (taille + ep + 1) + 1.2 * ep     # plus grand recul de la source (doubleBlock, circle)
                    recul = (pe[0] - arret[0]) * ux + (pe[1] - arret[1]) * uy
                    travers = (pe[0] - arret[0]) * uy - (pe[1] - arret[1]) * ux
                    bilan.verifier(-1e-9 <= recul <= rayon and abs(travers) <= 1e-9,
                                   f'{cas} : arrêt à {recul} le long de l\'arête, {travers} en travers')
                    valeurs = [v for f in formes for c in f.cmds for v in c[1:]]
                    points = list(zip(valeurs[0::2], valeurs[1::2]))
                    bilan.verifier(bool(points) and all(math.isfinite(v) for v in valeurs)
                                   and all(math.dist(p, pe) <= 1.5 * rayon + 1 for p in points),
                                   f'{cas} : points absents, non finis ou loin de l\'extrémité')
    for nom in ('none', '', None, 'inconnu', '__proto__'):
        bilan.verifier(marqueurs.creer_marqueur(nom, (0, 0), 1, 0, 6, 1, True, '#000') is None, f'« {nom} » ≠ None')


def galerie(fichier) -> int:
    """Un marqueur par ligne : à l'arrivée plein, à l'arrivée creux, puis au départ (trait vers la gauche).
    Écrit `fichier` et renvoie le nombre de marqueurs."""
    largeur, hauteur, taille, ep = 150, 46, 6.0, 1.0
    colonnes = (('arrivée, plein', True, False), ('arrivée, creux', False, False), ('départ, plein', True, True))
    noms = list(marqueurs.MARQUEURS)
    lignes = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {110 + 3 * largeur} {22 + hauteur * len(noms)}" '
              f'width="{3 * (110 + 3 * largeur)}" height="{3 * (22 + hauteur * len(noms))}" '
              'font-family="Helvetica" font-size="7">',
              f'<rect width="{110 + 3 * largeur}" height="{22 + hauteur * len(noms)}" fill="#ffffff"/>']
    lignes += [f'<text x="{110 + k * largeur + 8}" y="12" font-weight="bold">{titre}</text>'
               for k, (titre, _, _) in enumerate(colonnes)]
    for i, nom in enumerate(noms):
        y = 22 + i * hauteur + hauteur / 2
        lignes.append(f'<text x="6" y="{y + 2.5}">{nom}</text>')
        for k, (_, plein, source) in enumerate(colonnes):
            x0 = 110 + k * largeur
            # Le sommet (trait gris) est à droite pour une arrivée, à gauche pour un départ.
            debut, pe, ux = ((x0 + 120, y), (x0 + 50, y), -1.0) if source else ((x0 + 20, y), (x0 + 90, y), 1.0)
            arret, formes = marqueurs.creer_marqueur(nom, pe, ux, 0.0, taille, ep, plein, '#000000', source)
            lignes.append(f'<path d="M {pe[0]} {y - 18} L {pe[0]} {y + 18}" stroke="#b0b0b0" stroke-width="0.5"/>')
            lignes.append(f'<path d="M {debut[0]} {debut[1]} L {arret[0]} {arret[1]}" fill="none" '
                          f'stroke="#d04040" stroke-width="{ep}"/>')
            lignes += [f'<path d="{texte_d(f.cmds)}" fill="{f.fond or "none"}" stroke="{f.trait}" '
                       f'stroke-width="{f.epaisseur}" stroke-miterlimit="10"/>' for f in formes]
    lignes.append('</svg>')
    fichier.write_bytes(('\n'.join(lignes) + '\n').encode('utf-8'))     # fins de ligne LF
    return len(noms)


@functools.lru_cache(maxsize=None)
def bilans() -> tuple:
    """Les deux bilans, dans l'ordre de l'essai d'origine : ils puisent l'un après l'autre dans le même tirage."""
    alea = random.Random(20261203)
    face, generaux = Bilan('Marqueurs face à la transcription des sources'), Bilan('Marqueurs, contrôles généraux')
    face_aux_sources(face, alea, TIRAGES)
    controles_generaux(generaux, alea, TIRAGES)
    return face, generaux


class Marqueurs(CasDeTest):

    def test_face_aux_sources(self):
        self.conclure(bilans()[0], au_moins=1 + 2 * 4 * TIRAGES * len(marqueurs.MARQUEURS))

    def test_controles_generaux(self):
        self.conclure(bilans()[1], au_moins=5 + 3 * 4 * TIRAGES * len(marqueurs.MARQUEURS))

    def test_registre(self):
        """Les planchers ci-dessus suivent le registre : il ne doit pas s'être vidé."""
        self.assertGreaterEqual(len(marqueurs.MARQUEURS), 34)

    def test_galerie(self):
        """La planche de contrôle visuel se construit pour chaque marqueur, plein, creux et au départ."""
        fichier = self.dossier_temporaire() / 'galerie_marqueurs.svg'
        self.assertEqual(galerie(fichier), len(marqueurs.MARQUEURS))
        self.assertGreaterEqual(len(racine_svg(fichier).findall('{*}path')), 9 * len(marqueurs.MARQUEURS))

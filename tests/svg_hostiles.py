# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Outillage des tests du lecteur SVG face aux entrées hostiles : lecture surveillée (tout fichier
ouvert, toute prise réseau, tout processus lancé pendant une lecture est noté), santé d'une forme
lue, vérification d'un cas.
"""
from __future__ import annotations

import math
import sys
import time

from commun import Bilan, CasDeTest

from d2i import image_svg
from d2i.image_svg import lire_svg
from d2i.scene import Forme, aplatir

# Secondes au-delà desquelles une lecture est comptée comme un blocage. Ce n'est pas une mesure de
# performance : la lecture la plus lente prend moins de deux secondes, la marge couvre une machine
# d'intégration continue lente.
DELAI_MAX = 60.0
BOITE = (0, 0, 100, 100)
SVG = '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 100 100">'
RECT = '<rect width="10" height="10"/>'
ACCES = []              # (événement, arguments) de chaque accès extérieur vu pendant une lecture
_surveille = False


def _audit(evenement: str, arguments) -> None:
    """Tout fichier ouvert, toute prise réseau et tout processus lancé pendant une lecture sont notés."""
    if _surveille and (evenement in ('open', 'os.system', 'subprocess.Popen', 'urllib.Request')
                       or evenement.startswith('socket.')):
        ACCES.append((evenement, str(arguments)[:80]))


sys.addaudithook(_audit)        # posé une fois pour le processus : un crochet d'audit ne se retire pas


def lire(donnees, boite=BOITE, proportions=True) -> tuple:
    """((formes, avertissements), durée) d'une lecture, sous surveillance."""
    global _surveille
    _surveille = True
    debut = time.perf_counter()
    try:
        resultat = lire_svg(donnees, boite, proportions)
    finally:
        _surveille = False
    return resultat, time.perf_counter() - debut


def saine(f: Forme, boite) -> bool:
    """La forme se dessine sans surprise : nombres finis, couleur lisible, et rien qui s'éloigne de la boîte."""
    x, y, l, h = (float(v) for v in boite)
    cote, g, motif = max(l, h), f.degrade, f.tirets or ()
    nombres = (f.epaisseur, f.opacite_fond, f.opacite_trait, *motif, *((g.x1, g.y1, g.x2, g.y2, g.rayon or 0.0, g.rayon_y or 0.0) if g else ()))
    # Un fond tient dans la boîte, à la tolérance près ; un trait seul peut en sortir de sa portée, plus une période de tirets.
    marge = (image_svg.TOLERANCE_CADRE + 1e-3) * cote + (image_svg.ONGLET * f.epaisseur + sum(motif) if f.fond is None else 0.0)
    points = [p for pts, _ in aplatir(f.cmds, 0.5) for p in pts]
    return (all(map(math.isfinite, nombres)) and all(v > 0 for v in motif)
            and (f.fond is None or (f.fond[0] == '#' and len(f.fond) == 7))
            and (f.trait is None or 0 < f.epaisseur <= image_svg.LARGEUR_MAX * cote)
            and all(x - marge <= px <= x + l + marge and y - marge <= py <= y + h + marge for px, py in points))


def svg(corps: str, entete: str = '') -> bytes:
    return (entete + SVG + corps + '</svg>').encode('utf-8')


class Verification:
    """Série de cas hostiles : chaque cas est une vérification du bilan."""

    def __init__(self, titre: str):
        self.bilan = Bilan(titre)

    def verifier(self, condition: bool, message: str) -> bool:
        return self.bilan.verifier(condition, message)

    def cas(self, titre: str, donnees, attendu: str | None = None, formes: int | None = None, boite=BOITE,
            avertit: str | None = None) -> None:
        """Vérifie un cas : refus dont la raison contient `attendu`, ou lecture donnant `formes` formes."""
        try:
            (obtenues, avertissements), duree = lire(donnees, boite)
        except (Exception, SystemExit) as erreur:       # c'est précisément ce qui ne doit jamais arriver
            self.verifier(False, f'{titre} : exception {type(erreur).__name__} : {erreur}')
            return
        correct = isinstance(obtenues, list) and isinstance(avertissements, list) and duree < DELAI_MAX \
            and all(isinstance(f, Forme) and saine(f, boite) for f in obtenues) and all(isinstance(a, str) for a in avertissements)
        if attendu is not None:
            correct = correct and obtenues == [] and len(avertissements) == 1 and attendu in avertissements[0]
        if formes is not None:
            correct = correct and len(obtenues) == formes
        if avertit is not None:
            correct = correct and any(avertit in a for a in avertissements)
        if any(a.startswith('SVG illisible') for a in avertissements) and attendu != 'SVG illisible':
            correct = False     # le dernier filet a servi : une erreur interne n'a pas été prévue
        self.verifier(correct, f'{titre} : {len(obtenues)} formes en {duree * 1000:.0f} ms — '
                      + '; '.join(avertissements)[:150])


class CasDeLecture(CasDeTest):
    """Cas de test où aucune lecture ne doit ouvrir de fichier, de prise réseau ni lancer de processus."""

    def setUp(self):
        self._deja_vus = len(ACCES)

    def conclure(self, bilan: Bilan, au_moins: int = 1) -> None:
        super().conclure(bilan, au_moins)
        self.sans_acces_exterieur()

    def derouler_les_cas(self, cas, titre: str, au_moins: int) -> None:
        """Déroule une série de cas (une fonction qui reçoit une Verification) et conclut son bilan."""
        v = Verification(titre)
        cas(v)
        self.conclure(v.bilan, au_moins)

    def sans_acces_exterieur(self) -> None:
        self.assertEqual(ACCES[self._deja_vus:], [], 'fichier ouvert, prise réseau ou processus pendant une lecture')

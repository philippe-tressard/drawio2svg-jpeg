# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Socle commun des tests : racine du dépôt, bilans de vérifications, bibliothèque de draw.io,
sorties temporaires, lancement du convertisseur.

Les tests se lancent depuis la racine du dépôt :

    python -B -m unittest discover -s tests

La découverte met `tests/` sur le chemin d'import, pas la racine : ce module l'y ajoute, pour que
`d2i` se charge d'où que la commande soit lancée. Rien n'est écrit dans le dépôt : toute sortie va
dans un dossier temporaire, supprimé à la fin du test.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
RACINE = TESTS.parent
DONNEES = TESTS / 'donnees'
EXEMPLES = RACINE / 'exemples'
BIBLIOTHEQUE = RACINE / 'bibliotheque'
LOT = BIBLIOTHEQUE / 'stencils.min.js'
CONVERTISSEUR = RACINE / 'drawio2img.py'
EXIGER_BIBLIOTHEQUE = 'EXIGER_BIBLIOTHEQUE'     # variable d'environnement posée par la CI

sys.dont_write_bytecode = True          # aucun __pycache__ laissé dans le dépôt, même sans « -B »
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from d2i.composition import VARIABLE_STRICTE     # noqa: E402 — après la mise en place du chemin d'import

# Sous les tests, un défaut du programme remonte au lieu d'être rattrapé par son filet de sécurité :
# un test ne doit pas réussir sur une page à laquelle il manque une cellule.
os.environ.setdefault(VARIABLE_STRICTE, '1')


def sans_mode_strict():
    """Contexte : le programme tel qu'un utilisateur le lance, son filet de sécurité actif."""
    return mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if k != VARIABLE_STRICTE}, clear=True)


def sommets_dessines(source) -> list:
    """Identifiants des sommets visibles d'un diagramme : de quoi en désigner un comme fautif."""
    import d2i
    return [c.id for c in d2i.lire(source)._diagramme.par_id.values() if c.sommet and c.boite and c.visible]


def sommet_fautif(fautive: str):
    """Contexte : un défaut du programme simulé au dessin du sommet `fautive`."""
    from d2i import composition
    d_origine = composition.dessiner_sommet

    def dessiner(c, journal):
        if c.id == fautive:
            raise RuntimeError('défaut simulé')
        return d_origine(c, journal)
    return mock.patch.object(composition, 'dessiner_sommet', dessiner)


class Bilan:
    """Compte les vérifications d'un essai et garde le message de chacune de celles qui échouent."""

    def __init__(self, titre: str):
        self.titre, self.total, self.echecs = titre, 0, []

    def verifier(self, condition: bool, message: str) -> bool:
        self.total += 1
        if not condition:
            self.echecs.append(message)
        return condition


class JournalTemoin:
    """Journal de conversion factice : garde les messages qu'une forme ou un sommet y dépose."""

    def __init__(self):
        self.messages = []

    def avertir(self, message):
        self.messages.append(message)

    def hors_entree(self, *args):
        self.messages.append(f'hors entrée : {args}')


def bilan_des_couples(titre: str, couples) -> Bilan:
    """Bilan d'une liste de (libellé, obtenu, attendu) : une vérification d'égalité par couple."""
    bilan = Bilan(titre)
    for libelle, obtenu, attendu in couples:
        bilan.verifier(obtenu == attendu, f'{libelle} : {obtenu!r} au lieu de {attendu!r}')
    return bilan


def proches(a, b, tolerance: float) -> bool:
    """Deux commandes de chemin (ou deux suites de nombres) égales à `tolerance` près, lettres comprises."""
    return len(a) == len(b) and all(
        (x == y) if isinstance(x, str) else abs(x - y) <= tolerance for x, y in zip(a, b))


def lancer_python(*arguments: str, dossier=None, strict: bool = True,
                  delai: float = 300) -> subprocess.CompletedProcess:
    """Lance Python dans un processus à part, le projet sur son chemin d'import.

    La sortie est écrite et relue en UTF-8 : sous Windows, redirigée, elle suivrait sinon la page de
    code du poste. `strict=False` retire le mode strict, pour éprouver le filet de sécurité tel
    qu'un utilisateur le rencontre. `delai` ne mesure pas une performance : il borne l'attente, pour
    qu'un blocage soit un échec (subprocess.TimeoutExpired) et non une suite qui ne rend jamais la main.
    """
    environnement = {**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONPATH': str(RACINE)}
    if not strict:
        environnement.pop(VARIABLE_STRICTE, None)
    return subprocess.run([sys.executable, '-B', *arguments], cwd=dossier, env=environnement,
                          capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=delai)


def lancer_convertisseur(*arguments: str, **reglages) -> subprocess.CompletedProcess:
    """Lance drawio2img.py comme le ferait un utilisateur (réglages : ceux de lancer_python)."""
    return lancer_python(str(CONVERTISSEUR), *arguments, **reglages)


def bloc_png(nature: bytes, valeur: bytes) -> bytes:
    return len(valeur).to_bytes(4, 'big') + nature + valeur + zlib.crc32(nature + valeur).to_bytes(4, 'big')


def png_porteur(xml: str, comprime: bool) -> bytes:
    """Un PNG réduit à ce que draw.io y lit : sa signature, puis le bloc de texte qui porte le diagramme."""
    texte = urllib.parse.quote(xml, safe='').encode('ascii')
    bloc = bloc_png(b'zTXt', b'mxfile\0\0' + zlib.compress(texte)) if comprime else bloc_png(b'tEXt', b'mxfile\0' + texte)
    return b'\x89PNG\r\n\x1a\n' + bloc + bloc_png(b'IDAT', b'') + bloc_png(b'IEND', b'')


def racine_svg(chemin) -> ET.Element:
    """Racine d'un fichier SVG ; lève si le fichier n'est pas du XML bien formé ou n'est pas un SVG."""
    racine = ET.parse(chemin).getroot()
    if racine.tag.rsplit('}', 1)[-1] != 'svg':
        raise ValueError(f'{chemin} : la racine est <{racine.tag}>, pas <svg>')
    return racine


class CasDeTest(unittest.TestCase):
    """Cas de test du projet : conclusion d'un bilan, dossier temporaire, bibliothèque de draw.io."""

    ECHECS_MONTRES = 15

    def conclure(self, bilan: Bilan, au_moins: int = 1) -> None:
        """Échoue si une vérification du bilan a échoué, ou s'il en compte moins que `au_moins` :
        un essai qui ne vérifie plus rien — boucle vidée, registre devenu vide — n'a rien prouvé."""
        if bilan.echecs:
            montres = '\n  '.join(str(m) for m in bilan.echecs[:self.ECHECS_MONTRES])
            reste = len(bilan.echecs) - self.ECHECS_MONTRES
            self.fail(f'{bilan.titre} : {len(bilan.echecs)} échec(s) sur {bilan.total} vérifications\n  {montres}'
                      + (f'\n  … et {reste} autre(s)' if reste > 0 else ''))
        self.assertGreaterEqual(bilan.total, au_moins,
                                f'{bilan.titre} : {bilan.total} vérifications faites, {au_moins} attendues au moins')

    def dossier_temporaire(self) -> Path:
        """Dossier de travail hors du dépôt, supprimé à la fin du test."""
        dossier = tempfile.TemporaryDirectory(prefix='d2i-tests-')
        self.addCleanup(dossier.cleanup)
        return Path(dossier.name)

    def exiger_bibliotheque(self) -> Path:
        """Chemin du lot de gabarits de draw.io. La bibliothèque n'est pas versionnée : si elle
        manque, le test est SAUTÉ — ou ÉCHOUE quand EXIGER_BIBLIOTHEQUE=1, comme en CI, où un test
        sauté ne doit pas passer pour un test réussi."""
        if LOT.is_file():
            return LOT
        message = (f'bibliothèque de draw.io absente ({LOT.relative_to(RACINE).as_posix()}) : '
                   'la télécharger avec « python outils/telecharger_bibliotheque.py »')
        if os.environ.get(EXIGER_BIBLIOTHEQUE) == '1':
            self.fail(f'{message} — {EXIGER_BIBLIOTHEQUE}=1 interdit de sauter ce test')
        self.skipTest(message)

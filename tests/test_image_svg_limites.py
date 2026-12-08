# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Lecteur SVG (d2i.image_svg) aux limites : valeurs d'un million de caractères, documents énormes,
découpe à la boîte, et mutations aléatoires de documents réels. Jamais d'exception, jamais de
blocage, aucun accès extérieur.
"""
from __future__ import annotations

import math
import random
import re

from commun import DONNEES
from svg_hostiles import DELAI_MAX, RECT, CasDeLecture, lire, saine, svg

from d2i.chemin_svg import rogner_fond, rogner_trait
from d2i.scene import aplatir

N = 1_000_000


def lecture_en_temps_lineaire(v) -> None:
    """Valeurs d'un million de caractères : les expressions régulières restent linéaires."""
    v.cas('longueur d’un million de chiffres', svg(f'<rect width="{"1" * N}!" height="5"/>'), formes=0)
    v.cas('longueur suivie d’un million d’espaces', svg(f'<rect width="1{" " * N}!" height="5"/>'), formes=0)
    v.cas('couleur d’un million de caractères', svg(f'<rect width="5" height="5" fill="{"a" * N}"/>'), formes=1)
    v.cas('rgb( sans fin', svg(f'<rect width="5" height="5" fill="rgb({"1," * (N // 2)}"/>'), formes=1)
    v.cas('url( sans fin', svg(f'<rect width="5" height="5" fill="url({" " * N}"/>'), formes=1)
    v.cas('transform d’un million de lettres', svg(f'<rect width="5" height="5" transform="{"a" * N}"/>'), formes=1)
    v.cas('transform d’un million de parenthèses', svg(f'<rect width="5" height="5" transform="{"a(" * (N // 2)}"/>'), formes=1)
    v.cas('transform : un million de fonctions', svg(f'<rect width="5" height="5" transform="{"scale(1)" * (N // 8)}"/>'), formes=1)
    v.cas('style d’un million de points-virgules', svg(f'<rect width="5" height="5" style="{";" * N}"/>'), formes=1)
    v.cas('chemin : un million de chiffres puis une lettre', svg(f'<path d="M0 0 L{"1" * N}x"/>'), formes=0)
    v.cas('chemin : séparateurs sans fin', svg(f'<path d="M0 0 L5 5{", " * (N // 2)}!"/>'), formes=1)
    v.cas('points : nombres collés', svg(f'<polygon points="{"1.5.5-.5" * 20000}"/>'), formes=1)
    v.cas('tirets : cent mille valeurs', svg(f'<rect width="5" height="5" stroke="red" stroke-dasharray="{"1 " * 100000}"/>'), formes=1)
    v.cas('identifiant d’un million de caractères', svg(f'<rect id="{"i" * N}" width="5" height="5" fill="url(#{"i" * N})"/>'), formes=0)


def documents_enormes(v) -> None:
    """Bornes de taille, de formes, de segments et de profondeur."""
    v.cas('9 Mo : refusé sur sa taille', svg('<!--' + ' ' * (9 * 2 ** 20) + '-->' + RECT), attendu='Mo')
    v.cas('7,9 Mo de commentaire : accepté', svg('<!--' + ' ' * int(7.9 * 2 ** 20) + '-->' + RECT), formes=1)
    v.cas('250 000 rectangles (7 Mo)', svg('<rect width="1" height="1"/>' * 250_000), attendu='trop gros')
    v.cas('30 000 rectangles', svg('<rect width="1" height="1"/>' * 30_000), attendu='trop de formes')
    v.cas('19 000 rectangles : acceptés', svg('<rect width="1" height="1"/>' * 19_000), formes=19_000)
    v.cas('un chemin de 1,3 million de segments (7,8 Mo)', svg('<path d="M0 0' + 'l1 1' * 1_300_000 + '"/>'), attendu='trop de segments')
    v.cas('un chemin de 190 000 lignes : accepté', svg('<path fill="none" stroke="red" d="M0 0' + 'l.001 .001' * 190_000 + '"/>'), formes=1)
    courbes = 'c1 1 2 1 3 0s2 1 3 0' * 95_000
    v.cas('190 000 courbes sous un dégradé en boîte englobante', svg(
        '<linearGradient id="g"><stop stop-color="red"/><stop offset="1"/></linearGradient><path fill="url(#g)" d="M0 0' + courbes + '"/>'),
        formes=1)
    v.cas('190 000 arcs', svg('<path d="M0 0' + 'a5 3 20 0 1 .01 .01' * 190_000 + '"/>'), formes=None)
    v.cas('polygone de 300 000 points', svg('<polygon points="' + '1,2 ' * 300_000 + '"/>'), attendu='trop de segments')
    v.cas('un million de <g> emboîtés', svg('<g>' * N + '</g>' * N), attendu='trop')
    v.cas('500 000 <text> emboîtés (balise ignorée)', svg('<text>' * (N // 2) + '</text>' * (N // 2) + RECT), formes=1)
    v.cas('20 000 noms de balises inconnus', svg(''.join(f'<x{i}/>' for i in range(20_000)) + RECT), formes=1)
    v.cas('use de 12 000 fois un chemin de 15 commandes', svg(
        '<defs><path id="p" d="M0 0h1v1h-1zm2 2h1v1h-1zm2 2h1v1h-1z"/></defs>' + '<use href="#p" x="1"/>' * 12_000), formes=12_000)
    v.cas('use de 1 000 fois un chemin de 1 000 segments', svg(
        '<defs><path id="p" d="M0 0' + 'l1 1' * 1000 + '"/></defs>' + '<use href="#p"/>' * 1000), attendu='trop de segments')
    v.cas('attribut de 7 Mo', svg(f'<rect width="5" height="5" data-x="{"x" * (7 * 2 ** 20)}"/>'), formes=1)


def tours(contours: list, q: tuple) -> int:
    """Nombre de tours des contours fermés autour de q (croisements signés d'une demi-droite)."""
    n = 0
    for pts in contours:
        for a, b in zip(pts, pts[1:] + pts[:1]):
            if (a[1] <= q[1]) != (b[1] <= q[1]) and a[0] + (q[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) > q[0]:
                n += 1 if b[1] > a[1] else -1
    return n



def decoupe_au_hasard() -> tuple:
    """400 tracés au hasard, 10 000 points sondés : (points dont le nombre de tours change après la
    découpe du fond, pire écart de longueur de trait dans le cadre)."""
    tirage, CADRE, ecarts, pire_longueur = random.Random(7), (0.0, 0.0, 100.0, 60.0), 0, 0.0
    for _ in range(400):
        sous = [([(tirage.uniform(-150, 250), tirage.uniform(-120, 180)) for _ in range(tirage.randint(3, 9))], True)
                for _ in range(tirage.randint(1, 3))]
        rognes = [pts for pts, _ in aplatir(rogner_fond(sous, CADRE), 1.0)]
        for _ in range(25):
            q = (tirage.uniform(0.5, 99.5), tirage.uniform(0.5, 59.5))
            ecarts += tours([pts for pts, _ in sous], q) != tours(rognes, q)
        # Longueur du tracé dans le cadre : mesurée par échantillonnage sur l'original, exacte sur les morceaux gardés.
        attendue = 0.0
        for pts, _ in sous:
            for a, b in zip(pts, pts[1:] + pts[:1]):
                pas = math.dist(a, b) / 2000
                attendue += pas * sum(CADRE[0] <= a[0] + (b[0] - a[0]) * (i + .5) / 2000 <= CADRE[2]
                                      and CADRE[1] <= a[1] + (b[1] - a[1]) * (i + .5) / 2000 <= CADRE[3] for i in range(2000))
        morceaux = aplatir(rogner_trait(sous, CADRE), 1.0)
        obtenue = sum(math.dist(a, b) for pts, ferme in morceaux for a, b in zip(pts, pts[1:] + (pts[:1] if ferme else [])))
        dehors = any(not (-1e-6 <= x <= 100 + 1e-6 and -1e-6 <= y <= 60 + 1e-6) for pts, _ in morceaux for x, y in pts)
        pire_longueur = max(pire_longueur, abs(obtenue - attendue) + (1e9 if dehors else 0.0))
    return ecarts, pire_longueur


MUTATIONS = 4000
ALPHABET = b'<>/="\' #()%.,-+eE0123456789MmLlZzAaCcSsQqTtHhVv;:\x00\xff&[]!?'


def muter_les_octets(hasard, sources: list, internes: dict) -> float:
    """Mutations d'octets au hasard : range dans `internes` tout document qui révèle une erreur
    interne, renvoie la durée de la lecture la plus lente."""
    pire = 0.0
    for essai in range(MUTATIONS):
        octets = bytearray(hasard.choice(sources))
        for _ in range(hasard.randint(1, 8)):
            if not octets:
                break
            position, genre = hasard.randrange(len(octets)), hasard.randrange(5)
            if genre == 0:
                octets[position] = hasard.choice(ALPHABET)
            elif genre == 1:
                del octets[position:position + hasard.randint(1, 40)]
            elif genre == 2:
                morceau = octets[position:position + hasard.randint(1, 200)]
                cible = hasard.randrange(len(octets))
                octets[cible:cible] = morceau
            elif genre == 3:
                octets[position:position] = bytes(hasard.choice(ALPHABET) for _ in range(hasard.randint(1, 6)))
            else:
                del octets[position:]
        try:
            (obtenues, avertissements), duree = lire(bytes(octets), (0, 0, 300, 200), proportions=bool(essai % 2))
        except (Exception, SystemExit) as erreur:
            internes[f'exception {type(erreur).__name__}'] = bytes(octets)
            continue
        pire = max(pire, duree)
        if not isinstance(obtenues, list) or not all(isinstance(a, str) for a in avertissements):
            internes['forme du résultat'] = bytes(octets)
        elif not all(saine(f, (0, 0, 300, 200)) for f in obtenues):
            internes['forme invalide (octets)'] = bytes(octets)
        for a in avertissements:
            if a.startswith('SVG illisible'):
                internes[a] = bytes(octets)
    return pire


# Mutations à l'intérieur des valeurs d'attributs : le XML reste bien formé, les lecteurs de valeurs sont atteints.
VALEUR = re.compile(rb'="([^"]*)"')
JETONS = [b'-', b'.', b'e', b'E', b'+', b',', b' ', b'%', b'#', b'(', b')', b';', b':', b'1e999', b'-1e-999', b'NaN', b'inf', b'0', b'00',
          b'url(#', b'rgb(', b'rgba(', b'none', b'inherit', b'currentColor', b'matrix(', b'rotate(', b'scale(0)', b'skewX(90)', b'A', b'a',
          b'z', b'M', b'm', b'S', b'T', b'q', b'c', b'h', b'v', b'#rad', b'#lin3', b'#boucle', b'#cible', b'100%', b'-5', b'1px', b'1em',
          b'\t', b'\xc3\xa9', b'9' * 40, b'.' * 5, b'0 0 0 0', b'xMinYMax slice', b'userSpaceOnUse', b'evenodd', b'hidden']


def muter_les_valeurs(hasard, sources: list, internes: dict) -> tuple:
    """Mutations de valeurs d'attributs : (durée de la lecture la plus lente, nombre de documents
    qui ont encore donné des formes)."""
    pire, atteints = 0.0, 0
    for essai in range(MUTATIONS):
        source = hasard.choice(sources)
        valeurs = list(VALEUR.finditer(source))
        octets, decalage = bytearray(source), 0
        for m in sorted(hasard.sample(valeurs, hasard.randint(1, 6)), key=lambda m: m.start()):
            valeur = bytearray(m.group(1))
            for _ in range(hasard.randint(1, 4)):
                position = hasard.randrange(len(valeur) + 1)
                genre = hasard.randrange(4)
                if genre == 0:
                    valeur[position:position] = hasard.choice(JETONS)
                elif genre == 1:
                    del valeur[position:position + hasard.randint(1, 6)]
                elif genre == 2:
                    valeur = valeur[:position] + valeur[position:] * 2
                else:
                    valeur = bytearray(hasard.choice(JETONS))
            octets[m.start(1) + decalage:m.end(1) + decalage] = valeur
            decalage += len(valeur) - (m.end(1) - m.start(1))
        try:
            (obtenues, avertissements), duree = lire(bytes(octets), (5, 5, 300, 200), proportions=bool(essai % 2))
        except (Exception, SystemExit) as erreur:
            internes[f'exception {type(erreur).__name__}'] = bytes(octets)
            continue
        pire = max(pire, duree)
        atteints += bool(obtenues)
        for a in avertissements:
            if a.startswith('SVG illisible'):
                internes[a] = bytes(octets)
        if not all(saine(f, (5, 5, 300, 200)) for f in obtenues):
            internes['forme invalide'] = bytes(octets)
    return pire, atteints


class LecteurSvgAuxLimites(CasDeLecture):

    def test_lecture_en_temps_lineaire(self):
        self.derouler_les_cas(lecture_en_temps_lineaire, 'Lecture en temps linéaire', au_moins=14)

    def test_documents_enormes(self):
        self.derouler_les_cas(documents_enormes, 'Documents énormes', au_moins=16)

    def test_decoupe_a_la_boite(self):
        """Mêmes tours autour de chaque point de la boîte, même longueur de trait dans le cadre."""
        ecarts, pire_longueur = decoupe_au_hasard()
        self.assertEqual(ecarts, 0, 'points dont le nombre de tours change après la découpe')
        self.assertLess(pire_longueur, 1.0, 'écart de longueur de trait, ou morceau gardé hors du cadre')

    def test_mutations_de_documents_reels(self):
        sources = [(DONNEES / nom).read_bytes() for nom in ('complet.svg', 'approches.svg')]
        hasard, internes = random.Random(20261203), {}
        pire = muter_les_octets(hasard, sources, internes)
        pire_valeurs, atteints = muter_les_valeurs(hasard, sources, internes)
        self.assertEqual({raison: (len(octets), octets[:300]) for raison, octets in internes.items()}, {},
                         'erreur interne révélée par une mutation (raison, taille et début du document)')
        self.assertLess(max(pire, pire_valeurs), DELAI_MAX, 'une lecture a duré assez pour être un blocage')
        # Les mutations de valeurs laissent le XML bien formé : si presque aucune ne donne plus de forme,
        # elles n'atteignent plus les lecteurs de valeurs.
        self.assertGreaterEqual(atteints, MUTATIONS // 2)
        self.sans_acces_exterieur()

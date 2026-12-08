# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Gabarits de draw.io face aux cas hostiles : dossier absent, lot tronqué ou abîmé, contenus
compressés invalides, bombe de décompression, chemins de fichier et noms de gabarit hostiles. Aucun
cas ne doit lever d'exception ni lire hors du dossier de la bibliothèque.

Les cas fabriqués de toutes pièces tournent toujours ; ceux qui partent du vrai lot demandent la
bibliothèque de draw.io.
"""
from __future__ import annotations

import builtins
import os
import struct
import time
import unittest

from commun import BIBLIOTHEQUE, LOT, CasDeTest
from gabarits_hostiles import NOM, Serie, blob, encoder

from d2i import gabarits, gabarits_lot


def dossier_absent(h) -> None:
    un_fichier = os.path.join(h.travail, 'un_fichier')
    with open(un_fichier, 'wb') as f:
        f.write(b'ceci est un fichier, pas un dossier')
    for titre, chemin in (('dossier absent', os.path.join(h.travail, 'nulle_part')), ('dossier None', None),
                          ('dossier vide (pas de lot)', h.dossier('vide')), ('dossier = un fichier', un_fichier)):
        b = h.sans_exception(titre, lambda: gabarits.Bibliotheque(chemin))
        r = h.sans_exception(titre, lambda: (b.gabarit(NOM), b.fichier('img/lib/active_directory/database.svg')))
        h.verifier(f'{titre} : gabarit() et fichier() renvoient None', r == (None, None), f'signalé : {b.signalements}')


def choix_du_dossier(h) -> None:
    gabarits.choisir_dossier(os.path.join(h.travail, 'nulle_part'))
    h.verifier('choisir_dossier(absent) puis bibliotheque().gabarit()', gabarits.bibliotheque().gabarit(NOM) is None)
    gabarits.choisir_dossier(None)
    h.verifier('choisir_dossier(None) revient au dossier du projet', gabarits.bibliotheque().gabarit(NOM) is not None)


def lot_tronque_ou_abime(h) -> None:
    with open(LOT, encoding='utf-8') as f:
        lignes = f.readlines()
    rang = next(i for i, ligne in enumerate(lignes) if ligne.startswith("f['aws4.xml']"))
    entier = ''.join(lignes)
    variantes = {
        'lot coupé au milieu du fichier aws4.xml': ''.join(lignes[:rang]) + lignes[rang][:len(lignes[rang]) // 2],
        'aws4.xml au texte base64 raccourci': ''.join(lignes[:rang]) + lignes[rang][:4000] + "';\n",
        'aws4.xml au texte base64 altéré': ''.join(lignes[:rang]) + lignes[rang][:300] + 'AAAA' + lignes[rang][304:],
        'lot vide': '',
        'lot sans aucune entrée (texte quelconque)': 'alert(1);\n' * 1000,
        'lot binaire': entier[:5000].encode().hex() + '\x00\x01\x02',
    }
    for titre, texte in variantes.items():
        b = gabarits.Bibliotheque(h.dossier(f'lot{len(os.listdir(h.travail))}', texte))
        r = h.sans_exception(titre, lambda: b.gabarit(NOM))
        autre = h.sans_exception(titre, lambda: b.gabarit('mxgraph.android.phone2'))
        h.verifier(f'{titre} : gabarit() renvoie None sans exception', r is None,
                 f"autre fichier du lot lisible : {autre is not None} ; signalé : {[s[-60:] for s in b.signalements]}")


def contenus_invalides(h) -> None:
    """Contenus décompressés invalides, fabriqués à la main (voir le format dans gabarits_lot._decoder)."""
    profond = bytes([0, 0]) * 200_000                   # 200 000 nœuds « a » emboîtés, jamais refermés
    trop = bytes([1, 0]) * (gabarits_lot.NOEUDS_MAX + 1)    # plus de nœuds que le plafond
    contenus = {
        'contenu vide': b'',
        'en-tête seul (19 octets)': b'\0' * 19,
        'longueurs de section démesurées': struct.pack('>5I', 2 ** 32 - 1, 5, 5, 5, 5) + b'abc',
        'remontée sans parent': blob(bytes([255, 255])),
        'nom de nœud jamais déclaré': blob(bytes([40, 0])),
        'attribut numérique sans donnée': blob(bytes([0, 1, 0, 1]), chaines=b'shape\0w'),
        'nombre sans fin (octets à bit de suite)': blob(bytes([0, 1, 0, 1]), autres=b'\xff' * 64, chaines=b'shape\0w'),
        'arbre de 200 000 niveaux': blob(profond, chaines=b'a'),
        f'plus de {gabarits_lot.NOEUDS_MAX} nœuds': blob(trop, chaines=b'a'),
    }
    for titre, contenu in contenus.items():
        debut = time.time()
        try:
            arbre = gabarits_lot.decoder(encoder(contenu))
            issue = f'arbre de racine <{arbre.tag}>'
            for _ in gabarits_lot.formes_nommees(arbre):
                pass
            del arbre
        except gabarits_lot.ErreurLot as e:
            issue = f'ErreurLot : {e}'
        except Exception as e:
            issue = None
            h.verifier(titre, False, f'exception non prévue {e!r}')
        if issue:
            h.verifier(f'{titre} : décodage borné', time.time() - debut < 20, f'{issue} ({time.time() - debut:.2f} s)')


def bombe_de_decompression(h) -> None:
    """80 Mo de zéros tiennent en 80 ko compressés."""
    debut = time.time()
    bombe = encoder(b'\0' * (80 * 1024 * 1024))
    try:
        gabarits_lot.decoder(bombe)
        h.verifier('bombe de décompression (80 Mo) refusée', False, 'acceptée')
    except gabarits_lot.ErreurLot as e:
        h.verifier('bombe de décompression (80 Mo) refusée sur sa taille', 'décompressé' in str(e), f'{len(bombe)} caractères → ErreurLot : {e} '
                 f'({time.time() - debut:.2f} s)')
    b = gabarits.Bibliotheque(h.dossier('bombe', f"f['aws4.xml'] = '{bombe}';\n"))
    h.verifier('bombe dans un lot : gabarit() renvoie None', h.sans_exception('bombe', lambda: b.gabarit(NOM)) is None,
             str(b.signalements)[:150])


def chemins_de_fichier_hostiles(h) -> None:
    racine = h.dossier('fichiers')
    os.makedirs(os.path.join(racine, 'img', 'lib'))
    with open(os.path.join(racine, 'img', 'lib', 'bon.svg'), 'wb') as f:
        f.write(b'<svg xmlns="http://www.w3.org/2000/svg"/>')
    secret = os.path.join(h.travail, 'secret.txt')
    with open(secret, 'wb') as f:
        f.write(b'secret')
    liens = {'lien_fichier.svg': secret, 'lien_dossier': h.travail,
             'lien_interne.svg': os.path.join(racine, 'img', 'lib', 'bon.svg')}
    for nom, cible in liens.items():
        try:
            os.symlink(cible, os.path.join(racine, 'img', nom))
        except OSError as e:        # Windows refuse de créer un lien sans droit particulier
            raise unittest.SkipTest(f'liens symboliques refusés sur ce poste : {e}') from e
    b = gabarits.Bibliotheque(racine)
    h.verifier('fichier légitime lu', b.fichier('img/lib/bon.svg') == b'<svg xmlns="http://www.w3.org/2000/svg"/>')
    h.verifier('lien symbolique qui reste dans le dossier : lu', b.fichier('img/lien_interne.svg') is not None)
    hostiles = ['../../etc/passwd', '/etc/passwd', 'img/../../secret.txt', 'img/../../../../../../etc/passwd',
                '..', '.', '', 'img', 'img/lib', 'img\\..\\..\\secret.txt', '..\\secret.txt', 'C:\\Windows\\win.ini',
                'C:/Windows/win.ini', 'file:///etc/passwd', 'img/lien_fichier.svg', 'img/lien_dossier/secret.txt',
                'img/lib/bon.svg\0.png', 'img/lib/absent.svg', '//etc/passwd', 'img//../../secret.txt',
                'img/' + 'a' * 5000, None, 42, b'img/lib/bon.svg', ['img']]
    for chemin in hostiles:
        r = h.sans_exception(f'fichier({chemin!r:.40})', lambda: b.fichier(chemin))
        h.verifier(f'fichier({chemin!r:.50}) → None', r is None, '' if r is None else f'a renvoyé {r!r:.40}')


def noms_farfelus(h) -> None:
    """Aucun chemin de fichier n'est tiré d'un nom de gabarit : seul le lot est ouvert."""
    ouverts, vrai_open = [], builtins.open

    def espion(chemin, *a, **k):
        ouverts.append(os.fspath(chemin) if not isinstance(chemin, int) else chemin)
        return vrai_open(chemin, *a, **k)

    builtins.open = espion
    try:
        b = gabarits.Bibliotheque(str(BIBLIOTHEQUE))
        farfelus = ['', ' ', 'n_importe_quoi', 'mxgraph', 'mxgraph.', 'mxgraph..', 'mxgraph.x/../../y.z',
                    'mxgraph.../../../etc/passwd.x', 'mxgraph./etc/passwd.x', 'mxgraph.aws4.', 'mxgraph.aws4.inconnu',
                    'mxgraph.aws4.flow_logs\0', 'MXGRAPH.AWS4.FLOW_LOGS', 'mxgraph.' + 'a.' * 50000 + 'b', 'mxgraph.é.ü',
                    "mxgraph.aws4'] = '", 'mxgraph.__proto__.x', None, 12, 3.5, b'mxgraph.aws4.flow_logs', ('a',), ['a'], {}]
        for nom in farfelus:
            r = h.sans_exception(f'gabarit({nom!r:.40})', lambda: b.gabarit(nom))
            h.verifier(f'gabarit({nom!r:.50}) → None', r is None)
    finally:
        builtins.open = vrai_open
    h.verifier('noms farfelus : seul le lot a été ouvert', set(ouverts) <= {str(LOT)}, f'ouvertures : {sorted(set(ouverts))}')


class GabaritsHostiles(CasDeTest):

    def serie(self, titre: str) -> Serie:
        self.addCleanup(gabarits.choisir_dossier, None)     # quoi qu'il arrive, retour au dossier du projet
        return Serie(titre, self.dossier_temporaire())

    def test_dossier_absent(self):
        h = self.serie('Dossier de bibliothèque absent')
        dossier_absent(h)
        self.conclure(h.bilan, au_moins=4)

    def test_choix_du_dossier(self):
        self.exiger_bibliotheque()
        h = self.serie('Choix du dossier de la bibliothèque')
        choix_du_dossier(h)
        self.conclure(h.bilan, au_moins=2)

    def test_lot_tronque_ou_abime(self):
        self.exiger_bibliotheque()
        h = self.serie('Lot tronqué ou abîmé')
        lot_tronque_ou_abime(h)
        self.conclure(h.bilan, au_moins=6)

    def test_contenus_invalides(self):
        h = self.serie('Contenus compressés invalides')
        contenus_invalides(h)
        self.conclure(h.bilan, au_moins=9)

    def test_bombe_de_decompression(self):
        h = self.serie('Bombe de décompression')
        bombe_de_decompression(h)
        self.conclure(h.bilan, au_moins=2)

    def test_chemins_de_fichier_hostiles(self):
        h = self.serie('Chemins de fichier hostiles')
        chemins_de_fichier_hostiles(h)
        self.conclure(h.bilan, au_moins=2 + 25)

    def test_noms_farfelus(self):
        self.exiger_bibliotheque()
        h = self.serie('Noms de gabarit farfelus')
        noms_farfelus(h)
        self.conclure(h.bilan, au_moins=24 + 1)

#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Télécharge la bibliothèque de formes de draw.io dans `bibliotheque/` — une fois, à l'installation.

    python outils/telecharger_bibliotheque.py                 # le lot de gabarits (3,9 Mo) et ses licences
    python outils/telecharger_bibliotheque.py --image img/lib/active_directory/database.svg
    python outils/telecharger_bibliotheque.py --verifier      # contrôle l'empreinte, sans réseau

C'est la SEULE étape du projet qui touche au réseau : une conversion n'ouvre jamais de connexion.
La bibliothèque n'est pas versionnée ici — elle appartient à draw.io (Apache 2.0, plus la restriction
de son fichier `stencils/LICENSE`, copié à côté) : chacun la prend à sa source, le dépôt officiel
`jgraph/drawio`, à un commit épinglé et sous contrôle d'empreinte.

Codes de retour : 0 fait et vérifié, 1 échec (réseau, empreinte, chemin refusé),
2 INCONNU (--verifier sans fichier à vérifier).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import ssl
import sys
import urllib.error
import urllib.request

DEPOT = 'jgraph/drawio'
VERSION = '32.8.0'
COMMIT = '87d742c0a2dd2b730fac6a19d1896434367b6dbd'     # étiquette v32.8.0, 02/12/2026
ORIGINE = f'https://raw.githubusercontent.com/{DEPOT}/{COMMIT}/'
WEBAPP = 'src/main/webapp/'
LOT = 'stencils.min.js'
PROVENANCE = 'PROVENANCE.md'
EMPREINTE_LOT = 'c9beaba2221993dcb398802078b7d44222edaa2cfa09b9b1541aa2c846ee948c'    # SHA-256
# (chemin dans le dépôt de draw.io, nom local) : le lot et les licences qui l'accompagnent.
FICHIERS = ((WEBAPP + 'js/' + LOT, LOT),
            ('LICENSE', 'LICENCE-Apache-2.0.txt'),
            (WEBAPP + 'stencils/LICENSE', 'LICENCE-gabarits.txt'))
TAILLE_MAX = 16 * 1024 * 1024       # octets acceptés par fichier (celle que le convertisseur accepte de lire)
DELAI = 60                          # secondes
SANS_BIBLIOTHEQUE = ('  Le convertisseur fonctionne sans cette bibliothèque : une forme qui en vient est alors\n'
                     '  remplacée par un rectangle, avec un avertissement.')
CONSEIL_RESEAU = '  Derrière un proxy, définir HTTPS_PROXY puis relancer.'
CONSEIL_CERTIFICAT = ('  Le certificat reçu n\'a pas pu être vérifié. Sur un réseau d\'entreprise qui inspecte le trafic,\n'
                      '  l\'autorité du proxy doit être installée sur le poste ; à défaut, copier bibliotheque/ depuis\n'
                      '  un poste où le téléchargement a réussi, puis lancer ce script avec --verifier.')
_IMAGE = re.compile(r'img/[\w ./-]+\Z')
DOSSIER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'bibliotheque')


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    """Une redirection mènerait ailleurs que chez draw.io : elle est refusée."""

    def redirect_request(self, *_):
        return None


def empreinte(octets: bytes) -> str:
    return hashlib.sha256(octets).hexdigest()


def contexte_tls() -> ssl.SSLContext:
    """Vérification complète du certificat (chaîne de confiance, nom d'hôte), sans le contrôle
    « strict » que Python ajoute par défaut depuis la 3.13. Les proxys d'entreprise qui réémettent
    les certificats omettent souvent un champ qu'il exige (Authority Key Identifier), et la connexion
    échouait. C'est la vérification de Python 3.10 à 3.12. Le lot reste contrôlé par son empreinte."""
    contexte = ssl.create_default_context()
    contexte.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return contexte


def conseil(erreur: BaseException) -> str:
    """Ce que l'utilisateur peut faire après un échec du téléchargement."""
    cause = getattr(erreur, 'reason', erreur)       # une URLError porte l'erreur TLS dans « reason »
    aide = CONSEIL_CERTIFICAT if isinstance(cause, ssl.SSLCertVerificationError) else CONSEIL_RESEAU
    return f'{SANS_BIBLIOTHEQUE}\n{aide}'


def telecharger(chemin_distant: str) -> bytes:
    ouvreur = urllib.request.build_opener(_SansRedirection, urllib.request.HTTPSHandler(context=contexte_tls()))
    with ouvreur.open(ORIGINE + chemin_distant, timeout=DELAI) as reponse:
        octets = reponse.read(TAILLE_MAX + 1)
    if len(octets) > TAILLE_MAX:
        raise ValueError(f'plus de {TAILLE_MAX} octets')
    return octets


def ecrire(dossier: str, nom: str, octets: bytes) -> None:
    """Écrit à côté puis renomme : un téléchargement interrompu ne laisse pas de fichier tronqué."""
    cible = os.path.join(dossier, nom)
    os.makedirs(os.path.dirname(cible), exist_ok=True)
    with open(cible + '.partiel', 'wb') as f:
        f.write(octets)
    os.replace(cible + '.partiel', cible)


def provenance(dossier: str) -> str:
    """D'où vient chaque fichier présent dans le dossier, et son empreinte."""
    lignes = [f'# Bibliothèque de formes de draw.io {VERSION}\n',
              f'Source : https://github.com/{DEPOT}, commit {COMMIT}.',
              'Licence : Apache 2.0 (LICENCE-Apache-2.0.txt) et restriction de LICENCE-gabarits.txt.',
              'Les logos et marques représentés restent la propriété de leurs détenteurs.\n',
              '| Fichier | SHA-256 |', '|---|---|']
    for racine, _, noms in sorted(os.walk(dossier)):
        for nom in sorted(noms):
            if nom != PROVENANCE and not nom.endswith('.partiel'):
                chemin = os.path.join(racine, nom)
                with open(chemin, 'rb') as f:
                    lignes.append(f'| `{os.path.relpath(chemin, dossier).replace(os.sep, "/")}` | `{empreinte(f.read())}` |')
    return '\n'.join(lignes) + '\n'


def image_admise(chemin: str) -> bool:
    """Un chemin d'image de draw.io : sous img/, sans remontée ni caractère inattendu."""
    return bool(_IMAGE.match(chemin)) and '..' not in chemin.split('/') and '//' not in chemin


def verifier(dossier: str) -> int:
    cible = os.path.join(dossier, LOT)
    if not os.path.isfile(cible):
        print(f'INCONNU : {cible} est absent, rien à vérifier', file=sys.stderr)
        return 2
    with open(cible, 'rb') as f:
        obtenue = empreinte(f.read())
    if obtenue != EMPREINTE_LOT:
        print(f'ÉCHEC : {cible} n\'est pas le lot de draw.io {VERSION} (SHA-256 {obtenue})', file=sys.stderr)
        return 1
    print(f'{cible} : lot de draw.io {VERSION}, empreinte conforme')
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description='Télécharge la bibliothèque de formes de draw.io (une fois).')
    p.add_argument('--dossier', default=DOSSIER, help='dossier de destination (défaut : bibliotheque/)')
    p.add_argument('--image', action='append', default=[], metavar='CHEMIN',
                   help='image de draw.io à prendre en plus (« img/lib/… »), autant de fois que voulu')
    p.add_argument('--verifier', action='store_true', help='contrôle l\'empreinte du lot présent, sans réseau')
    args = p.parse_args()
    if args.verifier:
        return verifier(args.dossier)
    refusees = [i for i in args.image if not image_admise(i)]
    if refusees:
        print(f'ÉCHEC : chemin d\'image refusé : {", ".join(refusees)}', file=sys.stderr)
        return 1
    for distant, local in FICHIERS + tuple((WEBAPP + i, i) for i in args.image):
        try:
            octets = telecharger(distant)
        except (urllib.error.URLError, OSError, ValueError) as e:
            print(f'ÉCHEC : {distant} : {e}\n{conseil(e)}', file=sys.stderr)
            return 1
        if local == LOT and empreinte(octets) != EMPREINTE_LOT:
            print(f'ÉCHEC : {distant} : empreinte inattendue ({empreinte(octets)}), fichier non gardé', file=sys.stderr)
            return 1
        ecrire(args.dossier, local, octets)
        print(f'  écrit : {os.path.join(args.dossier, local)} ({len(octets)} octets)')
    ecrire(args.dossier, PROVENANCE, provenance(args.dossier).encode('utf-8'))
    return 0


if __name__ == '__main__':
    sys.exit(main())

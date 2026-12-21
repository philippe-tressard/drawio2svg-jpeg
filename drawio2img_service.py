#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Service HTTP de conversion : un programme envoie un fichier draw.io, il reçoit l'image.

    drawio2img-service                          # écoute 127.0.0.1:8765, cette machine seulement
    curl --data-binary @schema.drawio 'http://127.0.0.1:8765/convertir?format=svg' -o schema.svg

Routes (la table fermée ROUTES) :
    GET  /sante       {"etat": "ok"}
    POST /convertir   l'image ; ?format=svg|jpg &page= &echelle= &qualite= &texte= &theme=
    POST /rapport     le rapport JSON de toutes les pages (dimensions, avertissements, polices)

Le service est éteint tant qu'on ne le lance pas, et n'écoute par défaut que la boucle locale.
L'ouvrir au réseau (--adresse) exige un jeton d'au moins 32 caractères, lu dans la variable
DRAWIO2IMG_JETON ou dans un fichier (--fichier-jeton), que l'appelant envoie par
« Authorization: Bearer ». Le service ne chiffre pas : hors de la machine, le placer derrière un
relais TLS, sans quoi le jeton et les schémas circulent en clair.

Seul le corps de la requête est converti : aucun chemin de fichier ne vient du réseau, rien n'est
écrit sur disque, et ni le contenu reçu ni le texte de la requête ne sont journalisés. Le module
n'emploie que la bibliothèque standard ; la conversion est celle de `d2i`, qui reste sans réseau.
Codes de retour : 0 arrêt demandé ; 1 écoute impossible ; 2 réglage refusé.
"""
from __future__ import annotations

import argparse
import hmac
import ipaddress
import json
import os
import re
import socket
import socketserver
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable
from urllib.parse import parse_qsl

from d2i import ErreurLecture, ErreurSortie, __version__, lire, lire_tout
from d2i.composition import mode_strict
from d2i.conversion import (ECHELLE_DEFAUT, QUALITE_DEFAUT, TEXTE_DEFAUT, THEME_DEFAUT, decrire,
                            verifier_reglages)
from drawio2img import sorties_tolerantes

ADRESSE, PORT = '127.0.0.1', 8765
VARIABLE_JETON = 'DRAWIO2IMG_JETON'
JETON_MIN = 32                  # caractères
CORPS_MAX = 16 * 2 ** 20        # octets d'un fichier reçu
ECHELLE_MAX = 4                 # plus bas que la bibliothèque : ici, ce n'est pas l'auteur du programme qui choisit
PIXELS_MAX = 25_000_000         # pixels d'un JPEG rendu
PAGES_MAX = 100                 # pages décrites par un rapport
SIMULTANEES = 4                 # demandes admises à la fois, chacune avec son fichier en mémoire
CONNEXIONS_MAX = 32             # connexions ouvertes à la fois ; au-delà, fermées sans réponse
DELAI = 30                      # secondes laissées à un client pour envoyer sa demande
FERMETURE = 2                   # secondes laissées à un client refusé pour lire le refus
RESTE_MAX = 2 ** 20             # octets écartés, au plus, après un refus
NOM_RECU = 'fichier reçu'
TYPES = {'svg': 'image/svg+xml; charset=utf-8', 'jpg': 'image/jpeg'}
TYPE_JSON = 'application/json; charset=utf-8'
VERBES = ('GET', 'POST', 'HEAD', 'PUT', 'PATCH', 'DELETE', 'OPTIONS')
# Aucun en-tête CORS, nulle part : une page web ne lit jamais une réponse du service.
ENTETES_FIXES = {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                 'Content-Security-Policy': "default-src 'none'; sandbox", 'Connection': 'close'}
# Paramètre de requête → (forme écrite admise, conversion, valeur par défaut, ce qui est attendu).
# Les bornes et les listes de valeurs sont celles de la bibliothèque (verifier_reglages).
PARAMETRES = {
    'format': (re.compile('|'.join(TYPES)), str, 'svg', ' ou '.join(TYPES)),
    'page': (re.compile('[1-9][0-9]{0,5}'), int, 1, 'un numéro à partir de 1'),
    'echelle': (re.compile(r'[0-9]{1,2}(\.[0-9]{1,3})?'), float, ECHELLE_DEFAUT, 'un nombre, comme 2 ou 1.5'),
    'qualite': (re.compile('[0-9]{1,3}'), int, QUALITE_DEFAUT, 'un entier'),
    'texte': (re.compile('[a-z]{1,16}'), str, TEXTE_DEFAUT, 'un mot'),
    'theme': (re.compile('[a-z]{1,16}'), str, THEME_DEFAUT, 'un mot'),
}


class Refus(Exception):
    """Une demande que le service n'honore pas : statut HTTP, message, en-têtes et détails éventuels."""

    def __init__(self, statut: int, message: str, entetes: dict | None = None, details: list | None = None):
        super().__init__(message)
        self.statut, self.message, self.entetes, self.details = statut, message, entetes or {}, details


@dataclass(frozen=True)
class Reponse:
    type: str
    corps: bytes
    statut: int = 200
    entetes: dict = field(default_factory=dict)


def _json(valeur, statut: int = 200, entetes: dict | None = None) -> Reponse:
    return Reponse(TYPE_JSON, json.dumps(valeur, ensure_ascii=False).encode('utf-8'), statut, entetes or {})


def _refus_en_reponse(refus: Refus) -> Reponse:
    corps = {'erreur': refus.message}
    if refus.details:
        corps['details'] = refus.details
    return _json(corps, refus.statut, refus.entetes)


def reglages(requete: str, admis: tuple) -> dict:
    """Les réglages d'une demande, lus dans sa chaîne de requête contre la liste fermée `admis`.

    Lève Refus(400) pour un paramètre inconnu, répété, mal écrit ou hors bornes — avant tout travail.
    Un nom ou une valeur refusés ne sont pas répétés dans la réponse."""
    try:
        couples = parse_qsl(requete, keep_blank_values=True, strict_parsing=True,
                            max_num_fields=len(PARAMETRES)) if requete else []
    except ValueError:
        raise Refus(400, 'paramètres illisibles') from None
    valeurs, vus = {nom: PARAMETRES[nom][2] for nom in admis}, set()
    for nom, texte in couples:
        if nom not in admis:
            raise Refus(400, f'paramètre inconnu — admis ici : {", ".join(admis) or "aucun"}')
        forme, convertir, _, attendu = PARAMETRES[nom]
        if nom in vus or not forme.fullmatch(texte):
            raise Refus(400, f'{nom} : {"répété" if nom in vus else "valeur mal écrite"} — attendu : {attendu}')
        vus.add(nom)
        valeurs[nom] = convertir(texte)
    if valeurs.get('echelle', 0) > ECHELLE_MAX:
        raise Refus(400, f'echelle : {ECHELLE_MAX} au plus pour ce service')
    try:
        verifier_reglages(**{nom: valeurs[nom] for nom in ('texte', 'theme', 'echelle', 'qualite') if nom in valeurs})
    except ValueError as e:
        raise Refus(400, str(e)) from None
    return valeurs


def _sante(corps: bytes, r: dict) -> Reponse:
    return _json({'etat': 'ok'})


def _convertir(corps: bytes, r: dict) -> Reponse:
    page = lire(corps, r['page'], nom=NOM_RECU)         # des octets, jamais un chemin
    if r['format'] == 'svg':
        image = page.svg(r['texte'], r['theme']).encode('utf-8')
    else:
        if page.largeur * page.hauteur * r['echelle'] ** 2 > PIXELS_MAX:
            raise Refus(422, f'page de {page.largeur} × {page.hauteur} à l\'échelle {r["echelle"]:g} : ce service '
                             f'rend {PIXELS_MAX // 10 ** 6} millions de pixels au plus — réduire echelle')
        image = page.jpeg(r['echelle'], r['qualite'])
    if page.erreurs:        # un défaut du programme a laissé un trou dans le dessin : ne pas le rendre pour juste
        raise Refus(500, 'conversion incomplète : un défaut du programme, à signaler', details=page.erreurs)
    return Reponse(TYPES[r['format']], image, entetes={'X-D2I-Avertissements': str(len(page.avertissements))})


def _rapport(corps: bytes, r: dict) -> Reponse:
    pages = lire_tout(corps, nom=NOM_RECU)
    if len(pages) > PAGES_MAX:
        raise Refus(422, f'fichier de {len(pages)} pages : ce service en décrit {PAGES_MAX} au plus')
    return _json(decrire(pages).en_dict())


@dataclass(frozen=True)
class Route:
    methode: str
    chemin: str
    traiter: Callable               # (corps, réglages) → Reponse
    parametres: tuple = ()          # les seuls paramètres de requête admis
    publique: bool = False          # servie sans jeton

    @property
    def avec_corps(self) -> bool:
        return self.methode == 'POST'


# Tout ce que le service sait faire. Ce qui n'y est pas n'existe pas.
ROUTES = (
    Route('GET', '/sante', _sante, publique=True),
    Route('POST', '/convertir', _convertir, parametres=tuple(PARAMETRES)),
    Route('POST', '/rapport', _rapport),
)


def trouver(methode: str, chemin: str) -> tuple:
    """(la route, ou None ; les méthodes que ce chemin admet)."""
    admises = tuple(r.methode for r in ROUTES if r.chemin == chemin)
    return next((r for r in ROUTES if r.chemin == chemin and r.methode == methode), None), admises


def est_boucle(adresse: str) -> bool:
    """Vrai pour une adresse IP de boucle locale (127.0.0.0/8, ::1) : jugé sur l'adresse, pas sur un nom."""
    try:
        return ipaddress.ip_address(adresse).is_loopback
    except ValueError:
        return False


def nomme_cette_machine(hote: str) -> bool:
    """Vrai si un en-tête Host désigne la boucle locale, par adresse ou par « localhost »."""
    nom = hote.strip()
    nom = nom[1:].partition(']')[0] if nom.startswith('[') else nom.partition(':')[0]
    return nom.lower() == 'localhost' or est_boucle(nom)


def verifier_jeton(jeton: str) -> None:
    if len(jeton) < JETON_MIN or not jeton.isascii() or not jeton.isprintable() or ' ' in jeton:
        raise ValueError(f'jeton refusé : {JETON_MIN} caractères au moins, sans espace ni accent — en tirer un par '
                         '« python -c "import secrets; print(secrets.token_urlsafe(32))" »')


def lire_jeton(fichier: str | None = None) -> str | None:
    """Le jeton du service : celui de `fichier`, sinon celui de la variable DRAWIO2IMG_JETON, sinon None.

    Jamais lu sur la ligne de commande, que les autres comptes de la machine peuvent voir."""
    if fichier is None:
        jeton = os.environ.get(VARIABLE_JETON)
    else:
        try:
            with open(fichier, encoding='utf-8') as f:
                jeton = f.read(4096)
        except (OSError, UnicodeDecodeError) as e:
            raise ValueError(f'{fichier} : jeton illisible ({getattr(e, "strerror", None) or type(e).__name__})') from None
    if jeton is not None:
        jeton = jeton.strip()
        verifier_jeton(jeton)
    return jeton


def _sur_stderr(ligne: str) -> None:
    print(ligne, file=sys.stderr, flush=True)


class Service(ThreadingHTTPServer):
    """Le serveur : `Service(adresse, port, jeton)`, puis `serve_forever()`. Port 0 : un port libre,
    à lire dans `server_address`. Lève ValueError si l'écoute sortirait de la machine sans jeton."""

    daemon_threads = True
    allow_reuse_port = False                    # jamais deux programmes derrière le même port
    allow_reuse_address = os.name != 'nt'       # sous Windows, cette option partagerait le port

    def __init__(self, adresse: str = ADRESSE, port: int = PORT, jeton: str | None = None, *,
                 journal: Callable = _sur_stderr):
        if jeton is not None:
            verifier_jeton(jeton)
        # Une seule résolution : l'adresse jugée est celle qui sera écoutée.
        famille, _, _, _, cible = socket.getaddrinfo(adresse or None, port, type=socket.SOCK_STREAM,
                                                     flags=socket.AI_PASSIVE)[0]
        if jeton is None and not est_boucle(cible[0]):
            raise ValueError(f'écouter sur {cible[0]} ouvre le service au réseau : il lui faut un jeton '
                             f'(variable {VARIABLE_JETON}, ou --fichier-jeton)')
        self.jeton, self.delai, self.corps_max, self._journal = jeton, DELAI, CORPS_MAX, journal
        self.places = threading.BoundedSemaphore(SIMULTANEES)
        self.connexions = threading.BoundedSemaphore(CONNEXIONS_MAX)
        self.address_family = famille
        super().__init__(cible, Gestionnaire)

    def server_bind(self) -> None:
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):      # Windows : le port est à ce programme seul
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)        # sans la recherche de nom de HTTPServer : aucune requête DNS
        self.server_name, self.server_port = self.server_address[:2]

    def autoriser(self, route: Route | None, entetes) -> None:
        """L'unique décision d'accès du service ; lève Refus.

        Aucun appel venu d'une page web (en-tête Origin). Sans jeton, le service n'écoute que la boucle
        locale et n'admet que les demandes qui la nomment : un site ne peut pas se faire passer pour lui
        en changeant de nom. Avec un jeton, toute route qui n'est pas publique l'exige."""
        if entetes.get('Origin') is not None:
            raise Refus(403, 'appel depuis une page web refusé')
        if self.jeton is None:
            hotes = entetes.get_all('Host') or []
            if len(hotes) != 1 or not nomme_cette_machine(hotes[0]):
                raise Refus(403, 'en-tête Host refusé : sans jeton, le service ne répond qu\'à cette machine')
        elif route is None or not route.publique:
            schema, _, recu = entetes.get('Authorization', '').partition(' ')
            if schema.lower() != 'bearer' or not hmac.compare_digest(recu.strip().encode('utf-8'),
                                                                    self.jeton.encode('utf-8')):
                raise Refus(401, 'jeton absent ou refusé', {'WWW-Authenticate': 'Bearer'})

    def journal(self, ligne: str) -> None:
        self._journal(f'{time.strftime("%Y-%m-%d %H:%M:%S")} {ligne}')

    def process_request(self, request, client_address) -> None:
        if not self.connexions.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.connexions.release()
            raise

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.connexions.release()

    def handle_error(self, request, client_address) -> None:
        """Un client parti en cours de route : une ligne, pas une trace."""
        erreur = sys.exc_info()[1]
        self.journal(f'{client_address[0]} connexion abandonnée ({type(erreur).__name__})')


class Gestionnaire(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    route = None

    def version_string(self) -> str:
        return 'drawio2img'         # ni la version de Python, ni celle du service

    def setup(self) -> None:
        self.timeout = self.server.delai
        super().setup()

    def log_message(self, format, *args) -> None:
        """Rien : la seule ligne de journal est celle de _envoyer, qui ne cite jamais la requête."""

    def handle_expect_100(self) -> bool:
        return True         # « 100 Continue » ne part qu'une fois la demande admise : voir _corps

    def parse_request(self) -> bool:
        """HTTP/0.9 (« GET /chemin », sans version) n'a ni statut ni en-têtes : ni refus lisible, ni
        en-têtes de sécurité. Le service ne le parle pas."""
        admise = super().parse_request()
        if admise and self.request_version == 'HTTP/0.9':
            self.send_error(505)
            return False
        return admise

    def send_error(self, code, message=None, explain=None) -> None:
        """Les refus que http.server prononce seul (requête illisible, verbe inconnu) prennent la
        forme des nôtres : du JSON, sans reprendre un mot de la requête."""
        if self.request_version == 'HTTP/0.9':      # avant Python 3.14, une première ligne illisible reste notée
            self.request_version = 'HTTP/1.0'       # 0.9, et la réponse partirait sans statut ni en-têtes
        self._envoyer(_refus_en_reponse(Refus(code, 'requête refusée')))
        self._laisser_lire()

    def _traiter(self) -> None:
        try:
            reponse = self._honorer()
        except Refus as refus:
            reponse = _refus_en_reponse(refus)
        except Exception as e:      # un défaut du programme : un statut et une ligne de journal, jamais une trace
            self.server.journal(f'ERREUR interne : {type(e).__name__}')
            if mode_strict():
                traceback.print_exc()
            reponse = _refus_en_reponse(Refus(500, 'erreur interne du service'))
        self._envoyer(reponse)
        if reponse.statut >= 400:
            self._laisser_lire()

    do_GET = do_POST = do_HEAD = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _traiter

    def _honorer(self) -> Reponse:
        service = self.server
        chemin, _, requete = self.path.partition('?')
        self.route, admises = trouver(self.command, chemin)
        service.autoriser(self.route, self.headers)
        if self.route is None:
            if admises:
                raise Refus(405, 'méthode refusée pour cette route', {'Allow': ', '.join(admises)})
            raise Refus(404, 'route inconnue')
        valeurs = reglages(requete, self.route.parametres)
        if not self.route.avec_corps:
            return self.route.traiter(b'', valeurs)
        longueur = self._longueur()
        if not service.places.acquire(blocking=False):
            raise Refus(503, 'service occupé : réessayer dans un instant', {'Retry-After': '2'})
        try:
            return self.route.traiter(self._corps(longueur), valeurs)
        except (ErreurLecture, ErreurSortie) as e:
            raise Refus(422, str(e)) from None
        finally:
            service.places.release()

    def _longueur(self) -> int:
        """La taille annoncée du corps, contrôlée avant d'en lire un octet."""
        if self.headers.get('Transfer-Encoding') is not None:
            raise Refus(411, 'corps envoyé par morceaux refusé : annoncer sa taille par Content-Length')
        annonces = self.headers.get_all('Content-Length') or []
        if not annonces:
            raise Refus(411, 'Content-Length exigé')
        if len(annonces) != 1 or not re.fullmatch('[0-9]{1,12}', annonces[0].strip()):
            raise Refus(400, 'Content-Length illisible')
        longueur = int(annonces[0])
        if longueur > self.server.corps_max:
            raise Refus(413, f'fichier trop gros : {self.server.corps_max // 2 ** 20} Mo au plus')
        if not longueur:
            raise Refus(400, 'corps vide : envoyer le fichier draw.io')
        return longueur

    def _corps(self, longueur: int) -> bytes:
        """Les `longueur` octets du corps, à recevoir en entier dans le délai du service."""
        if self.headers.get('Expect', '').lower() == '100-continue' and self.request_version >= 'HTTP/1.1':
            self.send_response_only(100)
            self.end_headers()
        fin, morceaux, reste = time.monotonic() + self.server.delai, [], longueur
        try:
            while reste:
                restant = fin - time.monotonic()
                if restant <= 0:
                    raise TimeoutError
                self.connection.settimeout(restant)
                lu = self.rfile.read1(min(reste, 65536))
                if not lu:
                    raise Refus(400, 'corps plus court que son Content-Length')
                morceaux.append(lu)
                reste -= len(lu)
        except TimeoutError:
            raise Refus(408, f'corps non reçu en {self.server.delai:g} s') from None
        return b''.join(morceaux)

    def _envoyer(self, reponse: Reponse) -> None:
        self.send_response(reponse.statut)      # pose aussi Server et Date
        entetes = {'Content-Type': reponse.type, 'Content-Length': str(len(reponse.corps)), **ENTETES_FIXES,
                   **reponse.entetes}
        for nom, valeur in entetes.items():
            self.send_header(nom, valeur)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(reponse.corps)
        verbe = self.command if self.command in VERBES else '?'
        self.server.journal(f'{self.client_address[0]} {verbe} {self.route.chemin if self.route else "-"} '
                            f'{reponse.statut} {len(reponse.corps)} o')

    def _laisser_lire(self) -> None:
        """Après un refus, le corps peut encore être en route : fermer aussitôt ferait perdre la
        réponse au client. On cesse d'écrire, puis on écarte ce qui arrive, brièvement."""
        fin, reste = time.monotonic() + FERMETURE, RESTE_MAX
        try:
            self.connection.shutdown(socket.SHUT_WR)
            while reste > 0 and (restant := fin - time.monotonic()) > 0:
                self.connection.settimeout(restant)
                lu = self.connection.recv(65536)
                if not lu:
                    break
                reste -= len(lu)
        except OSError:
            pass


def _port(texte: str) -> int:
    port = int(texte)
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError('un port de 0 à 65535 (0 : un port libre)')
    return port


def _arguments():
    p = argparse.ArgumentParser(description='Service HTTP local de conversion draw.io vers SVG et JPEG.')
    p.add_argument('--version', action='version', version=f'drawio2img-service {__version__}')
    p.add_argument('--adresse', default=ADRESSE,
                   help=f'adresse d\'écoute (défaut : {ADRESSE}, cette machine seulement) ; toute autre exige un jeton')
    p.add_argument('--port', type=_port, default=PORT, help=f'port d\'écoute (défaut : {PORT} ; 0 : un port libre)')
    p.add_argument('--fichier-jeton', metavar='FICHIER',
                   help=f'fichier contenant le jeton exigé des appelants (défaut : la variable {VARIABLE_JETON})')
    return p.parse_args()


def main() -> int:
    sorties_tolerantes()
    args = _arguments()
    try:
        service = Service(args.adresse, args.port, lire_jeton(args.fichier_jeton))
    except ValueError as e:
        print(f'ERREUR : {e}', file=sys.stderr)
        return 2
    except OSError as e:
        print(f'ERREUR : écoute impossible sur {args.adresse}, port {args.port} : {e.strerror or e}', file=sys.stderr)
        return 1
    hote, port = service.server_address[:2]
    acces = 'jeton exigé' if service.jeton else 'sans jeton, cette machine seulement'
    print(f'drawio2img-service {__version__} : écoute sur http://{f"[{hote}]" if ":" in hote else hote}:{port} — '
          f'{acces} — Ctrl-C pour arrêter', file=sys.stderr, flush=True)
    try:
        service.serve_forever()
    except KeyboardInterrupt:
        print('arrêté', file=sys.stderr)
    finally:
        service.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())

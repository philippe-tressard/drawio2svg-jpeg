# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Le service HTTP (`drawio2img_service`) : ce qu'il rend, et surtout ce qu'il refuse.

Ce que ces tests tiennent : le service rend exactement ce que rend la bibliothèque ; il ne lit que
le corps de la requête, jamais un chemin ; il ne sort pas de la machine sans jeton ; chaque refus
est prononcé avant le travail, en JSON, sans trace d'exécution ni mot repris de la requête ; il
n'existe aucune route hors de sa table. Chaque service d'essai écoute un port libre de la boucle
locale et s'arrête à la fin du test.
"""
from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import time
from unittest import mock

from commun import EXEMPLES, RACINE, CasDeTest, lancer_python, sans_mode_strict, sommet_fautif, sommets_dessines

import d2i
import drawio2img_service as service_http
from drawio2img_service import ROUTES, VARIABLE_JETON, VERBES, Service

EFFETS = EXEMPLES / 'effets.drawio'
SCHEMA = EFFETS.read_bytes()
JETON = 'jeton-d-essai-' + 'x' * 30
PROGRAMME = str(RACINE / 'drawio2img_service.py')
MARQUE = 'MARQUE-A-NE-JAMAIS-REVOIR'


def page_attendue():
    return d2i.lire(SCHEMA, nom=service_http.NOM_RECU)


class CasDeService(CasDeTest):

    def service(self, jeton=None, **reglages) -> Service:
        """Un service sur un port libre, servi dans un fil et arrêté à la fin du test."""
        lignes = []
        service = Service('127.0.0.1', 0, jeton, journal=lignes.append)
        service.lignes = lignes
        for nom, valeur in reglages.items():
            setattr(service, nom, valeur)
        fil = threading.Thread(target=service.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        fil.start()
        self.addCleanup(fil.join, 10)
        self.addCleanup(service.server_close)
        self.addCleanup(service.shutdown)
        return service

    def appeler(self, service, methode: str, chemin: str, corps=None, entetes=None, jeton=None) -> tuple:
        """(statut, en-têtes, corps) d'un appel fait comme le ferait un programme client."""
        entetes = dict(entetes or {})
        if jeton:
            entetes['Authorization'] = f'Bearer {jeton}'
        connexion = http.client.HTTPConnection('127.0.0.1', service.server_address[1], timeout=60)
        try:
            connexion.request(methode, chemin, body=corps, headers=entetes)
            reponse = connexion.getresponse()
            return reponse.status, reponse.headers, reponse.read()
        finally:
            connexion.close()

    def brut(self, service, envoi: str, suite: bytes = b'', fermer: bool = False) -> bytes:
        """Réponse à des octets écrits à la main : ce qu'un client ordinaire ne sait pas envoyer."""
        port = service.server_address[1]
        with socket.create_connection(('127.0.0.1', port), timeout=30) as s:
            s.sendall(envoi.replace('HOTE', f'127.0.0.1:{port}').encode('latin-1') + suite)
            if fermer:
                s.shutdown(socket.SHUT_WR)
            return _jusqu_au_bout(s)

    def refus(self, reponse: tuple, statut: int) -> dict:
        """Vérifie la forme commune des refus et rend leur corps JSON."""
        obtenu, entetes, corps = reponse
        self.assertEqual(obtenu, statut, corps[:200])
        self.assertEqual(entetes['Content-Type'], service_http.TYPE_JSON)
        message = json.loads(corps)
        self.assertTrue(message['erreur'])
        self.assertNotIn('Traceback', corps.decode('utf-8'))
        self.assertNotIn(MARQUE, corps.decode('utf-8'))
        return message


def _jusqu_au_bout(s) -> bytes:
    recu = b''
    try:
        while morceau := s.recv(65536):
            recu += morceau
    except ConnectionError:
        pass
    return recu


def statut_brut(reponse: bytes) -> int:
    return int(reponse.split(b' ', 2)[1]) if reponse.startswith(b'HTTP/') else 0


class CeQueLeServiceRend(CasDeService):

    def test_la_sante(self):
        statut, entetes, corps = self.appeler(self.service(), 'GET', '/sante')
        self.assertEqual((statut, json.loads(corps)), (200, {'etat': 'ok'}))
        self.assertEqual(entetes['Server'], 'drawio2img')

    def test_la_conversion_est_celle_de_la_bibliotheque(self):
        service, page = self.service(), page_attendue()
        attendus = {
            '/convertir': ('image/svg+xml; charset=utf-8', page.svg().encode('utf-8')),
            '/convertir?format=svg&texte=natif&theme=clair': ('image/svg+xml; charset=utf-8',
                                                              page.svg('natif', 'clair').encode('utf-8')),
            '/convertir?format=jpg&echelle=2&qualite=80': ('image/jpeg', page.jpeg(2, 80)),
            '/convertir?format=jpg&echelle=1.5': ('image/jpeg', page.jpeg(1.5)),
        }
        for chemin, (type_attendu, corps_attendu) in attendus.items():
            with self.subTest(chemin):
                statut, entetes, corps = self.appeler(service, 'POST', chemin, SCHEMA)
                self.assertEqual((statut, entetes['Content-Type']), (200, type_attendu))
                self.assertEqual(corps, corps_attendu)
                self.assertEqual(entetes['X-D2I-Avertissements'], str(len(page.avertissements)))

    def test_le_rapport(self):
        statut, entetes, corps = self.appeler(self.service(), 'POST', '/rapport', SCHEMA)
        self.assertEqual((statut, entetes['Content-Type']), (200, service_http.TYPE_JSON))
        rapport, page = json.loads(corps), page_attendue()
        self.assertEqual(sorted(rapport), ['entree', 'pages', 'polices'])
        self.assertEqual([(p['page'], p['largeur'], p['hauteur'], p['produits'], p['erreurs']) for p in rapport['pages']],
                         [(page.nom, page.largeur, page.hauteur, [], [])])
        self.assertTrue(rapport['polices'])

    def test_les_en_tetes_de_toute_reponse(self):
        """Ni cache, ni interprétation du contenu, ni partage avec une page web — refus compris."""
        service = self.service()
        for methode, chemin, corps in (('GET', '/sante', None), ('POST', '/convertir', SCHEMA), ('GET', '/nulle-part', None),
                                       ('OPTIONS', '/convertir', None)):
            with self.subTest(chemin=chemin, methode=methode):
                _, entetes, _ = self.appeler(service, methode, chemin, corps, {'Access-Control-Request-Method': 'POST'})
                for nom, valeur in service_http.ENTETES_FIXES.items():
                    self.assertEqual(entetes[nom], valeur)
                self.assertEqual([nom for nom in entetes if nom.lower().startswith('access-control')], [])

    def test_des_demandes_simultanees(self):
        service, attendu, recus = self.service(), page_attendue().svg().encode('utf-8'), []

        def demander():
            recus.append(self.appeler(service, 'POST', '/convertir', SCHEMA))
        fils = [threading.Thread(target=demander) for _ in range(service_http.SIMULTANEES)]
        for fil in fils:
            fil.start()
        for fil in fils:
            fil.join(120)
        self.assertEqual([(statut, corps == attendu) for statut, _, corps in recus],
                         [(200, True)] * service_http.SIMULTANEES)

    def test_cent_continue_ne_part_qu_une_fois_la_demande_admise(self):
        service = self.service()
        tete = 'POST /convertir HTTP/1.1\r\nHost: HOTE\r\nExpect: 100-continue\r\nContent-Length: {}\r\n\r\n'
        admise = self.brut(service, tete.format(len(SCHEMA)), SCHEMA)
        self.assertTrue(admise.startswith(b'HTTP/1.1 100 Continue\r\n\r\nHTTP/1.1 200 '), admise[:80])
        self.assertEqual(statut_brut(self.brut(service, tete.format(service.corps_max + 1))), 413)


class CeQueLeServiceRefuse(CasDeService):

    def test_les_demandes_mal_formees(self):
        service = self.service()
        cas = (
            ('GET', '/nulle-part', None, 404), ('GET', '/', None, 404), ('GET', '/sante/', None, 404),
            ('GET', '//hote/sante', None, 404), ('GET', '/convertir', None, 405), ('POST', '/sante', b'x', 405),
            ('DELETE', '/rapport', None, 405), ('PUT', '/convertir', SCHEMA, 405),
            ('POST', '/convertir?format=png', SCHEMA, 400), ('POST', '/convertir?format=', SCHEMA, 400),
            ('POST', '/convertir?format=svg&format=jpg', SCHEMA, 400), ('POST', f'/convertir?{MARQUE}=1', SCHEMA, 400),
            ('POST', f'/convertir?texte={MARQUE}', SCHEMA, 400), ('POST', '/convertir?texte=autre', SCHEMA, 400),
            ('POST', '/convertir?theme=sombre', SCHEMA, 400), ('POST', '/convertir?page=0', SCHEMA, 400),
            ('POST', '/convertir?page=-1', SCHEMA, 400), ('POST', '/convertir?page=1e3', SCHEMA, 400),
            ('POST', '/convertir?echelle=0', SCHEMA, 400), ('POST', '/convertir?echelle=4.5', SCHEMA, 400),
            ('POST', '/convertir?echelle=nan', SCHEMA, 400), ('POST', '/convertir?qualite=96', SCHEMA, 400),
            ('POST', '/convertir?qualite=0', SCHEMA, 400), ('POST', '/convertir?format', SCHEMA, 400),
            ('POST', '/rapport?page=1', SCHEMA, 400), ('POST', '/convertir', b'', 400),
            ('POST', '/convertir', b'ceci n\'est pas un diagramme', 422), ('POST', '/convertir?page=99', SCHEMA, 422),
            ('POST', '/rapport', b'<mxfile/>', 422),
        )
        for methode, chemin, corps, statut in cas:
            with self.subTest(chemin=chemin, methode=methode):
                self.refus(self.appeler(service, methode, chemin, corps), statut)
        statut, entetes, corps = self.appeler(service, 'HEAD', '/sante')        # HEAD : le statut, sans corps
        self.assertEqual((statut, entetes['Allow'], corps), (405, 'GET', b''))

    def test_un_chemin_dans_le_corps_n_est_jamais_ouvert(self):
        """Le corps est le fichier : un chemin envoyé à sa place n'est qu'un texte illisible."""
        service = self.service()
        for corps in (str(EFFETS).encode('utf-8'), b'/etc/passwd', b'file:///etc/passwd'):
            for chemin in ('/convertir', '/rapport'):
                with self.subTest(corps=corps[:20], chemin=chemin):
                    message = self.refus(self.appeler(service, 'POST', chemin, corps), 422)
                    self.assertIn('XML illisible', message['erreur'])

    def test_la_taille_du_corps_se_juge_avant_de_le_lire(self):
        """Refus prononcés sur les seuls en-têtes : aucun octet de corps n'est envoyé."""
        service = self.service()
        tete = 'POST /convertir HTTP/1.1\r\nHost: HOTE\r\n{}\r\n'
        for entete, statut in ((f'Content-Length: {service.corps_max + 1}\r\n', 413), ('', 411),
                               ('Transfer-Encoding: chunked\r\n', 411), ('Content-Length: beaucoup\r\n', 400),
                               ('Content-Length: 5\r\nContent-Length: 6\r\n', 400), ('Content-Length: -1\r\n', 400)):
            with self.subTest(entete):
                self.assertEqual(statut_brut(self.brut(service, tete.format(entete))), statut)

    def test_un_corps_qui_n_arrive_pas(self):
        service = self.service(delai=0.4)
        tete = 'POST /convertir HTTP/1.1\r\nHost: HOTE\r\nContent-Length: 50\r\n\r\n'
        self.assertEqual(statut_brut(self.brut(service, tete, b'<mxfile>')), 408)
        self.assertEqual(statut_brut(self.brut(service, tete, b'<mxfile>', fermer=True)), 400)
        self.assertTrue(service.places.acquire(blocking=False), 'la place n\'a pas été rendue')

    def test_les_requetes_que_http_ne_comprend_pas(self):
        service = self.service()
        for envoi, statut in ((f'INFUSER /sante HTTP/1.1\r\nHost: HOTE\r\n\r\n', 501),
                              (f'GET /sante {MARQUE}\r\n\r\n', 400), ('GET /sante HTTP/9.9\r\nHost: HOTE\r\n\r\n', 505),
                              ('GET /sante\r\nHost: HOTE\r\n\r\n', 505), ('POST /convertir\r\n\r\n', 400)):
            with self.subTest(envoi[:20]):
                reponse = self.brut(service, envoi)
                self.assertEqual(statut_brut(reponse), statut)      # une ligne de statut, quelle que soit la version de Python
                self.assertIn(b'\r\nX-Content-Type-Options: nosniff\r\n', reponse)
                self.assertIn(b'"erreur"', reponse)
                self.assertNotIn(MARQUE.encode(), reponse)

    def test_service_occupe(self):
        service = self.service()
        for _ in range(service_http.SIMULTANEES):
            service.places.acquire()
        statut, entetes, corps = self.appeler(service, 'POST', '/convertir', SCHEMA)
        self.refus((statut, entetes, corps), 503)
        self.assertEqual(entetes['Retry-After'], '2')
        self.assertEqual(self.appeler(service, 'GET', '/sante')[0], 200)
        for _ in range(service_http.SIMULTANEES):
            service.places.release()
        self.assertEqual(self.appeler(service, 'POST', '/convertir', SCHEMA)[0], 200)

    def test_trop_de_connexions(self):
        service = self.service(connexions=threading.BoundedSemaphore(1))
        port = service.server_address[1]
        with socket.create_connection(('127.0.0.1', port), timeout=30) as muette:
            with socket.create_connection(('127.0.0.1', port), timeout=30) as seconde:
                self.assertEqual(_jusqu_au_bout(seconde), b'')
            muette.shutdown(socket.SHUT_WR)
            self.assertEqual(_jusqu_au_bout(muette), b'')
        fin = time.monotonic() + 10
        while not service.connexions.acquire(blocking=False):       # rendue quand le fil de la connexion finit
            self.assertLess(time.monotonic(), fin, 'la connexion fermée n\'a pas rendu sa place')
            time.sleep(0.02)
        service.connexions.release()
        self.assertEqual(self.appeler(service, 'GET', '/sante')[0], 200)

    def test_une_image_ou_un_fichier_trop_grands(self):
        service = self.service()
        with mock.patch.object(service_http, 'PIXELS_MAX', 1000):
            self.assertIn('réduire echelle', self.refus(self.appeler(service, 'POST', '/convertir?format=jpg', SCHEMA), 422)['erreur'])
            self.assertEqual(self.appeler(service, 'POST', '/convertir?format=svg', SCHEMA)[0], 200)
        deux_pages = b'<mxfile>' + 2 * b'<diagram><mxGraphModel><root><mxCell id="0"/></root></mxGraphModel></diagram>' + b'</mxfile>'
        self.assertEqual(len(json.loads(self.appeler(service, 'POST', '/rapport', deux_pages)[2])['pages']), 2)
        with mock.patch.object(service_http, 'PAGES_MAX', 1):
            self.assertIn('2 pages', self.refus(self.appeler(service, 'POST', '/rapport', deux_pages), 422)['erreur'])

    def test_un_defaut_du_programme_ne_montre_pas_de_trace(self):
        service, fautive = self.service(), sommets_dessines(EFFETS)[1]
        with sans_mode_strict(), sommet_fautif(fautive):         # le filet de sécurité rapporte le défaut
            message = self.refus(self.appeler(service, 'POST', '/convertir', SCHEMA), 500)
            self.assertIn('incomplète', message['erreur'])
            self.assertIn(fautive, message['details'][0])
            rapport = self.appeler(service, 'POST', '/rapport', SCHEMA)
            self.assertEqual((rapport[0], len(json.loads(rapport[2])['pages'][0]['erreurs'])), (200, 1))
        with sommet_fautif(fautive), mock.patch.object(service_http.traceback, 'print_exc') as trace:
            message = self.refus(self.appeler(service, 'POST', '/convertir', SCHEMA), 500)     # mode strict : il remonte
        self.assertEqual(message, {'erreur': 'erreur interne du service'})
        self.assertTrue(trace.called)
        self.assertTrue(any('ERREUR interne : RuntimeError' in ligne for ligne in service.lignes))
        self.assertEqual(self.appeler(service, 'POST', '/convertir', SCHEMA)[0], 200)

    def test_le_journal_ne_cite_ni_la_requete_ni_le_contenu(self):
        service = self.service(JETON)
        corps = SCHEMA.replace(b'</root>', f'<!-- {MARQUE} --></root>'.encode())
        self.appeler(service, 'POST', f'/convertir?{MARQUE}=1', corps, jeton=JETON)
        self.appeler(service, 'POST', f'/{MARQUE}', corps, jeton=JETON)
        self.appeler(service, 'POST', '/convertir', corps, jeton=JETON)
        self.brut(service, f'{MARQUE} /sante HTTP/1.1\r\nHost: HOTE\r\n\r\n')
        journal = '\n'.join(service.lignes)
        self.assertEqual(len(service.lignes), 4)
        self.assertIn('POST /convertir 200', journal)
        self.assertIn('POST - 404', journal)
        self.assertIn('? - 501', journal)
        for interdit in (MARQUE, JETON):
            self.assertNotIn(interdit, journal)


class QuiPeutAppeler(CasDeService):

    def test_sans_jeton_seule_cette_machine_est_servie(self):
        service = self.service()
        for hote, statut in (('127.0.0.1:1', 200), ('localhost', 200), ('LocalHost:8765', 200), ('[::1]:8765', 200),
                             ('exemple.invalid', 403), ('127.0.0.1.exemple.invalid', 403), ('localhost.exemple.invalid:80', 403),
                             ('192.0.2.10:8765', 403), ('', 403)):
            with self.subTest(hote):
                self.assertEqual(self.appeler(service, 'GET', '/sante', entetes={'Host': hote})[0], statut)
        self.assertEqual(statut_brut(self.brut(service, 'GET /sante HTTP/1.0\r\n\r\n')), 403)
        self.assertEqual(statut_brut(self.brut(service, 'GET /sante HTTP/1.1\r\nHost: HOTE\r\nHost: exemple.invalid\r\n\r\n')), 403)

    def test_une_page_web_n_est_jamais_servie(self):
        for service, jeton in ((self.service(), None), (self.service(JETON), JETON)):
            for origine in ('https://exemple.invalid', 'http://127.0.0.1:8765', 'null'):
                with self.subTest(origine, jeton=bool(jeton)):
                    self.refus(self.appeler(service, 'POST', '/convertir', SCHEMA, {'Origin': origine}, jeton), 403)

    def test_avec_un_jeton_toute_route_non_publique_l_exige(self):
        service = self.service(JETON)
        self.assertEqual(self.appeler(service, 'GET', '/sante')[0], 200)
        for presente in (None, {'Authorization': f'Bearer {JETON[:-1]}'}, {'Authorization': f'Bearer {JETON}x'},
                         {'Authorization': f'Basic {JETON}'}, {'Authorization': JETON}, {'Authorization': 'Bearer '},
                         {'Authorization': 'Bearer é'}):
            with self.subTest(presente):
                reponse = self.appeler(service, 'POST', '/convertir', SCHEMA, presente)
                self.refus(reponse, 401)
                self.assertEqual(reponse[1]['WWW-Authenticate'], 'Bearer')
        self.refus(self.appeler(service, 'GET', '/nulle-part'), 401)        # l'inconnu n'apprend pas quelles routes existent
        self.refus(self.appeler(service, 'GET', '/nulle-part', jeton=JETON), 404)
        for entetes in ({'Authorization': f'Bearer {JETON}'}, {'Authorization': f'bearer {JETON}', 'Host': 'convertisseur.exemple.invalid'}):
            self.assertEqual(self.appeler(service, 'POST', '/convertir', SCHEMA, entetes)[0], 200)

    def test_la_table_des_routes_est_fermee(self):
        """Chaque route de la table répond, exige le jeton si elle n'est pas publique, et rien d'autre n'existe."""
        service, chemins = self.service(JETON), sorted({r.chemin for r in ROUTES})
        self.assertEqual([(r.methode, r.chemin, r.publique) for r in ROUTES],
                         [('GET', '/sante', True), ('POST', '/convertir', False), ('POST', '/rapport', False)])
        for chemin in chemins:
            for verbe in VERBES:
                route = next((r for r in ROUTES if (r.methode, r.chemin) == (verbe, chemin)), None)
                corps = SCHEMA if verbe in ('POST', 'PUT', 'PATCH') else None
                with self.subTest(chemin=chemin, verbe=verbe):
                    sans = self.appeler(service, verbe, chemin, corps)[0]
                    avec = self.appeler(service, verbe, chemin, corps, jeton=JETON)[0]
                    self.assertEqual((sans, avec), ((200 if route.publique else 401), 200) if route else (401, 405))

    def test_hors_de_la_machine_il_faut_un_jeton(self):
        for adresse in ('0.0.0.0', '', '::', '192.0.2.1'):
            with self.subTest(adresse), self.assertRaisesRegex(ValueError, 'il lui faut un jeton'):
                Service(adresse, 0)
        for jeton in ('court', 'x' * 31, 'avec espace ' + 'x' * 30, 'accentué-' + 'é' * 30, 'x' * 31 + '\n'):
            with self.subTest(jeton[:12]), self.assertRaisesRegex(ValueError, 'jeton refusé'):
                Service('127.0.0.1', 0, jeton)

    def test_le_jeton_se_lit_dans_un_fichier_ou_dans_l_environnement(self):
        fichier = self.dossier_temporaire() / 'jeton'
        fichier.write_text(JETON + '\n', encoding='utf-8')
        with mock.patch.dict(os.environ, {VARIABLE_JETON: 'y' * 40}):
            self.assertEqual(service_http.lire_jeton(str(fichier)), JETON)
            self.assertEqual(service_http.lire_jeton(), 'y' * 40)
            with self.assertRaisesRegex(ValueError, 'jeton illisible'):
                service_http.lire_jeton(str(fichier) + '.absent')
        with mock.patch.dict(os.environ, {VARIABLE_JETON: ''}), self.assertRaisesRegex(ValueError, 'jeton refusé'):
            service_http.lire_jeton()
        with mock.patch.dict(os.environ):
            os.environ.pop(VARIABLE_JETON, None)
            self.assertIsNone(service_http.lire_jeton())


class LaCommande(CasDeService):

    def lancer(self, *arguments, **environnement) -> subprocess.CompletedProcess:
        with mock.patch.dict(os.environ, environnement):
            if VARIABLE_JETON not in environnement:
                os.environ.pop(VARIABLE_JETON, None)
            return lancer_python(PROGRAMME, *arguments, delai=60)

    def test_les_refus_de_demarrer_tiennent_en_une_ligne(self):
        occupe = self.service().server_address[1]
        cas = ((('--port', str(occupe)), {}, 1, 'écoute impossible'),
               (('--adresse', '0.0.0.0', '--port', '0'), {}, 2, 'il lui faut un jeton'),
               (('--port', '0'), {VARIABLE_JETON: 'trop-court'}, 2, 'jeton refusé'),
               (('--port', '0', '--fichier-jeton', str(RACINE / 'absent')), {}, 2, 'jeton illisible'))
        for arguments, environnement, code, message in cas:
            with self.subTest(message):
                resultat = self.lancer(*arguments, **environnement)
                self.assertEqual(resultat.returncode, code, resultat.stderr)
                self.assertIn(message, resultat.stderr)
                self.assertEqual(len(resultat.stderr.strip().splitlines()), 1, resultat.stderr)
                self.assertNotIn('trop-court', resultat.stderr)

    def test_la_commande_lancee_sert(self):
        """Le programme tel qu'on le lance : il annonce son adresse, puis répond."""
        environnement = {k: v for k, v in os.environ.items() if k != VARIABLE_JETON}
        processus = subprocess.Popen([sys.executable, '-B', PROGRAMME, '--port', '0'], stderr=subprocess.PIPE,
                                     env={**environnement, 'PYTHONIOENCODING': 'utf-8', 'PYTHONPATH': str(RACINE)})
        garde = threading.Timer(60, processus.kill)        # un programme muet ne bloque pas la suite
        garde.start()
        try:
            annonce = processus.stderr.readline().decode('utf-8')
            self.assertIn('sans jeton, cette machine seulement', annonce)
            port = int(annonce.split('http://127.0.0.1:')[1].split()[0])
            connexion = http.client.HTTPConnection('127.0.0.1', port, timeout=30)
            connexion.request('POST', '/convertir?format=jpg', body=SCHEMA)
            reponse = connexion.getresponse()
            self.assertEqual((reponse.status, reponse.read()[:3]), (200, b'\xff\xd8\xff'))
            connexion.close()
        finally:
            garde.cancel()
            processus.kill()
            processus.wait(30)
            processus.stderr.close()

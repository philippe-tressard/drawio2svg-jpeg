# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Téléchargement de la bibliothèque : la vérification TLS, et le conseil donné après un échec.

Hors réseau : rien ne se connecte. Le défaut d'origine (proxy d'entreprise dont le certificat n'a pas
d'Authority Key Identifier, refusé par Python 3.13 et suivants) ne se reproduit pas sans un tel
proxy ; ces tests tiennent la vérification qui reste exigée et le drapeau qui ne doit plus l'être.
"""
from __future__ import annotations

import importlib.util
import ssl
import urllib.error

from commun import RACINE, CasDeTest

_spec = importlib.util.spec_from_file_location('telecharger_bibliotheque',
                                               RACINE / 'outils' / 'telecharger_bibliotheque.py')
tb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tb)


class TestContexteTls(CasDeTest):

    def test_verification_gardee(self):
        contexte = tb.contexte_tls()
        self.assertEqual(contexte.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(contexte.check_hostname)

    def test_controle_strict_retire(self):
        self.assertFalse(tb.contexte_tls().verify_flags & ssl.VERIFY_X509_STRICT)


class TestConseil(CasDeTest):

    def test_certificat_refuse(self):
        erreur = urllib.error.URLError(ssl.SSLCertVerificationError('certificate verify failed'))
        texte = tb.conseil(erreur)
        self.assertIn('certificat', texte)
        self.assertNotIn('HTTPS_PROXY', texte)
        self.assertIn(tb.SANS_BIBLIOTHEQUE, texte)

    def test_reseau_injoignable(self):
        texte = tb.conseil(urllib.error.URLError(OSError('Name or service not known')))
        self.assertIn('HTTPS_PROXY', texte)
        self.assertIn(tb.SANS_BIBLIOTHEQUE, texte)

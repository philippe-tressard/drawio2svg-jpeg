# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Outillage du poste : le hook `pre-commit` est EXÉCUTÉ par un vrai `git commit`, dans des dépôts
jetables. Relire son texte ne prouverait rien : un contrôle qui ne sait pas échouer sort vert.

Ces essais n'utilisent ni Pillow ni la bibliothèque de draw.io, et ne lisent que le texte et git :
ils servent au contrôle rapide d'avant commit comme à la CI.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import unittest
from pathlib import Path

from commun import RACINE, CasDeTest

CROCHET = RACINE / '.githooks' / 'pre-commit'
REFUS = 'Commit refusé'
INCONNU = 'INCONNU'


def environnement_git(accueil: Path) -> dict:
    """Environnement d'un git jetable : rien de celui du poste, et surtout aucune variable GIT_* —
    ces essais tournent aussi depuis le hook pre-commit du dépôt, qui en pose (GIT_DIR, GIT_INDEX_FILE)."""
    base = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    base.update(HOME=str(accueil), GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                GIT_TERMINAL_PROMPT='0', GIT_AUTHOR_NAME='essai', GIT_AUTHOR_EMAIL='essai@example.invalid',
                GIT_COMMITTER_NAME='essai', GIT_COMMITTER_EMAIL='essai@example.invalid')
    return base


class DepotJetable:
    """Une origine nue, un clone armé comme le poste (core.hooksPath relatif) et un second clone qui
    fait avancer l'origine, comme la fusion d'une PR par quelqu'un d'autre."""

    def __init__(self, dossier: Path, controles: int = 0):
        self.dossier = dossier
        self.env = environnement_git(dossier / 'accueil')
        (dossier / 'accueil').mkdir()
        self.origine, self.clone, self.autre = dossier / 'origine.git', dossier / 'clone', dossier / 'autre'
        self.git('init', '-q', '--bare', '-b', 'main', str(self.origine), dans=dossier)
        self.git('clone', '-q', str(self.origine), str(self.autre), dans=dossier)
        self.valider(self.autre, 'f', 'un')
        self.git('push', '-q', 'origin', 'main', dans=self.autre)
        self.git('clone', '-q', str(self.origine), str(self.clone), dans=dossier)
        (self.clone / '.githooks').mkdir()
        shutil.copy(CROCHET, self.clone / '.githooks' / 'pre-commit')
        (self.clone / 'outils').mkdir()
        # Les contrôles rapides du dépôt réel ne sont pas l'objet de ces essais : un témoin à code réglable.
        (self.clone / 'outils' / 'controles.sh').write_text(f'#!/bin/sh\nexit {controles}\n', encoding='utf-8')
        self.git('config', 'core.hooksPath', '.githooks', dans=self.clone)

    def git(self, *arguments, dans=None, env=None, ok=True) -> subprocess.CompletedProcess:
        fait = subprocess.run(['git', '-c', 'commit.gpgsign=false', *arguments], cwd=dans or self.clone,
                              env={**self.env, **(env or {})}, capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=120)
        if ok and fait.returncode:
            raise AssertionError(f'git {" ".join(arguments)} : {fait.stdout}{fait.stderr}')
        return fait

    def valider(self, dans: Path, fichier: str, texte: str, env=None) -> subprocess.CompletedProcess:
        with (dans / fichier).open('a', encoding='utf-8') as f:
            f.write(texte + '\n')
        self.git('add', fichier, dans=dans)
        return self.git('commit', '-q', '-m', texte, dans=dans, env=env, ok=False)

    def origine_avance(self):
        """Une PR fusionnée par un autre : origin/main avance, sans que le clone le sache."""
        self.valider(self.autre, 'f', 'deux')
        self.git('push', '-q', 'origin', 'main', dans=self.autre)

    def rendre_origine_injoignable(self):
        """Hors ligne : l'adresse de l'origine ne mène plus nulle part (rien n'est supprimé : sous Windows,
        les objets git sont en lecture seule et rmtree échouerait)."""
        self.git('remote', 'set-url', 'origin', str(self.dossier / 'inexistant.git'))

    def commit(self, env=None) -> subprocess.CompletedProcess:
        return self.valider(self.clone, 'g', 'essai', env=env)


class CrochetPreCommit(CasDeTest):

    def depot(self, controles: int = 0) -> DepotJetable:
        return DepotJetable(self.dossier_temporaire(), controles)

    def refuse(self, fait) -> bool:
        return fait.returncode != 0 and REFUS in fait.stderr

    def test_main_en_retard_est_refusee(self):
        d = self.depot()
        d.origine_avance()
        fait = d.commit()
        self.assertTrue(self.refuse(fait), fait.stderr)
        self.assertIn('1 commit', fait.stderr)

    def test_branche_de_lot_sans_amont_en_retard_est_refusee(self):
        """Le défaut des tickets 4 et 11 : sans amont, `@{u}` ne mesurait rien et le commit passait."""
        d = self.depot()
        d.origine_avance()
        d.git('switch', '-q', '-c', 'lot')
        self.assertNotEqual(d.git('rev-parse', '--abbrev-ref', '@{u}', ok=False).returncode, 0)
        fait = d.commit()
        self.assertTrue(self.refuse(fait), fait.stderr)

    def test_branche_de_lot_avec_commits_propres_en_retard_est_refusee(self):
        d = self.depot()
        d.git('switch', '-q', '-c', 'lot')
        d.git('commit', '-q', '--allow-empty', '-m', 'propre', env={'ALLOW_STALE': '1'})
        d.origine_avance()
        self.assertTrue(self.refuse(d.commit()))

    def test_branche_a_jour_est_acceptee(self):
        d = self.depot()
        d.git('switch', '-q', '-c', 'lot')
        fait = d.commit()
        self.assertEqual(fait.returncode, 0, fait.stderr)

    def test_retard_rattrape_apres_fusion_est_accepte(self):
        d = self.depot()
        d.origine_avance()
        d.git('fetch', '-q')
        d.git('merge', '-q', '--ff-only', 'origin/main')
        self.assertEqual(d.commit().returncode, 0)

    def test_fusion_de_resynchronisation_est_acceptee(self):
        """Ce que la fusion apporte n'est pas du retard : sinon elle ne pourrait jamais être validée."""
        d = self.depot()
        d.git('switch', '-q', '-c', 'lot')
        d.valider(d.clone, 'g', 'propre', env={'ALLOW_STALE': '1'})
        d.origine_avance()
        d.git('fetch', '-q')
        d.git('merge', '-q', '--no-commit', '--no-ff', 'origin/main')
        fait = d.git('commit', '-q', '-m', 'fusion', ok=False)
        self.assertEqual(fait.returncode, 0, fait.stderr)

    def test_derogation_allow_stale(self):
        d = self.depot()
        d.origine_avance()
        self.assertEqual(d.commit(env={'ALLOW_STALE': '1'}).returncode, 0)

    def test_origine_injoignable_se_dit_et_juge_la_derniere_copie(self):
        """Hors ligne : le retard déjà connu refuse encore, et le fetch raté se dit (INCONNU)."""
        d = self.depot()
        d.origine_avance()
        d.git('fetch', '-q')
        d.rendre_origine_injoignable()
        fait = d.commit()
        self.assertTrue(self.refuse(fait), fait.stderr)
        self.assertIn(INCONNU, fait.stderr)

    def test_origine_injoignable_et_a_jour_est_accepte_en_le_disant(self):
        d = self.depot()
        d.rendre_origine_injoignable()
        fait = d.commit()
        self.assertEqual(fait.returncode, 0, fait.stderr)
        self.assertIn(INCONNU, fait.stderr)

    def test_sans_origin_main_le_retard_est_inconnu_et_dit(self):
        """Jamais un vert silencieux : sans référence à comparer, le hook le dit."""
        d = self.depot()
        d.git('remote', 'remove', 'origin')
        fait = d.commit()
        self.assertEqual(fait.returncode, 0, fait.stderr)
        self.assertIn(INCONNU, fait.stderr)

    def test_controles_rapides_en_ecart_refusent(self):
        d = self.depot(controles=1)
        self.assertNotEqual(d.commit().returncode, 0)

    def test_controles_rapides_inconnus_laissent_passer(self):
        """Code 2 de outils/controles.sh : un contrôle n'a pas pu s'exécuter, la CI tranche."""
        d = self.depot(controles=2)
        self.assertEqual(d.commit().returncode, 0)


if __name__ == '__main__':
    unittest.main()

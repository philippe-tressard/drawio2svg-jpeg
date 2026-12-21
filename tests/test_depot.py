# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Ce que le dépôt publie : la liste blanche du `.gitignore` et les fichiers suivis (CLAUDE.md, règle 4).

Le dépôt est public : un historique git garde ce qu'on y met. Deux contrôles, qui ne lisent que git :
 - tout fichier suivi qui n'est pas du code Python est nommé dans FICHIERS_NON_CODE — un diagramme,
   une image ou une sortie de plus entre par une ligne écrite et relue, jamais par mégarde ;
 - le `.gitignore` refuse, à tous les étages, ce qui n'est pas admis (un dossier admis ne l'est que
   pour ses extensions).

Hors d'un dépôt git (archive, paquet installé), rien ne peut être jugé : le test est SAUTÉ en disant
INCONNU — et ÉCHOUE en CI (variable CI), où un contrôle sauté ne doit pas passer pour réussi.
"""
from __future__ import annotations

import os
import subprocess
import unittest

from commun import RACINE, CasDeTest

# Tout fichier suivi qui n'est pas du Python, nommé un à un. Une entrée qui ne désigne plus un fichier
# suivi fait échouer le test : une exception qui ne sert plus n'est pas gardée.
FICHIERS_NON_CODE = frozenset('''
.claude/env-report.sh .claude/settings.json .gitattributes .githooks/pre-commit .gitignore
.github/ISSUE_TEMPLATE/config.yml .github/ISSUE_TEMPLATE/evolution.yml
.github/ISSUE_TEMPLATE/plantage.yml .github/ISSUE_TEMPLATE/schema-mal-converti.yml
.github/dependabot.yml .github/pull_request_template.md .github/requirements-ci.txt
.github/workflows/ci.yml
CHANGELOG.md CLAUDE.md CONTRIBUTING.md LICENSE LICENSES/Apache-2.0.txt LICENSES/LicenseRef-drawio-formes.txt
MENTIONS-TIERCES.md README.md REUSE.toml SECURITY.md pyproject.toml
docs/FONCTIONNEMENT.md docs/LIMITES.md docs/images/apercu.jpg
exemples/apercu.drawio exemples/aretes.drawio exemples/effets.drawio exemples/formes_arete.drawio
exemples/libelles.drawio
outils/controles.sh
tests/donnees/approches.svg tests/donnees/complet.svg
'''.split())

# Ce que la liste blanche doit refuser, par dossier admis (les cas du ticket 5 et leurs voisins).
A_REFUSER = (
    'exemples/x.svg', 'exemples/sortie/effets.svg', 'exemples/sortie/effets.jpg', 'exemples/x.png',
    'tests/donnees/reel.drawio', 'tests/donnees/x.jpg', 'tests/temoins/x.drawio', 'tests/x.svg',
    'docs/z.drawio', 'docs/images/x.png', 'docs/x.svg',
    'd2i/sortie.svg', 'd2i/sous/sortie.jpg', 'd2i/stencils.min.js', 'comparaison/x.drawio',
    'outils/stencils.min.js', 'outils/x.jpg', 'bibliotheque/stencils.min.js', 'sortie/x.svg', 'x.drawio',
    '.github/x.json', '.github/workflows/x.zip', '.githooks/x.bak', 'LICENSES/x.bin',
)
# Ce qu'elle doit admettre : de quoi prouver que le refus ci-dessus ne tient pas à une règle trop large.
A_ADMETTRE = (
    'd2i/nouveau.py', 'd2i/sous/nouveau.py', 'comparaison/nouveau.py', 'outils/nouveau.py', 'outils/nouveau.sh',
    'tests/test_nouveau.py', 'tests/temoins/nouveau.py', 'tests/donnees/nouveau.svg',
    'exemples/nouveau.drawio', 'docs/images/apercu.jpg', 'docs/NOUVEAU.md',
    '.github/workflows/nouveau.yml', '.github/ISSUE_TEMPLATE/nouveau.yml', 'LICENSES/Apache-2.0.txt',
)


def fichiers_suivis_hors_code(suivis) -> list:
    """Fichiers suivis qui ne sont ni du Python ni nommés dans FICHIERS_NON_CODE."""
    return sorted(f for f in suivis if not f.endswith('.py') and f not in FICHIERS_NON_CODE)


def entrees_mortes(suivis) -> list:
    """Entrées de FICHIERS_NON_CODE qui ne désignent plus un fichier suivi."""
    return sorted(FICHIERS_NON_CODE - set(suivis))


def git(*arguments: str, entree=None):
    """Résultat de git dans le dépôt, ou None si git est absent, illisible ou si ce n'est pas un dépôt
    (code 128 : une erreur de git n'est jamais lue comme « rien à signaler »)."""
    env = {k: v for k, v in os.environ.items() if k not in ('GIT_DIR', 'GIT_WORK_TREE')}
    try:
        fait = subprocess.run(['git', *arguments], cwd=RACINE, env=env, input=entree, capture_output=True,
                              text=True, encoding='utf-8', errors='replace', timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return fait if fait.returncode in (0, 1) else None


def ignores(chemins) -> set:
    """Parmi `chemins`, ceux que le .gitignore écarte (suivis ou non : --no-index)."""
    fait = git('check-ignore', '--no-index', '-z', '--stdin', entree=''.join(c + '\0' for c in chemins))
    if fait is None:
        raise AssertionError('git check-ignore illisible')
    return {c for c in fait.stdout.split('\0') if c}


class Depot(CasDeTest):

    def exiger_depot_git(self):
        """Le dépôt, ou INCONNU : saute, ou échoue en CI."""
        fait = git('rev-parse', '--show-toplevel')
        if fait is not None and fait.returncode == 0:
            return
        message = 'INCONNU : pas un dépôt git (archive, paquet installé) — fichiers publiés non contrôlés'
        if os.environ.get('CI'):
            self.fail(message)
        self.skipTest(message)

    def suivis(self) -> list:
        self.exiger_depot_git()
        fait = git('ls-files', '-z')
        self.assertIsNotNone(fait, 'git ls-files illisible')
        suivis = [f for f in fait.stdout.split('\0') if f]
        self.assertTrue(suivis, 'git ls-files : aucun fichier suivi (un contrôle qui ne lit rien ne contrôle rien)')
        return suivis

    def test_tout_fichier_suivi_hors_code_est_declare(self):
        self.assertEqual(fichiers_suivis_hors_code(self.suivis()), [])

    def test_aucune_entree_declaree_ne_manque(self):
        self.assertEqual(entrees_mortes(self.suivis()), [])

    def test_la_liste_blanche_refuse_ce_qui_n_est_pas_admis(self):
        self.exiger_depot_git()
        self.assertEqual(sorted(set(A_REFUSER) - ignores(A_REFUSER)), [], 'ces chemins ne sont pas ignorés')

    def test_la_liste_blanche_admet_ce_qui_est_admis(self):
        self.exiger_depot_git()
        self.assertEqual(sorted(ignores(A_ADMETTRE)), [], 'ces chemins sont ignorés à tort')

    def test_aucun_fichier_suivi_n_est_ignore(self):
        """Un fichier suivi que le .gitignore refuserait : la liste blanche et le dépôt se contredisent."""
        self.assertEqual(sorted(ignores(self.suivis())), [])


class ControlesQuiSaventEchouer(CasDeTest):
    """Les décisions sont essayées sur un défaut fabriqué : un contrôle incapable d'échouer ne prouve rien."""

    def test_un_diagramme_de_plus_sous_tests_est_refuse(self):
        suivis = sorted(FICHIERS_NON_CODE) + ['tests/donnees/reel.drawio', 'exemples/sortie/effets.svg', 'd2i/x.py']
        self.assertEqual(fichiers_suivis_hors_code(suivis), ['exemples/sortie/effets.svg', 'tests/donnees/reel.drawio'])

    def test_une_entree_sans_fichier_est_relevee(self):
        suivis = sorted(FICHIERS_NON_CODE - {'docs/LIMITES.md'})
        self.assertEqual(entrees_mortes(suivis), ['docs/LIMITES.md'])

    def test_l_etat_sain_ne_releve_rien(self):
        suivis = sorted(FICHIERS_NON_CODE) + ['d2i/x.py', 'tests/test_x.py']
        self.assertEqual((fichiers_suivis_hors_code(suivis), entrees_mortes(suivis)), ([], []))


if __name__ == '__main__':
    unittest.main()

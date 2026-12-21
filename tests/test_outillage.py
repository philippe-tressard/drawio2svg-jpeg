# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Outillage du poste : le hook `pre-commit`, `outils/controles.sh` et `outils/signaler-echec-ci.py` sont
EXÉCUTÉS, dans des dépôts jetables. Relire leur texte ne prouverait rien : un contrôle qui ne sait pas
échouer sort vert.

Ces essais n'utilisent ni Pillow ni la bibliothèque de draw.io, et ne lisent que le texte et git :
ils servent au contrôle rapide d'avant commit comme à la CI.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import shutil
import stat
import subprocess
import sys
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


def _charger_signaleur():
    """outils/signaler-echec-ci.py : le tiret du nom interdit `import`."""
    spec = importlib.util.spec_from_file_location('signaler_echec_ci', RACINE / 'outils' / 'signaler-echec-ci.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ALERTE = """      - name: Alerte d'échec
        if: failure()
        run: python outils/signaler-echec-ci.py --signaler
"""
WORKFLOW_SAIN = f"""name: CI
on:
  push:
    branches: [main]
jobs:
  controles:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@abc
      - name: Contrôles
        run: sh outils/controles.sh
{ALERTE}  second:
    runs-on: ubuntu-latest
    steps:
      - run: echo
{ALERTE}"""


def reindente(texte: str, pas: int) -> str:
    """Le même YAML avec `pas` espaces par niveau au lieu de 2 (une indentation valide qui en vaut une autre)."""
    return '\n'.join(' ' * ((len(l) - len(l.lstrip())) // 2 * pas) + l.lstrip() for l in texte.split('\n'))


class AlerteDEchecDeLaCI(CasDeTest):
    """`signaler-echec-ci.py --verifier` : chaque job finit par l'alerte. Un contrôle qui lit mal un
    workflow valide sortirait vert sans avoir rien lu — chaque forme fautive est essayée."""

    @classmethod
    def setUpClass(cls):
        cls.signaleur = _charger_signaleur()

    def sans_alerte(self, texte: str) -> list:
        return self.signaleur.jobs_sans_alerte(texte)

    def test_workflow_sain(self):
        self.assertEqual(self.sans_alerte(WORKFLOW_SAIN), [])

    def test_job_sans_alerte(self):
        fautif = WORKFLOW_SAIN.replace(ALERTE + '  second:', '  second:')
        self.assertEqual(self.sans_alerte(fautif), ['controles'])

    def test_alerte_qui_n_est_pas_le_dernier_pas(self):
        fautif = WORKFLOW_SAIN.replace(ALERTE + '  second:', ALERTE + '      - run: echo après\n  second:')
        self.assertEqual(self.sans_alerte(fautif), ['controles'])

    def test_alerte_sans_condition_d_echec(self):
        self.assertEqual(self.sans_alerte(WORKFLOW_SAIN.replace('if: failure()', 'if: always()')), ['controles', 'second'])

    def test_une_autre_indentation_est_lue_aussi(self):
        """Quatre espaces par niveau : valide en YAML. Lu à deux espaces, aucun job n'était trouvé et
        le contrôle sortait vert sans rien contrôler."""
        self.assertEqual(self.sans_alerte(reindente(WORKFLOW_SAIN, 4)), [])
        fautif = reindente(WORKFLOW_SAIN.replace(ALERTE + '  second:', '  second:'), 4)
        self.assertEqual(self.sans_alerte(fautif), ['controles'])

    def test_liste_de_pas_au_meme_niveau_que_steps(self):
        sain = WORKFLOW_SAIN.replace('\n      - ', '\n    - ').replace('\n        ', '\n      ')
        self.assertEqual(self.sans_alerte(sain), [])

    def test_steps_suivi_d_un_commentaire(self):
        self.assertEqual(self.sans_alerte(WORKFLOW_SAIN.replace('    steps:\n', '    steps: # les pas\n')), [])

    def declencheur(self, on: str):
        return self.signaleur.declencheur_push_non_signale(f'name: CI\non:\n{on}jobs:\n  j:\n    steps:\n      - run: x\n')

    def test_push_limite_a_la_branche_principale_est_signale(self):
        for on in ('  push:\n    branches: [main]\n  pull_request:\n', '  push:\n    branches:\n      - main\n',
                   "  push:\n    branches: ['main']\n", '  pull_request:\n', '  schedule:\n    - cron: "0 3 * * 1"\n',
                   '  workflow_dispatch:\n', '  push:\n      branches: [main]\n'):
            with self.subTest(on=on):
                self.assertIsNone(self.declencheur(on))

    def test_push_qui_peut_tourner_hors_de_la_branche_principale_est_releve(self):
        """L'alerte ne parle que de refs/heads/main : un rouge sur une étiquette ou une autre branche resterait muet."""
        for on in ('  push:\n', '  push:\n  pull_request:\n', '  push:\n    branches: [main, dev]\n',
                   "  push:\n    branches: ['**']\n", '  push:\n    branches-ignore: [dev]\n',
                   '  push:\n    tags: ["v*"]\n', '  push:\n    branches: [main]\n    tags: ["v*"]\n',
                   '  push:\n    branches:\n      - main\n      - release\n'):
            with self.subTest(on=on):
                self.assertIsNotNone(self.declencheur(on))

    def test_forme_en_ligne_du_declencheur(self):
        for ligne, releve in (('on: push', True), ('on: [push, pull_request]', True), ('on: pull_request', False),
                              ('on: {push: {branches: [main]}}', True)):
            with self.subTest(ligne=ligne):
                resultat = self.signaleur.declencheur_push_non_signale(f'{ligne}\njobs:\n  j:\n    steps:\n      - run: x\n')
                self.assertEqual(resultat is not None, releve)

    def test_un_declencheur_non_signale_fait_echouer_verifier(self):
        code, message = self.verifier(ci__yml=WORKFLOW_SAIN.replace('    branches: [main]\n', ''))
        self.assertEqual(code, 1)
        self.assertIn('push', message)

    def test_job_sans_pas(self):
        """Un job qui appelle un workflow réutilisable n'a pas de pas : il n'a donc pas d'alerte."""
        self.assertEqual(self.sans_alerte(WORKFLOW_SAIN + '  appelle:\n    uses: ./.github/workflows/x.yml\n'), ['appelle'])

    def verifier(self, **fichiers) -> tuple:
        dossier = self.dossier_temporaire()
        for nom, texte in fichiers.items():
            (dossier / nom.replace('__', '.')).write_text(texte, encoding='utf-8')
        sortie = io.StringIO()
        with contextlib.redirect_stderr(sortie), contextlib.redirect_stdout(io.StringIO()):
            code = self.signaleur.verifier(dossier)
        return code, sortie.getvalue()

    def test_verifier_workflow_sain(self):
        self.assertEqual(self.verifier(ci__yml=WORKFLOW_SAIN)[0], 0)

    def test_verifier_lit_aussi_les_fichiers_yaml(self):
        code, message = self.verifier(ci__yaml=WORKFLOW_SAIN.replace(ALERTE + '  second:', '  second:'))
        self.assertEqual(code, 1)
        self.assertIn('controles', message)

    def test_verifier_sans_aucun_workflow(self):
        self.assertEqual(self.verifier()[0], 1)

    def test_verifier_un_fichier_ou_aucun_job_n_est_lu(self):
        """`jobs:` sans rien d'exploitable dessous : rien n'a été lu, ce n'est pas un vert."""
        self.assertEqual(self.verifier(ci__yml='name: CI\njobs:\n')[0], 1)


def _executable(chemin: Path, texte: str):
    chemin.write_text(texte, encoding='utf-8')
    chemin.chmod(chemin.stat().st_mode | stat.S_IXUSR)


class ControlesDuDepot(CasDeTest):
    """`outils/controles.sh` dans une copie jetable : ses sorties (0 juste, 1 écart, 2 INCONNU) et le
    périmètre de son nettoyage. Les outils tiers sont des témoins : seul le script est jugé."""

    def copie(self, git: bool = True) -> Path:
        dossier = self.dossier_temporaire()
        depot = dossier / 'depot'
        for nom in ('outils/controles.sh', 'outils/lancer_tests.py', 'outils/signaler-echec-ci.py', '.github/workflows/ci.yml'):
            (depot / nom).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(RACINE / nom, depot / nom)
        (depot / 'tests').mkdir()
        (depot / 'tests' / 'test_ok.py').write_text('import unittest\n\n\nclass T(unittest.TestCase):\n'
                                                    '    def test(self):\n        pass\n', encoding='utf-8')
        (depot / '.githooks').mkdir()
        _executable(depot / '.githooks' / 'pre-commit', '#!/bin/sh\n')
        (depot / '.claude').mkdir()
        _executable(depot / '.claude' / 'env-report.sh', '#!/bin/bash\n')
        # Outils tiers factices : python (sauf `-m reuse`, absent) et reuse (qui réussit toujours).
        (dossier / 'bin').mkdir()
        _executable(dossier / 'bin' / 'python', f'#!/bin/sh\nif [ "$1" = -m ] && [ "$2" = reuse ]; then exit 1; fi\n'
                                                f'exec "{Path(sys.executable).as_posix()}" "$@"\n')
        _executable(dossier / 'bin' / 'reuse', '#!/bin/sh\nexit 0\n')
        self.env = {**environnement_git(dossier), 'PYTHON': str(dossier / 'bin' / 'python'),
                    'PATH': str(dossier / 'bin') + os.pathsep + os.environ['PATH']}
        self.depot = depot
        if git:
            for commande in (['init', '-q'], ['add', '-A']):
                subprocess.run(['git', *commande], cwd=depot, env=self.env, check=True, capture_output=True)
            for nom in ('outils/controles.sh', 'outils/lancer_tests.py', 'outils/signaler-echec-ci.py', '.githooks/pre-commit',
                        '.claude/env-report.sh'):
                subprocess.run(['git', 'update-index', '--chmod=+x', nom], cwd=depot, env=self.env, check=True)
        return depot

    def lancer(self, *arguments) -> subprocess.CompletedProcess:
        return subprocess.run(['sh', 'outils/controles.sh', *arguments], cwd=self.depot, env=self.env,
                              capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=240)

    def test_un_depot_sain_est_juste(self):
        self.copie()
        fait = self.lancer()
        self.assertEqual((fait.returncode, 'Tout est juste.' in fait.stdout), (0, True), fait.stdout + fait.stderr)

    def test_un_test_en_echec_fait_echouer(self):
        self.copie()
        (self.depot / 'tests' / 'test_ko.py').write_text(
            'import unittest\n\n\nclass T(unittest.TestCase):\n    def test(self):\n        self.fail("x")\n', encoding='utf-8')
        self.assertEqual(self.lancer().returncode, 1)

    def test_un_script_a_shebang_hors_mode_executable_fait_echouer(self):
        self.copie()
        subprocess.run(['git', 'update-index', '--chmod=-x', '.githooks/pre-commit'], cwd=self.depot, env=self.env, check=True)
        fait = self.lancer()
        self.assertEqual(fait.returncode, 1, fait.stdout)
        self.assertIn('.githooks/pre-commit : shebang', fait.stdout)

    def test_hors_d_un_depot_git_le_resultat_est_inconnu_pas_juste(self):
        self.copie(git=False)
        fait = self.lancer()
        self.assertEqual(fait.returncode, 2, fait.stdout + fait.stderr)
        self.assertIn(INCONNU, fait.stderr)

    def test_le_nettoyage_reste_dans_les_dossiers_du_projet(self):
        """Il sortait de sa copie : un __pycache__ d'une autre copie de travail ou d'un environnement
        virtuel posé sous la racine disparaissait aussi."""
        self.copie()
        ailleurs = ('.claude/worktrees/autre/d2i', 'bibliotheque/sous', '.venv/lib', 'inconnu')
        dedans = ('d2i', 'comparaison/sous', 'outils', 'tests/sous')
        for chemin in ailleurs + dedans:
            (self.depot / chemin / '__pycache__').mkdir(parents=True)
        self.assertEqual(self.lancer().returncode, 0)
        self.assertEqual([c for c in ailleurs if not (self.depot / c / '__pycache__').exists()], [])
        self.assertEqual([c for c in dedans if (self.depot / c / '__pycache__').exists()], [])


def _charger_lanceur():
    spec = importlib.util.spec_from_file_location('lancer_tests', RACINE / 'outils' / 'lancer_tests.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LanceurDeTests(CasDeTest):
    """`outils/lancer_tests.py` répartit la suite entre des processus et rend le verdict de l'ensemble.
    Un lanceur qui perd un test, ou rend vert sur un échec, est pire qu'une suite lente."""

    @classmethod
    def setUpClass(cls):
        cls.lanceur = _charger_lanceur()

    def test_chaque_test_est_dans_un_seul_groupe(self):
        ids = [f'm.C.t{i}' for i in range(40)]
        groupes = self.lanceur.repartir(ids, {'m.C.t0': 90.0, 'm.C.t1': 80.0, 'm.C.t2': 40.0}, 4)
        self.assertEqual(sorted(i for g in groupes for i in g), sorted(ids))
        self.assertEqual(len(groupes), 4)

    def test_les_tests_lourds_ne_s_empilent_pas(self):
        poids = {'m.C.a': 90.0, 'm.C.b': 80.0, 'm.C.c': 40.0, 'm.C.d': 30.0}
        groupes = self.lanceur.repartir(list(poids) + [f'm.C.x{i}' for i in range(50)], poids, 4)
        self.assertEqual([sum(1 for i in g if i in poids) for g in groupes], [1, 1, 1, 1])

    def test_la_repartition_est_deterministe(self):
        ids = [f'm.C.t{i}' for i in range(30)]
        self.assertEqual(self.lanceur.repartir(ids, {}, 3), self.lanceur.repartir(list(reversed(ids)), {}, 3))

    def test_plus_de_groupes_que_de_tests(self):
        self.assertEqual([g for g in self.lanceur.repartir(['m.C.a', 'm.C.b'], {}, 8) if g], [['m.C.a'], ['m.C.b']])

    def test_chaque_poids_declare_designe_un_test_qui_existe(self):
        """Une entrée qui ne sert plus (test renommé ou retiré) fait échouer : comme toute exception déclarée."""
        # Découverte réelle, pas lecture du source : test_bandes et test_fichiers_hostiles fabriquent leurs tests.
        existants, casses = self.lanceur.decouvrir(RACINE / 'tests')
        if casses:      # Pillow absent du poste (hook rapide) : INCONNU, jamais OK ; la CI charge tout et échoue
            self.skipTest('modules de tests non chargeables ici : ' + ', '.join(t.id() for t in casses))
        existants = set(existants)
        self.assertEqual(sorted(set(self.lanceur.POIDS) - existants), [])

    def suite(self, **tests) -> Path:
        dossier = self.dossier_temporaire() / 'tests'
        dossier.mkdir()
        for nom, corps in tests.items():
            (dossier / f'test_{nom}.py').write_text(
                'import unittest\n\n\nclass T(unittest.TestCase):\n' + ''.join(
                    f'    def test_{n}(self):\n        {c}\n' for n, c in corps.items()), encoding='utf-8')
        return dossier

    def lancer(self, dossier: Path, processus: int, **env_en_plus) -> subprocess.CompletedProcess:
        env = {**os.environ, 'TESTS_PROCESSUS': str(processus), **env_en_plus}
        return subprocess.run([sys.executable, '-B', str(RACINE / 'outils' / 'lancer_tests.py'), '--dossier', str(dossier)],
                              env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)

    def test_une_suite_verte_rend_zero_et_compte_tous_les_tests(self):
        dossier = self.suite(a={'un': 'pass', 'deux': 'pass'}, b={'trois': 'pass'}, c={'quatre': 'pass'})
        fait = self.lancer(dossier, 3)
        self.assertEqual(fait.returncode, 0, fait.stdout + fait.stderr)
        self.assertIn('Ran 4 tests', fait.stdout)

    def test_un_echec_dans_un_processus_fait_echouer_l_ensemble(self):
        dossier = self.suite(a={'un': 'pass'}, b={'casse': 'self.fail("voulu")'}, c={'trois': 'pass'})
        fait = self.lancer(dossier, 3)
        self.assertEqual(fait.returncode, 1, fait.stdout + fait.stderr)
        self.assertIn('voulu', fait.stdout + fait.stderr)

    def test_le_message_d_un_echec_ne_fausse_pas_le_compte(self):
        """Un test qui cite la sortie d'une autre suite (« Ran 1 test ») a fait compter 223 tests pour 221 sous Windows."""
        dossier = self.suite(a={'un': 'pass', 'cite': 'self.fail("Ran 1 test in 0.000s\\nRan 1 tests en 0 s")'})
        fait = self.lancer(dossier, 1)
        self.assertEqual(fait.returncode, 1, fait.stdout + fait.stderr)
        self.assertIn('Ran 2 tests', fait.stdout)
        self.assertNotIn('perdu en route', fait.stderr)

    def test_un_seul_processus_donne_le_meme_verdict(self):
        dossier = self.suite(a={'un': 'pass', 'casse': 'raise ValueError("boum")'})
        self.assertEqual(self.lancer(dossier, 1).returncode, 1)

    def test_une_console_qui_ne_connait_pas_les_traits_ne_fait_pas_tomber_le_lanceur(self):
        """Windows écrit en cp1252 : le lanceur y a levé UnicodeEncodeError avant d'attendre ses processus (#17)."""
        dossier = self.suite(a={'un': 'pass'}, b={'deux': 'pass'})
        fait = self.lancer(dossier, 2, PYTHONIOENCODING='cp1252', PYTHONUTF8='0')
        self.assertEqual(fait.returncode, 0, fait.stdout + fait.stderr)
        self.assertIn('Ran 2 tests', fait.stdout)

    def test_aucun_test_trouve_n_est_pas_un_succes(self):
        self.assertNotEqual(self.lancer(self.suite(), 2).returncode, 0)


if __name__ == '__main__':
    unittest.main()

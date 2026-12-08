# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Tenue du dépôt : taille et encodage des fichiers Python, code recopié, imports réseau.

Ces contrôles ne lisent que le texte des fichiers : ils tournent en une fraction de seconde, sans
Pillow ni bibliothèque de draw.io, et servent seuls au contrôle rapide d'avant commit.

Un écart déjà connu du code du projet est DÉCLARÉ plus bas, jamais toléré en silence : le contrôle
strict reste écrit et attendu en échec (« expected failure »), et un second contrôle refuse tout
écart nouveau. Une fois l'écart corrigé, le contrôle strict réussit « contre toute attente » et la
suite échoue : retirer alors la déclaration et le décorateur.
"""
from __future__ import annotations

import ast
import hashlib
from pathlib import Path

from commun import RACINE, CasDeTest

LIGNES_MAX = 500
PERIMETRE = ('d2i', 'comparaison', 'drawio2img.py', 'drawio2img_service.py', 'comparer.py', 'outils', 'tests')
FACULTATIFS = ('outils',)                   # contrôlé s'il existe
SANS_RESEAU = ('d2i', 'comparaison', 'drawio2img.py', 'comparer.py')
MODULES_RESEAU = frozenset(('socket', 'urllib', 'http', 'ftplib', 'ssl', 'requests', 'subprocess'))
MODULES_PERMIS = frozenset(('urllib.parse',))   # ne fait que décoder du texte (unquote) : aucune connexion
CORPS_MINIMAL = 10          # nœuds de syntaxe en deçà desquels deux corps se ressemblent sans être des copies


def fichiers_python(racine: Path, noms) -> list:
    """Fichiers .py désignés par `noms` (fichiers ou dossiers, parcourus en profondeur) sous `racine`."""
    trouves = []
    for nom in noms:
        chemin = racine / nom
        if chemin.is_dir():
            trouves += sorted(p for p in chemin.rglob('*.py') if '__pycache__' not in p.parts)
        elif chemin.is_file():
            trouves.append(chemin)
    return trouves


def relatif(chemin: Path, racine: Path) -> str:
    return chemin.relative_to(racine).as_posix()


def trop_longs(fichiers, racine: Path) -> list:
    """(fichier, nombre de lignes) de ceux qui dépassent LIGNES_MAX."""
    tailles = [(relatif(f, racine), len(f.read_bytes().splitlines())) for f in fichiers]
    return [(nom, lignes) for nom, lignes in tailles if lignes > LIGNES_MAX]


def mal_encodes(fichiers, racine: Path) -> list:
    """(fichier, défaut) : marque d'ordre d'octets, retour chariot, ou texte qui n'est pas de l'UTF-8."""
    defauts = []
    for f in fichiers:
        brut = f.read_bytes()
        if brut.startswith(b'\xef\xbb\xbf'):
            defauts.append((relatif(f, racine), 'BOM'))
        if b'\r' in brut:
            defauts.append((relatif(f, racine), 'CRLF'))
        try:
            brut.decode('utf-8')
        except UnicodeDecodeError:
            defauts.append((relatif(f, racine), 'pas de l\'UTF-8'))
    return defauts


def _modules_importes(arbre) -> list:
    """Modules absolus qu'un fichier importe, où que ce soit (en tête, dans une fonction, par
    __import__ ou import_module sur un nom écrit en clair)."""
    modules = []
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Import):
            modules += [alias.name for alias in noeud.names]
        elif isinstance(noeud, ast.ImportFrom) and not noeud.level and noeud.module:
            modules.append(noeud.module)
        elif isinstance(noeud, ast.Call) and noeud.args and isinstance(noeud.args[0], ast.Constant) \
                and isinstance(noeud.args[0].value, str):
            appele = noeud.func.id if isinstance(noeud.func, ast.Name) else getattr(noeud.func, 'attr', None)
            if appele in ('__import__', 'import_module'):
                modules.append(noeud.args[0].value)
    return modules


def imports_reseau(fichiers, racine: Path) -> set:
    """(fichier, module) de chaque import d'un module réseau ou de lancement de processus. Un module
    permis ne l'est qu'importé sous son nom entier : « from urllib import … » reste relevé."""
    return {(relatif(f, racine), module) for f in fichiers
            for module in _modules_importes(ast.parse(f.read_text(encoding='utf-8')))
            if module.split('.')[0] in MODULES_RESEAU and module not in MODULES_PERMIS}


_SANS_POIDS = (ast.expr_context, ast.operator, ast.unaryop, ast.cmpop, ast.boolop)


def _taille(corps) -> int:
    """Nœuds de syntaxe d'un corps, contextes et opérateurs mis à part. La longueur d'ast.dump ne
    convient pas : elle change d'une version de Python à l'autre (3.13 l'a raccourcie), et le même
    dépôt passerait sous l'une et échouerait sous l'autre."""
    return sum(1 for noeud in ast.walk(corps) if not isinstance(noeud, _SANS_POIDS))


def corps_recopies(fichiers, racine: Path) -> set:
    """Groupes de fonctions de fichiers DIFFÉRENTS dont le corps, docstring mise à part, est le même."""
    empreintes = {}
    for f in fichiers:
        for noeud in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
            if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)):
                corps = ast.Module(body=noeud.body[1:] if ast.get_docstring(noeud) else noeud.body, type_ignores=[])
                if _taille(corps) >= CORPS_MINIMAL:     # les corps d'une ligne se ressemblent sans être des copies
                    empreintes.setdefault(hashlib.sha1(ast.dump(corps).encode()).hexdigest(), []).append(
                        (relatif(f, racine), noeud.name))
    return {frozenset(f'{fichier}:{nom}' for fichier, nom in groupe) for groupe in empreintes.values()
            if len({fichier for fichier, _ in groupe}) > 1}


def lisible(groupes) -> list:
    return sorted(sorted(groupe) for groupe in groupes)


class Tenue(CasDeTest):

    def perimetre(self, noms=PERIMETRE) -> list:
        """Fichiers du périmètre ; un élément obligatoire absent ou vide est un échec : un contrôle
        qui ne lit rien n'a rien contrôlé."""
        for nom in noms:
            if nom not in FACULTATIFS or (RACINE / nom).exists():
                self.assertTrue(fichiers_python(RACINE, [nom]), f'{nom} : aucun fichier Python à contrôler')
        return fichiers_python(RACINE, noms)

    def test_aucun_fichier_de_plus_de_500_lignes(self):
        self.assertEqual(trop_longs(self.perimetre(), RACINE), [])

    def test_utf8_sans_bom_ni_crlf(self):
        self.assertEqual(mal_encodes(self.perimetre(), RACINE), [])

    def test_aucun_import_reseau(self):
        self.assertEqual(sorted(imports_reseau(self.perimetre(SANS_RESEAU), RACINE)), [])

    def test_aucun_corps_de_fonction_recopie(self):
        self.assertEqual(lisible(corps_recopies(self.perimetre(), RACINE)), [])


class ControlesQuiSaventEchouer(CasDeTest):
    """Chaque contrôle est essayé sur un défaut fabriqué : un contrôle incapable d'échouer ne prouve rien."""

    def depot_fautif(self) -> Path:
        racine = self.dossier_temporaire()
        (racine / 'paquet' / 'sous').mkdir(parents=True)
        corps = '    total = 0\n    for valeur in valeurs:\n        if valeur > seuil:\n            total += valeur * 2\n    return total\n'
        fichiers = {
            'paquet/long.py': b'x = 1\n' * (LIGNES_MAX + 1),
            'paquet/juste.py': b'x = 1\n' * LIGNES_MAX,
            'paquet/bom.py': b'\xef\xbb\xbfx = 1\n',
            'paquet/crlf.py': b'x = 1\r\n',
            'paquet/latin.py': 'x = "é"\n'.encode('latin-1'),
            'paquet/reseau.py': b'import os\nfrom urllib import request\nimport http.client as client\n\n\n'
                                b'def f():\n    import socket\n    return __import__("ssl"), socket\n',
            'paquet/sous/dynamique.py': b'from importlib import import_module\nimport html.parser\nimport urllib.parse\n'
                                        b'reseau = import_module("ftplib")\nfrom . import voisin\n',
            'paquet/a.py': ('def somme(valeurs, seuil):\n    """Première."""\n' + corps).encode(),
            'paquet/sous/b.py': ('def autre(valeurs, seuil):\n' + corps + '\n\ndef jumelle(valeurs, seuil):\n' + corps).encode(),
            'paquet/sous/c.py': ('def une(valeurs, seuil):\n' + corps + '\n\ndef deux(valeurs, seuil):\n' + corps).encode()
            .replace(b'valeur * 2', b'valeur * 3'),
        }
        for nom, contenu in fichiers.items():
            (racine / nom).write_bytes(contenu)
        return racine

    def test_fichier_trop_long_detecte(self):
        racine = self.depot_fautif()
        self.assertEqual(trop_longs(fichiers_python(racine, ['paquet']), racine), [('paquet/long.py', LIGNES_MAX + 1)])

    def test_encodage_fautif_detecte(self):
        racine = self.depot_fautif()
        self.assertEqual(mal_encodes(fichiers_python(racine, ['paquet']), racine),
                         [('paquet/bom.py', 'BOM'), ('paquet/crlf.py', 'CRLF'), ('paquet/latin.py', 'pas de l\'UTF-8')])

    def test_import_reseau_detecte(self):
        racine = self.depot_fautif()
        examines = [f for f in fichiers_python(racine, ['paquet']) if f.name in ('reseau.py', 'dynamique.py', 'a.py')]
        self.assertEqual(sorted(imports_reseau(examines, racine)),
                         [('paquet/reseau.py', 'http.client'), ('paquet/reseau.py', 'socket'), ('paquet/reseau.py', 'ssl'),
                          ('paquet/reseau.py', 'urllib'), ('paquet/sous/dynamique.py', 'ftplib')])

    def test_corps_recopie_detecte(self):
        """Détecté entre deux fichiers ; deux fonctions jumelles d'un même fichier (c.py) ne le sont pas."""
        racine = self.depot_fautif()
        lisibles = [f for f in fichiers_python(racine, ['paquet']) if f.name in ('a.py', 'b.py', 'c.py')]
        self.assertEqual(lisible(corps_recopies(lisibles, racine)),
                         [['paquet/a.py:somme', 'paquet/sous/b.py:autre', 'paquet/sous/b.py:jumelle']])

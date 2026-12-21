# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Tenue du dépôt : taille et encodage des fichiers Python, code recopié, imports et appels interdits.

Ces contrôles ne lisent que le texte des fichiers : ils tournent en une fraction de seconde, sans
Pillow ni bibliothèque de draw.io, et servent seuls au contrôle rapide d'avant commit.

Ce que chacun couvre, et ce qu'il laisse :
 - 500 lignes, encodage : les fichiers `.py` du périmètre ; ni les `.sh`, ni la documentation.
 - imports : liste BLANCHE des modules que le périmètre de conversion peut importer, où qu'ils soient
   écrits (en tête, dans une fonction, `__import__` ou `import_module` sur un nom en clair) ; un nom
   calculé (`import_module(variable)`) est refusé, faute de pouvoir le lire. Ne voit pas un module
   atteint par `getattr` ou depuis un autre module permis.
 - processus : aucun appel nommé `system`, `popen`, `exec*`, `spawn*`, `fork`, `startfile`, quel que
   soit l'objet qui le porte ; `subprocess` est hors liste. Ne voit pas un nom construit à l'exécution.
 - corps recopiés : deux fonctions du périmètre, même d'un même fichier, dont le corps est le même à
   la dénomination des variables locales près. Les jumelles qui doivent l'être (transcriptions de la
   source de draw.io) sont DÉCLARÉES dans JUMELLES_DECLAREES, avec leur raison : le contrôle échoue
   si une déclarée cesse d'exister, comme pour tout écart.
"""
from __future__ import annotations

import ast
import copy
import hashlib
from pathlib import Path

from commun import RACINE, CasDeTest

LIGNES_MAX = 500
PERIMETRE = ('d2i', 'comparaison', 'drawio2img.py', 'drawio2img_service.py', 'comparer.py', 'outils', 'tests')
FACULTATIFS = ('outils',)                   # contrôlé s'il existe
SANS_RESEAU = ('d2i', 'comparaison', 'drawio2img.py', 'comparer.py')
# Modules que le périmètre de conversion importe (nom entier, ou ses sous-modules). Un module de plus
# s'ajoute ICI, à la main, après lecture de ce qu'il fait : aucune connexion, aucun processus.
MODULES_PERMIS = frozenset('''
    __future__ argparse base64 binascii bisect collections dataclasses decimal functools hashlib io itertools
    json math os re struct sys threading typing warnings zlib
    PIL d2i comparaison
    html.parser urllib.parse xml.etree.ElementTree xml.parsers xml.sax.saxutils
'''.split())            # urllib.parse ne fait que décoder du texte (unquote) : aucune connexion
APPELS_DE_PROCESSUS = frozenset('''system popen fork forkpty startfile posix_spawn posix_spawnp
    execl execle execlp execlpe execv execve execvp execvpe
    spawnl spawnle spawnlp spawnlpe spawnv spawnve spawnvp spawnvpe'''.split())
# Fonctions jumelles voulues : le corps est celui de la source de draw.io, transcrite deux fois.
# Chaque entrée : les fonctions jumelles (« #2 » : la seconde du même nom dans le fichier) → pourquoi (21/12/2026).
JUMELLES_DECLAREES = {
    frozenset(('tests/temoins/reference_sauts.py:addPoint', 'tests/temoins/reference_sauts.py:addPoint#2')):
        'mxGraph écrit `addPoint` dans deux méthodes ; le témoin les transcrit telles quelles',
    frozenset(('tests/temoins/temoin_fleches.py:getEdgeWidth', 'tests/temoins/temoin_fleches.py:getEdgeWidth#2')):
        'deux classes de formes de mxGraph portent le même `getEdgeWidth` ; le témoin les transcrit telles quelles',
}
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
    __import__ ou import_module). Un nom qui n'est pas écrit en clair se relève « ? » : il ne se lit pas."""
    modules = []
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Import):
            modules += [alias.name for alias in noeud.names]
        elif isinstance(noeud, ast.ImportFrom) and not noeud.level and noeud.module:
            modules.append(noeud.module)
        elif isinstance(noeud, ast.Call) and _nom_appele(noeud) in ('__import__', 'import_module'):
            premier = noeud.args[0] if noeud.args else None
            en_clair = isinstance(premier, ast.Constant) and isinstance(premier.value, str)
            modules.append(premier.value if en_clair else '?')
    return modules


def _nom_appele(appel) -> str:
    return appel.func.id if isinstance(appel.func, ast.Name) else getattr(appel.func, 'attr', '')


def _permis(module: str) -> bool:
    return any(module == permis or module.startswith(permis + '.') for permis in MODULES_PERMIS)


def imports_hors_liste(fichiers, racine: Path) -> set:
    """(fichier, module) de chaque import d'un module qui n'est pas dans MODULES_PERMIS. Un module permis
    ne l'est que sous son nom entier : « from urllib import … » reste relevé, `urllib.parse` non."""
    return {(relatif(f, racine), module) for f in fichiers
            for module in _modules_importes(ast.parse(f.read_text(encoding='utf-8')))
            if not _permis(module)}


def appels_de_processus(fichiers, racine: Path) -> list:
    """(fichier, nom) de chaque appel, ou import par nom, de APPELS_DE_PROCESSUS — `os.system(…)`, `o.popen(…)`
    ou `from os import system` : le nom suffit, quel que soit l'objet qui le porte."""
    trouves = []
    for f in fichiers:
        for noeud in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
            if isinstance(noeud, ast.Call) and _nom_appele(noeud) in APPELS_DE_PROCESSUS:
                trouves.append((relatif(f, racine), _nom_appele(noeud)))
            elif isinstance(noeud, ast.ImportFrom) and noeud.module == 'os':
                trouves += [(relatif(f, racine), a.name) for a in noeud.names if a.name in APPELS_DE_PROCESSUS]
    return trouves


_SANS_POIDS = (ast.expr_context, ast.operator, ast.unaryop, ast.cmpop, ast.boolop)


def _taille(corps) -> int:
    """Nœuds de syntaxe d'un corps, contextes et opérateurs mis à part. La longueur d'ast.dump ne
    convient pas : elle change d'une version de Python à l'autre (3.13 l'a raccourcie), et le même
    dépôt passerait sous l'une et échouerait sous l'autre."""
    return sum(1 for noeud in ast.walk(corps) if not isinstance(noeud, _SANS_POIDS))


class _NomsLocauxNormalises(ast.NodeTransformer):
    """Renomme les variables LOCALES d'une fonction (paramètres, noms liés) dans l'ordre où elles
    apparaissent. Les autres noms — fonctions appelées, globaux, attributs — restent : deux corps qui
    appellent des fonctions différentes ne sont pas des copies."""

    def __init__(self, locaux):
        self.locaux, self.nouveaux = locaux, {}

    def _nom(self, ancien: str) -> str:
        return self.nouveaux.setdefault(ancien, f'_{len(self.nouveaux)}')

    def visit_Name(self, noeud):
        return ast.copy_location(ast.Name(id=self._nom(noeud.id) if noeud.id in self.locaux else noeud.id,
                                          ctx=noeud.ctx), noeud)

    def visit_arg(self, noeud):
        return ast.copy_location(ast.arg(arg=self._nom(noeud.arg), annotation=None), noeud)


def _forme_normalisee(fonction) -> str:
    """Le corps de `fonction`, sans docstring, variables locales renommées, sous forme de texte comparable."""
    corps = fonction.body[1:] if ast.get_docstring(fonction) else fonction.body
    locaux = {a.arg for a in ast.walk(fonction) if isinstance(a, ast.arg)}     # y compris ceux des lambdas
    locaux |= {n.id for instruction in corps for n in ast.walk(instruction)
               if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del))}
    normalisateur = _NomsLocauxNormalises(locaux)
    for a in ast.walk(fonction.args):          # les paramètres, dans l'ordre, avant le corps
        if isinstance(a, ast.arg):
            normalisateur._nom(a.arg)
    module = ast.Module(body=[normalisateur.visit(copy.deepcopy(i)) for i in corps], type_ignores=[])
    return ast.dump(module)


def corps_recopies(fichiers, racine: Path) -> set:
    """Groupes de fonctions — de fichiers différents ou d'un même fichier — dont le corps, docstring mise
    à part et variables locales renommées, est le même."""
    empreintes = {}
    for f in fichiers:
        for noeud in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
            if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)):
                corps = ast.Module(body=noeud.body[1:] if ast.get_docstring(noeud) else noeud.body, type_ignores=[])
                if _taille(corps) >= CORPS_MINIMAL:     # les corps d'une ligne se ressemblent sans être des copies
                    empreintes.setdefault(hashlib.sha1(_forme_normalisee(noeud).encode()).hexdigest(), []).append(
                        f'{relatif(f, racine)}:{noeud.name}')
    return {frozenset(_distincts(groupe)) for groupe in empreintes.values() if len(groupe) > 1}


def _distincts(noms) -> list:
    """Deux fonctions de même nom dans un même fichier (deux méthodes `addPoint`) : la seconde prend « #2 »."""
    vus = {}
    for nom in noms:
        vus[nom] = vus.get(nom, 0) + 1
    return [nom if i == 1 else f'{nom}#{i}' for nom in vus for i in range(1, vus[nom] + 1)]


def fonctions_sans_appelant(paquet: list, lecteurs: list, racine: Path) -> list:
    """(fichier, nom) des fonctions de niveau module de `paquet` que ni `paquet` ni `lecteurs` ne citent :
    un nom lu comme variable, comme attribut, importé, ou écrit en chaîne (table de dispatch, `__all__`).
    Les tests ne comptent pas : ce qu'un seul test emprunte n'a pas d'appelant dans le programme.
    Limites : un attribut de même nom sur un autre objet, ou un appel récursif, compte comme une citation."""
    arbres = {f: ast.parse(f.read_text(encoding='utf-8')) for f in {*paquet, *lecteurs}}
    cites = set()
    for arbre in arbres.values():
        for n in ast.walk(arbre):
            if isinstance(n, ast.Name):
                cites.add(n.id)
            elif isinstance(n, ast.Attribute):
                cites.add(n.attr)
            elif isinstance(n, ast.alias):
                cites.add(n.name.split('.')[-1])
            elif isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.isidentifier():
                cites.add(n.value)
    return sorted((relatif(f, racine), n.name) for f in paquet for n in arbres[f].body
                  if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name not in cites)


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

    def test_aucun_import_hors_de_la_liste_blanche(self):
        self.assertEqual(sorted(imports_hors_liste(self.perimetre(SANS_RESEAU), RACINE)), [])

    def test_aucun_appel_de_processus(self):
        self.assertEqual(sorted(appels_de_processus(self.perimetre(SANS_RESEAU), RACINE)), [])

    def test_toute_fonction_de_d2i_a_un_appelant(self):
        """Ce qui n'a plus d'appelant se retire (standards/02 §5) : le nom est cité ailleurs que dans sa définition."""
        paquet = self.perimetre(('d2i',))
        lecteurs = self.perimetre(('comparaison', 'drawio2img.py', 'drawio2img_service.py', 'comparer.py', 'outils'))
        self.assertEqual(fonctions_sans_appelant(paquet, lecteurs, RACINE), [])

    def test_la_liste_blanche_n_a_pas_d_entree_morte(self):
        """Un module permis que plus personne n'importe n'a plus de raison de l'être."""
        importes = {m for f in self.perimetre(SANS_RESEAU)
                    for m in _modules_importes(ast.parse(f.read_text(encoding='utf-8')))}
        inutiles = sorted(p for p in MODULES_PERMIS if not any(m == p or m.startswith(p + '.') for m in importes))
        self.assertEqual(inutiles, [])

    def test_aucun_corps_de_fonction_recopie_hors_jumelles_declarees(self):
        """Ni les écarts nouveaux, ni une déclaration qui ne sert plus."""
        self.assertEqual(lisible(corps_recopies(self.perimetre(), RACINE)), lisible(JUMELLES_DECLAREES))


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
                                        b'reseau = import_module("ftplib")\nfrom . import voisin\n\n\n'
                                        b'def calcule(nom):\n    return import_module(nom)\n',
            'paquet/a.py': ('def somme(valeurs, seuil):\n    """Première."""\n' + corps).encode(),
            'paquet/sous/b.py': ('def autre(valeurs, seuil):\n' + corps + '\n\ndef jumelle(valeurs, seuil):\n' + corps).encode(),
            'paquet/sous/c.py': ('def une(valeurs, seuil):\n' + corps + '\n\ndef deux(valeurs, seuil):\n' + corps).encode()
            .replace(b'valeur * 2', b'valeur * 3'),
            'paquet/d.py': ('def renomme(liste, limite):\n' + corps.replace('valeurs', 'liste').replace('seuil', 'limite')
                            .replace('valeur', 'x').replace('total', 'somme')).encode(),
            'paquet/e.py': ('def un(valeurs, seuil):\n' + corps.replace('valeur * 2', 'ceil(valeur)') + '\n\n'
                            'def deux(valeurs, seuil):\n' + corps.replace('valeur * 2', 'floor(valeur)')).encode(),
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

    def test_import_hors_liste_detecte(self):
        racine = self.depot_fautif()
        examines = [f for f in fichiers_python(racine, ['paquet']) if f.name in ('reseau.py', 'dynamique.py', 'a.py')]
        self.assertEqual(sorted(imports_hors_liste(examines, racine)),
                         [('paquet/reseau.py', 'http.client'), ('paquet/reseau.py', 'socket'), ('paquet/reseau.py', 'ssl'),
                          ('paquet/reseau.py', 'urllib'), ('paquet/sous/dynamique.py', '?'),
                          ('paquet/sous/dynamique.py', 'ftplib'), ('paquet/sous/dynamique.py', 'importlib')])

    def test_module_hors_liste_sans_rapport_avec_le_reseau_detecte(self):
        """Une liste noire n'aurait rien vu : ces modules lancent du code ou ouvrent un canal sans le dire."""
        racine = self.depot_fautif()
        (racine / 'paquet' / 'autres.py').write_text(
            'import socketserver, asyncio, smtplib, xmlrpc.client, webbrowser, multiprocessing, ctypes, pty\n'
            'import os.path, json\nfrom xml.etree import ElementTree\n', encoding='utf-8')
        trouves = {m for _, m in imports_hors_liste([racine / 'paquet' / 'autres.py'], racine)}
        self.assertEqual(trouves, {'socketserver', 'asyncio', 'smtplib', 'xmlrpc.client', 'webbrowser',
                                   'multiprocessing', 'ctypes', 'pty', 'xml.etree'})

    def test_appel_de_processus_detecte(self):
        racine = self.depot_fautif()
        (racine / 'paquet' / 'lance.py').write_text(
            'import os\nfrom os import system as s\n\n\ndef f(o):\n    os.system("x")\n    os.popen("x")\n'
            '    os.execvp("x", [])\n    o.spawnl(0, "x")\n    os.path.join("a")\n    return os.getcwd()\n',
            encoding='utf-8')
        self.assertEqual(sorted(appels_de_processus([racine / 'paquet' / 'lance.py'], racine)),
                         [('paquet/lance.py', 'execvp'), ('paquet/lance.py', 'popen'), ('paquet/lance.py', 'spawnl'),
                          ('paquet/lance.py', 'system'), ('paquet/lance.py', 'system')])

    def test_corps_recopie_detecte(self):
        """Détecté entre fichiers et dans un même fichier, variables locales renommées ou non ;
        deux corps qui diffèrent d'une constante, ou d'une fonction appelée, ne le sont pas."""
        racine = self.depot_fautif()
        lisibles = [f for f in fichiers_python(racine, ['paquet']) if f.name in ('a.py', 'b.py', 'd.py')]
        self.assertEqual(lisible(corps_recopies(lisibles, racine)),
                         [['paquet/a.py:somme', 'paquet/d.py:renomme', 'paquet/sous/b.py:autre',
                           'paquet/sous/b.py:jumelle']])

    def test_corps_qui_n_different_que_par_la_fonction_appelee_ne_sont_pas_des_copies(self):
        racine = self.depot_fautif()
        lisibles = [f for f in fichiers_python(racine, ['paquet']) if f.name == 'e.py']
        self.assertEqual(lisible(corps_recopies(lisibles, racine)), [])

    def test_variables_de_lambda_renommees_detectees(self):
        racine = self.depot_fautif()
        corps = '    ordre = sorted(valeurs, key=lambda v: v[0])\n    return [t for t in ordre if t[1] > seuil]\n'
        (racine / 'paquet' / 'l.py').write_text('def un(valeurs, seuil):\n' + corps + '\n\ndef deux(valeurs, seuil):\n'
                                                + corps.replace('lambda v: v[0]', 'lambda w: w[0]'), encoding='utf-8')
        self.assertEqual(lisible(corps_recopies([racine / 'paquet' / 'l.py'], racine)),
                         [['paquet/l.py:deux', 'paquet/l.py:un']])

    def test_fonction_sans_appelant_detectee(self):
        racine = self.depot_fautif()
        (racine / 'paquet' / 'morte.py').write_text(
            'def vivante():\n    return 1\n\n\ndef morte():\n    return 2\n\n\ndef par_chaine():\n    return 3\n\n\n'
            'def par_import():\n    return 4\n\n\nTABLE = {"x": "par_chaine"}\nvivante()\n', encoding='utf-8')
        (racine / 'paquet' / 'lecteur.py').write_text('from morte import par_import\n', encoding='utf-8')
        self.assertEqual(fonctions_sans_appelant([racine / 'paquet' / 'morte.py'], [racine / 'paquet' / 'lecteur.py'], racine),
                         [('paquet/morte.py', 'morte')])

    def test_corps_jumeaux_d_un_meme_fichier_detectes(self):
        racine = self.depot_fautif()
        lisibles = [f for f in fichiers_python(racine, ['paquet']) if f.name == 'c.py']
        self.assertEqual(lisible(corps_recopies(lisibles, racine)), [['paquet/sous/c.py:deux', 'paquet/sous/c.py:une']])

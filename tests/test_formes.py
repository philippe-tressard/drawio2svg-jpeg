# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Formes de sommet portées de draw.io (modules d2i/formes_*.py).

Chaque forme enregistrée est dessinée dans une boîte 120 × 80 avec le style par défaut puis avec
rounded=1 : pas d'exception, au moins une Forme, étendue dans la boîte. Puis boîtes et styles
extrêmes, passage par dessiner_sommet, galeries (écrites dans un dossier temporaire) et discipline
des imports des modules de formes.
"""
from __future__ import annotations

import ast
import math
import sys
from types import SimpleNamespace

from commun import RACINE, Bilan, CasDeTest, JournalTemoin, racine_svg
from formes_communes import (HAUTEUR, LARGEUR, MODULES, TOUTES, VARIANTES, cas_par_defaut, cas_particuliers,
                             depassement, dessiner, etendue, galerie)

from d2i import formes, scene, styles

TOLERANCE = 2.0             # unités admises hors de la boîte

# Formes dont le débordement ou l'absence de rendu est attendu, et pourquoi.
SANS_RENDU = {'transparent': 'ne peint qu\'un rectangle sans fond ni trait (capture des clics)'}
DEBORDEMENTS = {
    'wedgeCallout': 'pointe hors de la boîte par conception (tipX=-0,25 ; tipY=1 par défaut)',
}

ATTENDUES = '''actor cloud cylinder doubleEllipse hexagon triangle line
cube note note2 card tape document parallelogram trapezoid step process process2 callout plus cross corner
tee crossbar folder cylinder2 cylinder3 datastore dataStorage internalStorage manualInput loopLimit
offPageConnector delay display or xor orEllipse sumEllipse lineEllipse collate sortShape switch tapeData
singleArrow doubleArrow
umlActor umlBoundary umlEntity umlControl umlDestroy umlLifeline umlFrame umlState lollipop requires
requiredInterface providedRequiredInterface module component associativeEntity startState endState
partialRectangle curlyBracket dimension waypoint ext transparent isoRectangle isoCube isoCube2 smileyFace
wedgeCallout'''.split()


def essai_general(bilan) -> list:
    """Chaque forme, par défaut puis arrondie : ni exception ni avertissement, des Formes aux
    coordonnées finies. Renvoie les dessins dont l'étendue (points de contrôle) sort de la boîte."""
    debordantes = []
    for nom in TOUTES:
        for variante in VARIANTES:
            titre = f'{nom} [{variante or "défaut"}]'
            try:
                formes, messages = dessiner(nom, variante)
            except Exception as e:
                bilan.verifier(False, f'{titre} : exception {type(e).__name__} : {e}')
                continue
            bilan.verifier(not messages, f'{titre} : avertissement inattendu {messages}')
            bilan.verifier(all(isinstance(f, scene.Forme) for f in formes), f'{titre} : élément qui n\'est pas une Forme')
            bilan.verifier(all(math.isfinite(v) for f in formes for c in f.cmds for v in c[1:]),
                     f'{titre} : coordonnée non finie')
            if nom in SANS_RENDU:
                bilan.verifier(not formes, f'{titre} : rendu inattendu')
                continue
            bilan.verifier(len(formes) >= 1, f'{titre} : aucune Forme')
            if not formes:
                continue
            controle, reel = depassement(etendue(formes)), depassement(etendue(formes, exacte=True))
            if controle > TOLERANCE:
                debordantes.append((titre, nom, controle, reel))
    return debordantes


def expliquer_les_debordements(bilan, debordantes: list) -> None:
    """Un tracé qui sort RÉELLEMENT de la boîte (courbes aplaties) doit avoir une explication connue."""
    for titre, nom, controle, reel in debordantes:
        if reel > TOLERANCE:
            bilan.verifier(DEBORDEMENTS.get(nom) is not None, f'{titre} : déborde de {reel:.2f} sans explication')


BOITES_EXTREMES = ((0, 0, 0, 0), (5, 5, 1, 1), (0, 0, 3, 500), (0, 0, 500, 3), (-40, -30, 120, 80))
STYLES_EXTREMES = (
    'size=0', 'size=-5', 'size=1000', 'size=0.5;fixedSize=1', 'size=abc;arcSize=xyz',
    'rounded=1;arcSize=0', 'rounded=1;arcSize=1000', 'rounded=1;absoluteArcSize=1;arcSize=30', 'rounded=1;arcSize=-20',
    'strokeWidth=0;dashed=1', 'strokeColor=none', 'fillColor=none;strokeColor=none', 'dashed=1;dashPattern=1 x 4',
    'dx=1000;dy=-3;base=1000;position=7;position2=-7', 'tipX=nan;tipY=inf;base=-1', 'tipX=3;tipY=0', 'tipX=-3;tipY=-0.2',
    'tabWidth=1000;tabHeight=1000;rounded=1;tabPosition=left;folderSymbol=triangle',
    'umlStateConnection=connPointRefExit;umlStateSymbol=collapseState;rounded=1',
    'footerSize=4;rounded=1;arcSize=40', 'footerSize=1000;footerColor=none', 'double=1;margin=1000', 'double=1;margin=3',
    'centerRadius=1000;centerStroke=1', 'jettyWidth=1000;jettyHeight=1000', 'lid=0;size=1000', 'isoAngle=1000',
    'smileyType=sad', 'smileyType=neutral', 'lifelineMirror=1;participant=umlLifeline', 'participant=hexagon;lifelineColor=#00F',
    'width=1000;height=1000;swimlaneFillColor=default', 'top=0;left=0;right=0;bottom=0', 'line=vertical;margin=-50',
    'darkOpacity=5;darkOpacity2=-5', 'arrowWidth=5;arrowSize=5', 'symbol0=cube;symbol0ArcSpacing=0.5;rounded=1',
)


def essai_de_robustesse(bilan) -> int:
    """Aucune combinaison ne doit lever d'exception ni produire de coordonnée non finie."""
    nb = 0
    for nom in TOUTES:
        for boite in BOITES_EXTREMES:
            for style in STYLES_EXTREMES:
                nb += 1
                try:
                    formes, _ = dessiner(nom, style, boite)
                except Exception as e:
                    bilan.verifier(False, f'robustesse : {nom} [{style}] dans {boite} : {type(e).__name__} : {e}')
                    continue
                bilan.verifier(all(math.isfinite(v) for f in formes for c in f.cmds for v in c[1:]),
                         f'robustesse : {nom} [{style}] dans {boite} : coordonnée non finie')
    return nb


def essai_integration(bilan) -> None:
    """Chaque forme passe par dessiner_sommet (orientation, rotation, opacité, dégradé, ombre) ; chacune
    doit d'abord être celle que d2i.formes enregistre sous son nom."""
    autres = sorted(nom for nom, f in TOUTES.items() if formes.FORMES.get(nom) is not f)
    bilan.verifier(not autres, f'formes absentes de d2i.formes.FORMES ou remplacées : {autres}')
    registre = dict(formes.FORMES)
    formes.FORMES.update(TOUTES)
    try:
        for nom in TOUTES:
            s = styles.analyser(f'shape={nom};direction=south;rotation=30;flipH=1;shadow=1;opacity=50;'
                                'gradientColor=#ff0000;dashed=1', False)
            cellule = SimpleNamespace(style=s, id='essai', boite=(10, 20, LARGEUR, HAUTEUR))
            try:
                elements = formes.dessiner_sommet(cellule, JournalTemoin())
            except Exception as e:
                bilan.verifier(False, f'intégration de {nom} : {type(e).__name__} : {e}')
                continue
            bilan.verifier(nom in SANS_RENDU or (len(elements) == 1 and isinstance(elements[0], scene.Groupe)),
                     f'intégration de {nom} : groupe ombré attendu, obtenu {elements!r:.80}')
    finally:
        formes.FORMES.clear()
        formes.FORMES.update(registre)


def discipline_des_imports(bilan) -> None:
    """Les modules de formes se lisent en Python 3.9, n'importent du projet que la scène, les styles
    et leurs pairs, et rien hors de la bibliothèque standard."""
    for fichier in [RACINE / 'd2i' / f'formes_{nom}.py' for nom in ('outils', *MODULES)]:
        arbre = ast.parse(fichier.read_text(encoding='utf-8'), feature_version=(3, 9))
        for noeud in ast.walk(arbre):
            if isinstance(noeud, ast.ImportFrom) and noeud.level:
                modules = [noeud.module] if noeud.module else [a.name for a in noeud.names]
                for m in modules:
                    bilan.verifier(m in ('scene', 'styles') or m.startswith('formes_'),
                             f'{fichier.name} : import interdit de .{m}')
            elif isinstance(noeud, (ast.Import, ast.ImportFrom)):
                noms = [noeud.module] if isinstance(noeud, ast.ImportFrom) else [a.name for a in noeud.names]
                standard = getattr(sys, 'stdlib_module_names', None)        # Python 3.10 et suivants
                bilan.verifier(standard is None or all(n.split('.')[0] in standard for n in noms),
                         f'{fichier.name} : import hors bibliothèque standard {noms}')


class Formes(CasDeTest):

    def test_registre(self):
        bilan, vues = Bilan('Registre des formes'), {}
        for nom_module, module in MODULES.items():
            for nom in module.FORMES:
                bilan.verifier(nom not in vues, f'forme « {nom} » enregistrée dans {vues.get(nom)} et {nom_module}')
                vues[nom] = nom_module
        manquantes = [n for n in ATTENDUES if n not in TOUTES]
        en_trop = [n for n in TOUTES if n not in ATTENDUES]
        bilan.verifier(not manquantes, f'formes attendues absentes : {manquantes}')
        bilan.verifier(not en_trop, f'formes enregistrées hors liste : {en_trop}')
        self.conclure(bilan, au_moins=len(ATTENDUES) + 2)
        self.assertEqual(len(ATTENDUES), 74)

    def test_dessin_par_defaut_et_arrondi(self):
        bilan = Bilan('Formes par défaut et arrondies')
        debordantes = essai_general(bilan)
        expliquer_les_debordements(bilan, debordantes)
        # Par dessin : 3 vérifications, puis 1 (« aucune Forme » ou « rendu inattendu »).
        self.conclure(bilan, au_moins=4 * len(ATTENDUES) * len(VARIANTES))
        # La pointe de wedgeCallout sort de la boîte par conception : si plus rien ne déborde, la
        # mesure d'étendue ne mesure plus rien.
        self.assertTrue(any(nom == 'wedgeCallout' and reel > TOLERANCE for _, nom, _, reel in debordantes))

    def test_boites_et_styles_extremes(self):
        bilan = Bilan('Robustesse des formes')
        dessins = essai_de_robustesse(bilan)
        self.assertEqual(dessins, len(TOUTES) * len(BOITES_EXTREMES) * len(STYLES_EXTREMES))
        self.conclure(bilan, au_moins=len(ATTENDUES) * 5 * 37)

    def test_integration_dans_dessiner_sommet(self):
        bilan = Bilan('Intégration des formes')
        essai_integration(bilan)
        self.conclure(bilan, au_moins=1 + len(ATTENDUES))

    def test_discipline_des_imports(self):
        bilan = Bilan('Imports des modules de formes')
        discipline_des_imports(bilan)
        self.conclure(bilan, au_moins=6)

    def test_galeries(self):
        dossier = self.dossier_temporaire()
        planches = {'galerie': (cas_par_defaut(TOUTES), 4), 'galerie_variantes': (cas_particuliers(), None)}
        planches.update({f'galerie_{nom}': (cas_par_defaut(module.FORMES), None) for nom, module in MODULES.items()})
        for nom, (cas, colonnes) in planches.items():
            galerie(cas, dossier / f'{nom}.svg', colonnes)
            traces = [e for e in racine_svg(dossier / f'{nom}.svg').iter()
                      if e.tag.rsplit('}', 1)[-1] in ('path', 'ellipse', 'rect')]
            # Au moins le cadre pointillé et un tracé par dessin (transparent n'en a pas), plus le fond.
            self.assertGreaterEqual(len(traces), 2 * sum(len(v) for _, _, v in cas) - 2, nom)

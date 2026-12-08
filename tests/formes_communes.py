# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Outillage commun aux tests des formes de sommet (modules d2i/formes_*.py) : registre des formes
portées, dessin d'une forme dans une boîte 120 × 80, étendue, galeries SVG, variantes de style.
"""
from __future__ import annotations

import math
from types import SimpleNamespace
from xml.sax.saxutils import escape

from commun import JournalTemoin

from d2i import formes_base, formes_diverses, formes_flux, formes_uml, formes_volumes
from d2i import scene, styles
from d2i.formes import peinture

MODULES = {'base': formes_base, 'volumes': formes_volumes, 'flux': formes_flux, 'uml': formes_uml,
           'diverses': formes_diverses}
LARGEUR, HAUTEUR = 120, 80
TOLERANCE = 2.0             # unités admises hors de la boîte
VARIANTES = ('', 'rounded=1')

# Toutes les formes des modules, par nom (qu'aucune ne soit enregistrée deux fois : test_formes).
TOUTES = {nom: fonction for module in MODULES.values() for nom, fonction in module.FORMES.items()}


def dessiner(nom, style='', boite=(0, 0, LARGEUR, HAUTEUR), fonction=None):
    """(formes, messages du journal) d'une forme dessinée avec le style donné."""
    s = styles.analyser(f'shape={nom};{style}', False)
    cellule = SimpleNamespace(style=s, id='essai', boite=boite)
    journal = JournalTemoin()
    formes = (fonction or TOUTES[nom])(cellule, boite, peinture(s), journal)
    return formes, journal.messages


def etendue(formes, exacte=False):
    """Boîte englobante : points de contrôle, ou courbes aplaties si `exacte`."""
    if exacte:
        pts = [pt for f in formes for sous, _ in scene.aplatir(f.cmds, 0.25) for pt in sous]
        if not pts:
            return None
        return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
    boites = [e for e in (scene.etendue(f.cmds) for f in formes) if e]
    if not boites:
        return None
    return (min(b[0] for b in boites), min(b[1] for b in boites), max(b[2] for b in boites), max(b[3] for b in boites))


def depassement(e) -> float:
    return max(-e[0], -e[1], e[2] - LARGEUR, e[3] - HAUTEUR, 0.0)



def balise(f) -> str:
    attrs = [f'd="{scene.texte_d(f.cmds)}"', f'fill="{f.fond or "none"}"', f'stroke="{f.trait or "none"}"']
    if f.trait:
        attrs.append(f'stroke-width="{scene.nombre(f.epaisseur)}"')
        if f.tirets:
            attrs.append('stroke-dasharray="' + ' '.join(scene.nombre(v) for v in f.tirets) + '"')
        if f.bout != 'butt':
            attrs.append(f'stroke-linecap="{f.bout}"')
    if f.fond and f.opacite_fond != 1:
        attrs.append(f'fill-opacity="{scene.nombre(f.opacite_fond)}"')
    return '<path ' + ' '.join(attrs) + '/>'


def cas_par_defaut(noms) -> list:
    return [(nom, nom, VARIANTES) for nom in noms]


def galerie(cas, fichier, colonnes=None):
    """Grille de cas (libellé, forme, styles) : un dessin par style (deux au plus), libellé dessous.
    Sans nombre de colonnes imposé, la grille est à peu près carrée."""
    pas_x, pas_y, marge = 2 * LARGEUR + 70, HAUTEUR + 60, 30
    colonnes = colonnes or max(1, round(math.sqrt(len(cas) * pas_y / pas_x)))
    lignes = math.ceil(len(cas) / colonnes)
    largeur, hauteur = colonnes * pas_x + marge, lignes * pas_y + marge
    sortie = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{largeur}" height="{hauteur}" '
              f'viewBox="0 0 {largeur} {hauteur}" font-family="Helvetica" font-size="11">',
              '<rect width="100%" height="100%" fill="#f4f4f4"/>']
    for i, (libelle, nom, variantes) in enumerate(cas):
        for j, variante in enumerate(variantes):
            x = marge + (i % colonnes) * pas_x + j * (LARGEUR + 20)
            y = marge + (i // colonnes) * pas_y
            sortie.append(f'<rect x="{x}" y="{y}" width="{LARGEUR}" height="{HAUTEUR}" fill="none" '
                          'stroke="#e08080" stroke-width="0.5" stroke-dasharray="2 2"/>')
            try:
                formes, _ = dessiner(nom, variante, (x, y, LARGEUR, HAUTEUR))
            except Exception:       # déjà signalé par les essais
                formes = []
            sortie += [balise(f) for f in formes]
        x0, y0 = marge + (i % colonnes) * pas_x, marge + (i // colonnes) * pas_y + HAUTEUR + 24
        sortie.append(f'<text x="{x0 + LARGEUR + 10}" y="{y0}" text-anchor="middle">{escape(libelle)}</text>')
    sortie.append('</svg>')
    with open(fichier, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(sortie) + '\n')


# Branches de style non prises par défaut : (forme, premier style, second style).
CAS_PARTICULIERS = (
    ('folder', 'tabPosition=left;folderSymbol=triangle', 'tabPosition=left;rounded=1;tabWidth=40;tabHeight=14'),
    ('umlState', 'umlStateConnection=connPointRefExit;umlStateSymbol=collapseState',
     'umlStateConnection=connPointRefEntry;rounded=1'),
    ('cylinder3', 'lid=0', 'lid=0;size=30'),
    ('cylinder', 'fillColor=none', 'size=0.4'),
    ('datastore', 'fillColor=none', 'strokeWidth=3'),
    ('smileyFace', 'smileyType=sad', 'smileyType=neutral'),
    ('wedgeCallout', 'tipX=1;tipY=0.2', 'tipX=-0.2;tipY=-0.9;rounded=1;base=40'),
    ('wedgeCallout', 'tipX=-1;tipY=0', 'tipX=0.1;tipY=0.1;rounded=1'),
    ('callout', 'position=0.2;position2=0;base=40', 'rounded=1;size=20;position2=1'),
    ('plus', 'footerSize=12;footerColor=#c0c0c0', 'footerSize=12;footerColor=#c0c0c0;rounded=1'),
    ('ext', 'double=1', 'double=1;rounded=1;symbol0=cube;symbol0Width=24;symbol0Height=24;symbol0Align=right'),
    ('ext', 'symbol0=umlActor;symbol0Width=16;symbol0Height=30;symbol1=folder;symbol1Align=left;symbol1Width=30',
     'footerSize=10;rounded=1;absoluteArcSize=1;arcSize=30'),
    ('orEllipse', 'centerRadius=8;centerColor=#ff0000', 'centerRadius=8;centerStroke=1'),
    ('sortShape', 'double=1', 'double=1;rounded=1;margin=4'),
    ('cube', 'darkOpacity=0.2;darkOpacity2=0.4', 'darkOpacity=-0.6;size=40;fillColor=#6d8764'),
    ('note', 'darkOpacity=0.2', 'size=50;darkOpacity=-0.6;fillColor=#6d8764'),
    ('partialRectangle', 'top=0;right=0', 'left=0;bottom=0;fillColor=#dae8fc'),
    ('umlLifeline', 'participant=umlActor;size=30', 'lifelineMirror=1;size=20;lifelineDashed=0;footerSize=6'),
    ('umlFrame', 'swimlaneFillColor=#e1f5fe;width=40;height=20', 'width=1000;height=1000'),
    ('hexagon', 'fixedSize=1;size=30', 'size=0.5'),
    ('trapezoid', 'size=0.5', 'fixedSize=1;size=30;rounded=1'),
    ('curlyBracket', 'size=0.2', 'rounded=1;size=0.8'),
    ('isoCube2', 'isoAngle=30', 'isoAngle=94'),
    ('doubleEllipse', 'margin=12', 'strokeWidth=4'),
    ('singleArrow', 'arrowWidth=0.6;arrowSize=0.5', 'arrowWidth=1;arrowSize=1;rounded=1'),
    ('process', 'size=0.25', 'size=0.25;rounded=1;arcSize=40'),
    ('line', 'dashed=1;strokeWidth=3', 'dashed=1;fixDash=1;strokeWidth=3'),
    ('module', 'jettyWidth=40;jettyHeight=20', 'dashed=1'),
    ('dimension', 'strokeWidth=2', 'dashed=1'),
    ('lollipop', 'size=30', 'size=30;fillColor=none'),
    ('requires', 'size=30;inset=6', 'strokeWidth=3'),
    ('internalStorage', 'dx=40;dy=10', 'dx=40;dy=10;rounded=1'),
)


def cas_particuliers() -> list:
    return [(f'{nom} — {a.split(";")[0]} | {b.split(";")[0]}', nom, (a, b)) for nom, a, b in CAS_PARTICULIERS]

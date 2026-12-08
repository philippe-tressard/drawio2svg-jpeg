# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Galerie des formes d'arête : chaque forme, droite, coudée, arrondie et courbe, avec et sans
pointes, dans un SVG écrit à la main à partir des Formes (sans passer par d2i.sortie_svg), dans un
dossier temporaire. Le test vérifie que chaque page est un SVG bien formé où chaque case est peinte.
"""
from __future__ import annotations

from commun import CasDeTest, racine_svg

from d2i import formes_arete as fa
from d2i.formes import peinture
from d2i.styles import analyser

CASE_L, CASE_H, LIGNES_PAR_PAGE = 250, 150, 8
DROITE = [(30, 75), (220, 75)]
COUDEE = [(30, 120), (110, 120), (110, 40), (220, 40)]
BIAIS = [(30, 110), (90, 40), (150, 115), (220, 45)]
COLONNES = (
    ('droite, sans pointe', DROITE, 'startArrow=none;endArrow=none;rounded=0;'),
    ('droite, deux pointes', DROITE, 'startArrow=block;endArrow=block;rounded=0;'),
    ('coudée, pointe à l\'arrivée', COUDEE, 'startArrow=none;endArrow=block;rounded=0;'),
    ('coudée arrondie, deux pointes', COUDEE, 'startArrow=oval;endArrow=classic;rounded=1;'),
    ('en biais, tirets', BIAIS, 'startArrow=none;endArrow=block;rounded=0;dashed=1;'),
    ('courbe, deux pointes', BIAIS, 'startArrow=diamond;endArrow=block;curved=1;rounded=0;'),
)
PROPRES = {'pipe': 'width=8;strokeWidth=2;', 'filledEdge': 'strokeWidth=6;', 'wire': 'strokeWidth=4;dashPattern=8 8;',
           'mermaidSankeyLink': 'width=24;', 'taperedArrow': 'startWidth=16;endWidth=3;'}


def attributs(f) -> str:
    """Attributs de peinture d'une Forme, écrits ici sans l'aide du projet."""
    a = [f'fill="{f.fond or "none"}"', f'stroke="{f.trait or "none"}"', f'stroke-width="{f.epaisseur:g}"',
         f'stroke-linejoin="{f.jointure}"', f'stroke-linecap="{f.bout}"', 'stroke-miterlimit="10"']
    if f.tirets and f.trait:
        a.append('stroke-dasharray="' + ' '.join(f'{t:g}' for t in f.tirets) + '"')
    return ' '.join(a)


def balise(f) -> str:
    if f.nature == 'ellipse':
        cx, cy, rx, ry = f.params
        return f'<ellipse cx="{cx:g}" cy="{cy:g}" rx="{rx:g}" ry="{ry:g}" {attributs(f)}/>'
    d = ' '.join(c[0] + ''.join(f' {v:.3f}' for v in c[1:]) for c in f.cmds)
    return f'<path d="{d}" {attributs(f)}/>'


def case(nom: str, colonne: tuple, x: float, y: float) -> str:
    titre, points, options = colonne
    style = analyser(f'shape={nom};strokeColor=#1f3a5f;fillColor=#f5c542;{PROPRES.get(nom, "")}{options}', True)
    p = peinture(style)
    formes = fa.FORMES_ARETE[nom](points, style, p)
    boite = fa.boite_svg(style, formes, p)
    cadre = (f'<rect x="{boite[0]:g}" y="{boite[1]:g}" width="{boite[2] - boite[0]:g}" height="{boite[3] - boite[1]:g}"'
             ' fill="none" stroke="#d33" stroke-width="0.4" stroke-dasharray="2 2"/>') if boite else ''
    reperes = ''.join(f'<circle cx="{px:g}" cy="{py:g}" r="1.6" fill="#d33"/>' for px, py in points)
    return (f'<g transform="translate({x:g} {y:g})"><rect width="{CASE_L}" height="{CASE_H}" fill="#fff" stroke="#ccc"/>'
            f'<text x="6" y="13" font-family="Helvetica" font-size="9" fill="#555">{len(formes)} forme(s) — marge '
            f'{fa.marge(style, p):g}</text>{"".join(balise(f) for f in formes)}{cadre}{reperes}</g>')


def page(noms: list) -> str:
    largeur, hauteur = 150 + CASE_L * len(COLONNES), 24 + CASE_H * len(noms)
    corps = [f'<rect width="{largeur}" height="{hauteur}" fill="#f4f4f4"/>']
    corps += [f'<text x="{150 + CASE_L * j + 6}" y="16" font-family="Helvetica" font-size="12">{c[0]}</text>'
              for j, c in enumerate(COLONNES)]
    for i, nom in enumerate(noms):
        court = nom.rsplit('.', 1)[-1]
        corps.append(f'<text x="6" y="{24 + CASE_H * i + 80}" font-family="Helvetica" font-size="12" '
                     f'font-weight="bold">{court}</text>')
        corps += [case(nom, c, 150 + CASE_L * j, 24 + CASE_H * i) for j, c in enumerate(COLONNES)]
    cote = max(largeur, hauteur)        # page carrée : une vignette carrée la montre entière
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{cote}" height="{cote}" '
            f'viewBox="0 0 {cote} {cote}">{"".join(corps)}</svg>\n')


class GalerieDesFormesArete(CasDeTest):

    def test_pages(self):
        dossier, noms = self.dossier_temporaire(), list(fa.FORMES_ARETE)
        pages = range(0, len(noms), LIGNES_PAR_PAGE)
        self.assertGreaterEqual(len(pages), 2)
        for n, debut in enumerate(pages, 1):
            lot, fichier = noms[debut:debut + LIGNES_PAR_PAGE], dossier / f'galerie_{n}.svg'
            fichier.write_text(page(lot), encoding='utf-8', newline='\n')
            cases = [e for e in racine_svg(fichier) if e.tag.endswith('}g')]
            self.assertEqual(len(cases), len(lot) * len(COLONNES))
            for rang, case_peinte in enumerate(cases):
                nom = lot[rang // len(COLONNES)]
                traces = [e for e in case_peinte if e.tag.rsplit('}', 1)[-1] in ('path', 'ellipse')]
                # zigzag est une forme de sommet : sur une arête, draw.io ne peint rien.
                self.assertEqual(bool(traces), nom != 'zigzag', f'{fichier.name}, {nom} : case {rang}')

# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Sauts de ligne et tracé des arêtes (d2i.ligne_arete) : cas construits, comparés à des résultats
déduits À LA MAIN de la source de draw.io ; entrées hostiles ou dégénérées ; planches SVG de 9 cas,
écrites dans un dossier temporaire, pour un contrôle visuel éventuel.
"""
from __future__ import annotations

from commun import Bilan, CasDeTest, racine_svg

from d2i import ligne_arete
from d2i.ligne_arete import Validees, commandes_ligne, points_routes
from d2i.scene import texte_d
from d2i.styles import analyser

H, V = [(0, 50), (100, 50)], [(50, 0), (50, 100)]
COUDE = [(0, 0), (100, 0), (100, 100)]

# Chaque cas : (titre, [(points, style)] dans l'ordre du document, {rang: « d » attendu, déduit à la main}).
CAS = [
    ('arc, angle droit', [(V, ''), (H, 'jumpStyle=arc')],
     {1: 'M 0 50 L 47 50 C 47 46.1 53 46.1 53 50 L 53 50 L 100 50'}),
    ('gap, arête verticale', [(H, ''), (V, 'jumpStyle=gap')],
     {1: 'M 50 0 L 50 47 M 50 53 M 50 53 L 50 100'}),
    ('sharp, angle droit', [(V, ''), (H, 'jumpStyle=sharp')],
     {1: 'M 0 50 L 47 50 L 47 47 L 53 47 L 53 50 L 53 50 L 100 50'}),
    ('line, angle droit', [(V, ''), (H, 'jumpStyle=line')],
     {1: 'M 0 50 L 47 50 M 47 53 L 47 47 M 53 47 L 53 53 M 53 50 L 53 50 L 100 50'}),
    ('ordre : la 1re ne saute pas la 2e', [(H, 'jumpStyle=arc'), (V, 'jumpStyle=arc')],
     {0: 'M 0 50 L 100 50', 1: 'M 50 0 L 50 47 C 53.9 47 53.9 53 50 53 L 50 53 L 50 100'}),
    ('arrondie, croisement à 2 du coin : saut non dessiné, point gardé',
     [([(98, -20), (98, 20)], ''), (COUDE, 'jumpStyle=arc;rounded=1')],
     {1: 'M 0 0 L 88 0 Q 98 0 99 0 L 99.5 0 Q 100 0 100 10 L 100 100'}),
    ('la même sans jumpStyle', [([(98, -20), (98, 20)], ''), (COUDE, 'rounded=1')],
     {1: 'M 0 0 L 90 0 Q 100 0 100 10 L 100 100'}),
    ('T venant de gauche : bornes disjointes, pas de saut', [([(0, 50), (50, 50)], ''), (V, 'jumpStyle=arc')],
     {1: 'M 50 0 L 50 100'}),
    ('T venant de droite : saut', [([(100, 50), (50, 50)], ''), (V, 'jumpStyle=arc')],
     {1: 'M 50 0 L 50 47 C 53.9 47 53.9 53 50 53 L 50 53 L 50 100'}),
    ('jumpSize=16, strokeWidth=2 : taille (16-2)/2+2 = 9', [(V, ''), (H, 'jumpStyle=arc;jumpSize=16;strokeWidth=2')],
     {1: 'M 0 50 L 41 50 C 41 38.3 59 38.3 59 50 L 59 50 L 100 50'}),
    ('point aligné fusionné (jumpStyle), gardé sinon',
     [([(0, 50), (40, 50), (100, 50), (100, 100)], 'jumpStyle=arc;rounded=1'),
      ([(0, 80), (40, 80), (100, 80), (100, 130)], 'rounded=1')],
     {0: 'M 0 50 L 90 50 Q 100 50 100 60 L 100 100',
      1: 'M 0 80 L 30 80 Q 40 80 50 80 L 90 80 Q 100 80 100 90 L 100 130'}),
    ('courbe curved=1 (sans saut)', [([(0, 0), (50, 0), (50, 100), (100, 100)], 'curved=1')],
     {0: 'M 0 0 Q 50 0 50 50 Q 50 100 100 100'}),
    ('courbe à 2 points', [([(0, 0), (100, 60)], 'curved=1')], {0: 'M 0 0 Q 0 0 100 60'}),
    ('noJump=1 sur l\'arête croisée', [(V, 'noJump=1'), (H, 'jumpStyle=arc')], {1: 'M 0 50 L 100 50'}),
    # Courbe à points alignés : B(t) = 100·t, d'où des positions calculables à la main. Le croisement
    # tombe sur une jointure de la polyligne à 16 pas (deux intersections, une seule gardée).
    ('courbe alignée curveGeometry, arc : saut de 47 à 53',
     [(V, ''), ([(0, 50), (50, 50), (100, 50)], 'curved=1;curveGeometry=1;jumpStyle=arc')],
     {1: 'M 0 50 Q 23.5 50 47 50 C 47 46.1 53 46.1 53 50 Q 76.5 50 100 50'}),
    ('courbe alignée, trimCurve=1 : rognée de 12 à chaque bout',
     [([(0, 50), (50, 50), (100, 50)], 'curved=1;trimCurve=1')], {0: 'M 12 50 Q 50 50 88 50'}),
    ('courbe sans curveGeometry : ni sautée ni sauteuse',
     [([(50, 0), (60, 50), (50, 100)], 'curved=1;jumpStyle=arc'), (H, 'jumpStyle=arc')],
     {0: 'M 50 0 Q 60 50 50 100', 1: 'M 0 50 L 100 50'}),
    ('biais, arc', [([(0, 0), (100, 100)], ''), ([(0, 100), (100, 0)], 'jumpStyle=arc')], {}),
    ('biais, sharp', [([(0, 0), (100, 100)], ''), ([(0, 100), (100, 0)], 'jumpStyle=sharp')], {}),
    ('biais, line', [([(0, 0), (100, 100)], ''), ([(0, 100), (100, 0)], 'jumpStyle=line')], {}),
    ('biais, gap', [([(10, 0), (90, 100)], ''), ([(0, 80), (100, 20)], 'jumpStyle=gap')], {}),
    ('trois sauts, arrondie, extrémités raccourcies',
     [([(20, 0), (20, 100)], ''), ([(45, 0), (45, 100)], ''), ([(0, 80), (100, 80)], ''),
      ([(0, 30), (70, 30), (70, 100), (100, 100)], 'jumpStyle=arc;rounded=1')], {}),
    ('deux sauts trop proches (6 < 2 × 3 ne gêne pas, 2 oui)',
     [([(40, 0), (40, 100)], ''), ([(42, 0), (42, 100)], ''), ([(70, 0), (70, 100)], ''),
      ([(76, 0), (76, 100)], ''), (H, 'jumpStyle=arc')], {}),
    ('courbe curveGeometry, arc',
     [([(0, 20), (100, 20)], ''), ([(0, 80), (100, 80)], ''),
      ([(10, 0), (90, 30), (10, 70), (90, 100)], 'curved=1;curveGeometry=1;jumpStyle=arc')], {}),
    ('courbe curveGeometry, gap',
     [([(0, 20), (100, 20)], ''), ([(0, 80), (100, 80)], ''),
      ([(10, 0), (90, 30), (10, 70), (90, 100)], 'curved=1;curveGeometry=1;jumpStyle=gap')], {}),
    ('courbe curveGeometry, sharp',
     [([(0, 20), (100, 20)], ''), ([(0, 80), (100, 80)], ''),
      ([(10, 0), (90, 30), (10, 70), (90, 100)], 'curved=1;curveGeometry=1;jumpStyle=sharp')], {}),
    ('courbe curveGeometry, line',
     [([(0, 20), (100, 20)], ''), ([(0, 80), (100, 80)], ''),
      ([(10, 0), (90, 30), (10, 70), (90, 100)], 'curved=1;curveGeometry=1;jumpStyle=line')], {}),
    ('droite sautant une courbe curveGeometry',
     [([(10, 0), (90, 30), (10, 70), (90, 100)], 'curved=1;curveGeometry=1'),
      ([(0, 10), (100, 60)], 'jumpStyle=arc'), ([(0, 95), (100, 75)], 'jumpStyle=sharp')], {}),
    ('bezier=1 (cubique) sautant une droite',
     [(H, ''), ([(10, 0), (90, 0), (10, 100), (90, 100)], 'bezier=1;curveGeometry=1;jumpStyle=arc')], {}),
    ('trimCurve=1 : courbe rognée de 12 à chaque bout (trait fin : sans rognage)',
     [([(0, 50), (30, 0), (70, 100), (100, 50)], 'curved=1;trimCurve=1')], {}),
]


def tracer(aretes: list, raccourcir: bool = False) -> list:
    """(points routés, commandes) de chaque arête d'un cas, dans l'ordre du document."""
    validees, sorties = Validees(), []
    for points, texte in aretes:
        style = analyser(texte, True)
        routes = points_routes(points, style, validees)
        validees.append((points, style))
        peints = list(points)
        if raccourcir:      # comme un marqueur : extrémités reculées le long du tronçon
            for bout, voisin in ((0, 1), (-1, -2)):
                (x, y), (vx, vy) = peints[bout], peints[voisin]
                d = ((vx - x) ** 2 + (vy - y) ** 2) ** 0.5
                peints[bout] = (x + (vx - x) * 12 / d, y + (vy - y) * 12 / d)
        sorties.append((routes, commandes_ligne(peints, style, routes, (points[0], points[-1]))))
    return sorties


def planche(resultats: list) -> str:
    colonnes, lignes, pas_x, pas_y = 3, 3, 160, 160
    morceaux = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{colonnes * pas_x * 2}" height="{lignes * pas_y * 2}" '
                f'viewBox="0 0 {colonnes * pas_x} {lignes * pas_y}">',
                f'<rect width="{colonnes * pas_x}" height="{lignes * pas_y}" fill="#ffffff"/>']
    for rang, (titre, aretes, sorties) in enumerate(resultats):
        x, y = rang % colonnes * pas_x + 28, rang // colonnes * pas_y + 42
        mots, ligne, texte = titre.split(), '', []
        for mot in mots:
            if len(ligne) + len(mot) > 36:
                texte.append(ligne)
                ligne = ''
            ligne = f'{ligne} {mot}'.strip()
        texte.append(ligne)
        for n, t in enumerate(texte):
            t = t.replace('&', '&amp;').replace('<', '&lt;')
            morceaux.append(f'<text x="{x - 18}" y="{y - 30 + n * 7}" font-family="Helvetica" font-size="6">{t}</text>')
        morceaux.append(f'<g transform="translate({x},{y})" fill="none" stroke-linejoin="round">')
        for i, ((points, style_texte), (routes, cmds)) in enumerate(zip(aretes, sorties)):
            couleur = '#1565c0' if 'jumpStyle' in style_texte else '#e65100' if i == len(aretes) - 1 else '#9e9e9e'
            epaisseur = analyser(style_texte, True).nb('strokeWidth', 1)
            if 'trimCurve' in style_texte:      # la courbe entière, pour comparer
                entiere = commandes_ligne(points, analyser('curved=1', True))
                morceaux.append(f'<path d="{texte_d(entiere)}" stroke="#9e9e9e" stroke-width="0.3"/>')
            morceaux.append(f'<path d="{texte_d(cmds)}" stroke="{couleur}" stroke-width="{epaisseur}"/>')
        morceaux.append('</g>')
    return '\n'.join(morceaux) + '\n</svg>\n'


def resultats_des_cas() -> list:
    """(titre, arêtes, sorties) de chaque cas, extrémités raccourcies là où le titre le dit."""
    return [(titre, aretes, tracer(aretes, raccourcir='raccourcies' in titre or 'trimCurve' in titre))
            for titre, aretes, _ in CAS]


class SautsDeLigne(CasDeTest):

    def test_traces_deduits_de_la_source(self):
        bilan = Bilan('Tracés comparés à la déduction manuelle')
        for (titre, aretes, sorties), (_, _, attendus) in zip(resultats_des_cas(), CAS):
            for rang, (_, cmds) in enumerate(sorties):
                if rang in attendus:
                    bilan.verifier(texte_d(cmds) == attendus[rang],
                                   f'{titre} [{rang}] : {texte_d(cmds)} au lieu de {attendus[rang]}')
        self.conclure(bilan, au_moins=20)

    def test_robustesse(self):
        """Entrées hostiles ou dégénérées : aucune exception, et le plafond coupe les sauts."""
        nan, inf, appels = float('nan'), float('inf'), 0
        hostiles = ['jumpStyle=arc;jumpSize=nan;strokeWidth=inf;arcSize=-1e308', 'jumpStyle=arc;jumpSize=1e999',
                    'jumpStyle=arc;jumpSize=abc;curved=true;rounded=2', 'jumpStyle=arc;jumpSize=-50;strokeWidth=0',
                    'curved=1;curveGeometry=1;jumpStyle=arc;jumpSize=0', 'bezier=1;trimCurve=1;jumpStyle=sharp']
        listes = [[], [(0, 0)], [(0, 0), (0, 0)], [(0, 0), (nan, 1)], [(0, 0), (inf, 1)], [(0, 0), None],
                  [(0, 0), (1e300, 1e300)], [(5e-324, 0), (1e-200, 1e-200), (0, 1e-170)], [(0, 0), (0, 0), (0, 0), (0, 0)],
                  [(0, 50), (100, 50)], [(50, 0), (50, 100), (50, 100), (50, 0)], [(1, 1), (1, 1), (9e6, 9e6)]]
        for texte in hostiles:
            style = analyser(texte, True)
            for points in listes:
                for autres in listes:
                    routes = points_routes(points, style, [(autres, style), (autres, analyser('', True))])
                    commandes_ligne(points, style, routes, (points[0], points[-1]) if points else None)
                    appels += 1
        self.assertEqual(appels, 6 * 12 * 12)
        # Plafond de travail : une fois dépassé, plus de saut (droite : None ; courbe : ses deux bouts).
        validees = Validees([(V, analyser('', True))])
        validees.essais = ligne_arete.ESSAIS_MAX + 1
        self.assertIsNone(points_routes(H, analyser('jumpStyle=arc', True), validees))
        courbe = points_routes([(0, 50), (50, 40), (100, 50)], analyser('jumpStyle=arc;curved=1;curveGeometry=1', True), validees)
        self.assertEqual([tuple(r) for r in courbe], [(0, 50, False, None), (100, 50, False, None)])
        # jumpLayers=0 : seules les arêtes de la même couche sont sautées.
        meme = points_routes(H, analyser('jumpStyle=arc;jumpLayers=0', True), [(V, analyser('', True), 'a')], 'a')
        autre = points_routes(H, analyser('jumpStyle=arc;jumpLayers=0', True), [(V, analyser('', True), 'b')], 'a')
        self.assertEqual((sum(r.saut for r in meme), sum(r.saut for r in autre)), (1, 0))
        # Croisement sur une jointure de la courbe de saut : un seul point routé, dans le tronçon 0.
        jointure = points_routes([(0, 50), (50, 50), (100, 50)],
                                 analyser('curved=1;curveGeometry=1;jumpStyle=arc', True), [(V, analyser('', True))])
        self.assertEqual([tuple(r) for r in jointure],
                         [(0, 50, False, None), (50, 50, True, 0), (100, 50, False, None)])

    def test_planches(self):
        dossier, resultats = self.dossier_temporaire(), resultats_des_cas()
        self.assertEqual(len(resultats), 30)
        planches = [resultats[i:i + 9] for i in range(0, len(resultats), 9)]
        self.assertEqual(len(planches), 4)
        for numero, lot in enumerate(planches, 1):
            fichier = dossier / f'sauts-{numero}.svg'
            fichier.write_text(planche(lot), encoding='utf-8', newline='\n')
            traits = [e for e in racine_svg(fichier).iter() if e.tag.endswith('}path')]
            self.assertGreaterEqual(len(traits), sum(len(aretes) for _, aretes, _ in lot))

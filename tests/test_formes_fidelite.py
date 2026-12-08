# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Fidélité des formes de sommet : tracés calculés à la main d'après la source de draw.io."""
from __future__ import annotations

import math

from commun import Bilan, CasDeTest
from formes_communes import dessiner

from d2i import formes_outils, scene, styles
from d2i.formes import peinture


def d(forme) -> str:
    return scene.texte_d(forme.cmds)


def extremites(forme) -> list:
    """Opération et point d'arrivée de chaque commande."""
    return [(c[0], *[round(v, 6) for v in c[1:][-2:]]) for c in forme.cmds]


def en_ordre(attendus, obtenus) -> bool:
    """Vrai si `attendus` se retrouve, dans l'ordre, parmi `obtenus`."""
    reste = iter(obtenus)
    return all(any(a == o for o in reste) for a in attendus)


def egal(bilan, obtenu, attendu, titre):
    bilan.verifier(obtenu == attendu, f'{titre} : obtenu {obtenu!r}, attendu {attendu!r}')


def aire_et_perimetre(cmds) -> tuple:
    pts = scene.aplatir(cmds, 0.1)[0][0]
    aire = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) / 2
    return abs(aire), sum(math.dist(a, b) for a, b in zip(pts, pts[1:] + pts[:1]))


def essais_de_fidelite(bilan) -> None:
    # Polygone simple, et « size » relatif puis absolu (fixedSize).
    egal(bilan, d(dessiner('hexagon')[0][0]), 'M 30 0 L 90 0 L 120 40 L 90 80 L 30 80 L 0 40 Z', 'hexagon')
    egal(bilan, d(dessiner('hexagon', 'fixedSize=1')[0][0]), 'M 20 0 L 100 0 L 120 40 L 100 80 L 20 80 L 0 40 Z',
         'hexagon fixedSize')
    egal(bilan, d(dessiner('trapezoid', 'size=0.9')[0][0]), 'M 0 80 L 60 0 L 60 0 L 120 80 Z', 'trapezoid borné à 0,5')
    egal(bilan, d(dessiner('step', 'fixedSize=1;size=30', (10, 20, 120, 80))[0][0]),
         'M 10 20 L 100 20 L 130 60 L 100 100 L 10 100 L 40 60 Z', 'step translaté')

    # mxCylinder : corps puis calotte ; sans fond, la calotte est tracée d'abord, à part.
    corps = 'M 0 16 C 0 -5.33 120 -5.33 120 16 L 120 64 C 120 85.33 0 85.33 0 64 Z'
    calotte = 'M 0 16 C 0 32 120 32 120 16'
    f = dessiner('cylinder')[0]
    egal(bilan, [d(x) for x in f], [corps, calotte], 'cylinder')
    egal(bilan, [(x.fond, x.trait) for x in f], [('#ffffff', '#000000'), (None, '#000000')], 'cylinder peinture')
    f = dessiner('cylinder', 'fillColor=none')[0]
    egal(bilan, [d(x) for x in f], [calotte, corps], 'cylinder sans fond')
    egal(bilan, [(x.fond, x.trait) for x in f], [(None, '#000000')] * 2, 'cylinder sans fond peinture')
    egal(bilan, d(dessiner('cylinder', 'size=0.25')[0][1]), 'M 0 20 C 0 40 120 40 120 20', 'cylinder size')

    # datastore : trois calottes décalées de dy / 2 par translation, puis retour à l'origine.
    f = dessiner('datastore')[0]
    egal(bilan, d(f[1]), 'M 0 10 C 0 20 120 20 120 10 M 0 15 C 0 25 120 25 120 15 M 0 20 C 0 30 120 30 120 20',
         'datastore calottes')
    egal(bilan, d(f[0]), 'M 0 10 C 0 -3.33 120 -3.33 120 10 L 120 70 C 120 83.33 0 83.33 0 70 Z', 'datastore corps')
    egal(bilan, len(dessiner('datastore', 'fillColor=none')[0]), 4, 'datastore sans fond : trois calottes et le corps')

    # arcTo suit le point courant, sous translation (cylinder2 dans une boîte décalée).
    f = dessiner('cylinder2', '', (10, 20, 120, 80))[0]
    # (Un quart d'ellipse peut être rendu en deux cubiques, selon l'arrondi flottant : on compare
    # donc les points de passage, puis l'appartenance à l'ellipse.)
    bilan.verifier(en_ordre([('M', 10, 35), ('C', 70, 20), ('C', 130, 35), ('L', 130, 85), ('C', 70, 100),
                       ('C', 10, 85), ('Z',)], extremites(f[0])), f'cylinder2 corps : {extremites(f[0])}')
    bilan.verifier(en_ordre([('M', 130, 35), ('C', 70, 50), ('C', 10, 35)], extremites(f[1])),
             f'cylinder2 couvercle : {extremites(f[1])}')
    ecarts = [abs(((x - 70) / 60) ** 2 + ((y - 35) / 15) ** 2 - 1) for x, y in scene.aplatir(f[1].cmds, 0.5)[0][0]]
    bilan.verifier(max(ecarts) < 0.005, f'cylinder2 couvercle hors de son ellipse : écart {max(ecarts):.4f}')
    egal(bilan, len(dessiner('cylinder3', 'lid=0')[0]), 1, 'cylinder3 sans couvercle')
    egal(bilan, dessiner('cylinder3', 'size=0')[0][0].nature, 'rect', 'cylinder3 size=0')

    # isoCube : la translation de l'arrière-plan vaut pour l'avant-plan.
    f = dessiner('isoCube')[0]
    egal(bilan, f[0].cmds[0], f[1].cmds[0], 'isoCube : même origine pour les deux tracés')

    # Arrondi de JavaScript (la demie monte) : 125 × 0,1 = 12,5 → 13.
    egal(bilan, d(dessiner('process', '', (0, 0, 125, 80))[0][1]), 'M 13 0 L 13 80 M 112 0 L 112 80', 'process arrondi')
    f = dessiner('process', 'rounded=1')[0]
    egal(bilan, f[0].params, (0, 0, 120, 80, 12.0), 'process arrondi : rayon du rectangle')
    egal(bilan, d(f[1]), 'M 12 0 L 12 80 M 108 0 L 108 80', 'process arrondi : filets')

    # cube : faces voilées (darkOpacity), puis arêtes.
    f = dessiner('cube', 'darkOpacity=0.05;darkOpacity2=-0.1')[0]
    egal(bilan, [(x.fond, x.trait, x.opacite_fond) for x in f],
         [('#ffffff', '#000000', 1.0), ('#000000', None, 0.05), ('#ffffff', None, 0.1), (None, '#000000', 0.1)],
         'cube peinture')
    egal(bilan, d(f[3]), 'M 20 80 L 20 20 L 0 0 M 20 20 L 120 20', 'cube arêtes')
    egal(bilan, d(dessiner('note')[0][1]), 'M 90 0 L 90 30 L 120 30', 'note pli')

    # Contours courbes : sans arrondi, tracé direct ; avec, même contour que addPoints pour des droites.
    egal(bilan, d(dessiner('or')[0][0]), 'M 0 0 Q 120 0 120 40 Q 120 80 0 80 Z', 'or')
    egal(bilan, d(dessiner('document')[0][0]),
         'M 0 0 L 120 0 L 120 68 Q 90 46.4 60 68 Q 30 89.6 0 68 L 0 12 Z', 'document')
    egal(bilan, d(dessiner('tape')[0][0]),
         'M 0 16 Q 30 44.8 60 16 Q 90 -12.8 120 16 L 120 64 Q 90 35.2 60 64 Q 30 92.8 0 64 L 0 16 Z', 'tape')
    s = styles.analyser('rounded=1', False)
    carre = [(0, 0), (120, 0), (120, 80), (0, 80)]
    cv = formes_outils.Canevas(peinture(s), s)
    formes_outils.contour_courbe(cv, s, 0, 0, carre[1:])
    reference = scene.contour(carre, True, formes_outils.rayon_coins(s), True)
    for obtenu, attendu, nom in zip(aire_et_perimetre(cv._cmds), aire_et_perimetre(reference), ('aire', 'périmètre')):
        bilan.verifier(abs(obtenu - attendu) < 0.05, f'contour courbe de droites : {nom} {obtenu:.3f} ≠ {attendu:.3f}')
    egal(bilan, len(dessiner('tape', 'rounded=1')[0][0].cmds), 12, 'tape arrondie : M, 6 segments, 4 coins, Z')

    # Peinture qui persiste : ligne de vie en tirets, traits du sourire, bout carré.
    f = dessiner('umlLifeline')[0]
    egal(bilan, [(x.nature, x.tirets) for x in f], [('rect', None), ('chemin', (3.0, 3.0))], 'umlLifeline')
    egal(bilan, d(f[1]), 'M 60 40 L 60 80', 'umlLifeline ligne')
    f, messages = dessiner('umlLifeline', 'participant=umlActor;lifelineMirror=1;lifelineDashed=0',
                           (0, 0, 120, 200))
    egal(bilan, len(f), 5, 'umlLifeline à participant et miroir : deux acteurs et la ligne')
    egal(bilan, (d(f[4]), f[4].tirets), ('M 60 40 L 60 160', None), 'umlLifeline miroir')
    egal(bilan, len(dessiner('umlLifeline', 'lifelineMirror=1')[0]), 2, 'umlLifeline miroir sans place pour la ligne')
    egal(bilan, len(messages), 1, 'umlLifeline miroir : libellé du pied signalé')
    egal(bilan, dessiner('umlLifeline', 'strokeWidth=2')[0][1].tirets, (6.0, 6.0), 'tirets proportionnels au trait')
    f = dessiner('smileyFace')[0]
    egal(bilan, [(x.fond, x.trait, round(x.epaisseur, 4)) for x in f],
         [('#ffffff', '#000000', 1.0), ('#666666', '#666666', 5.3333), ('#666666', '#666666', 5.3333),
          ('#000000', '#666666', 2.6667)], 'smileyFace peinture')
    f = dessiner('partialRectangle', 'top=0;left=0')[0]
    egal(bilan, (d(f[1]), f[1].bout, f[0].trait), ('M 0 0 M 120 0 L 120 80 L 0 80', 'square', None), 'partialRectangle')
    egal(bilan, len(dessiner('partialRectangle', 'top=0;left=0;right=0;bottom=0')[0]), 1, 'partialRectangle sans côté')
    egal(bilan, [x.fond for x in dessiner('curlyBracket')[0]], [None], 'curlyBracket sans fond')
    egal(bilan, dessiner('waypoint', 'strokeColor=#FF0000')[0][0].fond, '#ff0000', 'waypoint')

    # Peintres hérités : double losange, disque central, pied de rectangle, double cadre et symbole.
    egal(bilan, len(dessiner('sortShape', 'double=1')[0]), 3, 'sortShape double')
    f = dessiner('orEllipse', 'centerRadius=10;centerColor=#00FF00')[0]
    egal(bilan, [(x.nature, x.fond, x.trait) for x in f][:2],
         [('ellipse', '#ffffff', '#000000'), ('ellipse', '#00ff00', None)], 'orEllipse disque central')
    f = dessiner('plus', 'footerSize=10')[0]
    egal(bilan, (d(f[2]), f[2].fond), ('M 0 70 L 0 80 Q 0 80 0 80 L 120 80 Q 120 80 120 80 L 120 70 Z', '#000000'),
         'plus pied')
    f, messages = dessiner('ext', 'double=1;symbol0=ellipse;symbol0Width=20;symbol0Height=10;'
                           'symbol0Align=right;symbol0VerticalAlign=bottom;symbol0Spacing=4;symbol1=inconnu')
    egal(bilan, [x.params for x in f], [(0, 0, 120, 80, 0.0), (2, 2, 116, 76, 0.0), (104.0, 69.0, 10.0, 5.0)], 'ext')
    egal(bilan, len(messages), 1, 'ext : symbole inconnu signalé')
    f = dessiner('umlFrame', 'swimlaneFillColor=#EEEEEE')[0]
    egal(bilan, [(x.fond, x.trait) for x in f], [('#eeeeee', None), ('#ffffff', '#000000'), (None, '#000000')], 'umlFrame')
    egal(bilan, d(f[1]), 'M 0 0 L 60 0 L 60 15 L 50 30 L 0 30 Z', 'umlFrame onglet')

    # Bulles : pointe jamais arrondie, queue insérée dans le contour.
    egal(bilan, d(dessiner('callout')[0][0]), 'M 0 0 L 120 0 L 120 50 L 80 50 L 60 80 L 60 50 L 0 50 Z', 'callout')
    egal(bilan, ('L', 60.0, 80.0) in [tuple(c) for c in dessiner('callout', 'rounded=1')[0][0].cmds], True,
         'callout arrondie : pointe vive')
    egal(bilan, d(dessiner('wedgeCallout')[0][0]), 'M 0 0 L 120 0 L 120 80 L 55 80 L 30 120 L 35 80 L 0 80 Z',
         'wedgeCallout')


class FideliteDesFormes(CasDeTest):

    def test_traces_calcules_a_la_main(self):
        bilan = Bilan('Fidélité des formes')
        essais_de_fidelite(bilan)
        self.conclure(bilan, au_moins=52)

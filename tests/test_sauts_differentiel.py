# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Essai différentiel : d2i.ligne_arete contre la transcription littérale de la source (tests/temoins).

Des scènes aléatoires (arêtes orthogonales sur grille, obliques, superposées, courbes, tous les
jumpStyle, tailles et arrondis variés, extrémités raccourcies comme par des marqueurs) sont passées
aux deux ; les points routés et les commandes de chemin doivent être identiques.
"""
from __future__ import annotations

import random

from commun import Bilan, CasDeTest

from d2i.ligne_arete import Validees, commandes_ligne, points_routes
from d2i.styles import analyser
from temoins import reference_javascript as js
from temoins.reference_peinture import Canvas, Connector
from temoins.reference_sauts import validate

SCENES, GRAINE = 3000, 20261203
TOLERANCE = 1e-9


def polyligne(alea, existantes):
    """Polyligne d'arête : orthogonale sur grille, oblique, ou reprenant le tracé d'une autre."""
    genre = alea.random()
    if genre < 0.2 and existantes:              # longe une arête existante (superposition)
        base = list(alea.choice(existantes))
        if alea.random() < 0.5:
            base.reverse()
        debut = alea.randrange(0, max(1, len(base) - 1))
        pts = base[debut:debut + alea.randint(2, 4)]
        if len(pts) < 2:
            pts = base[:2]
        if alea.random() < 0.6:
            pts = [(alea.randrange(0, 21) * 10.0, alea.randrange(0, 21) * 10.0), *pts]
        if alea.random() < 0.6:
            pts = [*pts, (alea.randrange(0, 21) * 10.0, alea.randrange(0, 21) * 10.0)]
        return pts
    n = alea.randint(2, 6)
    if genre < 0.65:                            # orthogonale, avec parfois des points alignés
        x, y = alea.randrange(0, 21) * 10.0, alea.randrange(0, 21) * 10.0
        pts, horizontal = [(x, y)], alea.random() < 0.5
        for _ in range(n - 1):
            if alea.random() < 0.8:
                horizontal = not horizontal
            if horizontal:
                x = alea.randrange(0, 21) * 10.0
            else:
                y = alea.randrange(0, 21) * 10.0
            pts.append((x, y))
        return pts
    return [(round(alea.uniform(0, 200), alea.choice((0, 1, 3))), round(alea.uniform(0, 200), alea.choice((0, 1, 3))))
            for _ in range(n)]


def style_aleatoire(alea) -> str:
    morceaux = []
    saut = alea.choice(('arc', 'arc', 'gap', 'sharp', 'line', 'none', None, ''))
    if saut is not None:
        morceaux.append(f'jumpStyle={saut}')
    if alea.random() < 0.5:
        morceaux.append(f'jumpSize={alea.choice((0, 3, 6, 10, 16, 30))}')
    if alea.random() < 0.5:
        morceaux.append(f'rounded={alea.choice((0, 1))}')
    if alea.random() < 0.3:
        morceaux.append(f'arcSize={alea.choice((0, 6, 20, 60))}')
    if alea.random() < 0.3:
        morceaux.append(f'strokeWidth={alea.choice((1, 2, 5))}')
    if alea.random() < 0.3:
        morceaux.append('curved=1')
    if alea.random() < 0.3:
        morceaux.append('curveGeometry=1')
    if alea.random() < 0.12:
        morceaux.append('bezier=1')
    if alea.random() < 0.2:
        morceaux.append('trimCurve=1')
    if alea.random() < 0.08:
        morceaux.append('noJump=1')
    if alea.random() < 0.1:
        morceaux.append('jumpLayers=0')
    if alea.random() < 0.05:
        morceaux.append('shape=arrow')
    return ';'.join(morceaux)


def raccourcis(alea, pts):
    """Points peints : extrémités reculées le long du premier et du dernier tronçon (marqueurs)."""
    peints = list(pts)
    for bout, voisin in ((0, 1), (-1, -2)):
        recul = alea.choice((0.0, 0.0, 3.0, 7.59))
        (x, y), (vx, vy) = peints[bout], peints[voisin]
        longueur = ((vx - x) ** 2 + (vy - y) ** 2) ** 0.5
        if recul and longueur > recul:
            peints[bout] = (x + (vx - x) * recul / longueur, y + (vy - y) * recul / longueur)
    return peints


def ecart(a, b) -> float:
    """Plus grand écart entre deux listes de commandes ; infini si elles n'ont pas la même forme."""
    if len(a) != len(b) or any(x[0] != y[0] or len(x) != len(y) for x, y in zip(a, b)):
        return float('inf')
    return max((abs(u - v) for x, y in zip(a, b) for u, v in zip(x[1:], y[1:])), default=0.0)


def scene(alea):
    vue, validees, traces = js.View(), Validees(), []
    resultats = []
    for _ in range(alea.randint(2, 7)):
        pts = polyligne(alea, traces)
        if any(p == q for p, q in zip(pts, pts[1:])) and alea.random() < 0.7:
            continue
        traces.append(pts)
        texte, couche = style_aleatoire(alea), alea.choice((1, 1, 2))
        # Référence
        etat = js.State(pts, js.parse_style(texte), couche)
        validate(vue, etat)
        attendues = None if etat.routedPoints is None else [
            (r.x, r.y, r.type == 1, r.segment) for r in etat.routedPoints]
        peints = raccourcis(alea, pts)
        canevas = Connector(etat, [js.P(*pts[0]), js.P(*pts[-1])])
        toile = Canvas()
        canevas.paintEdgeShape(toile, [js.P(*p) for p in peints])
        # Port
        style = analyser(texte, True)
        routes = points_routes(pts, style, validees, couche)
        validees.append((pts, style, couche))
        obtenues = None if routes is None else [tuple(r) for r in routes]
        cmds = commandes_ligne(peints, style, routes, (pts[0], pts[-1]))
        resultats.append((texte, pts, peints, attendues, obtenues, toile.ops, cmds))
    return resultats, vue.lineJumpTests, validees.essais


class SautsFaceALaSource(CasDeTest):

    def test_scenes_aleatoires(self):
        alea, bilan = random.Random(GRAINE), Bilan('Sauts de ligne face à la transcription de la source')
        aretes = sauts = courbes_sautees = 0
        for numero in range(SCENES):
            resultats, _, _ = scene(alea)
            for texte, pts, peints, attendues, obtenues, ops, cmds in resultats:
                aretes += 1
                if not bilan.verifier(attendues == obtenues, f'scène {numero}, points routés — style {texte!r}, '
                                      f'points {pts} : {obtenues} au lieu de {attendues}'):
                    continue
                nb = sum(1 for r in obtenues or () if r[2])
                sauts += nb
                courbes_sautees += nb > 0 and any(r[3] is not None for r in obtenues)
                e = ecart(ops, cmds)
                bilan.verifier(e <= TOLERANCE, f'scène {numero}, commandes (écart {e}) — style {texte!r}, '
                               f'points peints {peints} : {cmds} au lieu de {ops}')
        # Planchers un peu sous les nombres observés (12 942 arêtes, 9 693 croisements routés, 382
        # courbes à sauts) : un générateur qui ne produirait plus de croisement ne prouverait rien.
        self.conclure(bilan, au_moins=2 * 12_600)
        self.assertGreaterEqual(aretes, 12_600)
        self.assertGreaterEqual(sauts, 9_400)
        self.assertGreaterEqual(courbes_sautees, 350)

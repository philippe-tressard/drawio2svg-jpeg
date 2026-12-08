# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Formes d'arête : repère calculé à la main, contrôles à la main, témoins transcrits de la source,
marges, équivalences, sauts de ligne et entrées hostiles.

Ce qui est comparé ici l'est à une TRANSCRIPTION de la source (tests/temoins), pas à un export de
draw.io.
"""
from __future__ import annotations

import functools
import math
import random

import commun
from commun import Bilan, CasDeTest

from d2i import formes_arete as fa
from d2i.formes import peinture
from d2i.ligne_arete import points_routes
from d2i.scene import texte_d
from d2i.styles import analyser
from temoins import temoin_connecteur as tc
from temoins import temoin_fleches as tf
from temoins import temoin_fleches_formes as tff
from temoins.sources_communes import getWaypoints
from temoins.sources_marqueurs import Point

GRAINE, TIRAGES = 20261203, 600
TOLERANCE = 1e-6
ENCRE, FOND = '#112233', '#ffcc00'
proches = functools.partial(commun.proches, tolerance=TOLERANCE)


def style_de(texte: str):
    return analyser(f'strokeColor={ENCRE};' + texte, True)



# --- Comparaison aux témoins -------------------------------------------------------------------

def toile_de(s, p):
    js = tf.style_js(s)
    return tf.ToileEtat(js.get('fillColor'), js.get('strokeColor'), p['epaisseur'], js.get('dashed') == 1), js


def peindre_temoin(nom: str, s, p, points, routes=None):
    """Formes que la source peindrait : enregistrements de la toile, ou None si elle produit des NaN."""
    c, js = toile_de(s, p)
    pts = [Point(*pt) for pt in fa.points_peints(points)]
    ep, trait, fond = p['epaisseur'], js.get('strokeColor'), js.get('fillColor')
    fleches = {'arrowConnector': tf.ArrowConnector, 'link': tf.LinkShape, 'flexArrow': tf.FlexArrowShape}
    connecteurs = {'connector': tc.Connector, 'wire': tc.WireShape, 'filledEdge': tc.FilledEdge, 'pipe': tc.PipeShape,
                   'taperedArrow': tc.TaperedArrowShape, 'mermaidSankeyLink': tc.MermaidSankeyLinkShape}
    fonctions = {'arrow': tf.mxArrow, 'mxgraph.arrows2.wedgeArrow': tff.wedgeArrow,
                 'mxgraph.arrows2.wedgeArrowDashed': tff.wedgeArrowDashed,
                 'mxgraph.arrows2.wedgeArrowDashed2': tff.wedgeArrowDashed2,
                 'mxgraph.networks.comm_link_edge': tff.commLinkEdge,
                 'mxgraph.lean_mapping.electronic_info_flow_edge': tff.leanElectronicInfo,
                 'mxgraph.lean_mapping.manual_info_flow_edge': tff.leanManualInfo}
    try:
        if nom in fleches:
            fleches[nom](js, ep).paintEdgeShape(c, pts)
        elif nom in connecteurs:
            connecteurs[nom](js, s, fond, trait, ep, routes).paintEdgeShape(c, pts)
        else:
            fonctions[nom](type('Forme', (), {'style': js}), c, pts)
    except (ZeroDivisionError, ValueError):
        return None
    return c.formes


def ecart(formes: list, temoins: list, s) -> str | None:
    """Première différence entre les Formes du module et ce que la toile du témoin a reçu, ou None.
    Un nœud sans fond ni trait, que la source écrit et que le projet ne rend pas, est écarté."""
    visibles = [t for t in temoins if (t.fond is not None or t.trait is not None)
                and (t.nature != 'chemin' or t.contenu)]
    if len(formes) != len(visibles):
        return f'{len(formes)} formes au lieu de {len(visibles)}'
    for i, (f, t) in enumerate(zip(formes, visibles)):
        if f.nature != t.nature:
            return f'forme {i} : nature {f.nature} ≠ {t.nature}'
        if t.nature == 'ellipse':
            if not proches(f.params, t.contenu):
                return f'forme {i} : ellipse {f.params} ≠ {t.contenu}'
        elif len(f.cmds) != len(t.contenu) or not all(proches(a, b) for a, b in zip(f.cmds, t.contenu)):
            return f'forme {i} : chemin\n      module {texte_d(f.cmds)}\n      témoin {texte_d(t.contenu)}'
        if (f.fond, f.trait, f.evenements) != (t.fond, t.trait, t.evenements):
            return f'forme {i} : fond/trait/clics {(f.fond, f.trait, f.evenements)} ≠ {(t.fond, t.trait, t.evenements)}'
        if t.trait is not None:
            tirets = s.tirets(t.epaisseur) if t.pointille else None
            jointure = 'miter' if t.jointure == 'flat' else t.jointure
            if abs(f.epaisseur - t.epaisseur) > TOLERANCE or f.tirets != tirets or f.jointure != jointure:
                return (f'forme {i} : épaisseur/tirets/jointure {(f.epaisseur, f.tirets, f.jointure)}'
                        f' ≠ {(t.epaisseur, tirets, jointure)}')
    return None


# --- Tirages -----------------------------------------------------------------------------------

def points_au_hasard(alea, genre: str) -> list:
    x, y = float(alea.randint(0, 300)), float(alea.randint(0, 300))
    if genre == 'droite':
        angle, longueur = alea.uniform(0, 2 * math.pi), alea.uniform(60, 300)
        return [(x, y), (x + longueur * math.cos(angle), y + longueur * math.sin(angle))]
    pts = [(x, y)]
    for i in range(alea.randint(2, 4)):
        if genre == 'coudee':       # orthogonale, y compris demi-tours et points alignés
            pas = alea.choice((-1, 1)) * float(alea.randint(50, 160))
            x, y = (x + pas, y) if (i % 2 == 0) != (alea.random() < 0.15) else (x, y + pas)
        else:
            angle, longueur = alea.uniform(0, 2 * math.pi), alea.uniform(40, 200)
            x, y = x + longueur * math.cos(angle), y + longueur * math.sin(angle)
        pts.append((x, y))
    return pts


def options(alea, *choix) -> str:
    """Style tiré : chaque choix est (clé, valeurs possibles), None voulant dire « clé absente »."""
    return ''.join(f'{cle}={v};' for cle, valeurs in choix for v in [alea.choice(valeurs)] if v is not None)


COMMUNES = (('strokeWidth', (None, '1', '2', '5')), ('fillColor', (None, 'none', FOND)), ('dashed', (None, '1')),
            ('rounded', ('0', '1')), ('strokeColor', (None, None, 'none')), ('fixDash', (None, None, '1')))
POINTES = (('startArrow', (None, 'none', 'block', 'classic', '')), ('endArrow', (None, 'none', 'block')),
           ('startSize', (None, '3', '8')), ('endSize', (None, '2', '10')))
FLECHES = (*COMMUNES, *POINTES, ('width', (None, '4', '16')), ('startWidth', (None, '6', '30')),
           ('endWidth', (None, '0', '24')), ('curved', (None, None, '1')))
MARQUEURS = (None, 'none', 'classic', 'block', 'open', 'oval', 'diamond', 'diamondThin', 'box', 'doubleBlock',
             'classicThin', 'blockThin', 'ERzeroToMany', 'async', 'inconnu')
CONNECTEURS = (*COMMUNES, ('startArrow', MARQUEURS), ('endArrow', MARQUEURS), ('startSize', (None, '3', '9')),
               ('endSize', (None, '4', '12')), ('startFill', (None, '0')), ('endFill', (None, '0', '1')),
               ('startFillColor', (None, None, None, '#aa0000')), ('endFillColor', (None, None, None, '#00aa00')),
               ('startStrokeColor', (None, None, None, '#0000aa')), ('endStrokeColor', (None, None, None, '#aa00aa')),
               ('width', (None, '0', '7')), ('startWidth', (None, '4', '20')), ('endWidth', (None, '8')),
               ('curved', (None, None, None, '1')), ('bezier', (None, None, None, None, '1')),
               ('arcSize', (None, '8', '40')), ('stepSize', (None, '25')))
DETEIGNENT = ('ERzeroToMany',)      # parmi MARQUEURS : laissent leur fond sur le canevas (voir `fil`)
JEUX = {nom: FLECHES for nom in ('arrowConnector', 'link', 'flexArrow')}
JEUX.update({nom: CONNECTEURS for nom in fa.FORMES_ARETE if nom not in JEUX and nom != 'zigzag'})


def face_aux_temoins(bilan, alea, tirages: int) -> tuple:
    """Chaque forme donne les mêmes commandes, la même peinture et la même marge que la source transcrite.
    Renvoie le nombre de tirages non comparés, parce que la source divise par zéro ou sort du
    domaine, et celui des tirages de wire sans trait dont le marqueur de départ déteint (écart déclaré)."""
    sans_temoin = deteints = 0
    for nom, jeu in JEUX.items():
        for i in range(tirages):
            genre = ('droite', 'coudee', 'quelconque')[i % 3]
            texte = f'shape={nom};' + options(alea, *jeu)
            s, points = style_de(texte), points_au_hasard(alea, genre)
            p = peinture(s)
            cas = f'{nom} {genre} « {texte} » {[(round(x, 2), round(y, 2)) for x, y in points]}'
            temoins = peindre_temoin(nom, s, p, points)
            formes = fa.FORMES_ARETE[nom](points, s, p)
            if temoins is None:
                sans_temoin += 1
                continue
            e = ecart(formes, temoins, s)
            if e and nom == 'wire' and s.get('startArrow') in DETEIGNENT and p['trait'] is None:
                deteints += 1       # écart déclaré dans `fil` : le fond laissé par le marqueur de départ
                continue
            bilan.verifier(e is None, f'{cas} : {e}')
            bilan.verifier(abs(fa.marge(s, p) - marge_temoin(nom, s, p)) <= TOLERANCE and fa.marge(s) == fa.marge(s, p),
                           f'{cas} : marge {fa.marge(s, p)} ou {fa.marge(s)} ≠ {marge_temoin(nom, s, p)}')
    return sans_temoin, deteints


def marge_temoin(nom: str, s, p) -> float:
    js, ep = tf.style_js(s), p['epaisseur']
    trait, fond = js.get('strokeColor'), js.get('fillColor')
    fleches = {'arrowConnector': tf.ArrowConnector, 'link': tf.LinkShape, 'flexArrow': tf.FlexArrowShape}
    connecteurs = {'connector': tc.Connector, 'wire': tc.Connector, 'filledEdge': tc.Connector, 'pipe': tc.Connector,
                   'taperedArrow': tc.TaperedArrowShape, 'mermaidSankeyLink': tc.MermaidSankeyLinkShape}
    if nom in fleches:
        return fleches[nom](js, ep).augmentBoundingBox(trait)
    if nom in connecteurs:
        return connecteurs[nom](js, s, fond, trait, ep).augmentBoundingBox()
    return tf.debord_mxArrow(js, ep, trait)


# --- Repère et contrôles à la main -------------------------------------------------------------

def repere_a_la_main(bilan) -> None:
    """flexArrow droite, endArrow, width=10, endWidth=20, endSize=6 : les valeurs calculées à la main
    depuis la source."""
    s = style_de('shape=flexArrow;endArrow=block;width=10;endWidth=20;endSize=6;rounded=0;')
    p = peinture(s)
    main = [('M', 10.5, 25), ('L', 10.5, 15), ('L', 90.5, 15), ('L', 90.5, 4.5), ('L', 109.5, 20),
            ('L', 90.5, 35.5), ('L', 90.5, 25), ('Z',)]
    f = fa.FORMES_ARETE['flexArrow']([(10, 20), (110, 20)], s, p)[0]
    bilan.verifier(all(proches(a, b) for a, b in zip(f.cmds, main)) and len(f.cmds) == len(main),
                   f'repère calculé à la main : {texte_d(f.cmds)}')
    bilan.verifier((f.fond, f.trait, f.epaisseur, f.jointure, f.evenements) == (None, ENCRE, 1.0, 'miter', 'all'),
                   f'repère : peinture {(f.fond, f.trait, f.epaisseur, f.jointure, f.evenements)}')
    boite = fa.boite_svg(s, [f], p)
    bilan.verifier(proches(boite, (10, 4, 110, 36)), f'repère : boîte SVG {boite} (16 de part et d\'autre)')
    bilan.verifier(abs(fa.marge(s, p) - 16.5) <= TOLERANCE, f'repère : marge {fa.marge(s, p)} (augmentBoundingBox : 16,5)')
    # Dès que le trait dépasse 1, la source élargit aussi la pointe.
    s3 = style_de('shape=flexArrow;endArrow=block;width=10;endWidth=20;endSize=6;rounded=0;strokeWidth=3;')
    aile = fa.FORMES_ARETE['flexArrow']([(10, 20), (110, 20)], s3, peinture(s3))[0].cmds[3]
    bilan.verifier(proches(aile, ('L', 110 - 1.5 - 21, 20 - (10 + 2 + 20 + 3) / 2)), f'aile pour un trait de 3 : {aile}')


def controles_a_la_main(bilan) -> None:
    """Commandes écrites à la main en suivant mxArrowConnector.paintEdgeShape pas à pas."""
    s = style_de('shape=link;width=4;rounded=0;endArrow=none;')
    f = fa.FORMES_ARETE['link']([(0, 0), (100, 0), (100, 80)], s, peinture(s))
    attendu = [('M', 0, -2), ('L', 102, -2), ('L', 102, 80), ('M', 98, 80), ('L', 98, 2), ('L', 0, 2), ('M', 98, 80)]
    bilan.verifier(len(f) == 1 and len(f[0].cmds) == len(attendu) and all(proches(a, b) for a, b in zip(f[0].cmds, attendu))
                   and f[0].fond is None, f'link coudé : {texte_d(f[0].cmds)}')
    # flexArrow coudée à deux pointes, non arrondie : contour, puis les deux pointes repeintes au trait.
    s = style_de('shape=flexArrow;startArrow=block;endArrow=block;rounded=0;fillColor=' + FOND + ';')
    f = fa.FORMES_ARETE['flexArrow']([(0, 0), (100, 0), (100, 100)], s, peinture(s))
    contour = [('M', 19.5, 5), ('L', 19.5, 15.5), ('L', 0.5, 0), ('L', 19.5, -15.5), ('L', 19.5, -5),
               ('L', 105, -5), ('L', 105, 80.5), ('L', 115.5, 80.5), ('L', 100, 99.5), ('L', 84.5, 80.5),
               ('L', 95, 80.5), ('L', 95, 5), ('Z',)]
    bilan.verifier(len(f) == 3 and len(f[0].cmds) == len(contour) and all(proches(a, b) for a, b in zip(f[0].cmds, contour)),
                   f'flexArrow coudée : {texte_d(f[0].cmds)}')
    bilan.verifier(len(f) == 3 and [x.fond for x in f] == [FOND, None, None]
                   and proches(f[2].cmds[0], ('M', 105, 80.5)) and proches(f[1].cmds[0], ('M', 19.5, 5)),
                   'flexArrow coudée : pointes repeintes au trait seul')
    # pipe droite : enveloppe (width + 2 épaisseurs), puis intérieur de la couleur de fond.
    s = style_de('shape=pipe;width=6;strokeWidth=2;endArrow=none;fillColor=' + FOND + ';dashed=1;')
    f = fa.FORMES_ARETE['pipe']([(0, 0), (100, 0)], s, peinture(s))
    bilan.verifier([(x.trait, x.epaisseur, x.tirets, x.evenements) for x in f]
                   == [(ENCRE, 10.0, None, 'stroke'), (FOND, 6.0, (18.0, 18.0), 'stroke')]
                   and f[0].cmds == [('M', 0.0, 0.0), ('L', 100.0, 0.0)], f'pipe droite : {f}')


# --- Entrées hostiles, équivalences et tenue des fichiers --------------------------------------

def hostiles(bilan, alea) -> None:
    """Valeurs démesurées ou illisibles, points confondus : jamais d'exception ni de coordonnée non finie."""
    poisons = ('nan', 'inf', '-inf', '1e308', '-1e308', '1e999', '0', '-5', 'abc', '', '1e-320', '0x10', '9' * 400)
    cles = ('width', 'startWidth', 'endWidth', 'startSize', 'endSize', 'strokeWidth', 'arcSize', 'stepSize',
            'startArrow', 'endArrow', 'curved', 'rounded', 'bezier', 'fillColor', 'startFill', 'jumpSize')
    listes = ([(0, 0), (0, 0)], [(0, 0), (0.4, 0.4), (100, 0)], [(0, 0), (100, 0), (0, 0)], [(5, 5)], [],
              [(0, 0), (1e9, 0)], [(0, 0), (math.nan, 3)], [(0, 0), (50, 0), (50, 0), (50, 0.5), (100, 80)],
              [(0, 0), (100, 0), (200, 0)], [(0, 0), (3, 0), (3, 3), (0, 3), (0, 0)])
    for nom, peindre in fa.FORMES_ARETE.items():
        for i in range(400):
            texte = f'shape={nom};endArrow=block;startArrow=classic;' + ''.join(
                f'{alea.choice(cles)}={alea.choice(poisons)};' for _ in range(alea.randint(0, 4)))
            points = alea.choice(listes) if i % 2 else points_au_hasard(alea, 'quelconque')
            s = style_de(texte)
            try:
                p = peinture(s)
                formes = peindre(points, s, p)
                valeurs = [v for f in formes for c in f.cmds for v in c[1:]] + [f.epaisseur for f in formes]
                valeurs += [fa.marge(s, p), *(fa.boite_svg(s, formes, p) or ())]
                bilan.verifier(all(math.isfinite(v) for v in valeurs), f'{nom} « {texte} » {points} : valeur non finie')
            except Exception as e:      # noqa: BLE001 — toute exception est un échec de l'essai
                bilan.verifier(False, f'{nom} « {texte} » {points} : {type(e).__name__} {e}')


def equivalences(bilan, alea) -> None:
    for _ in range(300):
        pts = [(alea.choice((0, 0.3, 0.9, 1, 1.4, 7)) * alea.randint(0, 3), alea.choice((0, 0.5, 1, 2.5)) * alea.randint(0, 3))
               for _ in range(alea.randint(1, 7))]
        bilan.verifier(fa.points_peints(pts) == getWaypoints(pts), f'points peints de {pts}')
    for a, b, p, attendu in (((0, 0), (10, 0), (5, 5), -1), ((0, 0), (10, 0), (5, -5), 1), ((0, 0), (10, 0), (15, 0), 1),
                             ((0, 0), (10, 0), (5, 0), 0), ((0, 0), (10, 0), (-5, 0), -1), ((0, 0), (10, 0), (10, 0), 0)):
        bilan.verifier(fa._sens(a, b, p) == tf.relativeCcw(*a, *b, *p) == attendu, f'relativeCcw {a} {b} {p}')


def sauts_de_ligne(bilan) -> None:
    """Le connecteur, wire, filledEdge et pipe peignent les sauts des points routés ; les autres formes les ignorent."""
    points, autre = [(0.0, 50.0), (200.0, 50.0)], ([(100.0, 0.0), (100.0, 100.0)], style_de('rounded=0;'))
    for nom in fa.FORMES_ARETE:
        s = style_de(f'shape={nom};jumpStyle=arc;rounded=0;endArrow=block;strokeWidth=4;fillColor={FOND};')
        p, routes = peinture(s), points_routes(points, s, [autre])
        bilan.verifier(routes is not None and any(r.saut for r in routes), f'{nom} : pas de point de saut')
        formes, sans = fa.FORMES_ARETE[nom](points, s, p, routes), fa.FORMES_ARETE[nom](points, s, p)
        saute = [f for f in formes if f.evenements == 'stroke' and any(c[0] in 'QC' for c in f.cmds)]
        if nom in ('connector', 'wire', 'filledEdge', 'pipe'):
            e = ecart(formes, peindre_temoin(nom, s, p, points, routes), s)
            attendues = 1 if nom == 'connector' else 2
            bilan.verifier(len(saute) == attendues and e is None, f'{nom} : {len(saute)} lignes à saut, écart {e}')
        else:
            bilan.verifier([f.cmds for f in formes] == [f.cmds for f in sans], f'{nom} : les points routés changent le tracé')


@functools.lru_cache(maxsize=None)
def bilans_tires() -> dict:
    """Les trois essais qui tirent au hasard, déroulés une seule fois et dans l'ordre de l'essai
    d'origine : ils partagent le même générateur, et le rang d'un tirage en dépend."""
    alea = random.Random(GRAINE)
    temoins, equivalents, poisons = Bilan('Témoins transcrits'), Bilan('Équivalences'), Bilan('Entrées hostiles')
    non_compares = face_aux_temoins(temoins, alea, TIRAGES)
    equivalences(equivalents, alea)
    hostiles(poisons, alea)
    return {'temoins': temoins, 'non_compares': non_compares, 'equivalences': equivalents, 'hostiles': poisons}


class FormesArete(CasDeTest):

    def test_repere_calcule_a_la_main(self):
        bilan = Bilan('Repère calculé à la main')
        repere_a_la_main(bilan)
        self.conclure(bilan, au_moins=5)

    def test_controles_a_la_main(self):
        bilan = Bilan('Contrôles à la main')
        controles_a_la_main(bilan)
        self.conclure(bilan, au_moins=4)

    def test_face_aux_temoins(self):
        sans_temoin, deteints = bilans_tires()['non_compares']
        tirages = TIRAGES * len(JEUX)
        # Deux vérifications par tirage comparé ; les tirages écartés restent l'exception (5 observés).
        self.assertLessEqual(sans_temoin + deteints, tirages // 100)
        self.conclure(bilans_tires()['temoins'], au_moins=2 * (tirages - tirages // 100))

    def test_equivalences(self):
        self.conclure(bilans_tires()['equivalences'], au_moins=306)

    def test_sauts_de_ligne(self):
        bilan = Bilan('Sauts de ligne')
        sauts_de_ligne(bilan)
        self.conclure(bilan, au_moins=2 * len(fa.FORMES_ARETE))
        self.assertEqual(len(fa.FORMES_ARETE), 17)

    def test_entrees_hostiles(self):
        self.conclure(bilans_tires()['hostiles'], au_moins=400 * len(fa.FORMES_ARETE))

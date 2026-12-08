# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Choix du routeur, routeurs autres qu'orthogonaux, et transcription des tables d'OrthConnector.

Les points attendus ont été déroulés à la main sur la source (mxEdgeStyle.js, copies de Graph.js,
Shapes.js, mxGraphView.js), sans passer par le port. Les tables et les constantes sont comparées à
des extraits de la source de mxGraph, lus comme du texte (les tableaux de nombres sont du JSON
valide), jamais exécutés.
"""
from __future__ import annotations

import json
import re

from commun import CasDeTest, bilan_des_couples

from d2i import routeur_orth as orth
from d2i import routeur_segments as socle
from d2i import routeurs, styles
from d2i.routeurs import Extremite, router, sans_doublons
from d2i.styles import analyser
from temoins.extraits_mxgraph import MXCONSTANTS, MXEDGESTYLE

SOMMET = analyser('', False)
A = Extremite((0.0, 0.0, 100.0, 60.0), SOMMET)
B = Extremite((300.0, 200.0, 100.0, 60.0), SOMMET)          # en diagonale, en bas à droite de A
DESSOUS = Extremite((0.0, 200.0, 100.0, 60.0), SOMMET)
DECALE = Extremite((120.0, 200.0, 100.0, 60.0), SOMMET)
CHEVAUCHE = Extremite((50.0, 100.0, 100.0, 60.0), SOMMET)   # mêmes abscisses que A en partie
A_OUEST = Extremite(A.boite, analyser('portConstraint=west', False))
PORT = Extremite((95.0, 20.0, 10.0, 10.0), SOMMET, x_relatif=1.0)   # port posé sur le flanc droit


def route(style: str, source, cible, reperes=(), p0=None, pe=None):
    return router(analyser(style, True), p0, pe, source, cible, list(reperes))


def cas_de_routage() -> list:
    """Couples (libellé, obtenu, attendu)."""
    iso = route('edgeStyle=isometricEdgeStyle', A, B)
    return [
        # mxGraphView.getEdgeStyle
        ('sans style d\'arête : les repères', route('', A, B, [(5, 6)]), [(5.0, 6.0)]),
        ('edgeStyle=none', route('edgeStyle=none', A, B, [(5, 6)]), [(5.0, 6.0)]),
        ('noEdgeStyle=1', route('edgeStyle=elbowEdgeStyle;noEdgeStyle=1', A, B), []),
        ('nom inconnu du registre', route('edgeStyle=inconnuEdgeStyle', A, B, [(5, 6)]), [(5.0, 6.0)]),
        ('style connu de draw.io, non porté', route('edgeStyle=sequenceEdgeStyle', A, B), None),
        ('boucle : Loop malgré le style de l\'arête', route('edgeStyle=elbowEdgeStyle', A, A), [(120.0, 20.0), (120.0, 40.0)]),
        ('boucle à deux repères : style de l\'arête', route('edgeStyle=entityRelationEdgeStyle', A, A, [(1, 2), (3, 4)]),
         [(130.0, 30.0), (130.0, 30.0)]),
        ('boucle, loopStyle', route('loopStyle=entityRelationEdgeStyle', A, A), [(130.0, 30.0), (130.0, 30.0)]),
        # mxEdgeStyle.Loop
        ('Loop, direction=north', route('direction=north', A, A), [(40.0, -20.0), (60.0, -20.0)]),
        ('Loop, repère à côté du sommet', route('', A, A, [(150, 100)]), [(150.0, -40.0), (150.0, 100.0)]),
        ('Loop, repère au-dessus du sommet', route('', A, A, [(50, -80)]), [(40.0, -80.0), (60.0, -80.0)]),
        ('Loop, segment=25', route('segment=25', A, A), [(150.0, 5.0), (150.0, 55.0)]),
        # ElbowConnector, SideToSide, TopToBottom (copies de Graph.js)
        ('coude horizontal', route('edgeStyle=elbowEdgeStyle', A, B), [(200.0, 30.0), (200.0, 230.0)]),
        ('coude vertical', route('edgeStyle=elbowEdgeStyle;elbow=vertical', A, B), [(50.0, 130.0), (350.0, 130.0)]),
        ('coude, repère en face de la source', route('edgeStyle=elbowEdgeStyle', A, B, [(180, 20)]),
         [(180.0, 20.0), (180.0, 230.0)]),
        ('coude, repère sous les deux sommets', route('edgeStyle=elbowEdgeStyle', A, B, [(180, 300)]),
         [(50.0, 300.0), (350.0, 300.0)]),
        ('SideToSide, points dans les sommets : secours', route('edgeStyle=sideToSideEdgeStyle', A, CHEVAUCHE), [(75.0, 80.0)]),
        ('SideToSide entre points fixes', route('edgeStyle=sideToSideEdgeStyle', None, None, p0=(100, 30), pe=(300, 230)),
         [(200.0, 30.0), (200.0, 230.0)]),
        ('TopToBottom', route('edgeStyle=topToBottomEdgeStyle', A, B), [(50.0, 130.0), (350.0, 130.0)]),
        # mxEdgeStyle.EntityRelation
        ('entité, côtés opposés', route('edgeStyle=entityRelationEdgeStyle', A, B), [(130.0, 30.0), (270.0, 230.0)]),
        ('entité, même côté', route('edgeStyle=entityRelationEdgeStyle', A, DESSOUS), [(130.0, 30.0), (130.0, 230.0)]),
        ('entité, sommets trop proches', route('edgeStyle=entityRelationEdgeStyle', A, DECALE),
         [(130.0, 30.0), (130.0, 130.0), (90.0, 130.0), (90.0, 230.0)]),
        ('entité, portConstraint=west', route('edgeStyle=entityRelationEdgeStyle', A_OUEST, B), [(-30.0, 30.0), (-30.0, 230.0)]),
        ('entité, port relatif à droite', route('edgeStyle=entityRelationEdgeStyle;segment=20', PORT, DESSOUS),
         [(125.0, 25.0), (125.0, 230.0)]),
        # IsometricConnector : de (50, 30) à (350, 230) par leur milieu, segments à ±30°
        ('isométrique, passe par le milieu', [(round(x, 6), round(y, 6)) for x, y in iso[1:2]], [(200.0, 130.0)]),
        ('isométrique, pentes de ±30°', [round(abs((b[1] - a[1]) / (b[0] - a[0])), 6)
                                         for a, b in zip([(50, 30), *iso], [*iso, (350, 230)])], [0.57735] * 4),
    ]


def cas_de_doublons() -> list:
    """mxGraphView.removeDuplicatePoints : seulement pour les routeurs qui calculent leurs points."""
    pts = [(0, 0), (10, 0), (10, 0), (20, 0)]
    sans = [(0, 0), (10, 0), (20, 0)]

    def nettoyes(style: str, reperes=()):
        return sans_doublons(pts, analyser(style, True), None, None, A, B, list(reperes))

    return [
        ('doublon retiré, orthogonal sans repère', nettoyes('edgeStyle=orthogonalEdgeStyle'), sans),
        ('doublon gardé, orthogonal avec repères', nettoyes('edgeStyle=orthogonalEdgeStyle', [(10, 0)]), pts),
        ('doublon gardé, segments', nettoyes('edgeStyle=segmentEdgeStyle'), pts),
        ('doublon retiré, coude', nettoyes('edgeStyle=elbowEdgeStyle'), sans),
        ('doublon gardé, sans style', nettoyes(''), pts),
    ]


def tableau(texte: str, nom: str):
    """Tableau de nombres `nom: [...]` du texte JavaScript, lu comme du JSON."""
    litteral = re.search(nom + r':\s*(\[[\[\]\d,\s-]*\])', texte).group(1)
    return json.loads(litteral)


def constante(texte: str, nom: str) -> float:
    return float(re.search(r'\b' + nom + r':\s*(-?[\d.]+)', texte).group(1))


def cas_de_transcription() -> list:
    """Couples (libellé, obtenu, attendu) : tables et constantes face à la source, puis auxiliaires
    d'OrthConnector sur des valeurs calculées à la main depuis la source."""
    arete = lambda texte: socle.EtatArete(analyser(texte, True), None, None)        # noqa: E731
    sommet = lambda texte: socle.EtatSommet(0, 0, 100, 60, analyser(texte, False))  # noqa: E731
    boite_tournee = [socle.arrondi(v, 6) for v in orth._boite_englobante([0, 0, 100, 60], 90)]
    return [
        ('routePatterns', [[list(m) for m in ligne] for ligne in orth.MOTIFS], tableau(MXEDGESTYLE, 'routePatterns')),
        ('dirVectors (4 premiers)', [list(v) for v in orth.VECTEURS], tableau(MXEDGESTYLE, 'dirVectors')[:4]),
        ('orthBuffer', orth.TAMPON, constante(MXEDGESTYLE, 'orthBuffer')),
        ('masques de mxEdgeStyle', [orth.MASQUE_COTE, orth.MASQUE_CENTRE, orth.MASQUE_SOURCE, orth.MASQUE_CIBLE],
         [constante(MXEDGESTYLE, n) for n in ('SIDE_MASK', 'CENTER_MASK', 'SOURCE_MASK', 'TARGET_MASK')]),
        ('côtés de mxEdgeStyle', [orth.GAUCHE, orth.HAUT, orth.DROITE, orth.BAS],
         [constante(MXEDGESTYLE, n) for n in ('LEFT', 'TOP', 'RIGHT', 'BOTTOM')]),
        ('DIRECTION_MASK_*', [socle.OUEST, socle.NORD, socle.SUD, socle.EST, socle.TOUTES],
         [constante(MXCONSTANTS, 'DIRECTION_MASK_' + n) for n in ('WEST', 'NORTH', 'SOUTH', 'EAST', 'ALL')]),
        ('DEFAULT_MARKERSIZE', orth.TAILLE_MARQUEUR, constante(MXCONSTANTS, 'DEFAULT_MARKERSIZE')),
        ('ENTITY_SEGMENT', routeurs.SEGMENT_ENTITE, constante(MXCONSTANTS, 'ENTITY_SEGMENT')),
        # Math.round : la demie vers +∞, là où round() de Python donnerait 2, -2 et 0.2.
        ('arrondi', [socle.arrondi(2.5), socle.arrondi(-2.5), socle.arrondi(0.25, 1)], [3, -2, 0.3]),
        ('nombre / actif', [styles.nombre({'c': '1e1'}, 'c'), styles.nombre({'c': '0x10'}, 'c', -1),
                            styles.nombre({'c': '1_0'}, 'c', -1), styles.nombre({'c': 'nan'}, 'c', -1),
                            styles.nombre({'c': 'inf'}, 'c', -1), analyser('c=Infinity', False).nb('c', -1),
                            styles.actif({'c': '0'}, 'c'), styles.actif({'c': ''}, 'c'),
                            styles.actif({'c': 'false'}, 'c'), styles.actif({'c': 'none'}, 'c')],
         [10, -1, -1, -1, -1, -1, False, False, True, False]),
        ('jetée par défaut', orth.taille_jetee(arete(''), True), 10),
        ('jetée fixée, la source prime', orth.taille_jetee(arete('jettySize=30;sourceJettySize=14'), True), 14),
        # auto : max(2, ceil((taille + 10) / 10)) · 10 avec un marqueur, 20 sans.
        ('jetée auto, marqueur de 6', orth.taille_jetee(arete('jettySize=auto'), False), 20),
        ('jetée auto, marqueur de 14', orth.taille_jetee(arete('jettySize=auto;endSize=14'), False), 30),
        ('jetée auto, sans marqueur', orth.taille_jetee(arete('jettySize=auto;startSize=30'), True), 20),
        ('reversePortConstraints', [orth._inverse(c) for c in (1, 2, 4, 8, 3)], [8, 4, 2, 1, 12]),
        ('getBoundingBox à 90°', boite_tournee, [20, -20, 60, 100]),
        ('contraintes de port absentes', socle.contraintes_port(sommet(''), arete(''), True, 15), 15),
        ('contrainte du sommet', socle.contraintes_port(sommet('portConstraint=northsouth'), arete(''), True, 15), 6),
        ('contrainte de l\'arête', socle.contraintes_port(sommet(''), arete('targetPortConstraint=east'), False, 15), 8),
        ('contrainte tournée de 90°', socle.contraintes_port(
            sommet('portConstraint=north;portConstraintRotation=1;rotation=90'), arete(''), True, 15), 8),
    ]


class Routeurs(CasDeTest):

    def test_choix_du_routeur_et_routeurs_non_orthogonaux(self):
        self.conclure(bilan_des_couples('Routage déroulé à la main', cas_de_routage()), au_moins=26)

    def test_doublons(self):
        self.conclure(bilan_des_couples('removeDuplicatePoints', cas_de_doublons()), au_moins=5)

    def test_transcription_des_tables_et_auxiliaires(self):
        self.conclure(bilan_des_couples('Transcription', cas_de_transcription()), au_moins=21)

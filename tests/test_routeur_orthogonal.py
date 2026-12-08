# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Invariants d'OrthConnector sur des cas synthétiques.

Pour chaque cas, deux invariants sont vérifiés sur le tracé complet (points du routeur, extrémités
flottantes posées sur les périmètres) :
  1. tous les segments sont horizontaux ou verticaux ;
  2. aucun point intermédiaire n'est strictement à l'intérieur de la boîte d'un sommet.
Trois cas portent en plus `attendu` : les points que donne mxEdgeStyle.OrthConnector déroulé à la main.
Un invariant violé est signalé tel quel : le port suit la source, il n'est pas retouché pour passer.
Un cas dont la violation est expliquée par la source porte `echec_connu` : le test échoue pour une
violation inattendue comme pour une violation connue qui ne se produit plus.
"""
from __future__ import annotations

from commun import Bilan, CasDeTest

from d2i import routeurs
from d2i.perimetres import perimetre
from d2i.routeurs import Extremite, router, sans_doublons
from d2i.styles import analyser

EPS = 1e-9
ORTH = 'edgeStyle=orthogonalEdgeStyle;'
A = (400.0, 300.0, 120.0, 60.0)                             # sommet source de la plupart des cas


def cas(nom, source, cible, arete=ORTH, sommet_source='', sommet_cible='', p0=None, pe=None, reperes=(),
        echec_connu=None, attendu=None):
    return dict(nom=nom, source=source, cible=cible, arete=arete, sommet_source=sommet_source,
                sommet_cible=sommet_cible, p0=p0, pe=pe, reperes=list(reperes), echec_connu=echec_connu,
                attendu=attendu)


def attache(boite, fx: float, fy: float) -> tuple:
    """Point d'attache fixe (exitX/exitY ou entryX/entryY) sur une boîte."""
    return (boite[0] + boite[2] * fx, boite[1] + boite[3] * fy)


def boite(x: float, y: float) -> tuple:
    return (float(x), float(y), 120.0, 60.0)


DROITE, GAUCHE, DESSUS, DESSOUS = boite(700, 300), boite(100, 300), boite(400, 100), boite(400, 500)
CAS = [
    cas('cible à droite', A, DROITE),
    cas('cible à gauche', A, GAUCHE),
    cas('cible au-dessus', A, DESSUS),
    cas('cible en dessous', A, DESSOUS),
    cas('cible à droite, décalée vers le bas', A, boite(700, 340)),
    cas('diagonale nord-est', A, boite(700, 100)),
    cas('diagonale sud-est', A, boite(700, 500)),
    cas('diagonale sud-ouest', A, boite(100, 500)),
    cas('diagonale nord-ouest', A, boite(100, 100)),
    cas('diagonale proche (écart inférieur aux jetées)', A, boite(530, 370)),
    cas('boîtes qui se chevauchent', A, boite(460, 330), attendu=[(460.0, 370.0), (520.0, 370.0)],
        echec_connu='le motif de route (514, 1057, 513, 2568, 2308, 2561) contourne la source par sa limite '
                    'droite puis vise le centre de la cible (x = 520) à la hauteur de la jetée de la source '
                    '(y = 370), que la cible recouvre : déroulé à la main sur mxEdgeStyle.OrthConnector, même point'),
    cas('cible contenue dans la source', A, (420.0, 310.0, 40.0, 20.0)),
    cas('fixes : sortie à droite, entrée à gauche', A, DROITE, p0=attache(A, 1, 0.5), pe=attache(DROITE, 0, 0.5)),
    cas('fixes : sortie en haut, entrée en bas', A, DROITE, p0=attache(A, 0.5, 0), pe=attache(DROITE, 0.5, 1)),
    cas('fixes : sortie à gauche, entrée à droite (dos à dos)', A, DROITE,
        p0=attache(A, 0, 0.5), pe=attache(DROITE, 1, 0.5)),
    cas('fixes : sortie à droite, entrée en haut (diagonale)', A, boite(700, 500),
        p0=attache(A, 1, 0.5), pe=attache(boite(700, 500), 0.5, 0)),
    cas('fixes : sortie en bas, entrée en bas', A, DROITE, p0=attache(A, 0.25, 1), pe=attache(DROITE, 0.75, 1)),
    cas('sortie fixe à droite, entrée flottante', A, boite(700, 500), p0=attache(A, 1, 0.25)),
    cas('sortie flottante, entrée fixe à gauche', A, boite(100, 100), pe=attache(boite(100, 100), 0, 0.5)),
    cas('fixes trop proches (repli sur SegmentConnector)', A, boite(530, 300),
        p0=attache(A, 1, 0.5), pe=attache(boite(530, 300), 0, 0.5)),
    cas('boucle orthogonale (orthogonalLoop, points fixes)', A, A, arete=ORTH + 'orthogonalLoop=1;',
        p0=attache(A, 1, 0.5), pe=attache(A, 0.5, 0), attendu=[(530.0, 330.0), (530.0, 370.0), (460.0, 370.0)]),
    cas('boucle orthogonale, côtés opposés', A, A, arete=ORTH + 'orthogonalLoop=1;',
        p0=attache(A, 0, 0.5), pe=attache(A, 1, 0.5)),
    cas('boucle sans point fixe (style de boucle)', A, A, arete=ORTH + 'orthogonalLoop=1;'),
    cas('contrainte de port : source au nord', A, DROITE, sommet_source='portConstraint=north;'),
    cas('contraintes de port : sortie au sud, entrée à l\'est', A, DROITE,
        arete=ORTH + 'sourcePortConstraint=south;targetPortConstraint=east;'),
    cas('jetées automatiques (jettySize=auto, endSize=14)', A, boite(700, 500), arete=ORTH + 'jettySize=auto;endSize=14;'),
    cas('jetées de 30 (jettySize=30)', A, DESSOUS, arete=ORTH + 'jettySize=30;', p0=attache(A, 1, 0.5)),
    cas('extrémités libres alignées', None, None, p0=(20.0, 40.0), pe=(130.0, 40.0), attendu=[]),
    cas('extrémités libres en diagonale', None, None, p0=(20.0, 40.0), pe=(130.0, 120.0)),
    cas('source libre, cible à droite', None, DROITE, p0=(420.0, 520.0)),
]


def nom_routeur(style, p0, pe, source, cible, reperes) -> str:
    """Nom de la fonction que `router` choisit, pour dire quel routeur un cas exerce."""
    fonction = routeurs._routeur(style, p0, pe, source, cible, reperes)
    return getattr(fonction, '__name__', 'aucun style' if fonction is routeurs._SANS_STYLE else 'non porté')


def sur_le_perimetre(extremite: Extremite, voisin) -> tuple:
    return perimetre(extremite.style.get('perimeter'), extremite.boite, extremite.style, voisin, True)


def trace_complet(style, p0, pe, source: Extremite | None, cible: Extremite | None, reperes: list) -> list | None:
    """Arête entière : points du routeur, puis extrémités flottantes posées sur les périmètres dans
    l'ordre de mxGraphView.updateFloatingTerminalPoints (la cible d'abord, face au point voisin ou,
    à défaut, au centre de la source), enfin doublons retirés comme removeDuplicatePoints."""
    milieu = router(style, p0, pe, source, cible, reperes)
    if milieu is None:
        return None
    pts = [p0, *milieu, pe]
    if pts[-1] is None:
        voisin = pts[-2] or (source.boite[0] + source.boite[2] / 2, source.boite[1] + source.boite[3] / 2)
        pts[-1] = sur_le_perimetre(cible, voisin)
    if pts[0] is None:
        pts[0] = sur_le_perimetre(source, pts[1])
    return sans_doublons(pts, style, p0, pe, source, cible, reperes)


def strictement_dans(b, p) -> bool:
    return b[0] + EPS < p[0] < b[0] + b[2] - EPS and b[1] + EPS < p[1] < b[1] + b[3] - EPS


def defauts(trace: list, boites: list) -> list:
    """Invariants violés par un tracé complet."""
    trouves = []
    for a, b in zip(trace, trace[1:]):
        if abs(a[0] - b[0]) > EPS and abs(a[1] - b[1]) > EPS:
            trouves.append(f'segment oblique {a} → {b}')
    for p in trace[1:-1]:
        for b in boites:
            if strictement_dans(b, p):
                trouves.append(f'point intermédiaire {p} dans la boîte {b}')
    return trouves


def examen(c: dict) -> tuple:
    """(routeur exercé, tracé complet, invariants violés, points du routeur) d'un cas."""
    style = analyser(c['arete'], True)
    source = Extremite(c['source'], analyser(c['sommet_source'], False)) if c['source'] else None
    if c['cible'] is c['source']:
        cible = source                                  # boucle : le même sommet aux deux bouts
    else:
        cible = Extremite(c['cible'], analyser(c['sommet_cible'], False)) if c['cible'] else None
    routeur = nom_routeur(style, c['p0'], c['pe'], source, cible, c['reperes'])
    trace = trace_complet(style, c['p0'], c['pe'], source, cible, c['reperes'])
    trouves = defauts(trace, [b for b in {c['source'], c['cible']} if b])
    return routeur, trace, trouves, router(style, c['p0'], c['pe'], source, cible, c['reperes'])


class InvariantsOrthogonaux(CasDeTest):

    def test_invariants(self):
        bilan, connus = Bilan('Invariants d\'OrthConnector'), 0
        for c in CAS:
            routeur, trace, trouves, milieu = examen(c)
            lieu = f"{c['nom']} [{routeur}], tracé {trace}"
            hors_attendu = c['attendu'] is not None and milieu != c['attendu']
            bilan.verifier(not hors_attendu,
                           f"{lieu} : points {milieu} au lieu de {c['attendu']} (source déroulée à la main)")
            if c['echec_connu']:
                bilan.verifier(bool(trouves), f"{lieu} : échec connu QUI NE SE PRODUIT PLUS — {c['echec_connu']}")
            else:
                bilan.verifier(not trouves, f'{lieu} : {trouves}')
            connus += bool(trouves) and bool(c['echec_connu']) and not hors_attendu
        self.conclure(bilan, au_moins=2 * 30)
        self.assertEqual(connus, 1, 'un seul échec connu et expliqué est attendu : les boîtes qui se chevauchent')

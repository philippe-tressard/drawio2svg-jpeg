# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Routeur orthogonal de draw.io : port de mxEdgeStyle.OrthConnector et de ses auxiliaires.

Source : mxgraph/src/view/mxEdgeStyle.js et mxUtils.js de draw.io (licence Apache 2.0, © JGraph
Holdings Ltd et draw.io AG), à l'échelle 1 et sans translation. Le routeur choisit le côté de départ
et le côté d'arrivée selon la position relative des deux sommets, puis déroule un « motif de route »
tabulé : une suite de déplacements bornés par les sommets, leurs jetées et le milieu qui les sépare.
getRoutePattern et inlineRoutePatterns ne sont pas portés : la source ne les appelle jamais.
"""
from __future__ import annotations

import math

from .routeur_segments import (EST, NORD, OUEST, SUD, TOUTES, EtatArete, arrondi, connecteur_segments,
                               contraintes_port)
from .styles import TAILLE_MARQUEUR, nombre, valeur

TAMPON = 10                     # mxEdgeStyle.orthBuffer : jetée par défaut
GAUCHE, HAUT, DROITE, BAS = 1, 2, 4, 8          # côtés de mxEdgeStyle, indices des limites
# Champs d'un pas de motif : direction (4 bits), côté visé, puis ce que le pas vise.
MASQUE_COTE, MASQUE_CENTRE, MASQUE_SOURCE, MASQUE_CIBLE = 480, 512, 1024, 2048
VECTEURS = ((-1, 0), (0, -1), (1, 0), (0, 1))   # mxEdgeStyle.dirVectors : ouest, nord, est, sud
# mxEdgeStyle.routePatterns[côté de départ - 1][côté d'arrivée - 1], côtés ramenés au quadrant 0.
MOTIFS = (
    ((513, 2308, 2081, 2562), (513, 1090, 514, 2184, 2114, 2561),
     (513, 1090, 514, 2564, 2184, 2562), (513, 2308, 2561, 1090, 514, 2568, 2308)),
    ((514, 1057, 513, 2308, 2081, 2562), (514, 2184, 2114, 2561),
     (514, 2184, 2562, 1057, 513, 2564, 2184), (514, 1057, 513, 2568, 2308, 2561)),
    ((1090, 514, 1057, 513, 2308, 2081, 2562), (2114, 2561),
     (1090, 2562, 1057, 513, 2564, 2184), (1090, 514, 1057, 513, 2308, 2561, 2568)),
    ((2081, 2562), (1057, 513, 1090, 514, 2184, 2114, 2561),
     (1057, 513, 1090, 514, 2184, 2562, 2564), (1057, 2561, 1090, 514, 2568, 2308)))


def taille_jetee(arete: EtatArete, source: bool) -> float:
    """Port de mxEdgeStyle.getJettySize : longueur du segment qui quitte le sommet à angle droit.
    Une valeur qui n'est ni un nombre ni « auto » vaut ici la jetée par défaut."""
    v = valeur(arete.style, 'sourceJettySize' if source else 'targetJettySize', valeur(arete.style, 'jettySize'))
    if v != 'auto':
        return v if isinstance(v, float) else TAMPON
    if valeur(arete.style, 'startArrow' if source else 'endArrow') is None:
        return 2 * TAMPON
    taille = nombre(arete.style, 'startSize' if source else 'endSize', TAILLE_MARQUEUR)
    return max(2, math.ceil((taille + TAMPON) / TAMPON)) * TAMPON


def _inverse(contrainte: int) -> int:
    """Port de mxUtils.reversePortConstraints : nord ↔ sud, ouest ↔ est."""
    return ((contrainte & OUEST) << 3 | (contrainte & NORD) << 1
            | (contrainte & SUD) >> 1 | (contrainte & EST) >> 3)


def _boite_englobante(boite: list, rotation: float) -> list:
    """Port de mxUtils.getBoundingBox : boîte du rectangle tourné de `rotation` degrés autour de son centre."""
    x, y, l, h = boite
    rad = math.radians(rotation)
    cos, sin = math.cos(rad), math.sin(rad)
    cx, cy = x + l / 2, y + h / 2
    coins = [((px - cx) * cos - (py - cy) * sin + cx, (py - cy) * cos + (px - cx) * sin + cy)
             for px, py in ((x, y), (x + l, y), (x + l, y + h), (x, y + h))]
    xs, ys = [c[0] for c in coins], [c[1] for c in coins]
    return [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)]


def _indice_cote(direction: int) -> int:
    """Rang d'une direction en tournant depuis l'ouest : ouest 1, nord 2, est 3, sud 4."""
    return 3 if direction == EST else direction


def _directions(direction: list, ports: list, gauche: float, droite: float, haut: float, bas: float) -> list:
    """Côté de départ et côté d'arrivée (section « source and target direction determination » de
    la source). `direction` porte les côtés déjà imposés par un point d'attache fixe, `ports` les
    côtés permis, et les quatre distances séparent la source de la cible dans chaque sens."""
    direction = list(direction)
    pref_h = [OUEST if gauche >= droite else EST]
    pref_v = [NORD if haut >= bas else SUD]
    pref_h.append(_inverse(pref_h[0]))
    pref_v.append(_inverse(pref_v[0]))
    dist_h = gauche if gauche >= droite else droite
    dist_v = haut if haut >= bas else bas
    ordre = [[0, 0], [0, 0]]
    ordre_pose = False

    # Un côté préféré que les contraintes de port interdisent cède la place à son opposé.
    for i in range(2):
        if direction[i] != 0:
            continue
        if (pref_h[i] & ports[i]) == 0:
            pref_h[i] = _inverse(pref_h[i])
        if (pref_v[i] & ports[i]) == 0:
            pref_v[i] = _inverse(pref_v[i])
        ordre[i] = [pref_v[i], pref_h[i]]

    if dist_v > 0 and dist_h > 0:
        # Une arête à deux segments est possible.
        if (pref_h[0] & ports[0]) > 0 and (pref_v[1] & ports[1]) > 0:
            ordre = [[pref_h[0], pref_v[0]], [pref_v[1], pref_h[1]]]
            ordre_pose = True
        elif (pref_v[0] & ports[0]) > 0 and (pref_h[1] & ports[1]) > 0:
            ordre = [[pref_v[0], pref_h[0]], [pref_h[1], pref_v[1]]]
            ordre_pose = True
    if dist_v > 0 and not ordre_pose:
        ordre = [[pref_v[0], pref_h[0]], [pref_v[1], pref_h[1]]]
        ordre_pose = True
    if dist_h > 0 and not ordre_pose:
        ordre = [[pref_h[0], pref_v[0]], [pref_h[1], pref_v[1]]]

    # Liste ordonnée des côtés préférés et permis, un par octet, tassée sur ses trous.
    for i in range(2):
        if direction[i] != 0:
            continue
        if (ordre[i][0] & ports[i]) == 0:
            ordre[i][0] = ordre[i][1]
        pref = ordre[i][0] & ports[i]
        pref |= (ordre[i][1] & ports[i]) << 8
        pref |= (ordre[1 - i][i] & ports[i]) << 16
        pref |= (ordre[1 - i][1 - i] & ports[i]) << 24
        if (pref & 0xF) == 0:
            pref = (pref << 8) & 0xFFFFFFFF     # entier de 32 bits en JavaScript
        if (pref & 0xF00) == 0:
            pref = (pref & 0xF) | pref >> 8
        if (pref & 0xF0000) == 0:
            pref = (pref & 0xFFFF) | ((pref & 0xF000000) >> 8)
        direction[i] = pref & 0xF
        if ports[i] in (OUEST, NORD, EST, SUD):
            direction[i] = ports[i]
    return direction


def _parcours(motif: tuple, quadrant: int, direction: list, geo: list, contrainte: list,
              limites: list, separations: list, jetee_source: float) -> tuple:
    """Déroule le motif de route depuis le bout de la jetée de la source. Rend les points
    (wayPoints1), l'indice du dernier et l'orientation du premier segment (0 : horizontal)."""
    x, y, l, h = geo[0]
    depart = {OUEST: (x - jetee_source, y + contrainte[0][1] * h),
              SUD: (x + contrainte[0][0] * l, y + (h + jetee_source)),
              EST: (x + (l + jetee_source), y + contrainte[0][1] * h),
              NORD: (x + contrainte[0][0] * l, y - jetee_source)}
    passages = [list(depart.get(direction[0], (x, y)))]
    courant = 0
    derniere = 0 if direction[0] & (EST | OUEST) else 1
    initiale = derniere

    for pas in motif:
        # Le motif est écrit pour le quadrant 0 : sa direction tourne du quadrant réel.
        indice = _indice_cote(pas & 0xF) + quadrant
        if indice > 4:
            indice -= 4
        vecteur = VECTEURS[indice - 1]
        orientation = 0 if indice % 2 > 0 else 1    # aussi l'axe du déplacement : 0 pour x, 1 pour y
        # Un nouveau point seulement quand le segment change d'orientation ; il part du précédent.
        if orientation != derniere:
            courant += 1
            del passages[courant:]
            passages.append(list(passages[courant - 1]))
        vers_cible = (pas & MASQUE_CIBLE) > 0
        vers_source = (pas & MASQUE_SOURCE) > 0
        cote = ((pas & MASQUE_COTE) >> 5) << quadrant
        if cote > 0xF:
            cote >>= 4
        centre = (pas & MASQUE_CENTRE) > 0

        if (vers_source or vers_cible) and cote < 9:
            k = 0 if vers_source else 1
            if centre:
                limite = geo[k][orientation] + contrainte[k][orientation] * geo[k][orientation + 2]
            else:
                limite = limites[k][cote]
            delta = (limite - passages[courant][orientation]) * vecteur[orientation]
            if delta > 0:
                passages[courant][orientation] += vecteur[orientation] * delta
        elif centre:
            # Vers le milieu de l'espace qui sépare les deux sommets dans cette direction.
            passages[courant][0] += vecteur[0] * abs(separations[indice] / 2)
            passages[courant][1] += vecteur[1] * abs(separations[indice] / 2)

        # Un point qui n'a pas bougé n'est pas un coude : il sera repris par le pas suivant.
        if courant > 0 and passages[courant][orientation] == passages[courant - 1][orientation]:
            courant -= 1
        else:
            derniere = orientation
    return passages, courant, initiale


def connecteur_orth(arete: EtatArete, source_vue, cible_vue, reperes: list, resultat: list) -> None:
    """Port de mxEdgeStyle.OrthConnector : routeur orthogonal local entre deux sommets, sans point
    de passage. Avec des points de passage, ou entre deux points fixes plus proches que la somme
    des jetées, il s'en remet à SegmentConnector."""
    p0, pe = arete.extremites_au_dixieme()
    source = source_vue.au_dixieme() if source_vue is not None else None
    cible = cible_vue.au_dixieme() if cible_vue is not None else None
    tampons = [taille_jetee(arete, True), taille_jetee(arete, False)]
    # La source élargit ici les jetées d'une boucle (« target == source »), mais elle compare les
    # deux copies rendues par scaleCellState, jamais identiques : la branche ne s'exécute pas.
    total = tampons[0] + tampons[1]
    trop_court = False
    if p0 is not None and pe is not None:
        dx, dy = pe[0] - p0[0], pe[1] - p0[1]
        trop_court = dx * dx + dy * dy < total * total
    if trop_court or reperes:
        connecteur_segments(arete, source_vue, cible_vue, reperes, resultat)
        return

    # geo[0] et geo[1] : [x, y, largeur, hauteur] de la source et de la cible. Une extrémité libre
    # est un carré d'une unité posé au point, attaché par son coin haut gauche.
    geo, ports, direction = [], [TOUTES, TOUTES], [0, 0]
    contrainte = [[0.5, 0.5], [0.5, 0.5]]
    for i, (sommet, fixe) in enumerate(((source, p0), (cible, pe))):
        if sommet is None:
            geo.append([fixe[0], fixe[1], 1, 1])
            contrainte[i] = [0.0, 0.0]
            continue
        boite = [sommet.x, sommet.y, sommet.largeur, sommet.hauteur]
        ports[i] = contraintes_port(sommet, arete, i == 0, TOUTES)
        rotation = nombre(sommet.style, 'rotation')
        geo.append(_boite_englobante(boite, rotation) if rotation != 0 else boite)
    if any(g[2] == 0 or g[3] == 0 for g in geo):
        return

    # Jusqu'où contourner chaque sommet : ses bords écartés de sa jetée.
    limites = [[0.0] * 9 for _ in geo]
    for (x, y, l, h), tampon, limite in zip(geo, tampons, limites):
        limite[GAUCHE], limite[HAUT] = x - tampon, y - tampon
        limite[DROITE], limite[BAS] = x + l + tampon, y + h + tampon

    # Quadrant de la cible autour de la source : 0 | 1 au-dessus, 3 | 2 en dessous.
    dx = (geo[0][0] + geo[0][2] / 2.0) - (geo[1][0] + geo[1][2] / 2.0)
    dy = (geo[0][1] + geo[0][3] / 2.0) - (geo[1][1] + geo[1][3] / 2.0)
    quadrant = 0
    if dx < 0:
        quadrant = 2 if dy < 0 else 1
    elif dy <= 0:
        quadrant = 2 if dx == 0 else 3

    # Un point d'attache fixe sur un sommet impose sa position le long du côté, et le côté lui-même
    # s'il est à une unité d'un bord.
    for i, (sommet, fixe) in enumerate(((source, p0), (cible, pe))):
        if sommet is None or fixe is None:
            continue
        x, y, l, h = geo[i]
        contrainte[i] = [(fixe[0] - x) / l, (fixe[1] - y) / h]
        if abs(fixe[0] - x) <= 1:
            direction[i] = OUEST
        elif abs(fixe[0] - x - l) <= 1:
            direction[i] = EST
        if abs(fixe[1] - y) <= 1:
            direction[i] = NORD
        elif abs(fixe[1] - y - h) <= 1:
            direction[i] = SUD

    haut = geo[0][1] - (geo[1][1] + geo[1][3])          # sourceTopDist
    gauche = geo[0][0] - (geo[1][0] + geo[1][2])        # sourceLeftDist
    bas = geo[1][1] - (geo[0][1] + geo[0][3])           # sourceBottomDist
    droite = geo[1][0] - (geo[0][0] + geo[0][2])        # sourceRightDist
    # vertexSeperations, indexées par le rang de la direction (ouest, nord, est, sud).
    separations = [0.0] + [max(d - total, 0) for d in (gauche, haut, droite, bas)]
    direction = _directions(direction, ports, gauche, droite, haut, bas)

    index_source = _indice_cote(direction[0]) - quadrant
    index_cible = _indice_cote(direction[1]) - quadrant
    if index_source < 1:
        index_source += 4
    if index_cible < 1:
        index_cible += 4
    motif = MOTIFS[index_source - 1][index_cible - 1]
    passages, courant, initiale = _parcours(motif, quadrant, direction, geo, contrainte, limites,
                                            separations, tampons[0])

    for i in range(courant + 1):
        if i == courant:
            # Le dernier point peut prolonger la jetée d'arrivée : des côtés de même orientation
            # veulent un nombre pair de points, des côtés d'orientations différentes un nombre impair.
            orientation_cible = 0 if direction[1] & (EST | OUEST) else 1
            parite = 0 if orientation_cible == initiale else 1
            if parite != (courant + 1) % 2:
                break
        resultat.append((arrondi(passages[i][0], 1), arrondi(passages[i][1], 1)))

    # Retire les doublons consécutifs, point de départ compris.
    i = 1
    while i < len(resultat):
        if resultat[i - 1] is None or resultat[i] is None or tuple(resultat[i - 1]) != tuple(resultat[i]):
            i += 1
        else:
            del resultat[i]

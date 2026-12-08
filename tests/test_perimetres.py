# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Périmètres : chaque périmètre rend un point du contour attendu (ou de la boîte), sans exception.

Les contours attendus viennent de `contours_attendus`, écrits à la main. Pour chaque périmètre,
style, boîte et mode (orthogonal ou non), `suivant` parcourt des couronnes et une grille autour
de la boîte (centre, bords et coins compris).
"""
from __future__ import annotations

import math

import contours_attendus as attendu
from commun import Bilan, CasDeTest, racine_svg

from d2i.perimetres import PERIMETRES, perimetre
from d2i.styles import Style

FIN = 1e-6
DIRECTIONS = ('east', 'south', 'west', 'north')
BOITES = ((40.0, 60.0, 160.0, 80.0), (0.0, 0.0, 80.0, 200.0), (10.0, 10.0, 100.0, 100.0),
          (-37.5, 12.25, 123.4, 77.7))


def polygonal(fabrique, tolerance=FIN):
    """Contrôleur : (distance au contour, intérieur strict, tolérance) pour un contour polygonal."""
    def controleur(boite, style):
        poly = fabrique(boite, style, style.get('direction', 'east'))
        return (lambda p: attendu.distance_polygone(p, poly)), (lambda p: attendu.dans_polygone(p, poly)), tolerance
    return controleur


def hexagonal(boite, style):
    """hexagonPerimeter prolonge ses côtés avec des parties entières : exact si les cotes sont multiples de 4."""
    entier = all(v == int(v) and v % 4 == 0 for v in boite)
    return polygonal(attendu.hexagone, FIN if entier else 1.5)(boite, style)


def elliptique(boite, style):
    a, b = boite[2] / 2, boite[3] / 2
    dedans = lambda p: ((p[0] - boite[0] - a) / a) ** 2 + ((p[1] - boite[1] - b) / b) ** 2 < 1   # noqa: E731
    return (lambda p: attendu.distance_ellipse(p, boite)), dedans, FIN


def bulle(boite, style):
    """Sur le corps de la bulle ou sur son contour avec la pointe."""
    direction = style.get('direction', 'east')
    corps, contour = attendu.corps_bulle(boite, style, direction), attendu.bulle(boite, style, direction)
    distance = lambda p: min(attendu.distance_polygone(p, corps), attendu.distance_polygone(p, contour))  # noqa: E731
    return distance, (lambda p: attendu.dans_polygone(p, contour)), FIN


def nuageux(boite, style):
    """Huit segments par courbe : la corde s'écarte du nuage d'au plus 0,5 % de sa plus grande cote."""
    poly = attendu.nuage(boite, style, style.get('direction', 'east'))
    return (lambda p: attendu.distance_polygone(p, poly)), (lambda p: attendu.dans_polygone(p, poly)), \
        0.005 * max(boite[2], boite[3])


def personne(boite, style):
    """Tête ou corps, au plus proche ; arcs découpés en cordes : tolérance d'un quart de point."""
    distance = lambda p: min(abs(e) for e in attendu.ecarts_personne(p, boite))      # noqa: E731
    return distance, (lambda p: min(attendu.ecarts_personne(p, boite)) < 0), 0.25


def arrondi(boite, style):
    w, h = boite[2], boite[3]
    if style.get('absoluteArcSize') == '1':
        rayon = min(w / 2, h / 2, float(style.get('arcSize', 20)) / 2)
    else:
        rayon = min(min(w, h) * float(style.get('arcSize', 15)) / 100, w / 2, h / 2)
    ecart = lambda p: attendu.ecart_rectangle_arrondi(p, boite, rayon)       # noqa: E731
    return (lambda p: abs(ecart(p))), (lambda p: ecart(p) < 0), FIN


def variantes(base: dict, directions=DIRECTIONS, tailles=({},)) -> list:
    return [{**base, **({'direction': d} if d else {}), **t} for d in directions for t in tailles]


PANS = ({}, {'size': '0.35'}, {'fixedSize': '1'}, {'fixedSize': '1', 'size': '30'})
ARRONDI = {'rounded': '1', 'roundedPerimeter': '1'}
# (nom du périmètre, styles à essayer, contrôleur du contour attendu)
CAS = [
    (None, [{}], polygonal(attendu.rectangle)), ('rectanglePerimeter', [{}], polygonal(attendu.rectangle)),
    ('nomInconnu', [{}], polygonal(attendu.rectangle)), ('orthogonalPerimeter', [{}], polygonal(attendu.rectangle)),
    ('outlinePerimeter', [{'shape': 'actor'}], polygonal(attendu.rectangle)),
    ('rectanglePerimeter', [{'rounded': '1'}, {'roundedPerimeter': '1'}], polygonal(attendu.rectangle)),
    ('rectanglePerimeter', [ARRONDI, {**ARRONDI, 'arcSize': '40'}, {**ARRONDI, 'arcSize': '50'},
                            {**ARRONDI, 'absoluteArcSize': '1', 'arcSize': '30'}, {**ARRONDI, 'shape': 'process'}],
     arrondi),
    (None, [ARRONDI], arrondi), ('ellipsePerimeter', [{}], elliptique),
    ('cloudPerimeter', [{'shape': 'ellipse'}], elliptique), ('rhombusPerimeter', [{}], polygonal(attendu.losange)),
    ('trianglePerimeter', variantes({}, (None, *DIRECTIONS)), polygonal(attendu.triangle)),
    ('hexagonPerimeter', variantes({}, (None, *DIRECTIONS)), hexagonal),
    ('parallelogramPerimeter', variantes({}, tailles=PANS), polygonal(attendu.parallelogramme)),
    ('trapezoidPerimeter', variantes({}, tailles=PANS), polygonal(attendu.trapeze)),
    ('stepPerimeter', variantes({}, tailles=PANS), polygonal(attendu.chevron)),
    ('hexagonPerimeter2', variantes({}, tailles=PANS), polygonal(attendu.hexagone2)),
    ('calloutPerimeter', variantes({}, tailles=({}, {'position2': '0.9', 'base': '30'})), bulle),
    # Retournée en travers de sa direction, la bulle n'a plus que son corps, du côté opposé ; en long, rien ne change.
    ('calloutPerimeter', [{'flipV': '1'}, {'direction': 'west', 'flipV': '1'}, {'direction': 'south', 'flipH': '1'},
                          {'direction': 'north', 'flipH': '1'}], polygonal(attendu.corps_bulle_retourne)),
    ('calloutPerimeter', [{'flipH': '1'}, {'direction': 'south', 'flipV': '1'}], bulle),
    ('cloudPerimeter', variantes({'shape': 'cloud'}), nuageux), ('mermaidPersonPerimeter', [{}], personne),
]


def points_suivants(boite) -> list:
    """Couronnes (dedans, au ras, autour, loin) et grille débordant de la boîte."""
    x, y, w, h = boite
    cx, cy, rayon = x + w / 2, y + h / 2, math.hypot(w, h) / 2
    pts = [(cx + f * rayon * math.cos(math.radians(a + d)), cy + f * rayon * math.sin(math.radians(a + d)))
           for f, d in ((0.35, 0), (0.8, 1.7), (1.02, 0), (1.5, 2.3), (4.0, 0)) for a in range(0, 360, 5)]
    pts += [(x + w * i / 10, y + h * j / 10) for i in range(-6, 17) for j in range(-6, 17)]
    return pts


def hors_boite(boite, p, marge=FIN) -> bool:
    return (p[0] < boite[0] - marge or p[0] > boite[0] + boite[2] + marge
            or p[1] < boite[1] - marge or p[1] > boite[1] + boite[3] + marge)


def essayer_contours(bilan) -> None:
    """Chaque périmètre à contour rend un point de son contour, ou de la boîte si `suivant` y est."""
    for nom, styles, controleur in CAS:
        for style in styles:
            for boite in BOITES:
                distance, dedans, tolerance = controleur(boite, style)
                for suivant in points_suivants(boite):
                    for orthogonal in (False, True):
                        cas = f'{nom} {style} boîte={boite} suivant=({suivant[0]:.3f}, {suivant[1]:.3f}) orth={orthogonal}'
                        try:
                            p = perimetre(nom, boite, Style(style), suivant, orthogonal)
                        except Exception as erreur:     # noqa: BLE001 (l'essai doit tout attraper)
                            bilan.verifier(False, f'{cas} : exception {erreur!r}')
                            continue
                        if p is None:   # admis seulement si `suivant` est dans la forme ou sur son bord
                            bilan.verifier(dedans(suivant) or distance(suivant) <= tolerance, f'{cas} : None')
                            continue
                        ecart = distance(p)
                        if hors_boite(boite, suivant):
                            bilan.verifier(ecart <= tolerance, f'{cas} : {p} à {ecart:.4f} du contour')
                        else:
                            bilan.verifier(ecart <= tolerance or not hors_boite(boite, p),
                                           f'{cas} : {p} hors du contour et de la boîte')
    manquants = sorted(set(PERIMETRES) - {str(nom) for nom, _, _ in CAS} - {'centerPerimeter', 'lifelinePerimeter',
                                                                            'backbonePerimeter'})
    bilan.verifier(not manquants, f'périmètres sans essai de contour : {manquants}')


def essayer_lignes(bilan):
    """centerPerimeter, lifelinePerimeter et backbonePerimeter : point sur l'axe, à un demi-trait près."""
    lignes = [('centerPerimeter', {}), ('lifelinePerimeter', {}), ('lifelinePerimeter', {'strokeWidth': '3'}),
              ('lifelinePerimeter', {'size': '60', 'lifelineMirror': '1'}), ('backbonePerimeter', {}),
              ('backbonePerimeter', {'direction': 'south', 'strokeWidth': '2'}),
              ('backbonePerimeter', {'backboneSize': '8'}), ('backbonePerimeter', {'direction': 'north'})]
    for nom, style in lignes:
        for boite in BOITES:
            x, y, w, h = boite
            cx, cy = x + w / 2, y + h / 2
            demi = (float(style.get('strokeWidth', 1)) + float(style.get('backboneSize', 0))) / 2
            for suivant in points_suivants(boite):
                for orthogonal in (False, True):
                    p = perimetre(nom, boite, Style(style), suivant, orthogonal)
                    cas = f'{nom} {style} boîte={boite} suivant={suivant} : {p}'
                    if nom == 'centerPerimeter':
                        bilan.verifier(p == (cx, cy), cas)
                    elif nom == 'lifelinePerimeter':
                        tete = float(style.get('size', 40))
                        bas = y + h - (tete if style.get('lifelineMirror') == '1' else 0)
                        bilan.verifier(abs(p[0] - cx) <= demi + FIN and p[1] == min(bas, max(y + tete, suivant[1])), cas)
                    elif style.get('direction') in attendu.VERTICALES:
                        bilan.verifier(abs(p[0] - cx) <= demi + FIN and p[1] == min(y + h, max(y, suivant[1])), cas)
                    else:
                        bilan.verifier(abs(p[1] - cy) <= demi + FIN and p[0] == min(x + w, max(x, suivant[0])), cas)


def essayer_angle_droit(bilan):
    """Orthogonale et face à la boîte, l'arête reste sur l'horizontale ou la verticale de `suivant`."""
    for nom, style in ((None, {}), ('orthogonalPerimeter', {}), ('ellipsePerimeter', {}), (None, ARRONDI)):
        for boite in BOITES:
            x, y, w, h = boite
            for suivant in points_suivants(boite):
                if not hors_boite(boite, suivant, 0):
                    continue
                p = perimetre(nom, boite, Style(style), suivant, True)
                if x <= suivant[0] <= x + w:
                    bilan.verifier(p[0] == suivant[0], f'{nom} {style} {boite} suivant={suivant} : {p} non vertical')
                elif y <= suivant[1] <= y + h:
                    bilan.verifier(p[1] == suivant[1], f'{nom} {style} {boite} suivant={suivant} : {p} non horizontal')


def essayer_visee_oblique(bilan):
    """Oblique et hors de la boîte : le point est sur le segment centre-`suivant`, et rien du contour
    ne le sépare de `suivant` (c'est la traversée la plus proche de `suivant`)."""
    sans_objet = ('orthogonalPerimeter', 'calloutPerimeter')    # toujours orthogonal ; visée depuis le corps
    for nom, styles, controleur in CAS:
        if nom in sans_objet:
            continue
        for style in styles:
            for boite in BOITES:
                distance, dedans, tolerance = controleur(boite, style)
                if tolerance > 1:       # hexagone à cotes non multiples de 4 : côtés décalés par la source
                    continue
                cx, cy = boite[0] + boite[2] / 2, boite[1] + boite[3] / 2
                for suivant in points_suivants(boite):
                    if not hors_boite(boite, suivant):
                        continue
                    p = perimetre(nom, boite, Style(style), suivant, False)
                    cas = f'{nom} {style} boîte={boite} suivant=({suivant[0]:.3f}, {suivant[1]:.3f}) : {p}'
                    if p is None:
                        continue
                    vx, vy, wx, wy = suivant[0] - cx, suivant[1] - cy, p[0] - cx, p[1] - cy
                    longueur = math.hypot(vx, vy)
                    travers, avance = (vx * wy - vy * wx) / longueur, (vx * wx + vy * wy) / longueur
                    bilan.verifier(abs(travers) <= max(tolerance, FIN) and -FIN <= avance <= longueur + FIN,
                                   f'{cas} : à {travers:.2g} de la droite du centre, avance {avance:.4g}')
                    au_dela = [(p[0] + (suivant[0] - p[0]) * k / 20, p[1] + (suivant[1] - p[1]) * k / 20)
                               for k in range(1, 21)]
                    bilan.verifier(not any(dedans(q) and distance(q) > 2 * tolerance for q in au_dela),
                                   f'{cas} : le contour passe encore entre ce point et `suivant`')


def essayer_marge(bilan):
    """Boîte agrandie d'une marge (perimeterSpacing) : l'arc des coins est celui du sommet, écarté de la marge."""
    for style in (ARRONDI, {**ARRONDI, 'arcSize': '40'}, {**ARRONDI, 'absoluteArcSize': '1', 'arcSize': '30'}):
        for sommet in BOITES:
            _, _, w, h = sommet
            if style.get('absoluteArcSize') == '1':
                rayon = min(w / 2, h / 2, float(style['arcSize']) / 2)
            else:
                rayon = min(min(w, h) * float(style.get('arcSize', 15)) / 100, w / 2, h / 2)
            for marge in (4.0, 10.0):
                boite = (sommet[0] - marge, sommet[1] - marge, w + 2 * marge, h + 2 * marge)
                for suivant in points_suivants(boite):
                    if not hors_boite(boite, suivant):
                        continue
                    for orthogonal in (False, True):
                        p = perimetre(None, boite, Style(style), suivant, orthogonal, marge=marge)
                        ecart = abs(attendu.ecart_rectangle_arrondi(p, boite, rayon + marge))
                        bilan.verifier(ecart <= FIN, f'{style} sommet={sommet} marge={marge} suivant={suivant} '
                                                     f'orth={orthogonal} : {p} à {ecart:.4f} du contour écarté')


def essayer_degeneres(bilan):
    """Boîtes plates ou vides, `suivant` au centre ou sur un bord : jamais d'exception, point fini ou None."""
    styles = [{}, ARRONDI, {'shape': 'cloud'}, {'fixedSize': '1'}] + [{'direction': d} for d in DIRECTIONS]
    for nom in [None, 'nomInconnu', *PERIMETRES]:
        for style in styles:
            for boite in ((5.0, 7.0, 0.0, 0.0), (5.0, 7.0, 40.0, 0.0), (5.0, 7.0, 0.0, 30.0), (5.0, 7.0, 40.0, 30.0)):
                x, y, w, h = boite
                for suivant in ((x + w / 2, y + h / 2), (x, y), (x + w, y + h / 2), (x + w / 2, y - 20),
                                (x - 20, y + h / 2), (x + w + 9, y + h + 4), (x - 3, y - 11)):
                    for orthogonal in (False, True):
                        cas = f'{nom} {style} boîte={boite} suivant={suivant} orth={orthogonal}'
                        try:
                            p = perimetre(nom, boite, Style(style), suivant, orthogonal)
                        except Exception as erreur:     # noqa: BLE001
                            bilan.verifier(False, f'{cas} : exception {erreur!r}')
                            continue
                        bilan.verifier(p is None or (len(p) == 2 and all(math.isfinite(v) for v in p)), f'{cas} : {p}')


def galerie(fichier) -> int:
    """Par périmètre : boîte en pointillé, visées obliques (bleu) puis orthogonales (rouge) jusqu'au point rendu.
    Écrit `fichier` et renvoie le nombre de vues."""
    cellule, boite, par_rangee = 250, (75.0, 85.0, 100.0, 80.0), 3
    vues = [(nom, style) for nom, styles, _ in CAS for style in styles[:4]]
    largeur, hauteur = 2 * cellule * par_rangee, cellule * math.ceil(len(vues) / par_rangee)
    lignes = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{largeur}" height="{hauteur}" '
              f'font-family="Helvetica" font-size="8">', f'<rect width="{largeur}" height="{hauteur}" fill="#ffffff"/>']
    for i, (nom, style) in enumerate(vues):
        for k, orthogonal in enumerate((False, True)):
            dx, dy = (2 * (i % par_rangee) + k) * cellule, (i // par_rangee) * cellule
            lignes.append(f'<g transform="translate({dx} {dy})"><text x="4" y="10">{nom} {style or ""} '
                          f'{"orthogonal" if orthogonal else "oblique"}</text>'
                          f'<rect x="{boite[0]}" y="{boite[1]}" width="{boite[2]}" height="{boite[3]}" '
                          'fill="none" stroke="#b0b0b0" stroke-dasharray="2 2"/>')
            for suivant in points_suivants(boite)[216:288:2] + points_suivants(boite)[360::7]:
                p = perimetre(nom, boite, Style(style), suivant, orthogonal)
                if p is not None and hors_boite(boite, suivant, 0) and all(14 < v < cellule for v in suivant):
                    lignes.append(f'<path d="M {suivant[0]:.2f} {suivant[1]:.2f} L {p[0]:.2f} {p[1]:.2f}" '
                                  f'stroke="{"#d04040" if orthogonal else "#3060c0"}" stroke-width="0.4"/>'
                                  f'<circle cx="{p[0]:.2f}" cy="{p[1]:.2f}" r="1.1"/>')
            lignes.append('</g>')
    lignes.append('</svg>')
    fichier.write_bytes(('\n'.join(lignes) + '\n').encode('utf-8'))     # fins de ligne LF
    return len(vues)


class Perimetres(CasDeTest):
    """Un test par bilan de l'essai d'origine ; `au_moins` garde le nombre de vérifications qu'il faisait."""

    def test_contours(self):
        bilan = Bilan('Périmètres à contour')
        essayer_contours(bilan)
        self.conclure(bilan, au_moins=775_209)

    def test_lignes_et_centre(self):
        bilan = Bilan('Périmètres sur une ligne ou au centre')
        essayer_lignes(bilan)
        self.conclure(bilan, au_moins=56_896)

    def test_angle_droit(self):
        bilan = Bilan('Arêtes orthogonales face à la boîte')
        essayer_angle_droit(bilan)
        self.conclure(bilan, au_moins=7_000)

    def test_boites_degenerees(self):
        bilan = Bilan('Boîtes dégénérées')
        essayer_degeneres(bilan)
        self.conclure(bilan, au_moins=8_512)

    def test_visee_oblique(self):
        bilan = Bilan('Visées obliques alignées avec le centre')
        essayer_visee_oblique(bilan)
        self.conclure(bilan, au_moins=480_000)

    def test_marge(self):
        bilan = Bilan('Rectangle arrondi avec marge')
        essayer_marge(bilan)
        self.conclure(bilan, au_moins=32_000)

    def test_galerie(self):
        """La planche de contrôle visuel se construit pour chaque périmètre et chaque style essayés."""
        fichier = self.dossier_temporaire() / 'galerie_perimetres.svg'
        self.assertEqual(galerie(fichier), 54)
        self.assertGreater(len(racine_svg(fichier).findall('.//{*}circle')), 1000)

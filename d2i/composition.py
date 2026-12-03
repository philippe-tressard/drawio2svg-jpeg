# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Du modèle à la scène : parcours des cellules, dimensions de la page, journal."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

from .aretes import couche, point_libelle, tracer_arete
from .effets import boite_englobante
from .formes import dessiner_sommet
from .libelles import libelle_arete, libelle_sommet, mettre_en_page
from . import ligne_arete
from .ligne_arete import Validees
from .modele import Diagramme, placer_sur_arete
from .scene import Groupe, Libelle, appliquer, rotation_autour
from .texte import lien_sur

PASSES_MAX = 3                  # recadrages successifs tolérés avant d'abandonner
TEXTE_MAX = 1_000_000           # caractères de libellés mis en page par page ; la mise en page coûte par caractère
VARIABLE_STRICTE = 'DRAWIO2IMG_STRICT'


def mode_strict() -> bool:
    """Vrai quand une erreur interne doit remonter au lieu d'être rapportée : tests et intégration
    continue posent DRAWIO2IMG_STRICT=1, pour qu'un défaut du programme n'y passe pas pour un avertissement."""
    return os.environ.get(VARIABLE_STRICTE) == '1'


@dataclass
class Journal:
    """Ce que la conversion n'a pas pu rendre à l'identique, sans doublon.

    `erreurs` : ce qui manque au dessin par un défaut du programme — la sortie est incomplète."""
    avertissements: list = field(default_factory=list)
    erreurs: list = field(default_factory=list)

    def avertir(self, message: str) -> None:
        if message not in self.avertissements:
            self.avertissements.append(message)

    def echec(self, message: str) -> None:
        if message not in self.erreurs:
            self.erreurs.append(message)


@dataclass
class Scene:
    racine: Groupe
    largeur: int
    hauteur: int
    journal: Journal
    fond: str | None = None     # couleur de fond fixée par la page ; None : fond par défaut de draw.io


class _Cadre:
    """Boîte englobante du dessin."""

    def __init__(self):
        self.x0 = self.y0 = math.inf
        self.x1 = self.y1 = -math.inf

    def ajouter(self, x0, y0, x1, y1, marge=0.0) -> None:
        self.x0, self.y0 = min(self.x0, x0 - marge), min(self.y0, y0 - marge)
        self.x1, self.y1 = max(self.x1, x1 + marge), max(self.y1, y1 + marge)


def _cadrer_libelle(lib, cadre: _Cadre) -> None:
    b = lib.bloc
    if b is None or not b.lignes:
        return
    coins = [(b.x, b.y), (b.x + b.largeur, b.y), (b.x + b.largeur, b.y + b.hauteur), (b.x, b.y + b.hauteur)]
    if lib.rotation:            # le bloc tourne autour de l'ancre du libellé
        m = rotation_autour(lib.rotation, lib.x, lib.y)
        coins = [appliquer(m, p) for p in coins]
    cadre.ajouter(min(p[0] for p in coins), min(p[1] for p in coins), max(p[0] for p in coins), max(p[1] for p in coins))


def _composer(diag: Diagramme, mesureur, journal: Journal, cadre: _Cadre) -> Groupe:
    pertes = {}     # effet de style non rendu → cellules concernées
    validees = Validees()   # arêtes déjà tracées, que les suivantes peuvent sauter (jumpStyle)
    reste, omis = [TEXTE_MAX], []       # budget de texte de la page ; cellules dont le libellé ne l'a pas eu

    def texte_admis(c) -> str:
        """Le libellé de la cellule, tant que la page n'a pas épuisé son budget de texte."""
        libelle = diag.texte(c)
        if len(libelle) > reste[0]:
            omis.append(c.id)
            return ''
        reste[0] -= len(libelle)
        return libelle

    def dessiner(c, g: Groupe):
        """Ajoute à `g` les formes et le libellé de la cellule ; renvoie le tracé d'une arête."""
        lib = trace = None
        if c.sommet and c.boite:
            cadre.ajouter(*boite_englobante(c))
            g.elements += dessiner_sommet(c, journal)
            if mesureur:                # textes dessinés par un gabarit : mis en page comme les libellés
                for e in g.elements:
                    for texte in (e.elements if isinstance(e, Groupe) and e.id is None else [e]):
                        if isinstance(texte, Libelle):
                            mettre_en_page(texte, mesureur)
            lib = libelle_sommet(c, texte_admis(c))
        elif c.sommet:
            journal.avertir(f'sommet {c.id} attaché à une arête qui n\'a pas pu être tracée : ignoré')
        elif c.arete:
            trace = tracer_arete(c, diag, journal, validees)
            if trace:
                cadre.ajouter(*trace.boite)
                g.elements += trace.formes
                lib = libelle_arete(c, texte_admis(c), point_libelle(trace.points, c.geo))
                for e in c.enfants:     # étiquettes et formes posées sur l'arête
                    if e.sommet and e.geo is not None and e.geo.relatif:
                        placer_sur_arete(e, point_libelle(trace.points, e.geo))
        if lib:
            if mesureur:
                mettre_en_page(lib, mesureur)
                _cadrer_libelle(lib, cadre)
            g.elements.append(lib)
        return trace

    def groupe(c) -> Groupe:
        lien = c.attributs.get('link')
        g = Groupe(id=c.id, lien=lien if lien_sur(lien) else None, zone=c.boite if c.sommet else None)
        if not c.visible:
            return g
        for perte in c.style.non_portes():
            pertes.setdefault(perte, []).append(c.id)
        trace = None
        try:
            trace = dessiner(c, g)
        except (RecursionError, MemoryError):
            raise
        except Exception as e:      # un défaut du programme sur une cellule ne doit pas emporter la page
            if mode_strict():
                raise
            del g.elements[:]
            journal.echec(f'cellule {c.id} non dessinée : erreur interne ({type(e).__name__} : {e})')
        if not c.replie:            # un conteneur replié cache ce qu'il contient
            g.elements += [groupe(e) for e in c.enfants]
        if trace:                   # après ses enfants, comme mxGraphView.validateCellState
            validees.append((trace.points, c.style, couche(c)))
        return g

    racine = Groupe(elements=[groupe(r) for r in diag.racines])
    for perte, cellules in pertes.items():
        journal.avertir(f'{perte} : {len(cellules)} cellule(s), dont {cellules[0]}')
    if validees.essais > ligne_arete.ESSAIS_MAX:
        journal.avertir(f'plus de {ligne_arete.ESSAIS_MAX} essais de croisement sur la page : les arêtes suivantes '
                        'sont peintes sans saut de ligne')
    if omis:
        journal.avertir(f'plus de {TEXTE_MAX} caractères de libellés sur la page : {len(omis)} libellé(s) non rendu(s), '
                        f'dont celui de la cellule {omis[0]}')
    return racine


def composer_scene(diag: Diagramme, mesureur=None) -> Scene:
    """Construit la scène, recadrée pour que le dessin commence à l'origine."""
    journal = Journal()
    for remarque in diag.remarques:
        journal.avertir(remarque)
    if mesureur is None:
        journal.avertir('Pillow absent : libellés non mesurés, la page est cadrée sur les formes seules')
    dx = dy = 0.0
    for _ in range(PASSES_MAX):
        cadre = _Cadre()
        diag.placer(dx, dy)
        racine = _composer(diag, mesureur, journal, cadre)
        if cadre.x0 == math.inf:
            return Scene(racine, 1, 1, journal, diag.fond)
        # Comme draw.io : translation entière, puis taille arrondie au pixel supérieur.
        tx, ty = math.floor(-cadre.x0), math.floor(-cadre.y0)
        if tx == 0 and ty == 0:
            break
        dx, dy = dx + tx, dy + ty
    largeur = max(1, math.ceil(cadre.x1 - cadre.x0))
    hauteur = max(1, math.ceil(cadre.y1 - cadre.y0))
    return Scene(racine, largeur, hauteur, journal, diag.fond)

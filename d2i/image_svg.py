# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Lecture d'un SVG simple (une icône) en formes de la scène, pour le dessiner sans navigateur.

Le SVG vient d'un fichier non fiable : ni entité, ni DTD interne, ni référence externe suivie,
et des bornes sur la taille, la profondeur et le nombre d'éléments. `lire_svg` ne lève jamais.
Rien de ce qu'il rend ne s'éloigne de la boîte : le moteur n'a pas à se défendre d'un tracé lointain.
"""
from __future__ import annotations

import math
import re
from xml.parsers import expat

from .chemin_svg import (LONGUEUR_MAX, REFERENCE_EXTERNE, Refus, cadrage, essayer, geometrie, lire_transformation, longueur, nombres, part,
                         references, rogner_fond, rogner_trait)
from .geometrie_plane import boite_exacte
from .peinture_svg import DEGRADES, INITIAL, Nuancier, declarations, heriter
from .scene import IDENTITE, aplatir, chemin, etendue, produit, transformer_affine
from .styles import BORNE

TAILLE_MAX = 8 * 1024 * 1024    # octets du document
NOEUDS_MAX = 100_000            # éléments lus, puis éléments visités : un `use` revisite sa cible
FORMES_MAX = 20_000
SEGMENTS_MAX = 200_000
PLEINS_MAX = 100_000            # tirets à tracer, tous traits confondus
ROGNES_MAX = 300_000            # points des tracés à découper parce qu'ils débordent de la boîte
PROFONDEUR_MAX = 100
USE_MAX = 16                    # `use` emboîtés
AVERTISSEMENTS_MAX = 50
TOLERANCE_CADRE = 0.005         # part de la boîte dont un tracé peut dépasser sans être découpé ni signalé
ONGLET = 2.0                    # épaisseurs dont la pointe d'un coin de trait s'écarte au plus du tracé (stroke-miterlimit 4)
LARGEUR_MAX = 4.0               # épaisseur de trait, en côtés de la boîte, qui couvre déjà toute boîte traversée
PAS_COURBE = 0.25               # pas d'aplatissement d'un tracé à découper, plus fin que celui du moteur
COURBE_MAX = 64                 # segments qu'`aplatir` tire au plus d'une courbe
POINT = 1e-3                    # longueur donnée à un tiret ou à un vide nul

_SVG, _XLINK = 'http://www.w3.org/2000/svg', 'http://www.w3.org/1999/xlink'
_FORMES = ('path', 'rect', 'circle', 'ellipse', 'line', 'polyline', 'polygon')
_VUES = ('svg', 'symbol')
_DESSINEES = frozenset(_FORMES + _VUES + ('g', 'a', 'switch', 'use'))
_LUES = _DESSINEES | frozenset(DEGRADES + ('defs', 'stop'))
_MUETTES = ('title', 'desc', 'metadata')
_STYLE = 'feuille de style <style> ignorée : les sélecteurs CSS ne sont pas gérés'
# Encodages qu'expat lit seul. Pour tout autre, il chargerait un codec de Python sur la foi du document.
_ENCODAGES = (b'utf-8', b'utf-16', b'utf-16le', b'utf-16be', b'iso-8859-1', b'us-ascii')
_ENCODAGE = re.compile(rb'(?:\xef\xbb\xbf|\xff\xfe|\xfe\xff)?<\?xml\s[^>]*?encoding\s*=\s*["\']([^"\']*)')


def _translation(x: float, y: float) -> tuple:
    return (1.0, 0.0, 0.0, 1.0, x, y)


class _Noeud:
    __slots__ = ('balise', 'attributs', 'enfants')

    def __init__(self, balise: str, attributs: dict):
        self.balise, self.attributs, self.enfants = balise, attributs, []


class _Arbre:
    """Arbre minimal du document, bâti par expat : les balises SVG utiles, sans leur texte."""

    def __init__(self, donnees: bytes, avertir):
        self.racine, self.index, self._avertir = None, {}, avertir
        self._pile, self._sautees, self._noeuds = [], 0, 0
        lecteur = expat.ParserCreate(namespace_separator=' ')
        lecteur.StartElementHandler, lecteur.EndElementHandler = self._ouvrir, self._fermer
        # Refus à la déclaration, quel que soit l'encodage : aucune entité n'est jamais développée.
        lecteur.EntityDeclHandler, lecteur.StartDoctypeDeclHandler = self._entite, self._doctype
        try:
            lecteur.Parse(donnees, True)
        except expat.ExpatError as erreur:
            raise Refus(f'XML mal formé : {erreur}') from None

    def _entite(self, *_) -> None:
        raise Refus('SVG refusé : il déclare une entité XML')

    def _doctype(self, nom, systeme, public, interne) -> None:
        if interne:
            raise Refus('SVG refusé : il porte une DTD interne')

    def _ouvrir(self, nom: str, attributs: dict) -> None:
        espace, _, balise = nom.rpartition(' ')
        if self._sautees or espace not in ('', _SVG) or balise not in _LUES:
            # Balise d'éditeur, métadonnée ou élément non géré : son contenu ne sera jamais dessiné.
            if not self._sautees and espace in ('', _SVG) and balise not in _MUETTES:
                self._avertir(_STYLE if balise == 'style' else f'élément <{balise[:LONGUEUR_MAX]}> ignoré')
            self._sautees += 1
            return
        self._noeuds += 1
        if self._noeuds > NOEUDS_MAX or len(self._pile) >= PROFONDEUR_MAX:
            raise Refus('SVG trop gros ou trop profond')
        propres = {}
        for cle, valeur in attributs.items():
            espace, _, local = cle.rpartition(' ')
            if not espace:
                propres[cle] = valeur
            elif espace == _XLINK and local == 'href':
                propres.setdefault('href', valeur)      # l'attribut href de SVG 2 l'emporte
        noeud = _Noeud(balise, propres)
        if self._pile:
            self._pile[-1].enfants.append(noeud)
        else:
            self.racine = noeud
        self._pile.append(noeud)
        if 'id' in propres:
            self.index.setdefault(propres['id'], noeud)

    def _fermer(self, nom: str) -> None:
        if self._sautees:
            self._sautees -= 1
        else:
            self._pile.pop()


class _Lecture:
    """Parcours de l'arbre : cumule matrices et peinture, et produit les formes."""

    def __init__(self, arbre: _Arbre, vue: tuple, boite: tuple, avertir):
        self.racine, self.index, self.avertir = arbre.racine, arbre.index, avertir
        self.vue = vue          # taille de la vue courante, pour les pourcentages
        self.boite = boite      # (x0, y0, x1, y1) : hors de là, un navigateur ne montre rien
        cote = max(boite[2] - boite[0], boite[3] - boite[1])
        self.cadre = _elargie(boite, TOLERANCE_CADRE * cote)    # ce qui en sort à peine est laissé tel quel
        self.large = LARGEUR_MAX * cote
        self.nuancier = Nuancier(arbre.index, avertir)
        self.formes, self.visites, self.segments, self.pleins, self.rognes = [], 0, 0, 0.0, 0
        self._ouverts, self._uses = [], 0       # éléments en cours de dessin, de la racine au courant

    def _mesure(self, n: _Noeud, nom: str, axe: int, defaut):
        brut = n.attributs.get(nom)
        if brut is None or brut.strip() == 'auto':
            return defaut
        return essayer(lambda t: longueur(t, references(self.vue)[axe]), brut, defaut, nom, self.avertir)

    def element(self, n: _Noeud, ctm: tuple, etat: dict, opacite: float, taille=None) -> None:
        """Dessine `n` sous la matrice `ctm` ; `taille` : largeur et hauteur imposées par un `use`."""
        self.visites += 1
        if self.visites > NOEUDS_MAX or len(self._ouverts) >= PROFONDEUR_MAX:
            raise Refus('SVG trop gros ou trop profond')
        balise = n.balise
        if balise not in _DESSINEES or (balise == 'symbol' and taille is None):
            return              # defs, dégradé, symbol hors de tout `use` : rien à dessiner sur place
        decl = declarations(n.attributs)
        if decl.get('display', '').strip().lower() == 'none':
            return
        etat = heriter(etat, decl, self.avertir)
        propre = essayer(part, decl.get('opacity', '1'), 1.0, 'opacity', self.avertir)
        if propre < 1 and (balise not in _FORMES or (etat['fill'] is not None and etat['stroke'] is not None)):
            # Exact tant que rien ne se recouvre ; sinon les parties superposées ressortent plus denses.
            self.avertir('opacité d’ensemble approchée : appliquée à chaque fond et à chaque trait')
        opacite *= propre
        if 'transform' in n.attributs and n is self.racine:
            self.avertir('transform de la racine ignoré')
        elif 'transform' in n.attributs:
            ctm = produit(ctm, essayer(lire_transformation, n.attributs['transform'], IDENTITE, 'transform', self.avertir))
        self._ouverts.append(n)
        if balise in _FORMES:
            self._forme(n, ctm, etat, opacite)
        elif balise == 'use':
            self._use(n, ctm, etat, opacite)
        else:
            vue, enfants = self.vue, n.enfants
            if balise in _VUES and n is not self.racine:
                ctm, self.vue = self._cadrer(n, ctm, taille)
            if balise == 'switch':      # le premier enfant dessinable et sans condition d'extension
                enfants = [e for e in enfants if e.balise in _DESSINEES and 'requiredExtensions' not in e.attributs]
                del enfants[1:]
            for e in enfants if ctm else ():
                self.element(e, ctm, etat, opacite)
            self.vue = vue
        self._ouverts.pop()

    def _cadrer(self, n: _Noeud, ctm: tuple, taille) -> tuple:
        """(matrice, taille de la vue) d'un `svg` imbriqué ou d'un `symbol` ; matrice None s'il est sans surface."""
        x, y = self._mesure(n, 'x', 0, 0.0), self._mesure(n, 'y', 1, 0.0)
        l, h = taille or (None, None)
        l = self._mesure(n, 'width', 0, self.vue[0]) if l is None else l
        h = self._mesure(n, 'height', 1, self.vue[1]) if h is None else h
        vue, complet = nombres(n.attributs.get('viewBox', ''))
        if len(vue) != 4 or not complet:
            return produit(ctm, _translation(x, y)), self.vue
        if min(vue[2], vue[3], l, h) <= 0:
            return None, self.vue
        mode = n.attributs.get('preserveAspectRatio', 'xMidYMid meet')
        if 'slice' in mode:
            self.avertir('preserveAspectRatio « slice » sur une vue imbriquée : son contenu n’est pas découpé')
        return produit(ctm, cadrage(vue, (x, y, l, h), mode)), (vue[2], vue[3])

    def _use(self, n: _Noeud, ctm: tuple, etat: dict, opacite: float) -> None:
        cible = n.attributs.get('href', '')
        if cible and not cible.startswith('#'):         # hors du document : jamais suivie
            self.avertir(REFERENCE_EXTERNE)
            return
        r = self.index.get(cible[1:])
        if r is None:
            self.avertir(f'cible de use introuvable : {cible[:LONGUEUR_MAX]}')
            return
        if any(r is o for o in self._ouverts):
            self.avertir('use récursif ignoré')
            return
        if self._uses >= USE_MAX:
            raise Refus('SVG refusé : use emboîtés trop profondément')
        ctm = produit(ctm, _translation(self._mesure(n, 'x', 0, 0.0), self._mesure(n, 'y', 1, 0.0)))
        self._uses += 1
        self.element(r, ctm, etat, opacite, (self._mesure(n, 'width', 0, None), self._mesure(n, 'height', 1, None)))
        self._uses -= 1

    def _forme(self, n: _Noeud, ctm: tuple, etat: dict, opacite: float) -> None:
        if etat['visibility'] != 'visible':
            return
        cmds, complet = geometrie(n.balise, n.attributs, lambda nom, axe, defaut: self._mesure(n, nom, axe, defaut),
                                  SEGMENTS_MAX - self.segments)
        if not complet:
            self.avertir(f'<{n.balise}> : géométrie lue jusqu’à sa première erreur')
        self.segments += len(cmds)
        echelle = math.sqrt(abs(ctm[0] * ctm[3] - ctm[1] * ctm[2]))
        if len(cmds) < 2 or not echelle:
            return
        finales = transformer_affine(cmds, ctm) if _sensees(cmds) else []
        if not finales or not _sensees(finales):
            self.avertir('forme hors d’échelle ignorée')
            return
        peindre, couleur = self.nuancier.resoudre, etat['color']
        fond, opacite_fond, degrade = peindre(None if n.balise == 'line' else etat['fill'], couleur, ctm, cmds, self.vue)
        trait, opacite_trait, sur_trait = peindre(etat['stroke'], couleur, ctm, cmds, self.vue)
        if sur_trait:
            self.avertir('dégradé sur un trait : couleur unie à la place')
        opacite_fond *= etat['fill-opacity'] * opacite
        opacite_trait *= etat['stroke-opacity'] * opacite
        epaisseur = etat['stroke-width'] * echelle
        if not opacite_fond:
            fond = degrade = None
        if not opacite_trait or not 0 < epaisseur < BORNE:
            trait = None
        if fond is None and trait is None:
            return
        if trait and epaisseur > self.large:
            self.avertir('trait démesuré : épaisseur ramenée à quatre fois la boîte')
            epaisseur = self.large
        # Une forme dont rien, pas même la pointe d'un coin de trait, n'atteint la boîte ne s'y verrait pas.
        portee = _elargie(self.boite, ONGLET * epaisseur if trait else 0.0)
        # Le moteur ne veut ni tiret ni vide de longueur nulle.
        motif = tuple(min(v * echelle, BORNE) or POINT for v in (etat['stroke-dasharray'] or ()) if trait)
        etendu = etendue(finales)
        if etendu[2] < portee[0] or etendu[3] < portee[1] or etendu[0] > portee[2] or etendu[1] > portee[3]:
            return
        traces = [(finales, fond, trait)]
        if not _contenue(etendu, self.cadre) and not _contenue(boite_exacte(finales), self.cadre):
            traces = self._rogner(finales, fond, trait, portee, sum(motif))
        for trace, fond, trait in traces:
            if len(trace) > 1:
                self.formes.append(chemin(
                    trace, fond=fond, trait=trait, epaisseur=epaisseur if trait else 1.0,
                    tirets=self._tirets(trace, motif) if motif and trait else None,
                    opacite_fond=opacite_fond, opacite_trait=opacite_trait, degrade=degrade if fond else None,
                    bout=etat['stroke-linecap'], jointure=etat['stroke-linejoin'], regle=etat['fill-rule']))
        if len(self.formes) > FORMES_MAX:
            raise Refus('SVG refusé : trop de formes')

    def _rogner(self, finales: list, fond, trait, portee: tuple, periode: float) -> list:
        """Forme qui déborde, en deux tracés : son fond découpé à la boîte, comme le montre un navigateur,
        et son trait coupé là où il ne peut plus y revenir (`portee`) — au-delà de la boîte, il dépasse donc."""
        self.avertir('le dessin déborde de sa boîte : fonds découpés, traits seulement raccourcis')
        self.rognes += sum(COURBE_MAX if c[0] in 'QC' else 1 for c in finales)
        if self.rognes > ROGNES_MAX:
            self.avertir('trop de courbes débordent de la boîte : tracées à grands traits')
        sous = aplatir(finales, PAS_COURBE if self.rognes <= ROGNES_MAX else BORNE)
        return [(rogner_fond(sous, self.boite) if fond else [], fond, None),
                (rogner_trait(sous, portee, periode) if trait else [], None, trait)]

    def _tirets(self, trace: list, motif: tuple):
        """`motif`, ou None (trait plein) quand il y aurait trop de tirets à tracer."""
        longueur = sum(math.dist(a, b) for pts, _ in aplatir(trace, BORNE) for a, b in zip(pts, pts[1:]))
        self.pleins += 2 * longueur / sum(motif)
        if self.pleins > PLEINS_MAX:
            self.avertir('tirets trop nombreux : trait plein à la place')
            return None
        return motif


def _sensees(cmds: list) -> bool:
    """Faux si une coordonnée est démesurée ou n'est pas un nombre."""
    return all(abs(v) < BORNE for c in cmds for v in c[1:])


def _elargie(boite: tuple, marge: float) -> tuple:
    return (boite[0] - marge, boite[1] - marge, boite[2] + marge, boite[3] + marge)


def _contenue(boite, cadre: tuple) -> bool:
    return boite is None or (boite[0] >= cadre[0] and boite[1] >= cadre[1] and boite[2] <= cadre[2] and boite[3] <= cadre[3])


def _dimension(brut) -> float | None:
    """Largeur ou hauteur propre du SVG ; None si elle est absente, relative ou illisible."""
    v = essayer(longueur, brut, None) if brut else None
    return v if v is not None and 0 <= v < BORNE else None


def _placement(racine: _Noeud, boite: tuple, proportions: bool, avertir) -> tuple:
    """(matrice du repère du SVG vers la scène, taille de sa vue).

    Le placement est celui de <image> tel que WebKit le rend (mesuré ; Chromium est supposé faire de même),
    `proportions=False` valant preserveAspectRatio="none". Il suit donc le SVG lui-même : même avec
    `proportions=True`, un dessin sans viewBox ou marqué preserveAspectRatio="none" s'étire sur la boîte.
    """
    a = racine.attributs
    l, h = _dimension(a.get('width')), _dimension(a.get('height'))
    mode = a.get('preserveAspectRatio', 'xMidYMid meet')
    vue, complet = nombres(a.get('viewBox', ''))
    if len(vue) != 4 or not complet:
        if 'viewBox' in a:
            avertir('viewBox illisible ignoré')
        # Sans viewBox, les dimensions en tiennent lieu, et le dessin s'étire alors sans garder ses proportions.
        vue, mode = ([0.0, 0.0, l, h] if l and h else None), 'none'
    if l == 0 or h == 0 or (vue and (vue[2] <= 0 or vue[3] <= 0)):
        raise Refus('SVG de dimensions nulles : rien à dessiner')
    if vue is None:
        avertir('SVG sans viewBox ni dimensions : dessiné sans mise à l’échelle')
        return _translation(boite[0], boite[1]), boite[2:]
    if proportions:         # la boîte entière sert de vue au document
        return cadrage(vue, boite, mode), (vue[2], vue[3])
    # Le document est rendu à sa taille propre, puis étiré sur la boîte.
    propre = (0.0, 0.0, l, h) if l and h else (0.0, 0.0, vue[2], vue[3])
    return produit(cadrage(propre, boite, 'none'), cadrage(vue, propre, mode)), (vue[2], vue[3])


def _lire(donnees, boite, proportions: bool, avertir) -> list:
    if not isinstance(donnees, (bytes, bytearray)):
        raise Refus('données SVG absentes')
    if len(donnees) > TAILLE_MAX:
        raise Refus(f'SVG refusé : plus de {TAILLE_MAX // 2 ** 20} Mo')
    if b'<!ENTITY' in donnees:
        raise Refus('SVG refusé : il déclare une entité XML')
    try:
        boite = tuple(float(v) for v in boite)
    except (TypeError, ValueError):
        boite = ()
    if len(boite) != 4 or not all(abs(v) < BORNE for v in boite) or boite[2] <= 0 or boite[3] <= 0:
        raise Refus('boîte de destination vide ou invalide')
    donnees = bytes(donnees).lstrip()
    # La déclaration XML, s'il y en a une, tient avant le premier « > » ; les octets nuls sont ceux de l'UTF-16.
    declare = _ENCODAGE.match(donnees[:donnees.find(b'>') + 1].replace(b'\x00', b''))
    if declare and declare.group(1).lower() not in _ENCODAGES:
        raise Refus('SVG refusé : encodage déclaré non géré')
    arbre = _Arbre(donnees, avertir)
    if arbre.racine is None or arbre.racine.balise != 'svg':
        raise Refus('pas de racine <svg>')
    matrice, vue = _placement(arbre.racine, boite, proportions, avertir)
    x, y, l, h = boite
    lecture = _Lecture(arbre, vue, (x, y, x + l, y + h), avertir)
    lecture.element(arbre.racine, matrice, INITIAL, 1.0)
    return lecture.formes


def lire_svg(donnees: bytes, boite: tuple, proportions: bool = True) -> tuple:
    """(formes, avertissements) : les `Forme` du dessin, placées dans `boite` = (x, y, largeur, hauteur),
    et la liste de ce qui a été ignoré ou approché.

    `proportions=False` étire le dessin sur la boîte. Ce qui en sort n'est pas rendu : les fonds sont
    découpés à la boîte, les traits coupés à deux épaisseurs d'elle.
    Ne lève jamais d'exception : une entrée refusée ou mal formée donne ([], ['raison']).
    """
    avertissements = []

    def avertir(message: str) -> None:
        if message not in avertissements and len(avertissements) <= AVERTISSEMENTS_MAX:
            avertissements.append(message if len(avertissements) < AVERTISSEMENTS_MAX else 'autres avertissements omis')

    try:
        return _lire(donnees, boite, proportions, avertir), avertissements
    except Refus as refus:
        return [], [str(refus)]
    except Exception as erreur:     # dernier filet : un SVG hostile ne doit pas faire tomber la conversion
        return [], [f'SVG illisible ({type(erreur).__name__})']

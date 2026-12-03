# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Gabarits (« stencils ») de draw.io : interprète de leur description XML, et bibliothèque locale.

Un .drawio ne contient que le NOM de ces formes (« shape=mxgraph.aws4.flow_logs »,
« image=img/lib/… ») ; leur dessin vit dans la bibliothèque de draw.io, dont une copie locale
est lue ici (dossier `bibliotheque/` du projet ; le lot de gabarits est décodé par gabarits_lot).

Portage de mxStencil.js (interprète), de ce qu'il utilise de mxAbstractCanvas2D (état, pile,
chemin) et de mxSvgCanvas2D (ce qui est écrit pour un fond ou un trait), de
mxShape.configureCanvas (état de départ) et du registre mxStencilRegistry de Graph.js.
"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, replace

from .gabarits_lot import NOM_LOT, ErreurLot, Lot, fichiers_du_gabarit, formes_nommees
from .scene import Libelle, Police, arc_en_courbes, arrondi, chemin, contour, ellipse, nombre, rect
from .styles import COULEURS_DEFAUT, FACTEUR_ARRONDI, Style, couleur_sure, famille_sure

EPAISSEUR_MIN = 0.1             # trait le plus fin d'un export de draw.io (minSvgStrokeWidth, Graph.js)
IMBRICATION_MAX = 8             # chemins dans un chemin, gabarits inclus dans un gabarit
INCLUSIONS_MAX = 256            # gabarits inclus (include-shape) suivis pendant un dessin
TAILLE_MAX_FICHIER = 16 * 1024 * 1024       # fichier « img/… » de la bibliothèque
DOSSIER_PAR_DEFAUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'bibliotheque')
VARIABLE_DOSSIER = 'DRAWIO2IMG_BIBLIOTHEQUE'    # désigne la bibliothèque quand le projet n'est pas installé depuis son clone

# Ce que draw.io demande au navigateur (mxUtils.isValidColor) est approché ici : notation
# hexadécimale ou fonction rgb/hsl. Toute autre valeur est lue comme une clé du style.
_COULEUR_VALIDE = re.compile(r'(#(?:[0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})|(?:rgb|hsl)a?\([\w.,%/+-]*\))$', re.I)


def _nb(valeur) -> float:
    """Number() de JavaScript pour un attribut : absent ou vide → 0, illisible → NaN."""
    texte = '' if valeur is None else str(valeur).strip()
    try:
        return float(texte) if texte and '_' not in texte else (math.nan if texte else 0.0)
    except ValueError:
        return math.nan


def _unite(v: float) -> float:
    """Opacité ramenée entre 0 et 1, comme le fait un navigateur ; illisible, elle n'atténue rien."""
    return min(1.0, max(0.0, v)) if v == v else 1.0


@dataclass
class _Etat:
    """État de la toile (mxAbstractCanvas2D.createState), réduit à ce que lit un gabarit."""
    fond: str | None = None
    trait: str | None = None
    epaisseur: float = 1.0
    tirets: bool = False
    motif: tuple = (3.0, 3.0)
    tirets_fixes: bool = False              # fixDash : motif indépendant de l'épaisseur
    bout: str | None = 'flat'
    jointure: str | None = 'miter'
    alpha: float = 1.0                      # opacité générale ; celles du fond et du trait restent au style
    couleur_texte: str | None = '#000000'
    taille_texte: float = 11.0              # mxConstants.DEFAULT_FONTSIZE
    famille: str | None = 'Arial,Helvetica'     # mxConstants.DEFAULT_FONTFAMILY
    style_texte: int = 0                    # bits : gras 1, italique 2, souligné 4


def _etat_initial(style: Style, peinture: dict) -> _Etat:
    """État de la toile avant le dessin d'une forme (port de mxShape.configureCanvas)."""
    return _Etat(fond=peinture.get('fond'), trait=peinture.get('trait'),
                 tirets=peinture.get('tirets') is not None, tirets_fixes=style.nb('fixDash') == 1,
                 motif=tuple(_nb(v) for v in style.get('dashPattern', '3 3').split(' ')),
                 bout=style.get('linecap', 'flat'), jointure=style.get('linejoin', 'miter'),
                 alpha=_unite(style.nb('opacity', 100) / 100))


class _Toile:
    """Toile de dessin : ce qu'un gabarit utilise de mxAbstractCanvas2D et de mxSvgCanvas2D."""

    def __init__(self, etat: _Etat, signaler, origine: tuple = (0.0, 0.0)):
        self.etat, self.pile, self.alpha0 = etat, [], etat.alpha
        self.dx, self.dy = origine      # translation de la toile (mxAbstractCanvas2D.translate)
        self.cmds = None                # chemin en cours ; None tant qu'aucun chemin n'a été commencé
        self.noeud = None               # élément à peindre : ('chemin',), ('rect', …) ou ('ellipse', …)
        self.dernier = (0.0, 0.0)       # dernier point tracé, d'où part un arc
        self.elements, self.signaler, self.inclusions = [], signaler, INCLUSIONS_MAX

    def sauver(self) -> None:
        self.pile.append(self.etat)
        self.etat = replace(self.etat)

    def restaurer(self) -> None:
        if self.pile:
            self.etat = self.pile.pop()

    def commencer(self) -> None:
        self.cmds, self.noeud, self.dernier = [], ('chemin',), (0.0, 0.0)

    def ajouter(self, op: str, *points) -> None:
        """Port de addOp : hors d'un chemin, la commande est perdue ; la translation se pose à l'écriture."""
        if self.cmds is not None:
            self.cmds.append((op, *(v + (self.dy if i % 2 else self.dx) for i, v in enumerate(points))))
            if points:
                self.dernier = points[-2:]

    def arc(self, rx, ry, angle, grand, sens, x, y) -> None:
        v = (*self.dernier, rx, ry, angle, grand, sens, x, y)
        # Un nombre illisible sort du domaine des fonctions d'angle : la commande reste, marquée invalide.
        for c in (arc_en_courbes(*v) if all(map(math.isfinite, v)) else [('L', math.nan, math.nan)]):
            self.ajouter(*c)

    def attendre(self, nature: str, x, y, l, h, rayon=0.0) -> None:
        """Rectangle ou ellipse à peindre : il remplace l'élément en attente, sans toucher au chemin."""
        self.noeud = (nature, x + self.dx, y + self.dy, l, h, rayon)

    def peindre(self, rempli: bool, trace: bool) -> None:
        """Port de mxSvgCanvas2D.addNode : l'élément en attente devient une forme, une seule fois."""
        noeud, e = self.noeud, self.etat
        if noeud is None or (noeud[0] == 'chemin' and not self.cmds):
            return
        self.noeud = None
        fond, trait = (e.fond if rempli else None), (e.trait if trace else None)
        if not fond and not trait:
            return                      # invisible : draw.io n'en fait qu'une zone sensible à la souris
        est_chemin = noeud[0] == 'chemin'
        if not all(map(math.isfinite, [v for c in self.cmds for v in c[1:]] if est_chemin else noeud[1:])):
            return self.signaler('tracé aux coordonnées illisibles ignoré')
        p = {'fond': fond.lower() if fond else None, 'trait': trait.lower() if trait else None}
        if e.alpha != self.alpha0 and self.alpha0:
            # Le gabarit a REMPLACÉ l'opacité du style, que l'appelant multipliera (effets.habiller).
            p['opacite_fond'] = p['opacite_trait'] = e.alpha / self.alpha0
        if trait:                                                       # updateStroke
            epaisseur = e.epaisseur if math.isfinite(e.epaisseur) else 1.0
            p['epaisseur'] = max(EPAISSEUR_MIN, float(nombre(epaisseur)))
            if e.tirets:                # createDashPattern : le motif suit l'épaisseur courante
                k = 1.0 if e.tirets_fixes else epaisseur
                p['tirets'] = tuple(arrondi(v * k * 100) / 100 for v in e.motif if math.isfinite(v)) or None
            if est_chemin:              # updateStrokeAttributes : bouts et coins ne valent que pour un chemin
                p['bout'] = e.bout if e.bout in ('round', 'square') else 'butt'
                p['jointure'] = e.jointure if e.jointure in ('round', 'bevel') else 'miter'
        if est_chemin:
            forme = chemin(self.cmds, **p)
        elif noeud[0] == 'rect':
            forme = rect(*noeud[1:], **p)
        else:
            x, y, l, h = noeud[1:5]
            forme = ellipse(x + l / 2, y + h / 2, l / 2, h / 2, **p)
        if not est_chemin and not (noeud[3] > 0 and noeud[4] > 0):
            forme.cmds = []             # taille nulle : le SVG garde l'élément, mais rien ne se dessine
        self.elements.append(forme)

    def texte(self, x, y, texte: str, align, valign, rotation) -> None:
        """Port de l'appel à mxSvgCanvas2D.plainText : libellé en texte brut ancré en (x, y)."""
        e = self.etat
        if not texte.strip():
            return
        if not (all(map(math.isfinite, (x, y, rotation, e.taille_texte))) and e.taille_texte > 0):
            return self.signaler('texte à la position ou à la taille illisible ignoré')
        police = Police(famille_sure(e.famille, _Etat.famille), e.taille_texte, bool(e.style_texte & 1),
                        bool(e.style_texte & 2))
        self.elements.append(Libelle(
            x=x + self.dx, y=y + self.dy, align=align if align in ('center', 'right') else 'left',
            valign=valign, police=police,
            couleur=e.couleur_texte or '#000000', souligne=bool(e.style_texte & 4),
            lignes_brutes=texte.split('\n'), rotation=rotation, opacite=e.alpha))


class _Aspect:
    """Origine et échelles d'un dessin : le rectangle que renvoie mxStencil.computeAspect."""

    def __init__(self, x0: float, y0: float, ex: float, ey: float):
        self.x0, self.y0, self.ex, self.ey, self.mini = x0, y0, ex, ey, min(ex, ey)

    def point(self, n, rang: str = '') -> tuple:
        """Point (x, y) d'un nœud dans la boîte ; `rang` choisit (x1, y1), (x2, y2) ou (x3, y3)."""
        return (self.x0 + _nb(n.get('x' + rang)) * self.ex, self.y0 + _nb(n.get('y' + rang)) * self.ey)

    def taille(self, n, largeur: str = 'w', hauteur: str = 'h') -> tuple:
        return (_nb(n.get(largeur)) * self.ex, _nb(n.get(hauteur)) * self.ey)


def _rectangle_arrondi(t: _Toile, n, a: _Aspect) -> None:
    l, h = a.taille(n)
    arc = _nb(n.get('arcsize')) or FACTEUR_ARRONDI * 100
    t.attendre('rect', *a.point(n), l, h, min(l * arc / 100, h * arc / 100))


# Nœuds de tracé et de peinture de mxStencil.drawNode : nom → appel sur la toile.
_TRACES = {
    'close': lambda t, n, a: t.ajouter('Z'),
    'move': lambda t, n, a: t.ajouter('M', *a.point(n)),
    'line': lambda t, n, a: t.ajouter('L', *a.point(n)),
    'quad': lambda t, n, a: t.ajouter('Q', *a.point(n, '1'), *a.point(n, '2')),
    'curve': lambda t, n, a: t.ajouter('C', *a.point(n, '1'), *a.point(n, '2'), *a.point(n, '3')),
    'arc': lambda t, n, a: t.arc(*a.taille(n, 'rx', 'ry'), _nb(n.get('x-axis-rotation')),
                                 _nb(n.get('large-arc-flag')), _nb(n.get('sweep-flag')), *a.point(n)),
    'rect': lambda t, n, a: t.attendre('rect', *a.point(n), *a.taille(n)),
    'roundrect': _rectangle_arrondi,
    'ellipse': lambda t, n, a: t.attendre('ellipse', *a.point(n), *a.taille(n)),
    'fillstroke': lambda t, n, a: t.peindre(True, True),
    'fill': lambda t, n, a: t.peindre(True, False),
    'stroke': lambda t, n, a: t.peindre(False, True),
}

# Nœuds de réglage : nom → (champ de l'état, valeur lue sur le nœud). Dans cette version de
# draw.io, `fillalpha` et `strokealpha` règlent la même opacité générale que `alpha`.
_REGLAGES = {
    'strokewidth': ('epaisseur', lambda n, a: _nb(n.get('width')) * (1 if n.get('fixed') == '1' else a.mini)),
    'linecap': ('bout', lambda n, a: n.get('cap')),
    'linejoin': ('jointure', lambda n, a: n.get('join')),
    **dict.fromkeys(('alpha', 'fillalpha', 'strokealpha'), ('alpha', lambda n, a: _unite(_nb(n.get('alpha'))))),
    'fontstyle': ('style_texte', lambda n, a: int(v) if math.isfinite(v := _nb(n.get('style'))) else 0),
    'fontfamily': ('famille', lambda n, a: n.get('family')),
    'fontsize': ('taille_texte', lambda n, a: _nb(n.get('size')) * a.mini),
}
_COULEURS = {'fillcolor': 'fond', 'strokecolor': 'trait', 'fontcolor': 'couleur_texte'}


class Gabarit:
    """Forme décrite en XML : port de mxStencil (parseDescription, computeAspect, drawShape, drawNode)."""

    def __init__(self, description, registre: 'Bibliotheque | None' = None):
        self.description, self._registre = description, registre
        self.nom = description.get('name')
        self.avant = description.find('.//foreground')
        self.arriere = description.find('.//background')
        # Taille de référence du dessin ; nulle, elle rend ses échelles illisibles (NaN) et rien n'est tracé.
        self.l0, self.h0 = (_nb(description.get(cle) or 100) or math.nan for cle in ('w', 'h'))
        self.aspect = description.get('aspect', 'variable')         # « fixed » : proportions l0/h0 conservées
        self.epaisseur = description.get('strokewidth', '1')        # « inherit » ou un multiple de l'échelle

    def dessiner(self, boite: tuple, style: Style, peinture: dict, origine: tuple = (0.0, 0.0)) -> list:
        """Éléments de scène du gabarit dans `boite` = (x, y, largeur, hauteur), décalés de `origine`.

        `peinture` donne l'état de départ de la toile (fond, trait, tirets) ; `style` est celui de la
        cellule : couleurs que le gabarit cite par leur clé, épaisseur héritée, direction. Rotation,
        retournements et opacités du style restent à poser par l'appelant (effets.habiller).
        Un nœud `image` et un tracé aux nombres illisibles sont ignorés, et signalés à la bibliothèque.
        """
        toile = _Toile(_etat_initial(style, peinture), self._signaler, origine)
        try:
            self.tracer(toile, boite, style)
        except (ArithmeticError, ValueError) as e:      # nombre hors domaine : ce qui est déjà tracé est gardé
            self._signaler(f'dessin interrompu ({type(e).__name__})')
        return toile.elements

    def _signaler(self, message: str) -> None:
        if self._registre is not None:
            self._registre.signaler(f'gabarit « {self.nom} » : {message}')

    def tracer(self, t: _Toile, boite: tuple, style: Style, niveau: int = 0) -> None:
        """Port de mxStencil.drawShape, et de sa surcharge d'Editor.js pour « lineShape »."""
        x, y, l, h = boite
        if style.nb('lineShape') == 1:              # forme « ligne » : remplie à la couleur du trait
            t.etat.fond = style.couleur('strokeColor')
        pile = list(t.pile)
        a = self._aspect(x, y, l, h, style.get('direction'))
        t.etat.epaisseur = style.nb('strokeWidth', 1) if self.epaisseur == 'inherit' else _nb(self.epaisseur) * a.mini
        if style.nb('pointerEvents') == 1:
            # draw.io peint ici une zone invisible, sensible à la souris : elle consomme l'élément
            # en attente, et le trait reprend ensuite la couleur de la forme.
            t.noeud, t.etat.trait = None, style.couleur('strokeColor')
        if l > 0 and h > 0:
            for partie in (self.arriere, self.avant):
                for enfant in (partie if partie is not None else ()):
                    self._noeud(t, enfant, a, style, niveau)
        if len(t.pile) != len(pile):                # save et restore mal appariés : la pile revient à l'entrée
            t.pile = pile

    def _aspect(self, x, y, l, h, direction) -> _Aspect:
        """Port de mxStencil.computeAspect : la rotation d'une direction nord ou sud reste à l'appelant."""
        x0, y0, ex, ey = x, y, l / self.l0, h / self.h0
        inverse = direction in ('north', 'south')
        if inverse:
            ex, ey = h / self.l0, l / self.h0
            x0, y0 = x0 + (l - h) / 2, y0 - (l - h) / 2
        if self.aspect == 'fixed':                  # même échelle sur les deux axes, dessin centré
            ex = ey = min(ex, ey)
            large, haut = (h, l) if inverse else (l, h)
            x0, y0 = x0 + (large - self.l0 * ex) / 2, y0 + (haut - self.h0 * ey) / 2
        return _Aspect(x0, y0, ex, ey)

    def _noeud(self, t: _Toile, n, a: _Aspect, style: Style, niveau: int) -> None:
        """Port de mxStencil.drawNode, en mode peinture (jamais le seul contour de sélection)."""
        nom, e = n.tag, t.etat
        if nom == 'save':
            t.sauver()
        elif nom == 'restore':
            t.restaurer()
        elif nom == 'path' and niveau < IMBRICATION_MAX:    # un chemin dans un chemin, jamais sans fin
            self._chemin(t, n, a, style, niveau)
        elif nom in _TRACES:
            _TRACES[nom](t, n, a)
        elif nom in _REGLAGES:
            champ, valeur = _REGLAGES[nom]
            setattr(e, champ, valeur(n, a))
        elif nom in _COULEURS:
            setattr(e, _COULEURS[nom], self._couleur(n, style))
        elif nom == 'dashed':                       # setDashed(valeur) remet aussi fixDash à faux
            e.tirets, e.tirets_fixes = n.get('dashed') == '1', False
        elif nom == 'dashpattern' and n.get('pattern') is not None:
            e.motif = tuple(_nb(v) * a.mini for v in n.get('pattern').split(' ') if v)
        elif nom == 'text':
            self._texte(t, n, a, style)
        elif nom == 'include-shape':
            self._inclure(t, n, a, style, niveau)
        elif nom == 'image':                        # ni lecture ni téléchargement d'une image de gabarit
            t.signaler('image non reprise')
        # `miterlimit` : la scène n'a pas de limite d'onglet (le SVG écrit toujours 10).

    def _chemin(self, t: _Toile, n, a: _Aspect, style: Style, niveau: int) -> None:
        t.commencer()
        segments = self._segments(n, a) if n.get('rounded') == '1' else None
        if not segments:
            for enfant in n:
                self._noeud(t, enfant, a, style, niveau + 1)
            return
        for points in segments:         # coins arrondis, comme le contour d'une forme (mxShape.addPoints)
            ferme = points[0] == points[-1]
            for c in contour(points[:-1] if ferme else points, True, _nb(n.get('arcSize')), ferme):
                t.ajouter(*c)

    @staticmethod
    def _segments(n, a: _Aspect) -> list | None:
        """Lignes brisées d'un chemin fait seulement de `move` et de `line` ; None s'il contient autre chose."""
        segments = []
        for enfant in n:
            if enfant.tag not in ('move', 'line'):
                return None
            if enfant.tag == 'move' or not segments:
                segments.append([])
            segments[-1].append(a.point(enfant))
        return segments

    def _texte(self, t: _Toile, n, a: _Aspect, style: Style) -> None:
        """Nœud `text`. Non portés : `placeholders`, `localized` (la clé sert de texte) et `flip-shape`."""
        texte = n.get('str')
        if texte is None:               # draw.io évaluerait le contenu du nœud comme du code : jamais ici
            return
        rotation = -90.0 if n.get('vertical') == '1' else 0.0
        if n.get('align-shape') == '0':             # le texte ne suit pas la rotation de la forme
            retourne = (style.nb('flipH') == 1) != (style.nb('flipV') == 1)
            rotation += style.nb('rotation') * (1 if retourne else -1)
        rotation -= _nb(n.get('rotation'))
        t.texte(*a.point(n), texte, n.get('align') or 'left', n.get('valign') or 'top', rotation)

    def _inclure(self, t: _Toile, n, a: _Aspect, style: Style, niveau: int) -> None:
        gabarit = self._registre.gabarit(n.get('name')) if self._registre is not None else None
        if gabarit is None:
            return
        t.inclusions -= 1
        if niveau >= IMBRICATION_MAX or t.inclusions < 0:
            return t.signaler('gabarits inclus trop nombreux ou trop imbriqués : inclusion ignorée')
        gabarit.tracer(t, (*a.point(n), *a.taille(n)), style, niveau + 1)

    def _couleur(self, n, style: Style) -> str | None:
        """Couleur d'un nœud fillcolor, strokecolor ou fontcolor (mxStencil.parseColor, surchargé par Graph.js)."""
        v = n.get('color')
        if v == 'stroke':
            v = style.couleur('strokeColor')
        elif v == 'fill':
            v = style.couleur('fillColor')
        elif v == 'font':
            v = style.couleur('fontColor') or 'black'
        elif v != 'default' and not (v and _COULEUR_VALIDE.match(re.sub(r'\s', '', v))):
            v = self._couleur_de_style(n, v, style)
        if v == 'default':                          # couleur du thème : fond pour un remplissage, encre sinon
            v = COULEURS_DEFAUT['fillColor' if n.tag == 'fillcolor' else 'strokeColor']
        # Comme pour le style d'une cellule : jamais de valeur qui ferait charger une ressource.
        return v if v != 'none' and couleur_sure(v) else None

    @staticmethod
    def _couleur_de_style(n, cle, style: Style) -> str | None:
        """Port de mxStencil.getColorValue : valeur de la clé de style `cle`, sinon le défaut du nœud."""
        defaut, brut = n.get('default'), style.get(cle)
        if brut is None or brut == 'none':          # « none » dans le style l'emporte sur le défaut du nœud
            return defaut if brut is None else 'none'
        # « default » : couleur du thème pour les clés qui en ont une, sinon le défaut du nœud.
        return style.couleur(cle) or (defaut if defaut not in (None, 'none') else 'default')


class Bibliotheque:
    """Bibliothèque locale de draw.io : gabarits du lot (port de mxStencilRegistry) et fichiers « img/… »."""

    def __init__(self, dossier: str | None):
        self.dossier = dossier
        self.signalements = []          # ce qui n'a pas pu être lu ou rendu, sans doublon
        self._lot = Lot(os.path.join(dossier, NOM_LOT)) if dossier else None
        self._gabarits = {}             # nom complet → Gabarit (mxStencilRegistry.stencils)
        self._lus = set()               # fichiers du lot déjà demandés : chacun n'est lu qu'une fois

    def signaler(self, message: str) -> None:
        if message not in self.signalements:
            self.signalements.append(message)

    def gabarit(self, nom: str) -> Gabarit | None:
        """Gabarit nommé par « shape= » (« mxgraph.aws4.flow_logs »), ou None. Port de getStencil."""
        if not isinstance(nom, str):
            return None
        if nom not in self._gabarits:
            for fichier in fichiers_du_gabarit(nom):
                self._lire(fichier)
        return self._gabarits.get(nom)

    def _lire(self, fichier: str) -> None:
        if self._lot is None or fichier in self._lus:
            return
        self._lus.add(fichier)
        try:
            racine = self._lot.arbre(fichier)
        except FileNotFoundError:
            return self.signaler(f'bibliothèque de formes absente ({self._lot.chemin}) : la télécharger avec '
                                 '« python outils/telecharger_bibliotheque.py » depuis le clone du projet, '
                                 f'ou désigner son dossier par --bibliotheque ou par {VARIABLE_DOSSIER}')
        except (OSError, ErreurLot) as e:
            return self.signaler(f'gabarits « {fichier} » illisibles dans {self._lot.chemin} : {e}')
        for nom, forme in formes_nommees(racine) if racine is not None else ():
            self._gabarits[nom] = Gabarit(forme, self)

    def fichier(self, chemin_relatif: str) -> bytes | None:
        """Octets d'un fichier de la bibliothèque (« img/lib/… ») ; None s'il manque ou sort du dossier."""
        if not self.dossier or not isinstance(chemin_relatif, str) or '\0' in chemin_relatif:
            return None
        parties = chemin_relatif.replace('\\', '/').split('/')
        if os.path.isabs(chemin_relatif) or not parties[0] or ':' in parties[0] or '..' in parties:
            return None
        try:
            racine = os.path.realpath(self.dossier)
            cible = os.path.realpath(os.path.join(racine, *parties))    # liens suivis avant le contrôle
            if os.path.commonpath([racine, cible]) != racine or not os.path.isfile(cible):
                return None
            if os.path.getsize(cible) > TAILLE_MAX_FICHIER:
                return self.signaler(f'fichier « {chemin_relatif} » trop gros : ignoré')
            with open(cible, 'rb') as f:
                return f.read(TAILLE_MAX_FICHIER)
        except (OSError, ValueError):
            return None


_instance = None


def bibliotheque() -> Bibliotheque:
    """Bibliothèque du module, créée au premier appel : le dossier que désigne DRAWIO2IMG_BIBLIOTHEQUE,
    sinon le dossier `bibliotheque/` du projet."""
    if _instance is None:
        choisir_dossier(None)
    return _instance


def choisir_dossier(chemin: str | None) -> None:
    """Désigne le dossier de la bibliothèque, pour tout le processus ; None revient au dossier par défaut."""
    global _instance
    _instance = Bibliotheque(chemin or os.environ.get(VARIABLE_DOSSIER) or DOSSIER_PAR_DEFAUT)

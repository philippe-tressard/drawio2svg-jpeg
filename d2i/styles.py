# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Styles draw.io (« cle=valeur;cle=valeur ») et valeurs par défaut de draw.io."""
from __future__ import annotations

import math
import re

from .scene import Couleur

# Styles nommés de la feuille de style par défaut de draw.io (styles/default.xml) : jeton sans « = ».
_TEXTE = {'fillColor': 'none', 'gradientColor': 'none', 'strokeColor': 'none', 'align': 'left', 'verticalAlign': 'top'}
_ETIQUETTE = {'fontStyle': '1', 'align': 'left', 'verticalAlign': 'middle', 'spacing': '2', 'spacingLeft': '52',
              'imageWidth': '42', 'imageHeight': '42', 'rounded': '1'}
_IMAGE = {'shape': 'image', 'labelBackgroundColor': 'default', 'verticalAlign': 'top', 'verticalLabelPosition': 'bottom'}
# Teintes : (gradientColor, fillColor, strokeColor) ; « gray » ajoute ombre et verre, « plain-gray » non.
_TEINTES = {'gray': ('#B3B3B3', '#F5F5F5', '#666666'), 'blue': ('#7EA6E0', '#DAE8FC', '#6C8EBF'),
            'green': ('#97D077', '#D5E8D4', '#82B366'), 'turquoise': ('#67AB9F', '#D5E8D4', '#6A9153'),
            'yellow': ('#FFD966', '#FFF2CC', '#D6B656'), 'orange': ('#FFA500', '#FFCD28', '#D79B00'),
            'red': ('#EA6B66', '#F8CECC', '#B85450'), 'pink': ('#B5739D', '#E6D0DE', '#996185'),
            'purple': ('#8C6C9C', '#E1D5E7', '#9673A6')}
_EFFET = {'shadow': '1', 'glass': '1'}
STYLES_NOMMES = {
    'text': _TEXTE,
    'edgeLabel': {**_TEXTE, 'labelBackgroundColor': 'default', 'fontSize': '11'},
    'label': _ETIQUETTE,
    'icon': {**_ETIQUETTE, 'align': 'center', 'imageAlign': 'center', 'verticalLabelPosition': 'bottom',
             'verticalAlign': 'top', 'spacingTop': '6', 'labelBackgroundColor': 'default', 'spacing': '0',
             'spacingLeft': '0', 'fontStyle': '0', 'imageWidth': '48', 'imageHeight': '48'},
    'swimlane': {'shape': 'swimlane', 'fontSize': '12', 'fontStyle': '1', 'startSize': '23'},
    'group': {'verticalAlign': 'top', 'fillColor': 'none', 'strokeColor': 'none',
              'gradientColor': 'none', 'pointerEvents': '0'},
    'ellipse': {'shape': 'ellipse', 'perimeter': 'ellipsePerimeter'},
    'rhombus': {'shape': 'rhombus', 'perimeter': 'rhombusPerimeter'},
    'triangle': {'shape': 'triangle', 'perimeter': 'trianglePerimeter'},
    'line': {'shape': 'line', 'strokeWidth': '4', 'labelBackgroundColor': 'default',
             'verticalAlign': 'top', 'spacingTop': '8'},
    'image': _IMAGE,
    'roundImage': {**_IMAGE, 'perimeter': 'ellipsePerimeter'},
    'rhombusImage': {**_IMAGE, 'perimeter': 'rhombusPerimeter'},
    'arrow': {'shape': 'arrow', 'edgeStyle': 'none', 'fillColor': 'default'},
    'fancy': _EFFET,
}
for _nom, (_fin, _fond, _trait) in _TEINTES.items():
    STYLES_NOMMES[f'plain-{_nom}'] = {'gradientColor': _fin, 'fillColor': _fond, 'strokeColor': _trait}
    STYLES_NOMMES[_nom] = {**_EFFET, **STYLES_NOMMES[f'plain-{_nom}']}

HAUTEUR_TITRE = 23      # startSize par défaut d'un couloir (swimlane)
TAILLE_MARQUEUR = 6     # mxConstants.DEFAULT_MARKERSIZE : startSize / endSize par défaut
ARC_LIGNE = 20          # mxConstants.LINE_ARCSIZE : arcSize par défaut d'une ligne arrondie (diamètre)
FACTEUR_ARRONDI = 0.15  # mxConstants.RECTANGLE_ROUNDING_FACTOR

_COMMUNS = {'strokeColor': 'default', 'fontColor': 'default', 'fontFamily': 'Helvetica',
            'align': 'center', 'verticalAlign': 'middle'}
DEFAUTS_SOMMET = {**_COMMUNS, 'shape': 'label', 'perimeter': 'rectanglePerimeter', 'fillColor': 'default',
                  'fontSize': '12'}
DEFAUTS_ARETE = {**_COMMUNS, 'shape': 'connector', 'fontSize': '11', 'endArrow': 'classic',
                 'labelBackgroundColor': 'default', 'rounded': '1'}

# Valeur de « default » selon la clé : couleur du thème clair, couleur du thème sombre
# (Graph.shapeBackgroundColor et shapeForegroundColor de draw.io).
FOND_DEFAUT = Couleur('#ffffff', 'var(--ge-dark-color, #121212)')
_ENCRE = Couleur('#000000', '#ffffff')
COULEURS_DEFAUT = {'fillColor': FOND_DEFAUT, 'strokeColor': _ENCRE, 'fontColor': _ENCRE,
                   'labelBackgroundColor': FOND_DEFAUT, 'swimlaneFillColor': FOND_DEFAUT,
                   'imageBorder': _ENCRE, 'imageBackground': FOND_DEFAUT,
                   'gradientColor': _ENCRE, 'labelBorderColor': _ENCRE}

# Formes dont l'avant-plan est celui du rectangle de draw.io : elles portent l'effet verre.
FORMES_A_VERRE = ('rectangle', 'label', 'process', 'process2', 'internalStorage', 'plus', 'ext', 'associativeEntity',
              'umlLifeline')
# Clés que draw.io rend et que ce convertisseur ignore : (clé, valeurs sans effet, ce qui est perdu,
# formes pour lesquelles l'effet est pourtant rendu).
NON_PORTES = (
    ('sketch', ('0', 'false'), 'tracé à main levée ignoré, traits nets', ()),
    ('glass', ('0',), 'effet verre ignoré', FORMES_A_VERRE),
    ('swimlaneCorners', ('0',), 'coins de couloir étendus ignorés', ()),
)

# Seules formes de couleur admises d'un fichier : elles finissent dans des attributs et du CSS,
# où un url(…) ferait charger une ressource externe à l'ouverture du SVG.
_COULEUR_SURE = re.compile(r'(#[0-9a-fA-F]{3,8}|[a-zA-Z]{1,30}|(?:rgb|rgba|hsl|hsla)\([-0-9.,%\s/]{1,60}\))$')
_CLAIR_SOMBRE = re.compile(r'light-dark\(\s*((?:[^,()]|\([^()]*\))+),\s*((?:[^,()]|\([^()]*\))+)\)\s*$')


def couleur_sure(valeur: str | None) -> bool:
    return bool(valeur) and _COULEUR_SURE.match(valeur) is not None


def famille_sure(nom: str | None, defaut: str = 'Helvetica') -> str:
    """Famille de police réduite aux caractères d'un nom (lettres, chiffres, espace, tiret, virgule) :
    elle finit dans du CSS, où un « ; » ou une parenthèse ouvrirait une autre déclaration."""
    return re.sub(r'[^\w ,-]', '', nom or '').strip(' ,')[:100] or defaut


_NUMERIQUE = re.compile(r'\s*[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?\s*\Z')      # mxUtils.isNumeric
OMBRE_DECALAGE = (2.0, 3.0)     # ombre portée de draw.io (drop-shadow 2px 3px 2px) : décalage,
OMBRE_RAYON = 2.0               # rayon du flou,
OMBRE_OPACITE = 0.25            # opacité du noir
BORNE = 1e7             # plus grand nombre admis d'un fichier (coordonnée, taille, réglage de style)
INFIME = 1e-9           # en deçà, un nombre lu vaut zéro : son inverse déborderait


def borner(n: float, defaut: float = 0.0) -> float:
    """Nombre lu d'un fichier, ramené dans ±BORNE ; `defaut` s'il n'est pas fini. Les calculs qui
    suivent restent ainsi finis, sans contrôle à chaque opération."""
    if not math.isfinite(n):
        return defaut
    return 0.0 if abs(n) < INFIME else max(-BORNE, min(BORNE, n))


def valeur(style, cle: str, defaut=None):
    """mxUtils.getValue sur un style lu par mxStylesheet.getCellStyle : la clé y est effacée si elle
    vaut « none » et rangée en nombre si elle est numérique. Le résultat se compare donc comme en
    JavaScript (`valeur(s, 'rounded', 0) == 1`)."""
    v = style.get(cle) if style is not None else None
    if v is None or v == 'none':
        return defaut
    n = float(v) if _NUMERIQUE.match(v) else math.inf
    return borner(n) if math.isfinite(n) else v


def nombre(style, cle: str, defaut: float = 0.0) -> float:
    """Valeur numérique d'une clé ; `defaut` si elle est absente ou n'est pas un nombre."""
    v = valeur(style, cle)
    return v if isinstance(v, float) else defaut


def un(style, cle: str) -> bool:
    """Test « == 1 » de la source : vrai pour « 1 » ou « 1.0 », faux pour « true »."""
    return valeur(style, cle, 0) == 1


def actif(style, cle: str) -> bool:
    """Véracité JavaScript d'une valeur de style : absente, vide ou nulle, elle est fausse."""
    return valeur(style, cle) not in (None, '', 0.0)


def _nombres(texte: str) -> list:
    """Nombres d'une liste séparée par des espaces ; un terme illisible est ignoré."""
    valeurs = []
    for terme in texte.replace(',', ' ').split():
        if _NUMERIQUE.match(terme):
            valeurs.append(borner(float(terme)))
    return valeurs


class Style(dict):
    """Dictionnaire de style avec lectures typées."""

    def nb(self, cle: str, defaut: float = 0.0) -> float:
        return nombre(self, cle, defaut)

    def vrai(self, cle: str, defaut: bool = False) -> bool:
        v = self.get(cle)
        return defaut if v is None else v not in ('0', 'false', '')

    def tirets(self, epaisseur: float) -> tuple:
        """Motif de tirets : en multiples de l'épaisseur du trait, sauf avec fixDash."""
        facteur = 1.0 if self.vrai('fixDash') else epaisseur
        return tuple(n * facteur for n in _nombres(self.get('dashPattern', '3 3')))

    def non_portes(self) -> list:
        """Effets demandés par le style que ce convertisseur ne rend pas."""
        return [perte for cle, neutres, perte, rendu in NON_PORTES
                if self.get(cle, neutres[0]) not in neutres and self.get('shape') not in rendu]

    def couleur(self, cle: str, defaut: str | None = None) -> str | None:
        """Couleur ou None (« none », ou valeur qui n'est pas une couleur). « default » suit COULEURS_DEFAUT."""
        v = self.get(cle)
        if v is None:
            return defaut
        if v == 'none':
            return None
        if v in ('default', ''):
            return COULEURS_DEFAUT.get(cle, defaut)
        m = _CLAIR_SOMBRE.match(v)
        if m:
            claire, sombre = m.group(1).strip(), m.group(2).strip()
            return Couleur(claire, sombre) if couleur_sure(claire) and couleur_sure(sombre) else None
        return v if couleur_sure(v) else None


def analyser(texte: str | None, arete: bool) -> Style:
    """Applique, dans l'ordre du texte, styles nommés et paires cle=valeur."""
    texte = texte or ''
    # Comme mxStylesheet.getCellStyle : un style qui commence par « ; » renonce aux valeurs par défaut.
    style = Style() if texte.startswith(';') else Style(DEFAUTS_ARETE if arete else DEFAUTS_SOMMET)
    for partie in texte.split(';'):
        if '=' in partie:
            cle, texte_valeur = partie.split('=', 1)
            style[cle] = texte_valeur
        elif partie in STYLES_NOMMES:
            style.update(STYLES_NOMMES[partie])
    return style

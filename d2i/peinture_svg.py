# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Peinture des SVG embarqués : couleurs, propriétés héritées, dégradés.

Une peinture lue vaut None (rien), COURANTE (`currentColor`), ('#rrggbb', opacité) ou une
`Reference` vers un dégradé du document ; `Nuancier` la traduit pour une forme donnée.
"""
from __future__ import annotations

import math
import re
from collections import namedtuple

from .chemin_svg import LONGUEUR_MAX, REFERENCE_EXTERNE, essayer, lire_transformation, longueur, part, references
from .geometrie_plane import boite_exacte
from .scene import Degrade, appliquer, produit

# Noms de couleurs de CSS ; les variantes en « grey » se lisent par leur jumelle en « gray ».
_NOMS = dict(zip(*[iter((
    'aliceblue f0f8ff antiquewhite faebd7 aqua 00ffff aquamarine 7fffd4 azure f0ffff beige f5f5dc '
    'bisque ffe4c4 black 000000 blanchedalmond ffebcd blue 0000ff blueviolet 8a2be2 brown a52a2a '
    'burlywood deb887 cadetblue 5f9ea0 chartreuse 7fff00 chocolate d2691e coral ff7f50 cornflowerblue 6495ed '
    'cornsilk fff8dc crimson dc143c cyan 00ffff darkblue 00008b darkcyan 008b8b darkgoldenrod b8860b '
    'darkgray a9a9a9 darkgreen 006400 darkkhaki bdb76b darkmagenta 8b008b darkolivegreen 556b2f '
    'darkorange ff8c00 darkorchid 9932cc darkred 8b0000 darksalmon e9967a darkseagreen 8fbc8f '
    'darkslateblue 483d8b darkslategray 2f4f4f darkturquoise 00ced1 darkviolet 9400d3 deeppink ff1493 '
    'deepskyblue 00bfff dimgray 696969 dodgerblue 1e90ff firebrick b22222 floralwhite fffaf0 '
    'forestgreen 228b22 fuchsia ff00ff gainsboro dcdcdc ghostwhite f8f8ff gold ffd700 goldenrod daa520 '
    'gray 808080 green 008000 greenyellow adff2f honeydew f0fff0 hotpink ff69b4 indianred cd5c5c '
    'indigo 4b0082 ivory fffff0 khaki f0e68c lavender e6e6fa lavenderblush fff0f5 lawngreen 7cfc00 '
    'lemonchiffon fffacd lightblue add8e6 lightcoral f08080 lightcyan e0ffff lightgoldenrodyellow fafad2 '
    'lightgray d3d3d3 lightgreen 90ee90 lightpink ffb6c1 lightsalmon ffa07a lightseagreen 20b2aa '
    'lightskyblue 87cefa lightslategray 778899 lightsteelblue b0c4de lightyellow ffffe0 lime 00ff00 '
    'limegreen 32cd32 linen faf0e6 magenta ff00ff maroon 800000 mediumaquamarine 66cdaa mediumblue 0000cd '
    'mediumorchid ba55d3 mediumpurple 9370db mediumseagreen 3cb371 mediumslateblue 7b68ee '
    'mediumspringgreen 00fa9a mediumturquoise 48d1cc mediumvioletred c71585 midnightblue 191970 '
    'mintcream f5fffa mistyrose ffe4e1 moccasin ffe4b5 navajowhite ffdead navy 000080 oldlace fdf5e6 '
    'olive 808000 olivedrab 6b8e23 orange ffa500 orangered ff4500 orchid da70d6 palegoldenrod eee8aa '
    'palegreen 98fb98 paleturquoise afeeee palevioletred db7093 papayawhip ffefd5 peachpuff ffdab9 '
    'peru cd853f pink ffc0cb plum dda0dd powderblue b0e0e6 purple 800080 rebeccapurple 663399 red ff0000 '
    'rosybrown bc8f8f royalblue 4169e1 saddlebrown 8b4513 salmon fa8072 sandybrown f4a460 seagreen 2e8b57 '
    'seashell fff5ee sienna a0522d silver c0c0c0 skyblue 87ceeb slateblue 6a5acd slategray 708090 '
    'snow fffafa springgreen 00ff7f steelblue 4682b4 tan d2b48c teal 008080 thistle d8bfd8 tomato ff6347 '
    'turquoise 40e0d0 violet ee82ee wheat f5deb3 white ffffff whitesmoke f5f5f5 yellow ffff00 '
    'yellowgreen 9acd32').split())] * 2))

COURANTE = 'currentColor'
NOIR = ('#000000', 1.0)
Reference = namedtuple('Reference', 'cible repli')      # url(…), et la peinture à défaut
ARRETS_MAX = 256        # arrêts lus par dégradé
MOTIF_MAX = 64          # longueurs d'un motif de tirets
HERITAGES_MAX = 16      # longueur d'une chaîne de dégradés liés par href
DEGRADES = ('linearGradient', 'radialGradient')

_URL = re.compile(r'url\(\s*["\']?([^"\')\s]*)["\']?\s*\)(.*)', re.S)
_RVB = re.compile(r'rgba?\((.*)\)', re.S)
_HEXA = re.compile(r'[0-9a-f]+')


def lire_couleur(texte: str) -> tuple:
    """('#rrggbb', opacité) d'une couleur CSS ; ValueError si elle est illisible."""
    t = texte.strip().lower()
    if len(t) > LONGUEUR_MAX:
        raise ValueError(t[:LONGUEUR_MAX])
    if t.startswith('#') and _HEXA.fullmatch(t, 1) and len(t) in (4, 5, 7, 9):
        h = t[1:] if len(t) > 5 else ''.join(c * 2 for c in t[1:])
        return '#' + h[:6], int(h[6:] or 'ff', 16) / 255
    m = _RVB.fullmatch(t)
    v = [c for c in re.split(r'[\s,/]+', m.group(1)) if c] if m else []
    if len(v) in (3, 4):
        canaux = tuple(int(min(255.0, max(0.0, longueur(c, 255.0))) + 0.5) for c in v[:3])
        return '#%02x%02x%02x' % canaux, part(v[3]) if len(v) == 4 else 1.0
    nom = _NOMS.get(t.replace('grey', 'gray'))
    if nom is None:
        raise ValueError(t)
    return '#' + nom, 1.0


def _unie(texte: str):
    t = texte.strip().lower()
    if t in ('none', 'transparent'):
        return None
    return COURANTE if t == 'currentcolor' else lire_couleur(t)


def lire_peinture(texte: str):
    """Valeur de `fill` ou de `stroke`."""
    m = _URL.fullmatch(texte.strip())
    if not m:
        return _unie(texte)
    return Reference(m.group(1), _unie(m.group(2)) if m.group(2).strip() else None)


def _mot(*choix):
    def lire(texte: str) -> str:
        t = texte.strip().lower()
        if t not in choix:
            raise ValueError(t[:LONGUEUR_MAX])
        return t
    return lire


def _epaisseur(texte: str) -> float:
    v = longueur(texte)
    if v < 0:
        raise ValueError(texte)
    return v


def _tirets(texte: str):
    mots = texte.replace(',', ' ').split()
    if [m.lower() for m in mots] == ['none']:
        return None
    if not mots or len(mots) > MOTIF_MAX:
        raise ValueError(texte[:LONGUEUR_MAX])
    v = [_epaisseur(m) for m in mots]
    v = v * 2 if len(v) % 2 else v      # un motif impair se répète pour alterner pleins et vides
    return tuple(v) if any(v[1::2]) and any(v) else None    # sans aucun vide, ou tout nul : trait plein


# Une propriété SVG lue : nom → (lecteur de sa valeur, valeur initiale). Les deux tables dont le reste du
# code se sert en sont tirées : une propriété ne peut pas avoir un lecteur sans valeur initiale.
PROPRIETES_LUES = {
    'fill': (lire_peinture, NOIR), 'stroke': (lire_peinture, None), 'color': (lire_couleur, NOIR),
    'stroke-width': (_epaisseur, 1.0), 'stroke-dasharray': (_tirets, None),
    'stroke-linecap': (_mot('butt', 'round', 'square'), 'butt'),
    'stroke-linejoin': (_mot('miter', 'round', 'bevel'), 'miter'),
    'fill-rule': (_mot('nonzero', 'evenodd'), 'nonzero'), 'fill-opacity': (part, 1.0), 'stroke-opacity': (part, 1.0),
    'visibility': (_mot('visible', 'hidden', 'collapse'), 'visible'),
}
_LECTEURS = {nom: lecteur for nom, (lecteur, _) in PROPRIETES_LUES.items()}
INITIAL = {nom: initial for nom, (_, initial) in PROPRIETES_LUES.items()}
# Propriétés qui changeraient le rendu et que le moteur ne sait pas honorer, avec leur valeur sans effet.
_NON_GEREES = dict.fromkeys(('clip-path', 'mask', 'filter', 'marker', 'marker-start', 'marker-mid', 'marker-end',
                             'vector-effect'), 'none')
_NON_GEREES.update({'stroke-dashoffset': '0', 'mix-blend-mode': 'normal', 'paint-order': 'normal', 'transform-origin': '0 0'})
_INVALIDE = object()
_PROPRIETES = frozenset(_LECTEURS) | frozenset(_NON_GEREES) | {'opacity', 'display', 'stop-color', 'stop-opacity'}


def declarations(attributs: dict) -> dict:
    """Propriétés déclarées par un élément : attributs de présentation, puis `style`, qui l'emporte."""
    d = {nom: v for nom, v in attributs.items() if nom in _PROPRIETES}
    for morceau in attributs.get('style', '').split(';'):
        nom, separateur, valeur = morceau.partition(':')
        nom = nom.strip().lower()
        if separateur and nom in _PROPRIETES:
            d[nom] = valeur.replace('!important', '')
    return d


def heriter(etat: dict, decl: dict, avertir) -> dict:
    """État de peinture d'un élément : celui de son parent, corrigé par ses propres déclarations."""
    propre = None
    for nom, brut in decl.items():
        if nom in _NON_GEREES and brut.strip().lower() not in (_NON_GEREES[nom], 'inherit'):
            avertir(f'propriété {nom} ignorée')
        if nom not in _LECTEURS or brut.strip().lower() == 'inherit':
            continue
        valeur = essayer(_LECTEURS[nom], brut, _INVALIDE, nom, avertir)
        if valeur is _INVALIDE:         # comme en CSS, une déclaration invalide ne compte pas
            continue
        if propre is None:
            propre = dict(etat)
        propre[nom] = valeur
    return propre or etat


def _arrets(noeud) -> tuple:
    """Arrêts d'un dégradé : ((position, couleur, opacité), …), positions croissantes."""
    arrets, position = [], 0.0
    for e in noeud.enfants:
        if e.balise != 'stop' or len(arrets) >= ARRETS_MAX:
            continue
        decl = declarations(e.attributs)
        position = max(position, essayer(part, e.attributs.get('offset', '0'), 0.0))
        couleur = essayer(_unie, decl.get('stop-color', 'black'), NOIR)
        if couleur == COURANTE:         # la couleur héritée par l'arrêt n'est pas suivie : noir
            couleur = NOIR
        teinte, alpha = couleur or ('#000000', 0.0)
        arrets.append((position, teinte, alpha * essayer(part, decl.get('stop-opacity', '1'), 1.0)))
    return tuple(arrets)


def _moyenne(arrets: tuple) -> str:
    """Couleur de repli d'un dégradé, pour un moteur qui ne saurait pas le dessiner."""
    canaux = zip(*[[int(c[i:i + 2], 16) for i in (1, 3, 5)] for _, c, _ in arrets])
    return '#%02x%02x%02x' % tuple(int(sum(v) / len(arrets) + 0.5) for v in canaux)


class Nuancier:
    """Traduit une peinture en couleur ou en dégradé de la scène, pour une forme donnée."""

    def __init__(self, index: dict, avertir):
        self.index, self.avertir = index, avertir
        self._lus = {}          # (arrêts, couleur de repli) par dégradé : ils ne dépendent pas de la forme

    def resoudre(self, peinture, courante: tuple, ctm: tuple, cmds: list, vue: tuple) -> tuple:
        """(couleur ou None, opacité, Degrade ou None) ; `cmds` est la forme dans son propre repère."""
        if peinture is None:
            return None, 1.0, None
        if not isinstance(peinture, Reference):
            return (*(courante if peinture == COURANTE else peinture), None)
        noeud = self.index.get(peinture.cible[1:]) if peinture.cible.startswith('#') else None
        if noeud is not None and noeud.balise in DEGRADES:
            return self._degrade(noeud, ctm, cmds, vue)
        if peinture.cible.startswith('#'):
            self.avertir(f'peinture introuvable ou non gérée : {peinture.cible[:LONGUEUR_MAX]}')
        else:
            self.avertir(REFERENCE_EXTERNE)
        return self.resoudre(peinture.repli, courante, ctm, cmds, vue)

    def _degrade(self, noeud, ctm: tuple, cmds: list, vue: tuple) -> tuple:
        chaine = []             # le dégradé, puis ceux dont il hérite par href (boucles coupées)
        while noeud is not None and noeud.balise in DEGRADES and len(chaine) < HERITAGES_MAX:
            if any(noeud is c for c in chaine):
                break
            chaine.append(noeud)
            cible = noeud.attributs.get('href', '')
            noeud = self.index.get(cible[1:]) if cible.startswith('#') else None

        def attribut(nom: str, defaut: str = '') -> str:
            return next((c.attributs[nom] for c in chaine if nom in c.attributs), defaut)

        cle = id(chaine[0])
        if cle not in self._lus:
            arrets = next((a for a in map(_arrets, chaine) if a), ())
            self._lus[cle] = (arrets, _moyenne(arrets) if arrets else None)
        arrets, repli = self._lus[cle]
        if not arrets:
            return None, 1.0, None
        unie = (arrets[-1][1], arrets[-1][2], None)     # dégradé sans étendue : sa dernière couleur
        if len(arrets) == 1:
            return unie
        if attribut('spreadMethod', 'pad').strip() != 'pad':
            self.avertir('spreadMethod ignoré : le dégradé se prolonge par ses couleurs extrêmes')
        m, reference = ctm, references(vue)
        if attribut('gradientUnits').strip() != 'userSpaceOnUse':
            boite = boite_exacte(cmds)
            if boite is None or boite[2] <= boite[0] or boite[3] <= boite[1]:
                return None, 1.0, None          # boîte sans surface : le SVG ne peint rien
            m = produit(m, (boite[2] - boite[0], 0.0, 0.0, boite[3] - boite[1], boite[0], boite[1]))
            reference = (1.0, 1.0, 1.0)
        try:
            m = produit(m, lire_transformation(attribut('gradientTransform')))
        except ValueError:
            self.avertir('gradientTransform illisible ignoré')

        def coord(nom: str, axe: int, defaut: float) -> float:
            return essayer(lambda t: longueur(t, reference[axe]), attribut(nom), defaut)

        def rendu(*extremites, rayon=None, rayon_y=None) -> tuple:
            if not all(map(math.isfinite, (*extremites, rayon_y or 0.0))):  # démesuré : la couleur de repli seule
                return repli, 1.0, None
            return repli, 1.0, Degrade(*extremites, arrets, rayon=rayon, rayon_y=rayon_y)

        a, b, c, d = m[:4]
        if chaine[0].balise == 'linearGradient':
            x1, y1 = coord('x1', 0, 0.0), coord('y1', 1, 0.0)
            vx, vy = coord('x2', 0, reference[0]) - x1, coord('y2', 1, 0.0) - y1
            # Sous une matrice qui déforme, les lignes d'égale couleur ne restent pas perpendiculaires
            # à l'axe : on garde l'image de ces lignes (dx, dy) et on redresse l'axe (wx, wy) contre elles.
            wx, wy, dx, dy = a * vx + c * vy, b * vx + d * vy, c * vx - a * vy, d * vx - b * vy
            dd = dx * dx + dy * dy
            k = (wx * dx + wy * dy) / dd if dd else 0.0
            wx, wy = wx - k * dx, wy - k * dy
            if not dd or (wx == 0 and wy == 0):
                return unie
            px, py = appliquer(m, (x1, y1))
            return rendu(px, py, px + wx, py + wy)
        cx, cy, r = coord('cx', 0, reference[0] / 2), coord('cy', 1, reference[1] / 2), abs(coord('r', 2, reference[2] / 2))
        # Le cercle du dégradé devient une ellipse : `Degrade` la décrit si ses axes restent horizontal et vertical.
        rayon, rayon_y = r * math.hypot(a, c), r * math.hypot(b, d)
        if abs(a * b + c * d) > 1e-3 * (a * a + b * b + c * c + d * d):
            self.avertir('dégradé radial penché : approché par un cercle')
            rayon = rayon_y = r * math.sqrt(abs(a * d - b * c))
        if not rayon or not rayon_y:
            return unie
        if (coord('fx', 0, cx), coord('fy', 1, cy)) != (cx, cy):
            self.avertir('foyer de dégradé radial ignoré')
        px, py = appliquer(m, (cx, cy))
        # (x2, y2) : un point de l'ellipse, pour qu'un lecteur qui ignorerait `rayon` garde un axe non nul.
        return rendu(px, py, px + rayon, py, rayon=rayon, rayon_y=None if abs(rayon_y - rayon) <= 1e-6 * rayon else rayon_y)

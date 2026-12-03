# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0 AND LicenseRef-drawio-formes
"""Marqueurs d'extrémité des arêtes (pointes, ovales, losanges, notations ER et SysML).

Portés de draw.io : mxgraph/src/shape/mxMarker.js, js/grapheditor/Shapes.js,
shapes/er/mxER.js et shapes/mxSysML.js. Chaque constructeur reçoit l'extrémité `pe`,
le vecteur unitaire (ux, uy) dirigé vers elle, la taille du marqueur, l'épaisseur du
trait, le remplissage demandé, la couleur du trait et le côté de l'arête (`source`).
Il renvoie le point où le trait de l'arête doit s'arrêter — le `pe` que la source
raccourcit sur place — et les formes du marqueur, dans l'ordre où elle les peint.

Les sommets des marqueurs sont écrits dans un repère local : (recul le long de
l'arête, écart transversal), en multiples d'un vecteur porté par l'arête.
"""
from __future__ import annotations

from .scene import arc_en_courbes, chemin, ellipse

# Demi-épaisseur du trait rapportée à l'angle de la pointe (1 / sin 26,565° / 2).
RECUL_POINTE = 1.118
RECUL_LOSANGE, RECUL_LOSANGE_FIN = 0.7071, 0.9862       # même calcul pour 45° et pour le losange fin
FINESSE_LOSANGE, FINESSE_LOSANGE_FIN = 2, 3.4
FINESSE_MERMAID = 17 / 6        # marqueurs de mermaid : 17 de long pour 6 de demi-largeur
BLANC = '#ffffff'


def _repere(origine, vx, vy):
    """Fonction (recul, écart) → point absolu, dans le repère d'origine et de vecteur donnés."""
    def point(recul=0.0, ecart=0.0):
        return (origine[0] - recul * vx - ecart * vy, origine[1] - recul * vy + ecart * vx)
    return point


def _polylignes(point, lignes, ferme: bool = False) -> list:
    """Commandes d'un chemin dont chaque ligne est une suite de sommets du repère."""
    cmds = []
    for ligne in lignes:
        cmds += [('L' if i else 'M', *point(*sommet)) for i, sommet in enumerate(ligne)]
        if ferme:
            cmds.append(('Z',))
    return cmds


def _trace(cmds, couleur, ep, fond=None):
    return chemin(cmds, fond=fond, trait=couleur, epaisseur=ep)


def _disque(centre, rayon, couleur, ep, fond=None):
    return ellipse(centre[0], centre[1], rayon, rayon, fond=fond, trait=couleur, epaisseur=ep)


def _polygone(lignes, arret=0.0, recul=0.0, reculs=1, marge=0, ferme=True, depart=None):
    """Marqueur fait d'un seul chemin, dans le repère de vecteur u·(taille + ep + marge).

    Le sommet du repère est reculé de u·ep·recul, pour que la pointe du trait épais tombe
    sur l'extrémité. Le trait de l'arête perd `arret` vecteurs et `reculs` reculs. Un chemin
    ouvert n'est jamais rempli. `depart` : lignes de l'extrémité de départ, si elles diffèrent.
    """
    def construire(pe, ux, uy, taille, ep, plein, couleur, source=False):
        ox, oy = ux * ep * recul, uy * ep * recul
        vx, vy = ux * (taille + ep + marge), uy * (taille + ep + marge)
        point = _repere((pe[0] - ox, pe[1] - oy), vx, vy)
        cmds = _polylignes(point, depart if (source and depart) else lignes, ferme)
        fin = (pe[0] - vx * arret - ox * reculs, pe[1] - vy * arret - oy * reculs)
        return fin, [_trace(cmds, couleur, ep, couleur if (plein and ferme) else None)]
    return construire


def _pointe(finesse, classique: bool):
    """classic, classicThin, block et blockThin (mxMarker.js, createArrow)."""
    cran = [(0.75, 0)] if classique else []
    return _polygone([[(0, 0), (1, 1 / finesse), *cran, (1, -1 / finesse)]],
                     arret=0.75 if classique else 1, recul=RECUL_POINTE)


def _ouverte(finesse):
    """open et openThin (mxMarker.js, createOpenArrow) : le trait s'arrête à deux reculs de l'extrémité."""
    return _polygone([[(1, 1 / finesse), (0, 0), (1, -1 / finesse)]], recul=RECUL_POINTE, reculs=2, ferme=False)


def _losange(recul, finesse):
    """diamond et diamondThin (mxMarker.js, diamond)."""
    return _polygone([[(0, 0), (0.5, 1 / finesse), (1, 0), (0.5, -1 / finesse)]], arret=1, recul=recul)


def _traits(*lignes):
    """Traits seuls dans le repère n = u·(taille + ep + 1), sans raccourcir le trait de l'arête."""
    return _polygone(lignes, marge=1, ferme=False)


def _ovale(pe, ux, uy, taille, ep, plein, couleur, source=False):
    """oval (mxMarker.js) : disque centré sur l'extrémité."""
    a = taille / 2
    return (pe[0] - ux * a, pe[1] - uy * a), [_disque(pe, a, couleur, ep, couleur if plein else None)]


def _cercle(pe, ux, uy, taille, ep, plein, couleur, source=False):
    """circle (Shapes.js, circleMarker) : cercle de rayon taille + ep, à une épaisseur de l'extrémité."""
    rayon = taille + ep     # la source réaffecte « size » avant de s'en servir
    centre = (pe[0] - ux * (rayon + ep), pe[1] - uy * (rayon + ep))
    fin = (pe[0] - ux * (2 * rayon + ep), pe[1] - uy * (2 * rayon + ep))
    return fin, [_disque(centre, rayon, couleur, ep, couleur if plein else None)]


def _cercle_plus(pe, ux, uy, taille, ep, plein, couleur, source=False):
    """circlePlus (Shapes.js) : le cercle de `circle`, puis une croix inscrite."""
    fin, formes = _cercle(pe, ux, uy, taille, ep, plein, couleur)
    n = taille + 2 * ep
    croix = _polylignes(_repere(pe, ux, uy), [[(ep, 0), (2 * n - ep, 0)], [(n, n - ep), (n, ep - n)]])
    return fin, [*formes, _trace(croix, couleur, ep)]


def _demi_cercle(pe, ux, uy, taille, ep, plein, couleur, source=False):
    """halfCircle (Shapes.js) : deux quadratiques ouvertes vers l'extrémité ; le trait s'arrête au fond."""
    nx, ny = ux * (taille + ep + 1), uy * (taille + ep + 1)
    point = _repere(pe, nx, ny)
    cmds = [('M', *point(0, 1)), ('Q', *point(1, 1), *point(1, 0)), ('Q', *point(1, -1), *point(0, -1))]
    return point(1, 0), [_trace(cmds, couleur, ep)]


def _cercle_recule(pe, ux, uy, taille, ep, couleur, fond, raccourcir: bool):
    """Commun à manyOptional, ERzeroToMany et ERzeroToOne : repère n = u·(taille + ep + 1), cercle
    à 1,5 n de l'extrémité, et fin du trait de l'arête juste derrière ce cercle si elle est raccourcie."""
    nx, ny = ux * (taille + ep + 1), uy * (taille + ep + 1)
    point = _repere(pe, nx, ny)
    fin = (pe[0] - (2 * nx - ux * ep / 2), pe[1] - (2 * ny - uy * ep / 2)) if raccourcir else pe
    return point, fin, _disque(point(1.5), taille / 2, couleur, ep, fond)


def _plusieurs_facultatif(pe, ux, uy, taille, ep, plein, couleur, source=False):
    """manyOptional (mxMarker.js) : cercle, segment jusqu'à l'extrémité et patte d'oie."""
    point, fin, cercle = _cercle_recule(pe, ux, uy, taille, ep, couleur, couleur if plein else None, True)
    patte = _polylignes(point, [[(0, 0), (1, 0)], [(0, -0.5), (1, 0), (0, 0.5)]])
    return fin, [cercle, _trace(patte, couleur, ep)]


def _zero(lignes, segment_creux):
    """ERzeroToMany et ERzeroToOne (mxER.js) : cercle, puis traits.

    Plein, le cercle est blanc et masque le trait de l'arête, qui n'est pas raccourci. Creux,
    le trait s'arrête derrière le cercle et `segment_creux` (recul de son origine, en n, et
    en épaisseurs de trait) le prolonge du cercle à l'extrémité.
    """
    def construire(pe, ux, uy, taille, ep, plein, couleur, source=False):
        point, fin, cercle = _cercle_recule(pe, ux, uy, taille, ep, couleur, BLANC if plein else None, not plein)
        cmds = _polylignes(point, lignes)
        if not plein:
            en_n, en_ep = segment_creux
            origine = point(en_n)
            cmds += [('M', origine[0] - ux * ep * en_ep, origine[1] - uy * ep * en_ep), ('L', *pe)]
        return fin, [cercle, _trace(cmds, couleur, ep)]
    return construire


_ZERO_OU_UN = _zero([[(0.5, 0.5), (0.5, -0.5)]], (1, 0.5))


def _a_disque(lignes, rempli: bool):
    """Marqueurs SysML (mxSysML.js) : traits éventuels, puis disque de diamètre `taille` à n / 2.

    Le disque est rempli de la couleur du trait (sysMLLost, sysMLFound) ou laissé creux, quel
    que soit `plein`. sysMLReqInt le remplit de la couleur de fond de l'arête, que cette
    interface ne reçoit pas : il reste creux, ce qui est le cas par défaut de la source (« none »).
    """
    def construire(pe, ux, uy, taille, ep, plein, couleur, source=False):
        point = _repere(pe, ux * (taille + ep + 1), uy * (taille + ep + 1))
        traits = [_trace(_polylignes(point, lignes), couleur, ep)] if lignes else []
        return pe, [*traits, _disque(point(0.5), taille / 2, couleur, ep, couleur if rempli else None)]
    return construire


def _interface_fournie(pe, ux, uy, taille, ep, plein, couleur, source=False):
    """sysMLProvInt (mxSysML.js) : arc ouvert de rayon taille / 2 ; même réserve de fond que sysMLReqInt."""
    point = _repere(pe, ux * (taille + ep + 1), uy * (taille + ep + 1))
    debut, fin = point(0, 0.5), point(0, -0.5)
    return pe, [_trace([('M', *debut), *arc_en_courbes(*debut, taille / 2, taille / 2, 0, 0, 1, *fin)], couleur, ep)]


_BARRE, _BARRE_RECULEE = [(0.5, 0.5), (0.5, -0.5)], [(1, 0.5), (1, -0.5)]
_PATTE_D_OIE = [(0, -0.5), (1, 0), (0, 0.5)]
_OBLIQUE = [(0.5, 0.5), (1.5, -0.5)]

MARQUEURS = {
    # mxMarker.js
    'classic': _pointe(2, True), 'classicThin': _pointe(3, True),
    'block': _pointe(2, False), 'blockThin': _pointe(3, False),
    'open': _ouverte(2), 'openThin': _ouverte(3), 'oval': _ovale,
    'baseDash': _traits([(0, 0.5), (0, -0.5)]),
    'doubleBlock': _polygone([[(0, 0), (1, 0.5), (1, -0.5)], [(1, 0), (2, 0.5), (2, -0.5)]],
                             arret=2, recul=RECUL_POINTE),
    'diamond': _losange(RECUL_LOSANGE, FINESSE_LOSANGE),
    'diamondThin': _losange(RECUL_LOSANGE_FIN, FINESSE_LOSANGE_FIN),
    'manyOptional': _plusieurs_facultatif,
    # Shapes.js
    'dash': _traits(_OBLIQUE),
    'box': _polygone([[(0, 0.5), (0, -0.5), (1, -0.5), (1, 0.5)]], arret=1, marge=1),
    'cross': _traits(_OBLIQUE, [(0.5, -0.5), (1.5, 0.5)]),
    'circle': _cercle, 'circlePlus': _cercle_plus, 'halfCircle': _demi_cercle,
    'async': _polygone([[(0, 0), (1, -0.5), (1, 0)]], arret=1, recul=RECUL_POINTE,
                       depart=[[(0, 0), (1, 0.5), (1, 0)]]),
    'openAsync': _polygone([[(0, 0), (1, -0.5)]], ferme=False, depart=[[(0, 0), (1, 0.5)]]),
    'mermaidExtension': _polygone([[(0, 0), (1, 1 / FINESSE_MERMAID), (1, -1 / FINESSE_MERMAID)]], arret=1),
    'mermaidDiamond': _polygone([[(0, 0), (0.5, 1 / FINESSE_MERMAID), (1, 0), (0.5, -1 / FINESSE_MERMAID)]],
                                arret=1),
    # shapes/er/mxER.js
    'ERone': _traits(_BARRE), 'ERmandOne': _traits(_BARRE, _BARRE_RECULEE),
    'ERmany': _traits(_PATTE_D_OIE), 'ERoneToMany': _traits(_BARRE_RECULEE, _PATTE_D_OIE),
    'ERzeroToMany': _zero([_PATTE_D_OIE], (1, 0)), 'ERzeroToOne': _ZERO_OU_UN,
    # shapes/mxSysML.js
    'sysMLPackCont': _a_disque([_BARRE], False), 'sysMLReqInt': _a_disque([], False),
    'sysMLProvInt': _interface_fournie,
    'sysMLx': _traits([(0.5, 0.5), (-0.5, -0.5)], [(-0.5, 0.5), (0.5, -0.5)]),
    'sysMLLost': _a_disque([[(1.5, 0.5), (0.5, 0), (1.5, -0.5)]], True), 'sysMLFound': _a_disque([], True),
}


def creer_marqueur(nom, pe, ux, uy, taille, ep, plein, couleur, source: bool = False):
    """(point où le trait de l'arête doit s'arrêter, [formes de scène]) ; None si le marqueur est inconnu.

    `source` : vrai pour l'extrémité de départ ; seuls async et openAsync en dépendent.
    """
    construire = MARQUEURS.get(nom)
    return construire(pe, ux, uy, taille, ep, plein, couleur, source) if construire else None

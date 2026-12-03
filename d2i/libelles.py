# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Libellés : ancrage selon les règles de draw.io, puis mise en page.

L'ancre (x, y) et la largeur de césure reproduisent mxText / mxSvgCanvas2D : ce
sont elles qui deviennent `margin-left`, `padding-top` et `width` dans le SVG.
"""
from __future__ import annotations

from .scene import (Bloc, Fragment, Libelle, Ligne, Police, appliquer, arrondi, part_alignement, part_verticale,
                    quart_antihoraire, rotation_autour, transposee)
from .styles import famille_sure
from .texte import (INTERLIGNE, composer, lignes_logiques, lire_html, placer, sauts_en_html,
                    texte_avec_sauts, texte_de_repli, xhtml)
from .zones_libelle import zone_libelle

ESPACEMENT = 2          # marge intérieure par défaut (style « spacing »)
RETRAIT_HAUT = 5        # mxText.baseSpacingTop dans draw.io
RETRAIT_BAS = 1         # mxText.baseSpacingBottom dans draw.io
MARGE_HTML = 2          # mxSvgCanvas2D.foreignObjectPadding : jeu ajouté à la largeur du texte
TAILLE_TEXTE = 12       # mxConstants.DEFAULT_FONTSIZE
DEBORDS = ('hidden', 'fill', 'width', 'block')      # valeurs du style « overflow »
PLEINE_ZONE = ('fill', 'width', 'block')            # modes où le texte occupe la largeur de la zone


def _police(s) -> tuple:
    bits = int(s.nb('fontStyle', 0))
    taille = s.nb('fontSize', TAILLE_TEXTE)
    # Une taille négative n'est pas du CSS valable : le navigateur garde la taille par défaut.
    police = Police(famille_sure(s.get('fontFamily')), taille if taille >= 0 else TAILLE_TEXTE,
                    bool(bits & 1), bool(bits & 2))
    return police, bool(bits & 4)


def _libelle(s, texte: str, x, y, align, valign, largeur, cesure, rotation=0.0, debord=None, hauteur=0.0):
    """Libellé ancré en (x, y) ; conteneur et décalages suivent mxSvgCanvas2D.createCss."""
    if not texte.strip():
        return None
    police, souligne = _police(s)
    large = largeur + MARGE_HTML
    if cesure or debord in ('hidden', 'fill'):
        conteneur = arrondi(large)
    else:
        conteneur = arrondi(largeur) if debord else None
    lib = Libelle(x=x, y=y, align=align, valign=valign, police=police, souligne=souligne,
                  couleur=s.couleur('fontColor', '#000000') or '#000000',
                  largeur_css=conteneur, sans_cesure=not cesure, largeur_texte=largeur, hauteur=hauteur, debord=debord,
                  dx_css=-part_alignement(align) * large if conteneur is not None else 0.0,
                  dy_css=-part_verticale(valign) * hauteur if debord == 'fill' else 0.0,
                  fond=s.couleur('labelBackgroundColor'), bordure=s.couleur('labelBorderColor'), rotation=rotation,
                  opacite=s.nb('textOpacity', 100) / 100)
    if s.vrai('html'):
        arbre = lire_html(sauts_en_html(texte))
        lib.html = xhtml(arbre)
        lib.repli = texte_de_repli(texte_avec_sauts(arbre), largeur, police.taille)
    else:
        lib.lignes_brutes = texte.split('\n')
    return lib


def _marges(s) -> tuple:
    """Marges intérieures gauche, droite, haut et bas du texte."""
    esp = s.nb('spacing', ESPACEMENT)
    return (esp + s.nb('spacingLeft'), esp + s.nb('spacingRight'), esp + s.nb('spacingTop'), esp + s.nb('spacingBottom'))


def _ancre(s, zone: tuple, align: str, valign: str, retraits: bool = True) -> tuple:
    """Point d'ancrage du texte dans sa zone, marges comprises (mxText.getSpacing)."""
    x, y, l, h = zone
    gauche, droite, haut, bas = _marges(s)
    x += part_alignement(align) * l + {'left': gauche, 'right': -droite}.get(align, (gauche - droite) / 2)
    y += (part_verticale(valign) * h
          + {'top': haut + RETRAIT_HAUT * retraits, 'bottom': -bas - RETRAIT_BAS * retraits}.get(valign, (haut - bas) / 2))
    return x, y


def libelle_sommet(c, texte: str) -> Libelle | None:
    """Libellé d'un sommet, ancré comme mxCellRenderer.getLabelBounds le calcule."""
    s = c.style
    bx, by, bl, bh = c.boite
    centre = (bx + bl / 2, by + bh / 2)             # pivot des rotations : le centre de la cellule
    align, valign = s.get('align', 'center'), s.get('verticalAlign', 'middle')
    hpos, vpos = s.get('labelPosition', 'center'), s.get('verticalLabelPosition', 'middle')
    impose = s.nb('labelWidth') if 'labelWidth' in s else None
    dx = {'left': -(bl if impose is None else impose), 'right': bl}.get(hpos, 0.0)
    if hpos == 'center' and impose is not None:
        dx = -(impose - bl) * part_alignement(align)
    dy = {'top': -bh, 'bottom': bh}.get(vpos, 0.0)
    vertical = not s.vrai('horizontal', True)
    if vertical:                # le texte se met en page dans la boîte transposée
        dx, dy = dy, dx
    zone = (bx + dx, by + dy, max(1.0, bl), max(1.0, bh))
    if vertical:
        zone = transposee(zone)
    if hpos == 'center' and vpos == 'middle':       # la forme peut loger son libellé ailleurs
        zone = zone_libelle(s, zone, vertical)
    if impose is not None:
        zone = (zone[0], zone[1], impose, zone[3])
    debord = s.get('overflow') if s.get('overflow') in DEBORDS else None
    espace = s.get('blockSpacing') == '1'
    if debord in PLEINE_ZONE and not (debord == 'block' and espace):
        # Le texte occupe la zone entière, sans marges (mxCellRenderer.legacySpacing).
        x, y = zone[0] + part_alignement(align) * zone[2], zone[1] + part_verticale(valign) * zone[3]
        largeur, hauteur = zone[2], zone[3]
    else:
        x, y = _ancre(s, zone, align, valign, not espace)
        gauche, droite, haut, bas = _marges(s)
        largeur = max(0.0, zone[2] - (gauche + droite if hpos == 'center' and impose is None else 0.0))
        hauteur = max(0.0, zone[3] - (haut + bas if vpos == 'middle' else 0.0))
    rotation = s.nb('rotation') + (-90.0 if vertical else 0.0)
    if rotation == -90:         # quart de tour : calcul exact, sans arrondi trigonométrique
        x, y = quart_antihoraire((x, y), centre)
    elif rotation:
        x, y = appliquer(rotation_autour(rotation, *centre), (x, y))
    return _libelle(s, texte, x, y, align, valign, largeur, s.get('whiteSpace') == 'wrap', rotation, debord, hauteur)


def libelle_arete(c, texte: str, point: tuple) -> Libelle | None:
    """Libellé d'une arête : ancré sur son point, coupé seulement si sa géométrie fixe une largeur."""
    s = c.style
    align, valign = s.get('align', 'center'), s.get('verticalAlign', 'middle')
    largeur = max(0.0, c.geo.l) if c.geo is not None else 0.0
    x, y = _ancre(s, (point[0], point[1], 0.0, 0.0), align, valign)
    cesure = s.get('whiteSpace') == 'wrap' and largeur > 0
    return _libelle(s, texte, x, y, align, valign, largeur, cesure, 0.0 if s.vrai('horizontal', True) else -90.0)


def lignes_de_base(lib: Libelle) -> list:
    """Texte brut : (ligne, ordonnée de sa ligne de base), d'après mxSvgCanvas2D.plainText."""
    taille = lib.police.taille
    pas = arrondi(taille * INTERLIGNE)
    hauteur = taille + (len(lib.lignes_brutes) - 1) * pas
    base = lib.y + taille - 1 - {'middle': hauteur / 2, 'bottom': hauteur + 1}.get(lib.valign, 0.0)
    return [(texte, base + i * pas) for i, texte in enumerate(lib.lignes_brutes)]


def _brut(lib: Libelle, mesureur) -> Bloc:
    """Mise en page d'un libellé en texte brut."""
    asc, desc = mesureur.metriques(lib.police)
    part = part_alignement(lib.align)
    lignes = []
    for texte, base in lignes_de_base(lib):
        largeur = mesureur.largeur(texte, lib.police)
        x = lib.x - part * largeur
        fragments = [Fragment(x, texte, lib.police, lib.couleur, lib.souligne, largeur)] if texte.strip() else []
        lignes.append(Ligne(fragments, largeur, asc, desc, base))
    largeur = max(l.largeur for l in lignes)
    haut = lignes[0].base - asc
    return Bloc(lignes, largeur, lignes[-1].base + desc - haut, lib.x - part * largeur, haut)


def mettre_en_page(lib: Libelle, mesureur) -> None:
    """Calcule `lib.bloc` : la position de chaque fragment, dans le repère non tourné."""
    if lib.html is None:
        lib.bloc = _brut(lib, mesureur)
        return
    logiques = lignes_logiques(lire_html(lib.html), lib.police, lib.couleur, lib.souligne)
    # Le conteneur flex de draw.io fait 1 px de côté sans césure, `largeur_css` de large avec ;
    # il aligne une boîte, qui contient le bloc de texte (mxSvgCanvas2D.createCss).
    conteneur = lib.largeur_css if lib.largeur_css is not None else 1
    pleine = lib.debord in PLEINE_ZONE
    large = arrondi(lib.largeur_texte) if pleine else conteneur
    bloc = composer(logiques, lib.police, large if lib.cesure else None, mesureur)
    plafond = arrondi(lib.hauteur)
    if pleine:
        l_boite = large
    else:
        l_boite = min(bloc.largeur, conteneur) if lib.debord == 'hidden' else bloc.largeur
    if lib.debord == 'fill':
        h_boite = h_conteneur = plafond
    else:
        plafonne = (lib.debord == 'hidden' or (lib.debord == 'width' and lib.hauteur > 0)
                    or (lib.debord == 'block' and lib.valign == 'middle'))
        h_boite, h_conteneur = (min(bloc.hauteur, plafond) if plafonne else bloc.hauteur), 1
    part = part_alignement(lib.align)
    x_boite = lib.marge_gauche + part * (conteneur - l_boite)
    y_boite = lib.haut + part_verticale(lib.valign) * (h_conteneur - h_boite)
    placer(bloc, lib.align, x_boite + part * (l_boite if pleine else bloc.largeur), y_boite)
    if lib.debord:              # l'emprise du bloc est celle de sa boîte (fond, cadrage)
        bloc.x, bloc.largeur = x_boite, l_boite
        if lib.debord != 'block':
            bloc.hauteur = h_boite
            lib.rognure = (x_boite, y_boite, x_boite + l_boite, y_boite + h_boite)
    lib.bloc = bloc

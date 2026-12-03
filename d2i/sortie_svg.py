# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Écriture de la scène en SVG (bibliothèque standard seule), à la manière de mxSvgCanvas2D.

Deux modes de texte :
- « drawio » : libellés en HTML dans un <foreignObject>, avec un <text> de secours,
  exactement comme l'export de draw.io (rendu fidèle dans un navigateur) ;
- « natif » : libellés mis en page ici et écrits en <text>/<tspan>, lisibles par
  tout outil SVG (Inkscape, convertisseurs…). Ce mode demande Pillow pour mesurer.
Deux thèmes : « adaptatif » (couleurs light-dark() de draw.io, le SVG suit le thème
de l'afficheur) ou « clair » (couleurs claires seules).
"""
from __future__ import annotations

import base64
import re
from xml.sax.saxutils import escape, quoteattr

from .libelles import lignes_de_base
from .scene import AXES_DEGRADE, Couleur, Forme, Groupe, ImageScene, Libelle, Transformation, arrondi, nombre, texte_d
from .styles import FOND_DEFAUT, OMBRE_DECALAGE, OMBRE_OPACITE, OMBRE_RAYON

EXTENSIBILITE = 'http://www.w3.org/TR/SVG11/feature#Extensibility'
_FLEX = {'left': 'flex-start', 'right': 'flex-end', 'top': 'flex-start', 'bottom': 'flex-end'}
_ANCRE = {'left': None, 'right': 'end'}
_HEXA = re.compile(r'#([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2})$')


def _attrs(**paires) -> str:
    """Attributs XML ; une valeur None est omise, « _ » devient « - »."""
    return ''.join(f' {k.rstrip("_").replace("_", "-")}={quoteattr(str(v))}'
                   for k, v in paires.items() if v is not None)


def _rvb(couleur: str) -> str:
    """« #rrggbb » → « rgb(r, g, b) » : la forme qu'un navigateur écrit dans un attribut style."""
    m = _HEXA.match(couleur)
    return 'rgb(%d, %d, %d)' % tuple(int(v, 16) for v in m.groups()) if m else couleur


def _transformation(t: Transformation | None) -> str | None:
    """Attribut transform, composé comme mxSvgCanvas2D.rotate."""
    if t is None:
        return None
    texte = ''
    if t.retourne_h != t.retourne_v:
        tx, sx = (t.cx, -1) if t.retourne_h else (0, 1)
        ty, sy = (t.cy, -1) if t.retourne_v else (0, 1)
        texte = (f'translate({nombre(tx)},{nombre(ty)})scale({sx},{sy})'
                 f'translate({nombre(-tx)},{nombre(-ty)})')
    angle = t.angle_ecrit()
    if angle:
        texte += f'rotate({nombre(angle)},{nombre(t.cx)},{nombre(t.cy)})'
    return texte or None


class _Ecrivain:
    def __init__(self, natif: bool, adaptatif: bool):
        self.natif, self.adaptatif = natif, adaptatif
        self.sortie, self.degrades = [], {}

    # ── couleurs ───────────────────────────────────────────────────────────
    def css(self, couleur, brut: bool = False) -> str:
        """Valeur CSS d'une couleur ; adaptative, elle devient un light-dark()."""
        sombre = getattr(couleur, 'sombre', None) if self.adaptatif else None
        if sombre is None:
            return str(couleur) if brut else _rvb(couleur)
        if brut or 'var(' in sombre:        # un var() empêche le navigateur de normaliser la valeur
            return f'light-dark({couleur}, {sombre})'
        return f'light-dark({_rvb(couleur)}, {_rvb(sombre)})'

    def remplissage(self, couleur) -> str:
        """Attribut fill, doublé du style qui porte la variante sombre."""
        return _attrs(fill=couleur, style=f'fill: {self.css(couleur)};' if self.adaptatif else None)

    def ombre(self) -> str:
        a, (dx, dy) = nombre(OMBRE_OPACITE), OMBRE_DECALAGE
        couleur = f'light-dark(rgba(0, 0, 0, {a}), rgba(237, 237, 237, {a}))' if self.adaptatif else f'rgba(0, 0, 0, {a})'
        return f'filter: drop-shadow({couleur} {nombre(dx)}px {nombre(dy)}px {nombre(OMBRE_RAYON)}px);'

    # ── formes ─────────────────────────────────────────────────────────────
    def degrade(self, f: Forme) -> str:
        """Référence url(#…) du dégradé de la forme, déclaré une seule fois dans <defs>."""
        d, balise = f.degrade, 'linearGradient'
        (p0, c0, a0), (p1, c1, a1) = d.arrets[0], d.arrets[-1]
        if d.direction in AXES_DEGRADE or d.direction == 'radial':
            # Même identifiant et mêmes attributs que mxSvgCanvas2D (createGradientId, createSvgGradient).
            debut, fin = f'{self.css(c0, True).lower()}-{nombre(a0)}', f'{self.css(c1, True).lower()}-{nombre(a1)}'
            if d.direction in ('north', 'west'):
                debut, fin = fin, debut
            lettre = {'east': 'e', 'west': 'e', 'radial': 'r'}.get(d.direction, 's')
            ident = re.sub(r'^[^a-zA-Z]+|[^\w:.-]+', '_', f'mx-gradient-{debut}-{fin}-{lettre}') + '-0'
            axe = AXES_DEGRADE.get(d.direction, (0, 0, 0, 0))
            geometrie = _attrs(**{k: f'{v * 100}%' for k, v in zip(('x1', 'y1', 'x2', 'y2'), axe)})
            if d.direction == 'radial':
                balise = 'radialGradient'
        else:
            ident = f'degrade-{len(self.degrades)}'
            geometrie = _attrs(x1=nombre(d.x1), y1=nombre(d.y1), x2=nombre(d.x2), y2=nombre(d.y2), gradientUnits='userSpaceOnUse')
        if ident not in self.degrades:
            arrets = ''.join(
                f'<stop{_attrs(offset=f"{nombre(p * 100)}%", stop_color=c)}'
                f'{_attrs(style=f"stop-color: {self.css(c)}; stop-opacity: {nombre(a)};", stop_opacity=nombre(a))}/>'
                for p, c, a in d.arrets)
            self.degrades[ident] = f'<{balise}{geometrie}{_attrs(id=ident)}>{arrets}</{balise}>'
        return f'url(#{ident})'

    def peinture(self, f: Forme) -> str:
        fond = self.degrade(f) if f.degrade else (f.fond or 'none')
        style = None
        if self.adaptatif:      # draw.io double toujours les attributs d'un style, seul à porter les light-dark()
            style = ' '.join(f'{cle}: {self.css(c)};' for cle, c in (('fill', None if f.degrade else f.fond), ('stroke', f.trait)) if c) or None
        return _attrs(
            fill=fond, fill_opacity=nombre(f.opacite_fond) if fond != 'none' and f.opacite_fond < 1 else None,
            stroke=f.trait or 'none',
            stroke_opacity=nombre(f.opacite_trait) if f.trait and f.opacite_trait < 1 else None,
            stroke_width=nombre(f.epaisseur) if f.trait and f.epaisseur != 1 else None,
            stroke_linejoin=f.jointure if f.trait and f.jointure != 'miter' else None,
            stroke_linecap=f.bout if f.trait and f.bout != 'butt' else None,
            stroke_miterlimit='10' if f.nature == 'chemin' else None,
            stroke_dasharray=' '.join(nombre(v) for v in f.tirets) if f.trait and f.tirets else None,
            transform=_transformation(f.transformation), pointer_events=f.evenements, style=style)

    def forme(self, f: Forme) -> str:
        if f.nature == 'rect':
            x, y, l, h, r = f.params
            rayon = nombre(r) if r else None
            geometrie = _attrs(x=nombre(x), y=nombre(y), width=nombre(l), height=nombre(h), rx=rayon, ry=rayon)
            return f'<rect{geometrie}{self.peinture(f)}/>'
        if f.nature == 'ellipse':
            cx, cy, rx, ry = f.params
            return f'<ellipse{_attrs(cx=nombre(cx), cy=nombre(cy), rx=nombre(rx), ry=nombre(ry))}{self.peinture(f)}/>'
        return f'<path{_attrs(d=texte_d(f.cmds))}{self.peinture(f)}/>'

    def image(self, e: ImageScene) -> str:
        return (f'<image{_attrs(x=nombre(e.x), y=nombre(e.y), width=nombre(e.l), height=nombre(e.h))}'
                f' xlink:href={quoteattr(uri_image(e))}'
                f'{_attrs(preserveAspectRatio=None if e.proportions else "none", transform=_transformation(e.transformation))}'
                f'{_attrs(opacity=nombre(e.opacite) if e.opacite < 1 else None)}/>')

    # ── libellés ───────────────────────────────────────────────────────────
    def libelle_html(self, lib: Libelle) -> str:
        """Structure de draw.io : conteneur flex, boîte d'alignement, bloc de texte."""
        p = lib.police
        couleur = self.css(lib.couleur, True)
        haut, large = arrondi(lib.hauteur), arrondi(lib.largeur_texte)
        flex = (f'display: flex; align-items: unsafe {_FLEX.get(lib.valign, "center")}; '
                f'justify-content: unsafe {_FLEX.get(lib.align, "center")}; '
                f'width: {lib.largeur_css if lib.largeur_css is not None else 1}px; '
                f'height: {haut if lib.debord == "fill" else 1}px; '
                f'padding-top: {lib.haut}px; margin-left: {lib.marge_gauche}px;')
        fond = f'background-color: {self.css(lib.fond, True)}; ' if lib.fond else ''
        cadre = f'border: 1px solid {self.css(lib.bordure, True)}; ' if lib.bordure else ''
        plafond = f'max-height: {haut}px; '
        # Règles de la boîte et du bloc selon le débordement (mxSvgCanvas2D.createCss).
        regles, pleines = {
            'hidden': (plafond + 'overflow: hidden; ', ''),
            'fill': (f'width: {large}px; height: {haut}px; {fond}{cadre}overflow: hidden; ', 'width: 100%; height: 100%; '),
            'width': (f'width: {large}px; {plafond if lib.hauteur > 0 else ""}{fond}{cadre}overflow: hidden; ', 'width: 100%; '),
            'block': (f'width: {large}px; {plafond if lib.valign == "middle" else ""}', 'width: 100%; '),
        }.get(lib.debord, ('', ''))
        sur_bloc = '' if lib.debord in ('fill', 'width') else fond + cadre
        boite = (f'box-sizing: border-box; font-size: 0; text-align: {lib.align}; {regles}color: {lib.couleur}; {fond}'
                 + (f'border-color: {lib.bordure}; ' if lib.bordure else ''))
        bloc = (f'display: inline-block; font-size: {nombre(p.taille)}px; font-family: {_famille_css(p.famille)}; '
                f'color: {couleur}; line-height: 1.2; pointer-events: all; '
                + ('font-weight: bold; ' if p.gras else '') + ('font-style: italic; ' if p.italique else '')
                + ('text-decoration: underline; ' if lib.souligne else '') + pleines + sur_bloc
                + ('white-space: normal; word-wrap: normal; ' if lib.cesure else 'white-space: nowrap; '))
        dy = {'top': 1.0, 'bottom': 0.0}.get(lib.valign, 0.3)
        secours = (f'<text{_attrs(x=arrondi(lib.x), y=arrondi(lib.y + dy * p.taille), fill=couleur)}'
                   f'{_police_svg(p, lib.souligne)}{_attrs(text_anchor=_ANCRE.get(lib.align, "middle"))}>'
                   f'{escape(lib.repli)}</text>')
        return (f'<g{_opacite(lib)}><g{_rotation(lib)}><switch>'
                f'<foreignObject style="overflow: visible; text-align: left;" pointer-events="none" '
                f'width="100%" height="100%" requiredFeatures="{EXTENSIBILITE}">'
                f'<div xmlns="http://www.w3.org/1999/xhtml" style={quoteattr(flex)}>'
                f'<div style={quoteattr(boite)}><div style={quoteattr(bloc)}>{lib.html}</div></div></div>'
                f'</foreignObject>{secours}</switch></g></g>')

    def libelle_brut(self, lib: Libelle) -> str:
        """Texte brut : un <text> par ligne, comme mxSvgCanvas2D.plainText."""
        lignes = ''.join(f'<text{_attrs(x=nombre(lib.x), y=nombre(base))}>{escape(texte)}</text>'
                         for texte, base in lignes_de_base(lib) if texte.strip())
        return (f'<g{_opacite(lib)}><g{self.remplissage(lib.couleur)}{_police_svg(lib.police, lib.souligne)}'
                f'{_attrs(text_anchor=_ANCRE.get(lib.align, "middle"))}{_rotation(lib)}>{lignes}</g></g>')

    def libelle_natif(self, lib: Libelle) -> str:
        """Libellé mis en page ici : un <tspan> par fragment, positions absolues."""
        b = lib.bloc
        if b is None:
            raise RuntimeError('le mode de texte « natif » demande Pillow pour mesurer les libellés')
        fond = ''
        if (lib.fond or lib.bordure) and b.lignes:
            fond = (f'<rect{_attrs(x=nombre(b.x), y=nombre(b.y), width=nombre(b.largeur), height=nombre(b.hauteur))}'
                    f'{self.remplissage(lib.fond) if lib.fond else _attrs(fill="none")}'
                    f'{_attrs(stroke=lib.bordure)}/>')
        morceaux = ''.join(
            f'<tspan{_attrs(x=nombre(f.x), y=nombre(l.base))}{self.remplissage(f.couleur)}{_police_svg(f.police, f.souligne)}'
            f' xml:space="preserve">{escape(f.texte)}</tspan>'
            for l in b.lignes for f in l.fragments)
        texte = f'<text>{morceaux}</text>'
        if lib.rognure:         # un <svg> imbriqué coupe ce qui dépasse de sa fenêtre
            x0, y0, x1, y1 = lib.rognure
            fenetre = ' '.join(nombre(v) for v in (x0, y0, x1 - x0, y1 - y0))
            texte = (f'<svg{_attrs(x=nombre(x0), y=nombre(y0), width=nombre(x1 - x0), height=nombre(y1 - y0))}'
                     f' viewBox="{fenetre}">{texte}</svg>')
        return f'<g{_rotation(lib)}{_opacite(lib)}>{fond}{texte}</g>'

    # ── parcours ───────────────────────────────────────────────────────────
    def elements(self, elements: list) -> None:
        sortie = self.sortie
        for e in elements:
            if isinstance(e, Groupe):
                sortie.append(f'<g{_attrs(data_cell_id=e.id, style=self.ombre() if e.ombre else None)}>')
                enfants = [x for x in e.elements if isinstance(x, Groupe) and x.id is not None]
                propres = [x for x in e.elements if not (isinstance(x, Groupe) and x.id is not None)]
                if e.lien:
                    # Le lien porte sur la cellule seule ; sans forme visible, une zone invisible reste cliquable.
                    sortie.append(f'<a xlink:href={quoteattr(e.lien)} target="_blank">')
                    if e.zone and not any(isinstance(x, (Forme, ImageScene)) or (isinstance(x, Groupe) and x.ombre)
                                          for x in propres):
                        x, y, l, h = e.zone
                        sortie.append(f'<rect{_attrs(x=nombre(x), y=nombre(y), width=nombre(l), height=nombre(h))}'
                                      ' fill="none" stroke="none" pointer-events="all"/>')
                self.elements(propres)
                if e.lien:
                    sortie.append('</a>')
                self.elements(enfants)
                sortie.append('</g>')
            elif isinstance(e, Forme):
                sortie.append(f'<g>{self.forme(e)}</g>')
            elif isinstance(e, ImageScene):
                sortie.append(f'<g>{self.image(e)}</g>')
            elif isinstance(e, Libelle):
                if self.natif:
                    sortie.append(self.libelle_natif(e))
                else:
                    sortie.append(self.libelle_brut(e) if e.html is None else self.libelle_html(e))


def uri_image(e: ImageScene) -> str:
    return f'data:{e.mime};base64,{base64.b64encode(e.donnees).decode("ascii")}'


def _famille_css(famille: str) -> str:
    return f'"{famille}"' if ' ' in famille else famille


def _rotation(lib: Libelle) -> str:
    if not lib.rotation:
        return ''
    return _attrs(transform=f'rotate({nombre(lib.rotation)} {nombre(lib.x)} {nombre(lib.y)})')


def _opacite(lib: Libelle) -> str:
    return _attrs(opacity=nombre(lib.opacite) if lib.opacite < 1 else None)


def _police_svg(police, souligne: bool) -> str:
    return _attrs(font_family=_famille_css(police.famille), font_size=f'{nombre(police.taille)}px',
                  font_weight='bold' if police.gras else None, font_style='italic' if police.italique else None,
                  text_decoration='underline' if souligne else None)


def texte_svg(scene, texte: str = 'drawio', theme: str = 'adaptatif') -> str:
    """Le SVG de la scène ; `texte` : « drawio » ou « natif » ; `theme` : « adaptatif » ou « clair »."""
    l, h = scene.largeur, scene.hauteur
    ecrivain = _Ecrivain(texte == 'natif', theme == 'adaptatif')
    ecrivain.elements([scene.racine])
    fond = Couleur(scene.fond) if scene.fond else FOND_DEFAUT
    page, fond_page = f'background: {fond};', ''
    if ecrivain.adaptatif:      # comme Graph.getSvg : couleur claire en attribut, couleur adaptative en style
        page += f' background-color: {ecrivain.css(fond, True)}; color-scheme: light dark;'
        fond_page = _attrs(style=f'fill: {ecrivain.css(fond)};')
    sortie = [
        '<?xml version="1.0" encoding="UTF-8"?>\n',
        f'<svg xmlns="http://www.w3.org/2000/svg"{_attrs(style=page)} xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'version="1.1" width="{l}px" height="{h}px" viewBox="-0.5 -0.5 {l} {h}">',
        f'<defs>{"".join(ecrivain.degrades.values())}</defs>' if ecrivain.degrades else '<defs/>',
        f'<rect{_attrs(fill=fond)} width="100%" height="100%" x="0" y="0"{fond_page}/>',
        *ecrivain.sortie, '</svg>\n']
    return ''.join(sortie)


def ecrire_svg(scene, chemin: str, texte: str = 'drawio', theme: str = 'adaptatif') -> None:
    with open(chemin, 'w', encoding='utf-8', newline='\n') as f:
        f.write(texte_svg(scene, texte, theme))

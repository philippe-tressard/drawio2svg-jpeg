# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Libellés HTML : lecture, assainissement et mise en page (césure, lignes)."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from html.parser import HTMLParser
from xml.sax.saxutils import escape, quoteattr

from .scene import Bloc, Fragment, Ligne, Police, part_alignement
from .styles import borner, couleur_sure, famille_sure

INTERLIGNE = 1.2                      # line-height des libellés draw.io
TAILLES_FONT = {1: 10, 2: 13, 3: 16, 4: 18, 5: 24, 6: 32, 7: 48}   # <font size=N>
VIDES = {'br', 'hr', 'img', 'wbr', 'input', 'meta', 'link'}
TITRES = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
BLOCS = TITRES | {'div', 'p', 'li', 'ul', 'ol', 'table', 'tr', 'blockquote', 'pre', 'center'}
# Liste blanche : tout le reste est déballé (balise) ou retiré (attribut).
AUTORISEES = BLOCS | {'b', 'strong', 'i', 'em', 'u', 's', 'strike', 'font', 'span', 'br', 'hr',
                      'sub', 'sup', 'a', 'td', 'th', 'tbody', 'thead', 'code', 'small', 'big'}
INTERDITES = {'script', 'style', 'iframe', 'object', 'embed', 'svg', 'math', 'template'}
ATTRIBUTS = {'style', 'face', 'size', 'color', 'align', 'href', 'colspan', 'rowspan'}
# Liste blanche : hors des fonctions de couleur et de calcul, aucune parenthèse. url(), image-set()
# et leurs pareilles feraient appeler une ressource externe à l'ouverture du SVG.
_FONCTION_CSS_SURE = re.compile(r'\b(?:rgb|rgba|hsl|hsla|light-dark|calc|var)\([^()]*\)', re.I)
_CSS_DANGEREUX = re.compile(r'[()@\\]|expression|javascript:|behavior', re.I)
_LIEN_SUR = re.compile(r'^(https?:|mailto:|#)', re.I)
_VALEUR_SIMPLE = re.compile(r"[\w ,.+%'-]{0,100}\Z")      # face, size, align, colspan, rowspan
PROFONDEUR_MAX = 120        # balises imbriquées suivies ; l'arbre se parcourt par récursion
_BLANCS = re.compile(r'[ \t\r\n\f]+')
_CESURE_TIRET = re.compile(r'(?<=[^\W\d_]-)(?=[^\W\d_])')   # coupe possible après un tiret


@dataclass
class Noeud:
    balise: str
    attrs: dict
    enfants: list


class _Lecteur(HTMLParser):
    """Construit un arbre tolérant (balises mal fermées acceptées)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.racine = Noeud('', {}, [])
        self.pile = [self.racine]

    def handle_starttag(self, tag, attrs):
        n = Noeud(tag, {k: (v or '') for k, v in attrs}, [])
        self.pile[-1].enfants.append(n)
        # Au-delà de la profondeur admise, les balises se posent à plat (un navigateur fait de même, plus loin).
        if tag not in VIDES and len(self.pile) <= PROFONDEUR_MAX:
            self.pile.append(n)

    def handle_endtag(self, tag):
        for i in range(len(self.pile) - 1, 0, -1):
            if self.pile[i].balise == tag:
                del self.pile[i:]
                break

    def handle_data(self, data):
        self.pile[-1].enfants.append(data)


def lire_html(html: str) -> Noeud:
    lecteur = _Lecteur()
    lecteur.feed(html)
    lecteur.close()
    return lecteur.racine


def sauts_en_html(texte: str) -> str:
    """Sauts de ligne d'un libellé HTML, comme mxText : <br>, et une ligne vide par saut final."""
    corps = texte.rstrip('\n')
    return corps.replace('\n', '<br>') + '<div><br></div>' * (len(texte) - len(corps))


def lien_sur(url: str | None) -> bool:
    """Seuls http(s), mailto et les ancres sont repris dans la sortie."""
    return bool(url) and bool(_LIEN_SUR.match(url.strip()))


def _declaration_sure(declaration: str) -> bool:
    reste, precedent = declaration, None
    while precedent != reste:       # light-dark(rgb(…), rgb(…)) : de l'intérieur vers l'extérieur
        precedent, reste = reste, _FONCTION_CSS_SURE.sub('', reste)
    return not _CSS_DANGEREUX.search(reste)


def css_sur(style: str) -> str:
    """Attribut style réduit aux déclarations qui ne peuvent rien charger ; inchangé s'il est sain."""
    return ';'.join(d for d in style.split(';') if _declaration_sure(d))


def _attribut(nom: str, valeur: str) -> str | None:
    """Valeur de l'attribut reprise dans la sortie, None s'il est écarté."""
    if nom not in ATTRIBUTS:
        return None
    if nom == 'style':
        return css_sur(valeur)
    if nom == 'href':
        sur = lien_sur(valeur)
    elif nom == 'color':
        sur = couleur_sure(valeur)
    else:
        sur = _VALEUR_SIMPLE.match(valeur) is not None
    return valeur if sur else None


def xhtml(n) -> str:
    """Sérialise l'arbre en XHTML bien formé, réduit à la liste blanche."""
    if isinstance(n, str):
        return escape(n)
    if n.balise in INTERDITES:
        return ''
    interieur = ''.join(xhtml(e) for e in n.enfants)
    if n.balise not in AUTORISEES:
        return interieur
    repris = ((k, _attribut(k, v)) for k, v in n.attrs.items())
    attrs = ''.join(f' {k}={quoteattr(v)}' for k, v in repris if v is not None)
    if n.balise in VIDES:
        return f'<{n.balise}{attrs} />'
    return f'<{n.balise}{attrs}>{interieur}</{n.balise}>'


def texte_avec_sauts(n) -> str:
    """Texte seul, un saut de ligne par <br> et par limite de bloc."""
    if isinstance(n, str):
        return n
    if n.balise in INTERDITES:
        return ''
    if n.balise == 'br':
        return '\n'
    interieur = ''.join(texte_avec_sauts(e) for e in n.enfants)
    return f'\n{interieur}\n' if n.balise in BLOCS else interieur


def texte_de_repli(texte: str, largeur: float, taille: float) -> str:
    """Texte de secours de draw.io : début de la première ligne, puis « ... »."""
    limite = math.ceil(2 * largeur / taille) if taille > 0 else 0
    garde, i = [], 0
    while (limite == 0 or len(garde) < limite) and i < len(texte):
        if texte[i] in '\n\r':
            if garde:
                break
        else:
            garde.append(texte[i])
        i += 1
    if len(garde) < len(texte) and len(texte) - len(garde) > 1:
        return ''.join(garde).strip() + '...'
    return texte.strip()


# --- Segments stylés --------------------------------------------------------

@dataclass(frozen=True)
class Segment:
    texte: str
    police: Police
    couleur: str
    souligne: bool


def _taille_css(valeur: str, parente: float) -> float:
    m = re.match(r'\s*(\d+\.?\d*|\.\d+)\s*(px|pt|em|%)?', valeur)
    if not m:
        return parente
    v, unite = float(m.group(1)), m.group(2) or 'px'
    return borner({'px': v, 'pt': v * 4 / 3, 'em': v * parente, '%': v * parente / 100}[unite], parente)


def _famille(valeur: str) -> str:
    return famille_sure(valeur.split(',')[0])


def _etat(n: Noeud, parent: Segment) -> Segment:
    """Style hérité par le contenu de la balise (texte vide = simple porteur d'état)."""
    p, couleur, souligne = parent.police, parent.couleur, parent.souligne
    fam, taille, gras, ital = p.famille, p.taille, p.gras, p.italique
    b, a = n.balise, n.attrs
    gras = gras or b in ('b', 'strong') or b in TITRES
    ital = ital or b in ('i', 'em')
    souligne = souligne or b == 'u'
    if b == 'font':
        fam = _famille(a['face']) if a.get('face') else fam
        couleur = a['color'] if couleur_sure(a.get('color')) else couleur
        if a.get('size', '').lstrip('+-').isdigit():
            rang = int(a['size']) + (3 if a['size'][0] in '+-' else 0)
            taille = TAILLES_FONT[max(1, min(7, rang))]
    css = {k.strip().lower(): v.strip() for k, v in
           (d.split(':', 1) for d in a.get('style', '').split(';') if ':' in d)}
    if 'font-size' in css:
        taille = _taille_css(css['font-size'], taille)
    if 'font-family' in css:
        fam = _famille(css['font-family'])
    if couleur_sure(css.get('color')):
        couleur = css['color']
    if 'font-weight' in css:
        poids = css['font-weight']
        gras = poids in ('bold', 'bolder') or (poids.isdigit() and int(poids) >= 600)
    if 'font-style' in css:
        ital = css['font-style'] in ('italic', 'oblique')
    if 'underline' in css.get('text-decoration', ''):
        souligne = True
    return Segment('', Police(fam, taille, gras, ital), couleur, souligne)


class _Flux:
    """Accumule les lignes logiques (avant césure)."""

    def __init__(self):
        self.lignes, self.courante = [], []

    def texte(self, t: str, etat: Segment):
        t = _BLANCS.sub(' ', t)
        if t:
            self.courante.append(replace(etat, texte=t))

    def saut(self):
        self.lignes.append(self.courante)
        self.courante = []

    def bloc(self):
        if any(s.texte.strip(' ') for s in self.courante):
            self.saut()
        else:
            self.courante = []


def _parcourir(n, etat: Segment, flux: _Flux):
    if isinstance(n, str):
        flux.texte(n, etat)
        return
    if n.balise in INTERDITES:
        return
    if n.balise == 'br':
        flux.saut()
        return
    interieur = _etat(n, etat) if n.balise else etat
    if n.balise in BLOCS:
        flux.bloc()
    for e in n.enfants:
        _parcourir(e, interieur, flux)
    if n.balise in BLOCS:
        flux.bloc()


def lignes_logiques(arbre: Noeud, police: Police, couleur: str, souligne: bool) -> list:
    flux = _Flux()
    _parcourir(arbre, Segment('', police, couleur, souligne), flux)
    flux.bloc()         # un <br> final n'ajoute pas de ligne vide, comme dans un navigateur
    return flux.lignes


# --- Mise en page -----------------------------------------------------------

def _atomes(segments, mesureur) -> list:
    """Découpe une ligne logique en atomes insécables : (espace avant, [(texte, segment)])."""
    atomes, courant, espace = [], [], 0.0
    for seg in segments:
        for morceau in re.split(r'( +)', seg.texte):
            if not morceau:
                continue
            if morceau[0] == ' ':
                if courant:
                    atomes.append((espace, courant))
                    courant, espace = [], 0.0
                if atomes:              # les espaces de début de ligne sont perdus
                    espace = mesureur.largeur(' ', seg.police)
                continue
            for i, piece in enumerate(_CESURE_TIRET.split(morceau)):
                if i and courant:
                    atomes.append((espace, courant))
                    courant, espace = [], 0.0
                courant.append((piece, seg))
    if courant:
        atomes.append((espace, courant))
    return atomes


def _metriques(police: Police, mesureur) -> tuple:
    """(montée, descente) de la boîte de ligne d'une police, demi-interligne compris."""
    asc, desc = mesureur.metriques(police)
    demi = (INTERLIGNE * police.taille - (asc + desc)) / 2
    return asc + demi, desc + demi


def _ligne(atomes, base: Police, mesureur) -> Ligne:
    fragments, x = [], 0.0
    montee, descente = _metriques(base, mesureur)
    for espace, pieces in atomes:
        x += espace if fragments else 0.0
        for j, (texte, seg) in enumerate(pieces):
            largeur = mesureur.largeur(texte, seg.police)
            f = fragments[-1] if fragments else None
            if f and (f.police, f.couleur, f.souligne) == (seg.police, seg.couleur, seg.souligne):
                f.texte += (' ' if espace and j == 0 else '') + texte
                f.largeur = x + largeur - f.x
            else:
                fragments.append(Fragment(x, texte, seg.police, seg.couleur, seg.souligne, largeur))
                m, d = _metriques(seg.police, mesureur)
                montee, descente = max(montee, m), max(descente, d)
            x += largeur
    return Ligne(fragments, x, montee, descente)


def composer(logiques: list, base: Police, largeur_max: float | None, mesureur) -> Bloc:
    """Césure gloutonne aux espaces ; un mot trop long déborde sans être coupé."""
    lignes = []
    for segments in logiques:
        en_cours, largeur = [], 0.0
        for espace, pieces in _atomes(segments, mesureur):
            la = sum(mesureur.largeur(t, s.police) for t, s in pieces)
            if en_cours and largeur_max is not None and largeur + espace + la > largeur_max + 0.01:
                lignes.append(_ligne(en_cours, base, mesureur))
                en_cours, largeur = [], 0.0
            largeur += (espace if en_cours else 0.0) + la
            en_cours.append((espace, pieces))
        lignes.append(_ligne(en_cours, base, mesureur))
    return Bloc(lignes, max((l.largeur for l in lignes), default=0.0),
                sum(l.montee + l.descente for l in lignes))


def placer(bloc: Bloc, align: str, x_ref: float, y_haut: float) -> None:
    """Fixe les positions absolues : x_ref est le bord gauche, le centre ou le bord droit."""
    bloc.y = y_haut
    part = part_alignement(align)
    bloc.x = x_ref - part * bloc.largeur
    y = y_haut
    for ligne in bloc.lignes:
        x0 = x_ref - part * ligne.largeur
        for f in ligne.fragments:
            f.x += x0
        ligne.base = y + ligne.montee
        y += ligne.montee + ligne.descente

# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Lecture d'un fichier draw.io : cellules, styles, variables et géométrie absolue.

Le diagramme se lit dans un .drawio (ou .xml), compressé ou non, et dans les exports « modifiables »
de draw.io qui en embarquent une copie : .drawio.svg et .drawio.png.
"""
from __future__ import annotations

import base64
import itertools
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass, field

from .styles import Style, analyser, borner, couleur_sure

TAILLE_MAX_XML = 64 * 1024 * 1024    # octets d'un fichier, et de tout ce qu'il porte une fois décompressé
BALISES_MAX = 200_000                # balises XML d'un fichier, toutes pages comprises
MORCEAU = 1 << 20                    # la décompression et l'analyse avancent par morceaux de cette taille
SIGNATURE_PNG = b'\x89PNG\r\n\x1a\n'
CLES_PNG = (b'mxfile', b'mxGraphModel')     # blocs de texte où draw.io range le diagramme
SANS_DIAGRAMME = ('sans diagramme draw.io embarqué : l\'exporter avec « Inclure une copie de mon diagramme », '
                  'ou fournir le .drawio')
# Motif de draw.io (Graph.placeholderPattern).
MOTIF_VARIABLE = re.compile(r'%(date\{.*\}|[^%^{^}^ ^"^\'^=^;]+)%')


class ErreurLecture(Exception):
    """Fichier illisible ou qui n'est pas un diagramme draw.io."""


@dataclass
class Geometrie:
    x: float = 0.0
    y: float = 0.0
    l: float = 0.0
    h: float = 0.0
    relatif: bool = False
    points: list = field(default_factory=list)
    source: tuple | None = None
    cible: tuple | None = None
    decalage: tuple | None = None


@dataclass
class Cellule:
    id: str
    parent_id: str | None
    valeur: str
    style: Style
    sommet: bool
    arete: bool
    source_id: str | None
    cible_id: str | None
    geo: Geometrie | None
    attributs: dict
    est_objet: bool
    visible: bool
    replie: bool = False                # conteneur replié : ses enfants ne sont pas affichés
    parent: 'Cellule | None' = None
    enfants: list = field(default_factory=list)
    boite: tuple | None = None          # (x, y, l, h) absolus, pour un sommet
    origine: tuple = (0.0, 0.0)         # origine absolue du repère de la cellule


@dataclass
class Diagramme:
    nom: str
    racines: list
    par_id: dict
    variables: dict
    fond: str | None = None             # couleur de fond de la page, si le fichier en fixe une
    grille: float = 10.0                # pas de la grille (gridSize) : longueur des boucles d'arête
    remarques: list = field(default_factory=list)   # ce que la page demande et qui n'est pas rendu
    profondeur: int = 0                 # plus longue chaîne de cellules imbriquées

    def texte(self, c: Cellule) -> str:
        """Libellé de la cellule, variables %nom% résolues comme le fait draw.io."""
        valeur = c.valeur or ''
        if c.attributs.get('placeholders') != '1' or '%' not in valeur:
            return valeur

        def remplace(m):
            brut, nom = m.group(0), m.group(1)
            if brut in ('%label%', '%tooltip%'):
                return brut
            if nom == 'id':
                return c.id
            cur = c
            while cur is not None:          # la cellule, puis ses ancêtres
                if cur.est_objet and nom in cur.attributs:
                    return cur.attributs[nom]
                cur = cur.parent
            return self.variables.get(nom, brut)

        return MOTIF_VARIABLE.sub(remplace, valeur)

    def placer(self, dx: float = 0.0, dy: float = 0.0) -> None:
        """Calcule boîtes et origines absolues, décalées de (dx, dy)."""
        for racine in self.racines:
            _placer(racine, dx, dy)


def _placer(racine: Cellule, ox: float, oy: float) -> None:
    pile = [(racine, ox, oy)]           # sans récursion : l'imbrication des cellules n'est pas bornée
    while pile:
        c, ox, oy = pile.pop()
        c.origine = (ox, oy)
        g = c.geo
        if c.sommet and g is not None:
            dx, dy = g.decalage or (0.0, 0.0)
            p = c.parent
            if not g.relatif:
                c.boite = (ox + g.x, oy + g.y, g.l, g.h)
            elif p is not None and p.sommet and p.boite:
                px, py, pl, ph = p.boite
                c.boite = (px + g.x * pl + dx, py + g.y * ph + dy, g.l, g.h)
            else:
                c.boite = None              # sommet attaché à une arête : placé quand elle est tracée
            if c.boite:
                ox, oy = c.boite[0], c.boite[1]
        pile.extend((e, ox, oy) for e in c.enfants)


def _profondeur(racines: list) -> int:
    maxi, pile = 0, [(c, 1) for c in racines]
    while pile:
        c, rang = pile.pop()
        maxi = max(maxi, rang)
        pile.extend((e, rang + 1) for e in c.enfants)
    return maxi


def placer_sur_arete(c: Cellule, point: tuple) -> None:
    """Sommet attaché à une arête : son coin est le point de l'arête que vise sa géométrie."""
    c.boite = (point[0], point[1], c.geo.l, c.geo.h)
    for e in c.enfants:
        _placer(e, point[0], point[1])


def _reel(noeud, nom: str) -> float:
    try:
        return borner(float(noeud.get(nom, 0) or 0))
    except ValueError:
        return 0.0


def _point(noeud) -> tuple:
    return (_reel(noeud, 'x'), _reel(noeud, 'y'))


def _geometrie(noeud) -> Geometrie | None:
    if noeud is None:
        return None
    g = Geometrie(_reel(noeud, 'x'), _reel(noeud, 'y'), _reel(noeud, 'width'),
                  _reel(noeud, 'height'), noeud.get('relative') == '1')
    for e in noeud:
        role = e.get('as')
        if e.tag == 'Array' and role == 'points':
            g.points = [_point(p) for p in e.findall('mxPoint')]
        elif e.tag == 'mxPoint' and role == 'sourcePoint':
            g.source = _point(e)
        elif e.tag == 'mxPoint' and role == 'targetPoint':
            g.cible = _point(e)
        elif e.tag == 'mxPoint' and role == 'offset':
            g.decalage = _point(e)
    return g


def _cellule(noeud) -> Cellule | None:
    """Une cellule est un mxCell, éventuellement enveloppé d'un object/UserObject."""
    objet = noeud.tag in ('object', 'UserObject')
    mx = noeud.find('mxCell') if objet else noeud
    if mx is None or mx.tag != 'mxCell':
        return None
    ident = noeud.get('id') if objet else mx.get('id')
    if ident is None:
        return None
    arete = mx.get('edge') == '1'
    return Cellule(
        id=ident, parent_id=mx.get('parent'),
        valeur=(noeud.get('label') if objet else mx.get('value')) or '',
        style=analyser(mx.get('style'), arete),
        sommet=mx.get('vertex') == '1', arete=arete,
        source_id=mx.get('source'), cible_id=mx.get('target'),
        geo=_geometrie(mx.find('mxGeometry')),
        attributs=dict(noeud.attrib) if objet else {},
        est_objet=objet, visible=mx.get('visible') != '0', replie=mx.get('collapsed') == '1')


class _Budget:
    """Ce qu'un fichier peut encore faire décompresser et analyser. Un seul compte pour toutes ses
    pages : un fichier de quelques kilo-octets ne se déploie pas en gigaoctets."""

    def __init__(self):
        self.octets, self.balises = TAILLE_MAX_XML, BALISES_MAX

    def octets_lus(self, nombre: int) -> None:
        self.octets -= nombre
        if self.octets < 0:
            raise ErreurLecture(f'contenu de plus de {TAILLE_MAX_XML // 2 ** 20} Mo une fois décompressé')

    def balises_lues(self, nombre: int) -> None:
        self.balises -= nombre
        if self.balises < 0:
            raise ErreurLecture(f'plus de {BALISES_MAX} balises XML')


def tranches(octets: bytes):
    return (octets[i:i + MORCEAU] for i in range(0, len(octets), MORCEAU))


def _degonfler(donnees: bytes, bits: int, budget: _Budget):
    """Décompression par morceaux, comptée au budget ; `bits` : -15 pour un deflate brut, 15 pour un flux zlib."""
    moteur = zlib.decompressobj(bits)
    while donnees and not moteur.eof:
        clair = moteur.decompress(donnees, MORCEAU)
        budget.octets_lus(len(clair))
        yield clair
        donnees = moteur.unconsumed_tail
    reste = moteur.flush()      # ce que le dernier morceau, plein, a laissé en attente : quelques octets
    budget.octets_lus(len(reste))
    yield reste


def sans_pourcents(morceaux):
    """Décode l'encodage d'URL morceau par morceau ; un « %XX » à cheval sur deux morceaux attend la
    suite. D'un seul bloc, urllib dresse une liste d'un élément par « % » : vingt fois la taille du texte."""
    retenue = b''
    for morceau in morceaux:
        morceau = retenue + morceau
        coupe = morceau.rfind(b'%', max(0, len(morceau) - 2))
        retenue, morceau = (morceau[coupe:], morceau[:coupe]) if coupe != -1 else (b'', morceau)
        yield urllib.parse.unquote_to_bytes(morceau)
    yield urllib.parse.unquote_to_bytes(retenue)


def _analyser(morceaux, budget: _Budget):
    """Racine XML d'un flux d'octets ; les balises se comptent au budget pendant l'analyse, pas après."""
    lecteur, racine = ET.XMLPullParser(('start',)), None
    for morceau in itertools.chain(morceaux, (None,)):
        if morceau is None:
            lecteur.close()     # lève ParseError si le document est vide ou inachevé ; Expat peut n'analyser
        else:                   # les derniers octets qu'ici : les balises se relèvent donc encore après
            lecteur.feed(morceau)
        nombre = 0
        for _, element in lecteur.read_events():
            nombre += 1
            if racine is None:
                racine = element
        budget.balises_lues(nombre)
    if racine is None:
        raise ErreurLecture('aucune balise XML')
    return racine


def _decompresser(texte: str, budget: _Budget):
    """Diagramme compressé : base64 → deflate brut → encodage d'URL → XML, sans jamais tout tenir d'un bloc."""
    try:
        return _analyser(sans_pourcents(_degonfler(base64.b64decode(texte), -15, budget)), budget)
    except (ValueError, zlib.error, ET.ParseError) as e:
        raise ErreurLecture(f'diagramme compressé illisible : {e}') from e


def _diagramme_du_png(octets: bytes, budget: _Budget) -> bytes | None:
    """XML du diagramme qu'un PNG de draw.io transporte (port d'Editor.extractGraphModelFromPng)."""
    pos = len(SIGNATURE_PNG)
    while pos + 8 <= len(octets):
        longueur, nature = int.from_bytes(octets[pos:pos + 4], 'big'), octets[pos + 4:pos + 8]
        if nature == b'IDAT':           # les blocs de texte précèdent toujours l'image
            return None
        cle, _, valeur = octets[pos + 8:pos + 8 + longueur].partition(b'\0')
        if nature in (b'tEXt', b'zTXt') and cle in CLES_PNG:
            if nature == b'zTXt':       # un octet de méthode, puis un flux zlib — deflate brut chez d'anciens exports
                try:
                    valeur = b''.join(_degonfler(valeur[1:], 15, budget))
                except zlib.error:
                    valeur = b''.join(_degonfler(valeur[1:], -15, budget))
                valeur = valeur.replace(b'+', b' ')
            return b''.join(sans_pourcents(tranches(valeur))) if valeur.startswith(b'%') else valeur
        pos += 12 + longueur
    return None


def _contenu(source) -> tuple:
    """(octets, nom) d'une source : le chemin d'un fichier, ou son contenu."""
    if isinstance(source, (bytes, bytearray)):
        return bytes(source), 'diagramme'
    chemin = os.fspath(source)
    if os.path.isdir(chemin):
        raise ErreurLecture(f'{chemin} : c\'est un dossier, pas un fichier')
    try:
        with open(chemin, 'rb') as f:
            return f.read(TAILLE_MAX_XML + 1), chemin
    except FileNotFoundError:
        raise ErreurLecture(f'{chemin} : fichier introuvable') from None
    except OSError as e:
        raise ErreurLecture(f'{chemin} : lecture impossible ({e.strerror or e})') from e


def _racine(octets: bytes, nom: str, budget: _Budget):
    """Racine XML du diagramme, quel que soit son emballage."""
    if len(octets) > TAILLE_MAX_XML:
        raise ErreurLecture(f'{nom} : fichier de plus de {TAILLE_MAX_XML // 2 ** 20} Mo')
    if not octets.strip():
        raise ErreurLecture(f'{nom} : fichier vide')
    try:
        if octets.startswith(SIGNATURE_PNG):
            octets = _diagramme_du_png(octets, budget)
            if octets is None:
                raise ErreurLecture(f'{nom} : image PNG {SANS_DIAGRAMME}')
        racine = _analyser(tranches(octets), budget)
        if racine.tag.rpartition('}')[2] == 'svg':      # le diagramme est dans l'attribut « content »
            if not racine.get('content'):
                raise ErreurLecture(f'{nom} : image SVG {SANS_DIAGRAMME}')
            racine = _analyser(tranches(racine.get('content').encode('utf-8')), budget)
    except ET.ParseError as e:
        raise ErreurLecture(f'{nom} : ce n\'est pas un fichier draw.io (XML illisible, ligne {e.position[0]}, '
                            f'colonne {e.position[1]})') from None
    except (ValueError, zlib.error) as e:
        raise ErreurLecture(f'{nom} : diagramme embarqué illisible ({e})') from None
    return racine


def _pages(racine, budget: _Budget) -> list:
    """Liste des (nom, lecture du mxGraphModel) du fichier. Une page compressée ne se décompresse
    que si on la lit : en demander une ne coûte pas les autres."""
    if racine.tag == 'mxGraphModel':
        return [('', lambda: racine)]
    pages = []
    for d in racine.iter('diagram'):
        modele = d.find('mxGraphModel')
        pages.append((d.get('name', ''), (lambda m=modele: m) if modele is not None
                      else (lambda texte=(d.text or '').strip(): _decompresser(texte, budget))))
    return pages


def _au_nom(nom: str, lecture):
    """Résultat de `lecture` ; une erreur de lecture y gagne le nom du fichier, si elle ne le porte pas."""
    try:
        return lecture()
    except ErreurLecture as e:
        if str(e).startswith(nom):
            raise
        raise ErreurLecture(f'{nom} : {e}') from None


def _lire(source, nom: str | None = None) -> tuple:
    """(pages, nom du fichier) d'une source : un chemin, ou le contenu d'un fichier."""
    octets, chemin = _contenu(source)
    budget = _Budget()
    pages = _au_nom(nom or chemin, lambda: _pages(_racine(octets, nom or chemin, budget), budget))
    if not pages:
        raise ErreurLecture(f'{nom or chemin} : aucun diagramme draw.io dans ce fichier')
    return pages, nom or chemin


def _construire(pages: list, page: int, chemin: str) -> Diagramme:
    if not 0 <= page < len(pages):
        raise ErreurLecture(f'{chemin} : page {page + 1} absente, le fichier en compte {len(pages)}')
    nom, lecture = pages[page]
    modele = _au_nom(chemin, lecture)
    conteneur = modele.find('root')
    if conteneur is None:
        raise ErreurLecture(f'{chemin} : mxGraphModel sans <root>')

    par_id, ordre = {}, []
    for noeud in conteneur:
        c = _cellule(noeud)
        if c is not None and c.id not in par_id:
            par_id[c.id] = c
            ordre.append(c)
    racines = []
    for c in ordre:
        c.parent = par_id.get(c.parent_id) if c.parent_id else None
        (c.parent.enfants if c.parent else racines).append(c)
    # Des cellules qui se désignent en rond comme parents ne tiennent à aucune racine : draw.io ne les
    # affiche pas, et remonter leurs parents ne finirait jamais. Elles sortent du diagramme.
    atteintes, pile = set(), list(racines)
    while pile:
        c = pile.pop()
        atteintes.add(c.id)
        pile.extend(c.enfants)
    par_id = {ident: c for ident, c in par_id.items() if ident in atteintes}

    fond = modele.get('background')
    grille = _reel(modele, 'gridSize')
    diagramme = Diagramme(nom, racines, par_id, {
        'page': nom, 'pagenumber': str(page + 1), 'pagecount': str(len(pages)),
        'filename': os.path.basename(chemin)}, fond if couleur_sure(fond) and fond not in ('none', 'default') else None)
    if modele.get('shadow') == '1':
        diagramme.remarques.append('ombre portée demandée pour toute la page : non rendue')
    if modele.get('math') == '1':
        diagramme.remarques.append('formules mathématiques (MathJax) : laissées en texte')
    diagramme.grille = grille if 0 < grille <= 1000 else 10.0
    diagramme.profondeur = _profondeur(racines)
    diagramme.placer()
    return diagramme


def charger(source, page: int = 0, nom: str | None = None) -> Diagramme:
    """Lit une page (rang à partir de 0) d'un fichier draw.io ; `source` : son chemin, ou son contenu en octets.

    `nom` remplace le nom du fichier dans les messages et dans la variable %filename%."""
    return _charger(source, nom, page)


def charger_tout(source, nom: str | None = None) -> list:
    """Lit toutes les pages du fichier."""
    return _charger(source, nom)


def _charger(source, nom, page: int | None = None):
    pages, chemin = _lire(source, nom)
    if page is None:
        return [_construire(pages, rang, chemin) for rang in range(len(pages))]
    return _construire(pages, page, chemin)

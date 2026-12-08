# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Lecteur SVG (d2i.image_svg) face aux entrées hostiles ou cassées : jamais d'exception, jamais de
blocage, aucun accès extérieur. Chaque cas attend soit un refus dont la raison est nommée, soit un
nombre de formes, toutes saines (nombres finis, rien qui s'éloigne de la boîte).
"""
from __future__ import annotations

import random

from commun import DONNEES
from svg_hostiles import RECT, SVG, CasDeLecture, lire, svg


def entites_et_dtd(v) -> None:
    """Entités, DTD internes et encodages déclarés."""
    rires = ('<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY a "aaaaaaaaaa">' +
             ''.join(f'<!ENTITY {chr(98 + i)} "{("&" + chr(97 + i) + ";") * 10}">' for i in range(9)) + ']>')
    v.cas('entités en cascade (« milliard de rires »)', svg('<text>&j;</text>' + RECT, rires), attendu='entité')
    v.cas('entité externe vers un fichier', svg(RECT + '<text>&x;</text>', '<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]>'), attendu='entité')
    v.cas('entité paramètre externe', svg(RECT, '<!DOCTYPE svg [<!ENTITY % x SYSTEM "http://exemple.invalid/x.dtd">%x;]>'), attendu='entité')
    v.cas('DTD interne vide', svg(RECT, '<!DOCTYPE svg [ ]>'), attendu='DTD interne')
    v.cas('DTD interne sans entité', svg(RECT, '<!DOCTYPE svg [<!ELEMENT svg ANY>]>'), attendu='DTD interne')
    utf16 = ('<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE svg [<!ENTITY x "y">]>' + SVG + RECT + '</svg>').encode('utf-16')
    v.verifier(b'<!ENTITY' not in utf16, 'le document UTF-16 ne doit pas montrer « <!ENTITY » en octets')
    v.cas('entité dans un document UTF-16 (la recherche d’octets ne la voit pas)', utf16, attendu='DTD interne')
    v.cas('DOCTYPE public sans sous-ensemble interne : accepté',
        svg(RECT, '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">'), formes=1)
    v.cas('DOCTYPE externe SYSTEM : accepté, jamais chargé', svg(RECT, '<!DOCTYPE svg SYSTEM "http://exemple.invalid/x.dtd">'), formes=1)
    v.cas('entité non déclarée', svg('<rect width="&inconnue;" height="10"/>'), attendu='XML mal formé')
    v.cas('document UTF-16 sain', ('<?xml version="1.0" encoding="UTF-16"?>' + SVG + RECT + '</svg>').encode('utf-16'), formes=1)
    v.cas('document latin-1 déclaré', ('<?xml version="1.0" encoding="ISO-8859-1"?>' + SVG + '<!-- é -->' + RECT + '</svg>').encode('latin-1'), formes=1)
    for encodage, codec in (('US-ASCII', 'ascii'), ('utf-16le', 'utf-16-le'), ('UTF-16BE', 'utf-16-be')):
        v.cas(f'document {encodage} déclaré', (f'<?xml version="1.0" encoding="{encodage}"?>' + SVG + RECT + '</svg>').encode(codec), formes=1)
    for encodage in ('windows-1252', 'cp437', 'UTF-7', 'shift_jis', 'rot13', 'zlib', 'idna', 'inconnu', '../../x', ''):
        v.cas(f'encodage déclaré « {encodage} » : aucun codec chargé', svg(RECT, f'<?xml version="1.0"   encoding = "{encodage}"?>'), attendu='encodage')
    v.cas('encodage exotique après 100 000 blancs', svg(RECT, '<?xml version="1.0"' + ' ' * 100_000 + "encoding='cp437'?>"), attendu='encodage')
    v.cas('encodage exotique déclaré en UTF-16', ('<?xml version="1.0" encoding="cp437"?>' + SVG + RECT + '</svg>').encode('utf-16'), attendu='encodage')
    v.cas('encodage exotique déclaré en UTF-16 sans BOM', ('<?xml version="1.0" encoding="cp437"?>' + SVG + RECT + '</svg>').encode('utf-16-le'), attendu='encodage')
    v.cas('attribut « encoding » hors déclaration : sans effet', svg('<rect encoding="cp437" width="1" height="1"/>'), formes=1)


def references_externes(v) -> None:
    """Rien d'extérieur au document n'est suivi."""
    v.cas('use, image et peinture externes', svg(
        '<use href="http://exemple.invalid/a.svg#x"/><use xlink:href="file:///etc/passwd#x"/><image href="file:///etc/passwd"/>'
        '<image xlink:href="data:image/png;base64,AAAA"/><rect width="5" height="5" fill="url(http://exemple.invalid/g.svg#g)"/>'
        '<rect width="5" height="5" fill="url(autre.svg#g) red"/><linearGradient id="g" href="http://exemple.invalid/g.svg#h"/>'
        '<rect width="5" height="5" fill="url(#g)"/>' + RECT), formes=2, avertit='référence externe')


def use_recursifs_et_bombes(v) -> None:
    """Boucles de use, emboîtements et bombes."""
    v.cas('use qui se vise lui-même', svg('<use id="a" href="#a"/>' + RECT), formes=1, avertit='use récursif')
    # Un navigateur écarte les deux use ; le lecteur déroule chacun jusqu'à retomber sur un élément en cours : 2 formes au lieu de 1.
    v.cas('use mutuels', svg('<g id="a"><use href="#b"/></g><g id="b"><use href="#a"/>' + RECT + '</g>'), formes=2, avertit='use récursif')
    v.cas('use vers son ancêtre', svg('<g id="a">' + RECT + '<use href="#a"/></g>'), formes=1, avertit='use récursif')
    v.cas('use vers la racine', ('<svg xmlns="http://www.w3.org/2000/svg" id="r" viewBox="0 0 9 9">' + RECT + '<use href="#r"/></svg>').encode(),
        formes=1, avertit='use récursif')
    chaine = ''.join(f'<g id="n{i}"><use href="#n{i + 1}"/></g>' for i in range(20)) + '<g id="n20">' + RECT + '</g>'
    v.cas('20 use emboîtés sans boucle', svg('<defs>' + chaine + '</defs><use href="#n0"/>'), attendu='use emboîtés')
    chaine = ''.join(f'<g id="n{i}"><use href="#n{i + 1}"/></g>' for i in range(15)) + '<g id="n15">' + RECT + '</g>'
    v.cas('15 use emboîtés : acceptés', svg('<defs>' + chaine + '</defs><use href="#n0"/>'), formes=1)
    bombe = ''.join(f'<g id="b{i}">' + f'<use href="#b{i + 1}"/>' * 10 + '</g>' for i in range(12)) + '<g id="b12"/>'
    v.cas('bombe de use : 10 par niveau sur 12 niveaux, sans aucune forme', svg('<defs>' + bombe + '</defs><use href="#b0"/>'), attendu='trop gros')
    bombe = ''.join(f'<g id="b{i}">' + f'<use href="#b{i + 1}"/>' * 10 + '</g>' for i in range(12)) + '<path id="b12" d="M0 0h1v1z"/>'
    v.cas('bombe de use avec formes', svg('<defs>' + bombe + '</defs><use href="#b0"/>'), attendu='trop')
    v.cas('boucle de href entre dégradés', svg(
        '<linearGradient id="a" href="#b"/><linearGradient id="b" xlink:href="#a"><stop offset="0" stop-color="red"/><stop offset="1"/>'
        '</linearGradient><linearGradient id="c" href="#c"/><rect width="9" height="9" fill="url(#a)"/><rect width="9" height="9" fill="url(#c)"/>'),
        formes=1)
    v.cas('dégradé de 100 000 arrêts sur 15 000 formes', svg(
        '<linearGradient id="g">' + '<stop offset=".5" stop-color="red"/>' * 60000 + '</linearGradient>'
        + '<rect width="9" height="9" fill="url(#g)"/>' * 15000), formes=15000, avertit=None)


def documents_casses(v) -> None:
    """Documents tronqués, vides, mal formés ou d'un autre type."""
    reel = (DONNEES / 'complet.svg').read_bytes()
    v.cas('document réel intact (témoin)', reel, formes=113)
    v.cas('document tronqué à la moitié', reel[:len(reel) // 2], attendu='XML mal formé')
    v.cas('document tronqué dans une balise', reel[:reel.index(b'<svg ') + 40], attendu='XML mal formé')
    v.cas('document vide', b'', attendu='XML mal formé')
    v.cas('blancs seuls', b'  \n\t ', attendu='XML mal formé')
    v.cas('texte quelconque', b'bonjour', attendu='XML mal formé')
    v.cas('octets aléatoires', bytes(random.Random(1).randrange(256) for _ in range(4096)), attendu='XML mal formé')
    v.cas('octets nuls', b'\x00' * 1000, attendu='XML mal formé')
    v.cas('racine HTML', b'<html xmlns="http://www.w3.org/1999/xhtml"><body/></html>', attendu='pas de racine')
    v.cas('racine <g>', b'<g xmlns="http://www.w3.org/2000/svg"><rect width="1" height="1"/></g>', attendu='pas de racine')
    v.cas('balise mal fermée', svg('<g><rect width="1" height="1"></g>'), attendu='XML mal formé')
    v.cas('préfixe non déclaré', b'<svg xmlns="http://www.w3.org/2000/svg"><use xlink:href="#a"/></svg>', attendu='XML mal formé')
    v.cas('blancs avant la déclaration XML', b'\n  <?xml version="1.0"?>' + svg(RECT), formes=1)
    v.cas('SVG sans espace de noms : toléré', b'<svg viewBox="0 0 9 9"><rect width="1" height="1"/></svg>', formes=1)
    v.cas('données None', None, attendu='absentes')
    v.cas('données en str', '<svg/>', attendu='absentes')
    v.cas('bytearray accepté', bytearray(svg(RECT)), formes=1)
    v.cas('marque d’ordre d’octets UTF-8', b'\xef\xbb\xbf' + svg(RECT, '<?xml version="1.0" encoding="utf-8"?>'), formes=1)


def dimensions_nulles_ou_absentes(v) -> None:
    """viewBox, dimensions et boîtes nulles, absentes ou illisibles."""
    vide = '<svg xmlns="http://www.w3.org/2000/svg" %s>' + RECT + '</svg>'
    v.cas('viewBox de taille nulle', (vide % 'viewBox="0 0 0 0"').encode(), attendu='dimensions nulles')
    v.cas('viewBox de largeur négative', (vide % 'viewBox="0 0 -5 10"').encode(), attendu='dimensions nulles')
    v.cas('width nulle', (vide % 'width="0" height="10" viewBox="0 0 10 10"').encode(), attendu='dimensions nulles')
    v.cas('height nulle sans viewBox', (vide % 'width="10" height="0"').encode(), attendu='dimensions nulles')
    v.cas('ni viewBox ni dimensions', (vide % '').encode(), formes=1, avertit='sans mise à l’échelle')
    v.cas('dimensions en pourcentage, sans viewBox', (vide % 'width="100%" height="100%"').encode(), formes=1, avertit='sans mise à l’échelle')
    v.cas('width et height sans viewBox', (vide % 'width="20" height="10"').encode(), formes=1)
    v.cas('viewBox illisible, dimensions présentes', (vide % 'viewBox="a b c d" width="20" height="10"').encode(), formes=1, avertit='viewBox illisible')
    v.cas('viewBox à trois nombres, rien d’autre', (vide % 'viewBox="0 0 10"').encode(), formes=1, avertit='viewBox illisible')
    v.cas('viewBox démesuré', (vide % 'viewBox="0 0 1e999 1e999"').encode(), formes=0)
    v.cas('viewBox minuscule', (vide % 'viewBox="0 0 1e-300 1e-300"').encode(), formes=0)
    for titre, boite in (('nulle', (0, 0, 0, 0)), ('négative', (0, 0, -10, 10)), ('NaN', (0, 0, float('nan'), 10)),
                         ('infinie', (0, 0, float('inf'), 10)), ('trop courte', (0, 0, 10)), ('None', None), ('texte', 'abcd')):
        v.cas(f'boîte {titre}', svg(RECT), attendu='boîte', boite=boite)
    v.cas('boîte en liste de chaînes numériques', svg(RECT), formes=1, boite=['0', '0', '50', '50'])

    bande = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50"><rect y="%s" width="100" height="%s"/></svg>'
    v.cas('tracé qui sort de la boîte : signalé', (bande % (-30, 110)).encode(), formes=1, avertit='déborde')
    # Hors du viewBox mais dans la boîte : un navigateur le montre aussi (la boîte entière est la vue), rien à signaler.
    v.verifier(not lire((bande % (-20, 90)).encode())[0][1], 'un tracé resté dans la boîte ne doit rien signaler')
    v.verifier(not lire((bande % (0, 50)).encode())[0][1], 'un tracé exactement dans son viewBox ne doit rien signaler')


def formes_lointaines_ou_demesurees(v) -> None:
    """Rien de ce qui est rendu ne s'éloigne de la boîte."""
    loin = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">%s</svg>'
    v.cas('contour à 3 000 unités de la boîte', (loin % '<path d="M1 1h8v8h-8z M3000 3000h1v1h-1z"/>').encode(), formes=1, avertit='déborde')
    v.cas('découpe géante autour d’un trou', (loin % '<path fill-rule="evenodd" d="M-1e5 -1e5H1e5V1e5H-1e5z M3 3h4v4h-4z"/>').encode(),
        formes=1, avertit='déborde')
    v.cas('fond et trait d’une forme géante', (loin % '<circle cx="5" cy="5" r="4e4" fill="red" stroke="#000" stroke-dasharray="3 1"/>').encode(),
        formes=1, avertit='déborde')
    v.cas('trait venu de très loin, en tirets', (loin % '<path d="M-9e4 5H9e4" stroke="red" stroke-dasharray="1 1"/>').encode(), formes=1, avertit='déborde')
    v.cas('trait plus large que la boîte', (loin % '<path d="M1 5h8" stroke="red" stroke-width="1e5" stroke-linecap="round"/>').encode(),
        formes=1, avertit='trait démesuré')
    v.cas('tirets minuscules sur un long tracé', (loin % '<path d="M0 5h10" stroke="red" stroke-dasharray="1e-7"/>').encode(),
        formes=1, avertit='tirets trop nombreux')
    v.cas('pointillé à tirets nuls', (loin % '<path d="M0 5h10" stroke="red" stroke-dasharray="0 2 3 0" stroke-linecap="round"/>').encode(), formes=1)
    v.cas('4 600 longues courbes qui débordent (plafond de la découpe fine)', svg(
        '<path stroke="red" d="M0 50' + 'c40 60 80 -60 120 0s-80 60 -120 0' * 2300 + '"/>'), formes=2, avertit='déborde')
    hors, bruit = lire((loin % ('<rect x="50" width="5" height="5" stroke="red"/>' + RECT)).encode())[0]
    v.verifier(len(hors) == 1 and not bruit, 'une forme entièrement hors de la boîte doit être écartée, sans avertissement')


def nombres_et_valeurs_extremes(v) -> None:
    """Coordonnées, transformations et valeurs démesurées."""
    v.cas('dégradé aux coordonnées démesurées', svg(
        '<linearGradient id="g" gradientUnits="userSpaceOnUse" x1="-1e300" x2="1e300" gradientTransform="scale(1e200)">'
        '<stop stop-color="red"/><stop offset="1"/></linearGradient><radialGradient id="r" href="#g" r="1e999"/>'
        '<rect width="9" height="9" fill="url(#g)"/><rect width="9" height="9" fill="url(#r)"/>'), formes=2)
    v.cas('coordonnées démesurées', svg('<path d="M1e308 1e308 L-1e308 5 L1e999 1e999z"/><rect x="1e300" width="1e300" height="1"/>' + RECT),
        formes=1, avertit=None)
    v.cas('transformations démesurées', svg('<g transform="scale(1e200)"><g transform="scale(1e200)">' + RECT + '</g></g>'
                                          '<g transform="rotate(1e999)">' + RECT + '</g><g transform="skewX(90)">' + RECT + '</g>'
                                          '<g transform="scale(0)">' + RECT + '</g><g transform="matrix(1 2 3)">' + RECT + '</g>'), formes=None)
    v.cas('arcs dégénérés', svg('<path d="M0 0 A0 0 0 0 0 5 5 A1e-320 1e-320 0 1 1 9 9 A1e300 1e300 1e300 1 1 0 0 A5 5 0 0 1 0 0 a1 1 0 2 0 1 1"/>'),
        formes=None)
    v.cas('rayons et épaisseurs négatifs', svg('<rect width="-5" height="5"/><circle r="-3"/><ellipse rx="5" ry="-1"/>'
                                              '<rect width="5" height="5" rx="-2" stroke="red" stroke-width="-4"/>'), formes=1)
    v.cas('opacités hors bornes', svg('<rect width="5" height="5" opacity="7" fill-opacity="-3" stroke="red" stroke-opacity="250%"/>'), formes=1)
    v.cas('chemin sans M, chemin vide, d absent', svg('<path d="L5 5"/><path d=""/><path/><path d="M5 5"/><path d="Z"/>'), formes=0)
    v.cas('style difforme', svg('<rect width="5" height="5" style=";;:;fill;:red;fill:;stroke:url(;fill:url(#);opacity:x"/>'), formes=None)


class LecteurSvgHostile(CasDeLecture):

    def test_entites_et_dtd(self):
        self.derouler_les_cas(entites_et_dtd, 'Entités et DTD', au_moins=29)

    def test_references_externes(self):
        self.derouler_les_cas(references_externes, 'Références externes', au_moins=1)

    def test_use_recursifs_et_bombes(self):
        self.derouler_les_cas(use_recursifs_et_bombes, 'Use récursifs et bombes', au_moins=10)

    def test_documents_casses(self):
        self.derouler_les_cas(documents_casses, 'Documents cassés', au_moins=18)

    def test_dimensions_nulles_ou_absentes(self):
        self.derouler_les_cas(dimensions_nulles_ou_absentes, 'Dimensions nulles ou absentes', au_moins=22)

    def test_formes_lointaines_ou_demesurees(self):
        self.derouler_les_cas(formes_lointaines_ou_demesurees, 'Formes lointaines ou démesurées', au_moins=9)

    def test_nombres_et_valeurs_extremes(self):
        self.derouler_les_cas(nombres_et_valeurs_extremes, 'Nombres et valeurs extrêmes', au_moins=8)

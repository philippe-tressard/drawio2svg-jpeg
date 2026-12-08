# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Comparaison structurelle de deux SVG de draw.io, cellule par cellule.

Chaque <g data-cell-id> est réduit à la liste de ses primitives propres (formes,
images, libellés), nombres compris. On compare ces listes, jamais le texte du
fichier : l'ordre des attributs ou la mise en forme n'ont aucune importance.
"""
from __future__ import annotations

import base64
import hashlib
import re
import xml.etree.ElementTree as ET

XLINK = '{http://www.w3.org/1999/xlink}href'
POLICE = ('fill', 'font-family', 'font-size', 'font-weight', 'font-style', 'text-anchor', 'text-decoration')
_NOMBRE = re.compile(r'-?\d+(?:\.\d+)?(?:e-?\d+)?')
_RVB = re.compile(r'rgba?\(\s*(\d+)[ ,]+(\d+)[ ,]+(\d+)')
_CLAIR_SOMBRE = re.compile(r'light-dark\(\s*((?:[^,(]|\([^)]*\))+),')


def _nom(e) -> str:
    return e.tag.rsplit('}', 1)[-1]


def couleur(v: str | None) -> str | None:
    """Forme canonique : première valeur d'un light-dark(), rgb() en hexadécimal, minuscules."""
    if v is None:
        return None
    v = v.strip()
    m = _CLAIR_SOMBRE.match(v)
    if m:
        v = m.group(1).strip()
    m = _RVB.match(v)
    if m:
        v = '#%02x%02x%02x' % tuple(int(g) for g in m.groups())
    return v.lower()


def _css(style: str | None) -> dict:
    return {k.strip(): v.strip() for k, v in
            (d.split(':', 1) for d in (style or '').split(';') if ':' in d)}


def _brut(texte: str | None) -> str | None:
    """Valeur d'attribut telle qu'écrite, espaces normalisés : c'est elle qui porte les light-dark()."""
    return ' '.join(texte.split()).rstrip(';') if texte else None


def _nombres(texte: str | None) -> tuple:
    return tuple(float(v) for v in _NOMBRE.findall(texte or ''))


def _peinture(e) -> dict:
    return {'fond': couleur(e.get('fill')) or '#000000', 'trait': couleur(e.get('stroke')) or 'none',
            'epaisseur': float(e.get('stroke-width', 1)), 'tirets': _nombres(e.get('stroke-dasharray')),
            'css': _brut(e.get('style')), 'evenements': e.get('pointer-events'),
            'transformation': _nombres(e.get('transform')), 'jointure': e.get('stroke-linejoin', 'miter'),
            'bout': e.get('stroke-linecap', 'butt'),
            'opacites': (float(e.get('fill-opacity', 1)), float(e.get('stroke-opacity', 1)))}


EMBARQUE = 'sha1:'      # préfixe du contenu d'une image embarquée (data:), réduite à son empreinte


def _forme(e, nom: str) -> dict | None:
    """Primitive d'une forme ; None si elle est invisible (ni fond ni trait)."""
    p = _peinture(e)
    if nom == 'image':
        href = e.get(XLINK) or e.get('href') or ''
        if href.startswith('data:'):
            try:
                href = EMBARQUE + hashlib.sha1(base64.b64decode(href.split(',', 1)[1])).hexdigest()
            except ValueError:
                pass
        return {'type': 'image', 'boite': _nombres(' '.join(e.get(k, '0') for k in ('x', 'y', 'width', 'height'))),
                'contenu': href, 'proportions': e.get('preserveAspectRatio', 'défaut')}
    if p['fond'] == 'none' and p['trait'] == 'none':
        return None
    if p['trait'] == 'none':
        p['epaisseur'], p['tirets'] = 1.0, ()       # sans trait, épaisseur et tirets ne dessinent rien
        p['jointure'], p['bout'] = 'miter', 'butt'
    if nom == 'path':
        d = e.get('d', '')
        return {'type': 'chemin', 'commandes': ''.join(re.findall(r'[A-Za-z]', d)), 'points': _nombres(d), **p}
    cles = ('x', 'y', 'width', 'height', 'rx') if nom == 'rect' else ('cx', 'cy', 'rx', 'ry')
    return {'type': nom, 'boite': _nombres(' '.join(e.get(k, '0') for k in cles)), **p}


def _texte(e) -> str:
    return ' '.join(''.join(e.itertext()).replace('\xa0', ' ').split())


def _libelle(fo) -> dict:
    """Libellé HTML de draw.io : conteneur flex, boîte d'alignement, bloc de texte."""
    divs = []
    e = fo
    while len(e) and len(divs) < 3:
        e = e[0]
        divs.append(e)
    if len(divs) < 3:
        return {'type': 'libellé', 'texte': _texte(fo)}
    flex, boite, bloc = (_css(d.get('style')) for d in divs)
    item = {'type': 'libellé', 'texte': _texte(divs[2]),
            'balises': ' '.join(_nom(x) for x in divs[2].iter())[4:].strip(),
            'fond': couleur(boite.get('background-color')) or 'aucun',
            'alignement': f"{flex.get('justify-content')} / {flex.get('align-items')} / {boite.get('text-align')}",
            'couleur': couleur(bloc.get('color')),
            'couleurs_brutes': (_brut(boite.get('color')), _brut(bloc.get('color')), _brut(bloc.get('background-color'))),
            'police': ' '.join(str(bloc.get(k, '-')).strip('"') for k in
                               ('font-family', 'font-size', 'font-weight', 'font-style', 'text-decoration')),
            'cesure': bloc.get('white-space')}
    for cle in ('width', 'padding-top', 'margin-left'):
        item[cle] = _nombres(flex.get(cle))
    return item


def _texte_svg(e, herite: dict, type_: str) -> dict:
    attrs = {**herite, **{k: e.get(k) for k in POLICE if e.get(k)}}
    return {'type': type_, 'position': _nombres(f"{e.get('x', 0)} {e.get('y', 0)}"), 'texte': _texte(e),
            'couleur': couleur(attrs.get('fill')), 'couleur_brute': _brut(attrs.get('fill')),
            'police': ' '.join(str(attrs.get(k, '-')).strip('"') for k in POLICE[1:])}


def signatures(chemin: str) -> tuple:
    """(dimensions, {id de cellule: [primitives]}, nombre de formes invisibles ignorées)."""
    racine = ET.parse(chemin).getroot()
    cellules, invisibles = {}, [0]

    def visiter(e, ident, herite):
        nom = _nom(e)
        if nom == 'a' and ident is not None:
            cellules[ident].append({'type': 'lien', 'cible': e.get(XLINK) or e.get('href')})
        elif nom == 'g':
            if e.get('data-cell-id') is not None:
                ident = e.get('data-cell-id')
                cellules.setdefault(ident, [])
            if ident is not None:
                if 'drop-shadow' in e.get('style', ''):
                    cellules[ident].append({'type': 'ombre', 'css': _brut(e.get('style'))})
                elif e.get('style'):
                    cellules[ident].append({'type': 'style de groupe', 'css': _brut(e.get('style'))})
                if e.get('transform'):
                    cellules[ident].append({'type': 'transformation', 'valeur': _nombres(e.get('transform')),
                                            'nature': e.get('transform').split('(')[0]})
            herite = {**herite, **{k: e.get(k) for k in POLICE if e.get(k)}}
        elif ident is not None and nom in ('path', 'rect', 'ellipse', 'image'):
            item = _forme(e, nom)
            if item is None:
                invisibles[0] += 1
            else:
                cellules[ident].append(item)
        elif ident is not None and nom == 'foreignObject':
            cellules[ident].append(_libelle(e))
            return
        elif ident is not None and nom == 'text':
            cellules[ident].append(_texte_svg(e, herite, 'texte'))
            return
        elif ident is not None and nom == 'switch':
            for k in e:
                if _nom(k) == 'text':       # texte de secours, lu seulement hors navigateur
                    cellules[ident].append(_texte_svg(k, herite, 'repli'))
                else:
                    visiter(k, ident, herite)
            return
        for k in e:
            visiter(k, ident, herite)

    visiter(racine, None, {})
    fond = next((e for e in racine if _nom(e) == 'rect'), None)
    dimensions = (racine.get('width'), racine.get('height'), racine.get('viewBox'),
                  _brut(racine.get('style')), _brut(fond.get('style')) if fond is not None else None)
    return dimensions, cellules, invisibles[0]


def _egaux(a, b, tolerance: float) -> bool:
    if isinstance(a, tuple) and isinstance(b, tuple):
        return len(a) == len(b) and all(_egaux(x, y, tolerance) for x, y in zip(a, b))
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= tolerance
    return a == b


def _court(v) -> str:
    if isinstance(v, tuple):
        v = ' '.join(f'{x:g}' if isinstance(x, float) else str(x) for x in v)
    v = str(v)
    return v if len(v) <= 70 else v[:67] + '…'


def ecarts_cellule(reference: list, obtenu: list, tolerance: float, inconnus: list) -> list:
    """Liste lisible des différences entre les primitives de deux cellules.

    Ce qui n'a pas pu être comparé va dans `inconnus` : ce n'est ni un écart, ni une conformité.
    """
    ecarts = []
    if len(reference) != len(obtenu):
        ecarts.append(f'{len(reference)} primitive(s) en référence, {len(obtenu)} obtenue(s) : '
                      f"{[i['type'] for i in reference]} / {[i['type'] for i in obtenu]}")
    for rang, (r, o) in enumerate(zip(reference, obtenu)):
        if r['type'] != o['type']:
            ecarts.append(f"primitive {rang} : {r['type']} en référence, {o['type']} obtenu")
            continue
        for cle in r:
            if cle == 'contenu' and r[cle].startswith(EMBARQUE) != o[cle].startswith(EMBARQUE):
                # Un SVG embarque l'image, l'autre renvoie à un fichier que nous n'avons pas.
                externe = o[cle] if r[cle].startswith(EMBARQUE) else r[cle]
                inconnus.append(f"image {rang} : contenu non comparable, l'un des deux SVG renvoie à « {_court(externe)} »")
            elif cle in o and not _egaux(r[cle], o[cle], tolerance):
                ecarts.append(f"{r['type']} {rang}, {cle} : référence « {_court(r[cle])} », obtenu « {_court(o[cle])} »")
    return ecarts


def comparer_svg(obtenu: str, reference: str, tolerance: float = 0.02) -> dict:
    """Résultat par cellule : {} si identique, sinon la liste de ses écarts."""
    dim_r, ref, inv_r = signatures(reference)
    dim_o, obt, inv_o = signatures(obtenu)
    # Les dictionnaires suivent l'ordre du document, donc l'ordre d'empilement des cellules.
    resultat = {'dimensions': (dim_r, dim_o), 'invisibles': (inv_r, inv_o), 'cellules': {}, 'inconnus': {},
                'meme_ordre': [i for i in ref if i in obt] == [i for i in obt if i in ref]}
    for ident in sorted(set(ref) | set(obt)):
        if ident not in obt:
            resultat['cellules'][ident] = ['cellule absente de la sortie'] if ref[ident] else []
        elif ident not in ref:
            resultat['cellules'][ident] = ['cellule absente de la référence'] if obt[ident] else []
        else:
            inconnus = []
            resultat['cellules'][ident] = ecarts_cellule(ref[ident], obt[ident], tolerance, inconnus)
            if inconnus:
                resultat['inconnus'][ident] = inconnus
    return resultat

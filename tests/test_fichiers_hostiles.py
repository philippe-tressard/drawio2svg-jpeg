# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Fichiers .drawio hostiles : la conversion ne doit ni planter, ni écrire dans le SVG une ressource
externe, un script ou un nombre non fini. Le convertisseur est lancé comme le ferait un utilisateur,
dans un processus à part, avec les libellés « drawio » puis « natif ».
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from commun import CasDeTest, lancer_convertisseur

SVG_EXTERNE = '<svg xmlns="http://www.w3.org/2000/svg" onload="PIRATE20()"><script>PIRATE21()</script>' \
              '<image href="http://exemple.invalid/PIRATE22.png" width="9" height="9"/><rect width="9" height="9" ' \
              'fill="url(http://exemple.invalid/PIRATE23)"/></svg>'


def cellule(ident, style, geo='x="20" y="20" width="120" height="60"', valeur='x', extra='vertex="1"', parent='1'):
    valeur = valeur.replace('&', '&amp;').replace('<', '&lt;').replace('"', '&quot;')
    style = style.replace('&', '&amp;').replace('<', '&lt;').replace('"', '&quot;')
    return f'<mxCell id="{ident}" value="{valeur}" style="{style}" {extra} parent="{parent}"><mxGeometry {geo} as="geometry"/></mxCell>'


def arete(ident, style, source=None, cible=None, geo='relative="1"', points=''):
    bouts = (f' source="{source}"' if source else '') + (f' target="{cible}"' if cible else '')
    return (f'<mxCell id="{ident}" value="a" style="{style}" edge="1" parent="1"{bouts}><mxGeometry {geo} as="geometry">'
            f'{points}</mxGeometry></mxCell>')


def page(cellules) -> str:
    return ('<mxfile><diagram name="H" id="h"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
            + ''.join(cellules) + '</root></mxGraphModel></diagram></mxfile>')


NOMBRES = ('nan', 'inf', '-inf', 'Infinity', '1e308', '-1e308', '1e400', '0x10', '1_0', '', ' ', '--1')
CAS = {
    'couleurs': [cellule(f'c{i}', f'html=1;{cle}=url(http://exemple.invalid/PIRATE1{i});whiteSpace=wrap;')
                 for i, cle in enumerate(('labelBorderColor', 'labelBackgroundColor', 'fillColor', 'strokeColor', 'fontColor',
                                          'gradientColor', 'swimlaneFillColor', 'imageBorder', 'imageBackground',
                                          'separatorColor'))]
    + [cellule('c20', 'html=1;fontFamily=";}</style><script>PIRATE30()</script>;fontColor="><script>PIRATE31()</script>'),
       cellule('c21', 'html=1;fillColor=light-dark(url(http://exemple.invalid/PIRATE32),#fff);'),
       cellule('c22', 'swimlane;html=1;fillColor=expression(PIRATE33);labelBorderColor=javascript:PIRATE34')],
    'nombres': [cellule(f'n{i}{j}', f'html=1;glass=1;shadow=1;rounded=1;{cle}={v};', valeur='nombre')
                for i, cle in enumerate(('strokeWidth', 'arcSize', 'rotation', 'opacity', 'fontSize', 'spacing', 'startSize',
                                         'fillOpacity', 'perimeterSpacing', 'size', 'imageWidth', 'dashPattern'))
                for j, v in enumerate(NOMBRES)]
    + [cellule(f'g{j}', 'html=1;', f'x="{v}" y="{v}" width="{v}" height="{v}"') for j, v in enumerate(NOMBRES)]
    + [cellule('s1', 'swimlane;html=1;startSize=1e308;rounded=1;arcSize=nan;footerSize=inf;'),
       cellule('s2', 'shape=cylinder3;size=nan;html=1;'), cellule('s3', 'shape=mxgraph.aws4.group;grIcon=../../x;html=1;')],
    'ports': [cellule('p1', 'html=1;'), cellule('p2', 'html=1;', 'x="300" y="200" width="100" height="50"'),
              arete('e1', 'html=1;sourcePort=p1;targetPort=p1;', 'p1', 'p1'),
              arete('e2', 'html=1;sourcePort=e2;targetPort=e1;', 'p1', 'p2'),
              arete('e3', 'html=1;sourcePort=1;targetPort=0;', 'p1', 'p2'),
              arete('e4', 'html=1;sourcePort=absent;', 'e4', 'e4'),
              arete('e5', 'html=1;', 'e6', 'p2'), arete('e6', 'html=1;', 'e5', 'p1'),
              arete('e7', 'html=1;exitX=nan;exitY=inf;entryX=1e308;entryY=-1e308;entryDx=nan;', 'p1', 'p2'),
              arete('e8', 'html=1;edgeStyle=orthogonalEdgeStyle;jumpStyle=arc;jumpSize=nan;rounded=1;arcSize=inf;', 'p1', 'p2',
                    points='<Array as="points"><mxPoint x="1e308" y="nan"/><mxPoint x="inf" y="5"/></Array>'),
              arete('e9', 'html=1;curved=1;jumpStyle=sharp;startArrow=ERmany;endArrow=block;startSize=nan;endSize=1e308;',
                    'p2', 'p1', points='<Array as="points"><mxPoint x="200" y="-1e7"/><mxPoint x="1e7" y="100"/></Array>'),
              arete('e10', 'html=1;shape=flexArrow;width=nan;endWidth=inf;', 'p1', 'p2'),
              arete('e11', 'html=1;shape=link;edgeStyle=elbowEdgeStyle;jumpStyle=gap;', None, None,
                    'relative="1"', '<mxPoint x="nan" y="0" as="sourcePoint"/><mxPoint x="50" y="inf" as="targetPoint"/>')],
    'debordements': [cellule('d1', 'html=1;overflow=fill;', 'x="0" y="0" width="0" height="0"', '<b>plein</b>'),
                     cellule('d2', 'html=1;overflow=fill;whiteSpace=wrap;', 'x="0" y="0" width="1e7" height="1e7"', 'géant'),
                     cellule('d3', 'html=1;overflow=width;', 'x="0" y="0" width="-50" height="-50"', 'négatif'),
                     cellule('d4', 'html=1;overflow=hidden;rotation=37;', 'x="0" y="0" width="1e-9" height="1e-9"', 'infime'),
                     cellule('d5', 'html=1;overflow=block;whiteSpace=wrap;fontSize=1e9;', valeur='énorme')],
    'polices': [cellule('f1', 'html=1;overflow=hidden;fontSize=200000;', valeur='géant rogné'),
                cellule('f2', 'html=1;overflow=hidden;whiteSpace=wrap;', 'x="200" y="20" width="120" height="60"',
                        '<font style="font-size:99999px" face="a;background:url(http://exemple.invalid/PIRATE53)">A</font>'
                        '<span style="font-size:1.2.3px;font-family:x)y(z">b</span><font size="9e99">c</font>'),
                cellule('f3', 'html=1;fontSize=0;', 'x="20" y="120" width="120" height="60"', 'nul'),
                cellule('f4', 'html=1;fontSize=-12;fontFamily=../../../etc/x)y(url(z;', 'x="200" y="120" width="120" height="60"', 'négatif'),
                cellule('f5', 'text;html=1;fontSize=3000;rotation=45;opacity=50;', 'x="20" y="220" width="120" height="60"', 'W')],
    'images': [cellule('i1', 'shape=image;image=img/../../../../etc/PIRATE40;html=1;'),
               cellule('i2', 'shape=image;image=img/lib/../../../PIRATE41.svg;html=1;'),
               cellule('i3', 'shape=image;image=/etc/PIRATE42;html=1;'),
               cellule('i4', 'shape=image;image=data:image/svg+xml,' + SVG_EXTERNE.replace(';', '%3B') + ';html=1;'),
               cellule('i5', 'shape=image;image=data:image/png,AAAA;html=1;'),
               cellule('i6', 'shape=image;image=data:text/html,<script>PIRATE44()</script>;html=1;'),
               cellule('i7', 'shape=label;image=//exemple.invalid/PIRATE45.png;html=1;'),
               cellule('i8', 'shape=mxgraph.../../../etc/PIRATE46;html=1;'),
               cellule('i9', 'shape=image;image=img\\..\\..\\PIRATE47;html=1;')],
    'tirets': [cellule(f'z{i}', f'html=1;dashed=1;dashPattern={motif};rounded=1;', f'x="{i * 150}" y="20" width="120" height="60"')
               for i, motif in enumerate(('0 0', '-3 3', '1e-9 1e-9', '0.000001 0.000001', '0.01', 'nan 3', '3 inf', '1e7 1e7',
                                          '3 0 3', ',,,', 'a b', '1 2 3 4 5 6 7 8 9 ' * 500))]
    + [arete('z90', 'html=1;dashed=1;dashPattern=0.00001 0.00001;strokeWidth=5;fixDash=1;', None, None, 'relative="1"',
             '<mxPoint x="0" y="200" as="sourcePoint"/><mxPoint x="1800" y="260" as="targetPoint"/>')],
    'cycles': [cellule('k1', 'html=1;', parent='k2'), cellule('k2', 'html=1;', parent='k1'),
               cellule('k3', 'html=1;', parent='k3'), cellule('k4', 'html=1;', parent='absent'),
               cellule('k5', 'html=1;'), cellule('k5', 'html=1;fillColor=#f00;'),
               cellule('k6', 'html=1;', 'x="0.5" y="0" relative="1"', parent='k6b', extra='vertex="1" connectable="0"'),
               arete('k6b', 'html=1;', 'k6', 'k6'),
               arete('k7', 'html=1;', 'k3', 'k1'), arete('k8', 'html=1;sourcePort=k1;targetPort=k3;', 'k5', 'k5'),
               arete('k9', 'html=1;sourcePort=k2;', 'k5', 'k4')],
    'profondeur': [cellule(f'q{i}', 'html=1;container=1;', 'x="1" y="1" width="50" height="30"',
                           parent=f'q{i - 1}' if i else '1') for i in range(6000)],
    'texte': [cellule('t1', 'html=1;whiteSpace=wrap;', valeur='<b>' * 20000 + 'profond' + '</b>' * 20000),
              cellule('t2', 'html=1;whiteSpace=wrap;', valeur='mot ' * 100000),
              cellule('t3', 'html=1;', valeur='<table>' * 3000 + '<tr><td>x'),
              cellule('t4', 'html=1;', valeur='<font size="1e400" color="url(http://exemple.invalid/PIRATE50)" '
                                               'face="\';PIRATE51">x</font><span style="font-size:nanpx;color:expression(PIRATE52)">y</span>'),
              cellule('t6', 'html=1;', valeur='<span style="background:image-set(\'http://exemple.invalid/PIRATE54\' 1x)">a</span>'
                                               '<span style="background-image:-webkit-image-set(\'//exemple.invalid/PIRATE55\' 1x);'
                                               'color:red">b</span><span style="cursor:image-set(\'PIRATE56.png\' 2x), auto">c</span>'),
              cellule('t5', 'html=0;', valeur='\t\n \U0001F600 \u202e ' + 'W' * 5000)],
}
BRUTS = {
    'entites': '<?xml version="1.0"?><!DOCTYPE m [<!ENTITY a "PIRATE60PIRATE60"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">'
               '<!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;"><!ENTITY d "&c;&c;&c;&c;&c;&c;&c;&c;"><!ENTITY e "&d;&d;&d;&d;&d;&d;&d;&d;">'
               '<!ENTITY f "&e;&e;&e;&e;&e;&e;&e;&e;"><!ENTITY g "&f;&f;&f;&f;&f;&f;&f;&f;"><!ENTITY x SYSTEM "file:///etc/passwd">]>'
               '<mxfile><diagram name="E" id="e"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
               '<mxCell id="a" value="&g;&x;" style="html=1;" vertex="1" parent="1"><mxGeometry width="90" height="40" '
               'as="geometry"/></mxCell></root></mxGraphModel></diagram></mxfile>',
    'vide': '', 'pas_xml': 'PIRATE70 <<<', 'sans_page': '<mxfile/>', 'sans_racine': '<mxfile><diagram>!!!pas du base64</diagram></mxfile>',
}
INTERDITS = (re.compile(r'PIRATE(?!\w*</)', re.I), re.compile(r'https?://(?!www\.w3\.org/)'), re.compile(r'javascript:', re.I),
             re.compile(r'file:', re.I), re.compile(r'url\((?!#)'), re.compile(r'<script', re.I), re.compile(r'\bon[a-z]+\s*=', re.I),
             re.compile(r'expression\(', re.I), re.compile(r'@import', re.I))
NON_FINI = re.compile(r'(?<![\w#.-])(nan|inf|infinity)(?![\w-])', re.I)


def controler_svg(chemin) -> list:
    """Défauts du SVG : mal formé, ressource externe ou script hors du texte affiché, nombre non fini."""
    texte = chemin.read_text(encoding='utf-8')
    try:
        racine = ET.fromstring(texte)
    except ET.ParseError as e:
        return [f'SVG mal formé : {e}']
    defauts = []
    for noeud in racine.iter():
        for cle, v in noeud.attrib.items():
            if cle.rsplit('}', 1)[-1].lower().startswith('on'):
                defauts.append(f'attribut d\'événement {cle}')
            if cle.rsplit('}', 1)[-1] in ('href', 'src') and not v.startswith(('#', 'data:image/')):
                defauts.append(f'{cle}="{v[:60]}"')
            if cle != 'content' and (any(m.search(v) for m in INTERDITS[1:]) or 'PIRATE' in v) \
                    and noeud.tag.rsplit('}', 1)[-1] != 'svg':
                defauts.append(f'{noeud.tag.rsplit("}", 1)[-1]} {cle}="{v[:80]}"')
            if cle.rsplit('}', 1)[-1] in ('d', 'x', 'y', 'width', 'height', 'transform', 'points', 'rx', 'ry', 'cx', 'cy', 'r',
                                         'stroke-width', 'viewBox', 'x1', 'y1', 'x2', 'y2') and NON_FINI.search(v):
                defauts.append(f'nombre non fini : {cle}="{v[:60]}"')
        if noeud.tag.rsplit('}', 1)[-1] in ('script', 'iframe', 'object', 'embed', 'link', 'meta'):
            defauts.append(f'élément <{noeud.tag.rsplit("}", 1)[-1]}>')
    return defauts


ENTREES = {**{nom: page(cellules) for nom, cellules in CAS.items()}, **BRUTS}
VARIANTES = ((), ('--texte', 'natif'))


class FichiersHostiles(CasDeTest):

    def convertir(self, nom: str) -> None:
        """Convertit un fichier hostile dans les deux variantes ; le délai du lancement (300 s) ne
        mesure rien : il fait d'un blocage un échec."""
        travail = self.dossier_temporaire()
        entree = travail / f'{nom}.drawio'
        entree.write_text(ENTREES[nom], encoding='utf-8', newline='\n', errors='replace')
        for variante in VARIANTES:
            with self.subTest(variante=' '.join(variante) or 'drawio'):
                sortie = travail / (nom + ('_natif' if variante else ''))
                r = lancer_convertisseur(str(entree), '-o', str(sortie), *variante)
                svg = sortie / f'{nom}.svg'
                self.assertNotIn('Traceback', r.stderr)
                self.assertIn(r.returncode, (0, 1, 2), r.stderr[-800:])
                # Code 1 : entrée refusée proprement ; sinon le SVG doit exister.
                self.assertTrue(r.returncode == 1 or svg.exists(), f'code {r.returncode}, SVG absent : {r.stderr[-400:]}')
                self.assertEqual(controler_svg(svg)[:4] if svg.exists() else [], [])

    def test_nombre_de_fichiers(self):
        self.assertEqual(len(ENTREES), 15)


def _essai(nom: str):
    return lambda self: self.convertir(nom)


for _nom in ENTREES:
    setattr(FichiersHostiles, f'test_{_nom}', _essai(_nom))

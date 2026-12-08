# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Gabarits de draw.io face à des descriptions hostiles (inclusion de soi, tailles nulles, nombres et
couleurs illisibles), puis gabarits réels sous des styles et des boîtes extrêmes.
"""
from __future__ import annotations

import math
import time
import xml.etree.ElementTree as ET

from commun import CasDeTest
from gabarits_hostiles import BOITE, STYLE, Serie

from d2i import gabarits, scene
from d2i.formes import peinture
from d2i.styles import analyser


def descriptions_hostiles(h) -> None:
    """Inclusion de soi, tailles nulles, nombres illisibles : jamais d'exception ni de nombre non fini."""
    b = gabarits.Bibliotheque(None)


    def gabarit(xml: str, nom: str = 'mxgraph.t.a') -> gabarits.Gabarit:
        g = gabarits.Gabarit(ET.fromstring(xml), b)
        b._gabarits[nom] = g
        return g


    def dessin(titre: str, g, attendu=None):
        r = h.sans_exception(titre, lambda: g.dessiner(BOITE, STYLE, peinture(STYLE)))
        if isinstance(r, list):
            finis = all(math.isfinite(v) for e in r if isinstance(e, scene.Forme)
                        for v in [x for c in e.cmds for x in c[1:]] + list(e.params) + [e.epaisseur])
            ok = finis and (attendu is None or len(r) == attendu)
            h.verifier(titre, ok, f'{len(r)} élément(s), nombres finis : {finis} ; signalé : {b.signalements}')
            b.signalements.clear()
        return r


    RECT = '<rect x="0" y="0" w="10" h="10"/><fillstroke/>'
    debut = time.time()
    dessin('gabarit qui s\'inclut lui-même', gabarit(
        f'<shape name="a" w="10" h="10"><foreground>{RECT}<include-shape name="mxgraph.t.a" x="1" y="1" w="8" h="8"/>'
        '</foreground></shape>'))
    dessin('gabarit qui s\'inclut lui-même trois fois (croissance exponentielle)', gabarit(
        '<shape name="a" w="10" h="10"><foreground>' + RECT
        + '<include-shape name="mxgraph.t.a" x="1" y="1" w="8" h="8"/>' * 3 + '</foreground></shape>'))
    gabarit(f'<shape name="b" w="10" h="10"><foreground>{RECT}<include-shape name="mxgraph.t.a" x="0" y="0" w="10" h="10"/>'
            '</foreground></shape>', 'mxgraph.t.b')
    dessin('deux gabarits qui s\'incluent l\'un l\'autre', gabarit(
        f'<shape name="a" w="10" h="10"><foreground>{RECT}<include-shape name="mxgraph.t.b" x="0" y="0" w="10" h="10"/>'
        '</foreground></shape>'))
    h.verifier('inclusions : temps borné', time.time() - debut < 10, f'{time.time() - debut:.2f} s')
    dessin('inclusion d\'un gabarit inconnu', gabarit(
        f'<shape name="a" w="10" h="10"><foreground>{RECT}<include-shape name="mxgraph.t.zzz" x="0" y="0" w="1" h="1"/>'
        '</foreground></shape>'), attendu=1)
    imbrique = '<path>' * 5000 + '<move x="0" y="0"/><line x="5" y="5"/>' + '</path>' * 5000
    dessin('5000 chemins emboîtés', gabarit(f'<shape name="a" w="10" h="10"><foreground>{imbrique}<stroke/></foreground></shape>'))
    for attributs in ('w="0" h="0"', 'w="0" h="10"', 'w="abc" h="-5"', 'w="-10" h="-10"', 'w="1e-320" h="1e308"',
                      'w="Infinity" h="NaN"', 'w="" h=""', ''):
        dessin(f'taille de référence {attributs or "(absente)"}', gabarit(
            f'<shape name="a" {attributs}><foreground>{RECT}<path><move x="1" y="1"/><line x="5" y="9"/>'
            '<arc rx="2" ry="2" x-axis-rotation="0" large-arc-flag="0" sweep-flag="1" x="9" y="9"/></path><stroke/>'
            '<ellipse x="1" y="1" w="3" h="3"/><fill/></foreground></shape>'))
    TORDU = ('<shape name="a" w="10" h="10" strokewidth="abc"><background><path><move x="NaN" y="1"/><line x="abc" y="2"/>'
             '<quad x1="1e999" y1="0" x2="5" y2="5"/><curve x1="1" y1="1" x2="" y2="-Infinity" x3="3" y3="3"/>'
             '<arc rx="abc" ry="0" x-axis-rotation="1e400" large-arc-flag="2" sweep-flag="x" x="9" y="9"/><close/></path>'
             '<fillstroke/></background><foreground><strokewidth width="NaN"/><dashed dashed="1"/>'
             '<dashpattern pattern="a b  1e999 -3"/><rect x="x" y="1" w="1e999" h="2"/><stroke/>'
             '<roundrect x="1" y="1" w="5" h="5" arcsize="-1e309"/><fillstroke/><ellipse x="1" y="1" w="-5" h="NaN"/><fill/>'
             '<alpha alpha="abc"/><fillalpha alpha="-7"/><strokealpha alpha="1e999"/><linejoin join="zzz"/><linecap cap=""/>'
             '<miterlimit limit="abc"/><fontsize size="abc"/><fontstyle style="1e999"/><fontfamily family=""/>'
             '<fontcolor color="url(http://x/)"/><fillcolor color="url(#a)"/><strokecolor color="javascript:alert(1)"/>'
             '<text str="x" x="NaN" y="1"/><text str="ok" x="1" y="1" rotation="abc"/><text>alert(1)</text>'
             '<image src="http://exemple.invalid/a.png" x="0" y="0" w="5" h="5"/><restore/><restore/><save/><save/>'
             '<inconnu/><rect x="1" y="1" w="2" h="2"/><fillstroke/><stroke/><fill/></foreground></shape>')
    r = dessin('description aux nombres et couleurs illisibles', gabarit(TORDU))
    h.verifier('aucune couleur à ressource ni script dans le résultat', isinstance(r, list) and not any(
        'url' in str(getattr(e, cle, '') or '') or 'script' in str(getattr(e, cle, '') or '')
        for e in r for cle in ('fond', 'trait', 'couleur')))


def gabarits_reels_extremes(h) -> None:
    """Trois gabarits du vrai lot sous des styles et des boîtes extrêmes : 7 × 5 × 3 dessins."""
    dessins = 0
    for texte in ('strokeWidth=nan;opacity=nan;fillOpacity=inf;dashed=1;dashPattern=a b', 'strokeWidth=1e308;dashed=1;',
                  'strokeWidth=-5;direction=north;pointerEvents=1', 'opacity=0;lineShape=1;fixDash=1;dashed=1',
                  'fillColor=none;strokeColor=none', 'fillColor=url(#x);strokeColor=expression(1);direction=south',
                  'rotation=abc;flipH=1;linecap=zzz;linejoin=;accentColor=none;fillColor2=default'):
        for boite in (BOITE, (0.0, 0.0, 0.0, 0.0), (5.0, 5.0, -10.0, 20.0), (0.0, 0.0, 1e-9, 1e9), (1e300, -1e300, 1e300, 1e300)):
            style = analyser(texte, False)
            for nom in ('mxgraph.aws4.flow_logs', 'mxgraph.ios7.icons.envelope_(message)', 'mxgraph.android.phone2'):
                vrai = gabarits.bibliotheque().gabarit(nom)
                r = h.sans_exception(f'{nom} / {texte[:30]} / {boite}', lambda: vrai.dessiner(boite, style, peinture(style)))
                if not isinstance(r, list):
                    break
                dessins += 1
    h.verifier('gabarits réels sous styles et boîtes extrêmes : aucune exception (105 dessins)', dessins == 105,
               f'{dessins} dessins')
    gabarits.bibliotheque().signalements.clear()


class DescriptionsDeGabarits(CasDeTest):

    def test_descriptions_hostiles(self):
        h = Serie('Descriptions de gabarit hostiles', self.dossier_temporaire())
        descriptions_hostiles(h)
        self.conclure(h.bilan, au_moins=16)

    def test_gabarits_reels_sous_styles_et_boites_extremes(self):
        self.exiger_bibliotheque()
        self.addCleanup(gabarits.choisir_dossier, None)
        h = Serie('Gabarits réels, styles et boîtes extrêmes', self.dossier_temporaire())
        gabarits_reels_extremes(h)
        self.conclure(h.bilan, au_moins=1)

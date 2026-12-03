# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-FileCopyrightText: 2006-2015 JGraph Ltd, Gaudenz Alder (mxGraph)
# SPDX-FileCopyrightText: 2006-2026 JGraph Holdings Ltd, draw.io AG (draw.io)
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Lot de gabarits de draw.io (`stencils.min.js`) : lecture, décodage, fichiers d'un gabarit.

Le lot associe à chaque fichier de gabarits (« aws4.xml », « ios7/icons.xml »…) un texte
base64 : un flux deflate brut, puis un format binaire qui reconstitue l'arbre XML. Ce module
porte le décodeur écrit à la fin de `stencils.min.js` et, pour savoir quels fichiers lire
pour un gabarit, `mxStencilRegistry.getBasenameForStencil` (Graph.js) et la table
`mxStencilRegistry.libraries` (Editor.js).

Le lot est une donnée non fiable : rien n'en est exécuté, les tailles sont bornées, et un
nom de gabarit ne sert jamais à construire un chemin (ce n'est qu'une clé de la table du lot).
"""
from __future__ import annotations

import base64
import os
import re
import struct
import xml.etree.ElementTree as ET
import zlib

NOM_LOT = 'stencils.min.js'
TAILLE_MAX_LOT = 64 * 1024 * 1024               # le fichier du lot lui-même
TAILLE_MAX_DECOMPRESSEE = 64 * 1024 * 1024      # un fichier de gabarits décompressé (bombe de décompression)
NOEUDS_MAX = 2_000_000          # nœuds XML d'un fichier ; le plus gros du lot (aws4.xml) en compte 117 000
OCTETS_MAX_NOMBRE = 9           # un nombre du lot tient sur 9 octets de 7 bits (entier de JavaScript)
REMONTER = 255                  # opération « fin des enfants, retour au parent »

# Entrée du lot : « f['aws4.xml'] = '<base64>'; », une par ligne.
_ENTREE = re.compile(r"f\['([^'\\]+)'\] = '([A-Za-z0-9+/=]*)';\s*$")
# Nœuds dont les coordonnées sont cumulées d'un nœud à l'autre (tables `draw`, `xs` et `ys` du décodeur).
_TRACES = frozenset(('move', 'line', 'quad', 'curve', 'arc', 'rect', 'roundrect', 'ellipse', 'text',
                     'image', 'include-shape'))
_ABSCISSES = frozenset(('x', 'x1', 'x2', 'x3'))
_ORDONNEES = frozenset(('y', 'y1', 'y2', 'y3'))

# Port de mxStencilRegistry.libraries : préfixe du nom de gabarit → fichiers XML du lot à lire.
# Les fichiers JavaScript de la table d'origine (formes codées) n'y figurent pas : une entrée
# vide veut dire « aucun gabarit XML pour ce préfixe », et non « fichier du même nom ».
BIBLIOTHEQUES = {
    'mockup': (), 'arrows2': (), 'atlassian': ('atlassian.xml',), 'bpmn': ('bpmn.xml',),
    'bpmn2': ('bpmn.xml',), 'c4': (), 'cisco19': ('cisco19.xml',),
    'cisco_safe': tuple(f'cisco_safe/{n}.xml' for n in (
        'architecture', 'business_icons', 'capability', 'design', 'iot_things_icons',
        'people_places_things_icons', 'security_icons', 'technology_icons', 'threat')),
    'dfd': (), 'er': (), 'kubernetes': ('kubernetes.xml', 'kubernetes2.xml'),
    'flowchart': ('flowchart.xml',), 'ios': (), 'rackGeneral': ('rack/general.xml',),
    'rackF5': ('rack/f5.xml',), 'lean_mapping': ('lean_mapping.xml',), 'basic': ('basic.xml',),
    'ios7icons': ('ios7/icons.xml',), 'ios7ui': ('ios7/misc.xml',), 'android': ('android/android.xml',),
    'electrical/abstract': ('electrical/abstract.xml',),
    'electrical/logic_gates': ('electrical/logic_gates.xml',),
    'electrical/miscellaneous': ('electrical/miscellaneous.xml',),
    'electrical/signal_sources': ('electrical/signal_sources.xml',),
    'electrical/electro-mechanical': ('electrical/electro-mechanical.xml',),
    'electrical/transmission': ('electrical/transmission.xml',),
    'infographic': (), 'mockup/buttons': (), 'mockup/containers': (), 'mockup/forms': (),
    'mockup/graphics': ('mockup/misc.xml',), 'mockup/markup': (), 'mockup/misc': ('mockup/misc.xml',),
    'mockup/navigation': ('mockup/misc.xml',), 'mockup/text': (), 'floorplan': ('floorplan.xml',),
    'bootstrap': ('bootstrap.xml',), 'gmdl': ('gmdl.xml',), 'gcp2': ('gcp2.xml',),
    'cloudflare': ('cloudflare.xml',), 'ibm': ('ibm.xml',), 'ibmcloud': ('ibm_cloud.xml',),
    'cabinets': ('cabinets.xml',), 'archimate': (), 'archimate4': (), 'archimate3': (), 'sysml': (),
    'eip': ('eip.xml',), 'networks': ('networks.xml',), 'networks2': ('networks2.xml',),
    'atlassian2': ('atlassian2.xml',), 'aws3d': ('aws3d.xml',), 'aws4': ('aws4.xml',),
    'aws4b': ('aws4.xml',), 'uml25': (),
    'veeam': ('veeam/2d.xml', 'veeam/3d.xml', 'veeam/veeam.xml'),
    'veeam2': ('veeam/2d.xml', 'veeam/3d.xml', 'veeam/veeam2.xml'),
    'pid2inst': (), 'pid2misc': ('pid/misc.xml',), 'pid2valves': (),
    'pidFlowSensors': ('pid/flow_sensors.xml',), 'salesforce': ('salesforce.xml',),
    'sap': ('sap.xml',), 'emoji': (),
}


class ErreurLot(Exception):
    """Lot ou fichier de gabarits illisible, ou refusé parce que trop gros."""


def prefixe_du_gabarit(nom: str) -> str | None:
    """Port de mxStencilRegistry.getBasenameForStencil : « mxgraph.a.b.forme » → « a/b »."""
    parties = nom.split('.')
    if len(parties) < 2 or parties[0] != 'mxgraph':
        return None
    return '/'.join(parties[1:-1] if len(parties) > 2 else parties[1:])


def fichiers_du_gabarit(nom: str) -> tuple:
    """Fichiers du lot où chercher le gabarit `nom` (choix fait par mxStencilRegistry.getStencil)."""
    prefixe = prefixe_du_gabarit(nom)
    if prefixe is None:
        return ()
    if prefixe in BIBLIOTHEQUES:
        return BIBLIOTHEQUES[prefixe]
    return (prefixe.replace('_-_', '_', 1) + '.xml',)


def formes_nommees(racine):
    """Couples (nom de gabarit, nœud `shape`) d'un fichier : port de mxStencilRegistry.parseStencilSet.

    Nom = nom du paquet + « . » + nom de la forme, espaces remplacés par « _ », le tout en minuscules.
    """
    if racine.tag == 'stencils':
        for jeu in racine:
            if jeu.tag == 'shapes':
                yield from formes_nommees(jeu)
        return
    paquet = racine.get('name')
    prefixe = (paquet + '.').lower() if paquet is not None else ''
    for forme in racine:
        nom = forme.get('name')
        if nom is not None:
            yield prefixe + nom.replace(' ', '_').lower(), forme


def _texte_js(n: int) -> str:
    """String(n / 1000) de JavaScript : les entiers s'écrivent sans décimale."""
    v = n / 1000
    return str(int(v)) if v == int(v) else repr(v)


def _decompresser(texte: str) -> bytes:
    flux = zlib.decompressobj(-15)
    donnees = flux.decompress(base64.b64decode(texte, validate=True), TAILLE_MAX_DECOMPRESSEE + 1)
    if len(donnees) > TAILLE_MAX_DECOMPRESSEE:
        raise ErreurLot(f'plus de {TAILLE_MAX_DECOMPRESSEE >> 20} Mo une fois décompressé')
    if not flux.eof:
        raise ErreurLot('flux compressé incomplet')
    return donnees


def _decoder(donnees: bytes) -> ET.Element:
    """Arbre XML d'un fichier décompressé (port de `decode`, fin de stencils.min.js).

    Cinq sections, dont les longueurs occupent les 20 premiers octets : opérations, abscisses,
    ordonnées, autres nombres, chaînes séparées par un octet nul. Un nombre est un entier en
    millièmes, écrit en longueur variable et en écart avec la valeur précédente de sa série.
    """
    sections, debut = [], 20
    for longueur in struct.unpack_from('>5I', donnees):
        sections.append(donnees[debut:debut + longueur])
        debut += longueur
    ops, chaines = sections[0], iter(sections[4].decode('utf-8', 'replace').split('\0'))
    curseurs = [0, 0, 0, 0]         # position de lecture dans chacune des quatre premières sections
    textes = {}                     # nombre → son écriture, partagée par les valeurs répétées

    def octet() -> int:
        curseurs[0] += 1
        return ops[curseurs[0] - 1]

    def nombre(serie: int) -> int:
        """Entier suivant de la série : longueur variable, signe replié sur le bit de poids faible."""
        n = 0
        for rang in range(OCTETS_MAX_NOMBRE):
            c = sections[serie][curseurs[serie]]
            curseurs[serie] += 1
            n += (c & 127) << (7 * rang)
            if not c & 128:
                return -(n + 1) // 2 if n % 2 else n // 2
        raise ErreurLot('nombre trop long')

    def ecrire(n: int) -> str:
        if n not in textes:
            textes[n] = _texte_js(n)
        return textes[n]

    noms, attributs = [], []
    racine = ET.Element('document')
    parent, ancetres, restant = racine, [], NOEUDS_MAX
    x = y = 0
    autres = {}                     # « nœud attribut » → dernière valeur de cette série
    while curseurs[0] < len(ops):
        op = octet()
        if op == REMONTER:
            parent = ancetres.pop()
            continue
        if op >> 1 == len(noms):
            noms.append(next(chaines))
        nom = noms[op >> 1]
        restant -= 1
        if restant < 0:
            raise ErreurLot(f'plus de {NOEUDS_MAX} nœuds')
        noeud = ET.SubElement(parent, nom)
        cumule = nom in _TRACES
        if nom == 'shape':          # les séries repartent de zéro à chaque forme
            x = y = 0
            autres = {}
        for _ in range(octet()):
            rang = octet()
            if rang == len(attributs):
                attributs.append(next(chaines))
            attribut = attributs[rang]
            if octet() == 0:
                noeud.set(attribut, next(chaines))
            elif cumule and attribut in _ABSCISSES:
                x += nombre(1)
                noeud.set(attribut, ecrire(x))
            elif cumule and attribut in _ORDONNEES:
                y += nombre(2)
                noeud.set(attribut, ecrire(y))
            else:
                cle = nom + ' ' + attribut
                autres[cle] = autres.get(cle, 0) + nombre(3)
                noeud.set(attribut, ecrire(autres[cle]))
        if not op & 1:              # bit de poids faible à 0 : le nœud a des enfants
            ancetres.append(parent)
            parent = noeud
    return racine[0]


def decoder(texte: str) -> ET.Element:
    """Racine `<shapes name="…">` d'un fichier du lot ; lève ErreurLot s'il est illisible."""
    try:
        return _decoder(_decompresser(texte))
    except (ValueError, zlib.error, struct.error, IndexError, StopIteration, OverflowError) as e:
        raise ErreurLot(f'contenu illisible ({type(e).__name__})') from e


class Lot:
    """Table « nom de fichier → texte encodé » du lot ; chaque fichier est décodé à la demande."""

    def __init__(self, chemin: str):
        self.chemin = chemin
        self._encodes = None
        self._arbres = {}

    def _table(self) -> dict:
        if self._encodes is None:
            if os.path.getsize(self.chemin) > TAILLE_MAX_LOT:
                raise ErreurLot(f'lot de plus de {TAILLE_MAX_LOT >> 20} Mo')
            with open(self.chemin, encoding='utf-8', errors='replace') as f:
                self._encodes = dict(m.groups() for m in map(_ENTREE.match, f) if m)
        return self._encodes

    def fichiers(self) -> list:
        """Noms des fichiers de gabarits du lot ; lève OSError ou ErreurLot si le lot est illisible."""
        return sorted(self._table())

    def arbre(self, nom: str) -> ET.Element | None:
        """Racine du fichier `nom`, None s'il n'est pas dans le lot ; lève OSError ou ErreurLot."""
        if nom not in self._arbres:
            texte = self._table().get(nom)
            if texte is None:
                return None
            self._arbres[nom] = decoder(texte)
        return self._arbres[nom]

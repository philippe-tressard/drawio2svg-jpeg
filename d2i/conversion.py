# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
"""Conversion d'un fichier draw.io depuis un autre programme Python.

    import d2i

    page = d2i.lire('schema.drawio')            # la première page ; d2i.lire_tout(...) les rend toutes
    svg = page.svg()                            # le SVG, en texte
    image = page.image(echelle=2)               # une image Pillow
    octets = page.jpeg()                        # le JPEG, en octets
    print(page.avertissements)                  # ce qui n'est pas rendu comme draw.io

    resultat = d2i.convertir('schema.drawio', 'sortie')     # écrit les fichiers, comme la commande

Rien ne s'affiche et rien n'arrête le programme appelant : une entrée illisible lève ErreurLecture,
une sortie impossible ErreurSortie, un réglage refusé ValueError.

Les conversions d'un même processus passent l'une après l'autre (un verrou les met en file) : le
dossier de la bibliothèque de formes et la pile d'appels sont communs au processus. Pour convertir en
parallèle, lancer plusieurs processus.
"""
from __future__ import annotations

import io
import json
import os
import sys
import threading
from dataclasses import dataclass, field

from .composition import composer_scene, mode_strict
from .gabarits import choisir_dossier
from .modele import ErreurLecture, charger, charger_tout
from .sortie_svg import texte_svg

FORMATS = ('svg', 'jpg')
TEXTES = ('drawio', 'natif')
THEMES = ('adaptatif', 'clair')
ECHELLE_MAX = 16
TEXTE_DEFAUT, THEME_DEFAUT = 'drawio', 'adaptatif'     # réglages sans demande : lus par la commande, le service, les signatures
ECHELLE_DEFAUT = 1.0
QUALITE_DEFAUT = 92
QUALITE_MAX = 95                # au-delà, Pillow désactive la quantification : fichiers énormes, gain nul
SUFFIXES = ('.drawio.svg', '.drawio.png', '.drawio', '.xml')    # retirés du nom d'entrée pour nommer les sorties
PROFONDEUR_ORDINAIRE = 100      # imbrication de cellules que la pile d'appels ordinaire supporte largement
APPELS_PAR_NIVEAU = 40          # marge d'appels imbriqués par niveau de cellule (parcours et écrivains)
PILE_PAR_NIVEAU = 64 * 1024     # octets de pile réservés par niveau
PILE_MAX = 1024 ** 3
_VERROU = threading.RLock()


class ErreurSortie(Exception):
    """Une sortie demandée n'a pas pu être produite : Pillow absent, image trop grande, dossier refusé."""


def _en_profondeur(fonction, profondeur: int):
    """Exécute `fonction`. Le diagramme se parcourt par récursion : pour une imbrication hors du commun,
    l'exécution passe dans un fil dont la pile et la limite de récursion suivent la profondeur mesurée.
    Les deux réglages, communs au processus, sont rendus tels qu'ils étaient."""
    if profondeur <= PROFONDEUR_ORDINAIRE:
        return fonction()
    issue = {}

    def corps():
        try:
            issue['resultat'] = fonction()
        except BaseException as e:      # rapportée au fil appelant, qui décide
            issue['erreur'] = e

    limite = sys.getrecursionlimit()
    sys.setrecursionlimit(max(limite, APPELS_PAR_NIVEAU * profondeur + 1000))
    try:
        try:
            pile = threading.stack_size(min(PILE_MAX, 16 * 1024 ** 2 + PILE_PAR_NIVEAU * profondeur))
        except (ValueError, RuntimeError):
            return fonction()           # pile non réglable ici : on tente avec celle du fil appelant
        try:
            fil = threading.Thread(target=corps)
            fil.start()
        finally:
            threading.stack_size(pile)
        fil.join()
    finally:
        sys.setrecursionlimit(limite)
    if 'erreur' in issue:
        raise issue['erreur']
    return issue['resultat']


def _parmi(nom: str, valeur, admises: tuple) -> None:
    if valeur not in admises:
        raise ValueError(f'{nom} : « {valeur} » inconnu — attendu : {", ".join(admises)}')


def _nombre(valeur, nature) -> bool:
    return isinstance(valeur, nature) and not isinstance(valeur, bool)


def _echelle(valeur) -> None:
    if not (_nombre(valeur, (int, float)) and 0 < valeur <= ECHELLE_MAX):
        raise ValueError(f'echelle : « {valeur} » refusé — attendu : un nombre supérieur à 0, {ECHELLE_MAX} au plus')


def _qualite(valeur) -> None:
    if not (_nombre(valeur, int) and 1 <= valeur <= QUALITE_MAX):
        raise ValueError(f'qualite : « {valeur} » refusé — attendu : un entier de 1 à {QUALITE_MAX}')


def verifier_reglages(*, texte: str = TEXTE_DEFAUT, theme: str = THEME_DEFAUT, echelle: float = ECHELLE_DEFAUT,
                      qualite: int = QUALITE_DEFAUT) -> None:
    """Lève ValueError si un réglage de sortie est refusé — avant tout travail, pour qui veut
    distinguer une demande mal formée d'un défaut de conversion."""
    _parmi('texte', texte, TEXTES)
    _parmi('theme', theme, THEMES)
    _echelle(echelle)
    _qualite(qualite)


class Page:
    """Une page d'un fichier draw.io. Sa scène se calcule une fois, au premier rendu demandé ;
    le SVG et l'image en sont deux écritures."""

    def __init__(self, diagramme, mesureur):
        self._diagramme, self._mesureur, self._scene = diagramme, mesureur, None

    def _executer(self, fonction):
        with _VERROU:
            try:
                return _en_profondeur(fonction, self._diagramme.profondeur)
            except RecursionError:
                raise ErreurLecture(f'page « {self.nom} » : {self._diagramme.profondeur} niveaux de cellules '
                                    'imbriquées, trop pour la pile d\'appels de cette machine') from None

    @property
    def scene(self):
        if self._scene is None:
            self._scene = self._executer(lambda: composer_scene(self._diagramme, self._mesureur))
        return self._scene

    @property
    def nom(self) -> str:
        return self._diagramme.nom

    @property
    def largeur(self) -> int:
        return self.scene.largeur

    @property
    def hauteur(self) -> int:
        return self.scene.hauteur

    @property
    def avertissements(self) -> list:
        """Ce que le programme n'a pas pu rendre comme draw.io."""
        return list(self.scene.journal.avertissements)

    @property
    def erreurs(self) -> list:
        """Ce qui manque au dessin par un défaut du programme : s'il y en a, la sortie est incomplète."""
        return list(self.scene.journal.erreurs)

    def svg(self, texte: str = TEXTE_DEFAUT, theme: str = THEME_DEFAUT) -> str:
        """Le SVG de la page. `texte` : « drawio » (HTML embarqué, comme draw.io) ou « natif » (<text>) ;
        `theme` : « adaptatif » (suit le thème clair ou sombre) ou « clair »."""
        _parmi('texte', texte, TEXTES)
        _parmi('theme', theme, THEMES)
        if texte == 'natif' and self._mesureur is None:
            raise ErreurSortie('le texte natif demande Pillow (pip install pillow)')
        scene = self.scene
        return self._executer(lambda: texte_svg(scene, texte, theme))

    def image(self, echelle: float = 1.0):
        """L'image Pillow (RVB) de la page, à `echelle` pixels par unité du diagramme."""
        _echelle(echelle)
        if self._mesureur is None:
            raise ErreurSortie('l\'image demande Pillow (pip install pillow)')
        from .sortie_jpeg import rendre
        scene = self.scene
        try:
            return self._executer(lambda: rendre(scene, self._mesureur, echelle))
        except ValueError as e:         # image trop grande pour un JPEG ou pour la mémoire
            raise ErreurSortie(str(e)) from None

    def jpeg(self, echelle: float = ECHELLE_DEFAUT, qualite: int = QUALITE_DEFAUT) -> bytes:
        """Le JPEG de la page, en octets ; `qualite` de 1 à 95."""
        _qualite(qualite)
        from .sortie_jpeg import encoder_jpeg
        tampon = io.BytesIO()
        encoder_jpeg(self.image(echelle), tampon, qualite)
        return tampon.getvalue()


def _mesureur():
    """Mesureur de texte, ou None si Pillow n'est pas installé."""
    try:
        from .polices import Mesureur
    except ImportError:
        return None
    return Mesureur()


def _bibliotheque(dossier) -> None:
    if dossier is not None:
        if not os.path.isdir(dossier):
            raise ValueError(f'bibliotheque : {dossier} n\'est pas un dossier')
        choisir_dossier(os.fspath(dossier))


def lire(source, page: int = 1, *, nom: str | None = None, bibliotheque=None) -> Page:
    """La page numéro `page` (à partir de 1) d'un fichier draw.io.

    `source` : le chemin d'un .drawio, .xml, .drawio.svg ou .drawio.png, ou le contenu d'un tel
    fichier en octets — `nom` le nomme alors dans les messages. `bibliotheque` désigne une autre
    copie locale de la bibliothèque de formes de draw.io, pour tout le processus."""
    if not (_nombre(page, int) and page >= 1):
        raise ValueError(f'page : « {page} » refusé — attendu : un numéro à partir de 1')
    _bibliotheque(bibliotheque)
    return Page(charger(source, page - 1, nom), _mesureur())


def lire_tout(source, *, nom: str | None = None, bibliotheque=None) -> list:
    """Toutes les pages du fichier, dans l'ordre."""
    _bibliotheque(bibliotheque)
    mesureur = _mesureur()
    return [Page(d, mesureur) for d in charger_tout(source, nom)]


@dataclass
class PageEcrite:
    """Ce que `convertir` a fait d'une page."""
    nom: str
    largeur: int
    hauteur: int
    fichiers: list = field(default_factory=list)            # chemins écrits
    avertissements: list = field(default_factory=list)      # ce qui n'est pas rendu comme draw.io
    erreurs: list = field(default_factory=list)             # sorties manquantes ou incomplètes


@dataclass
class Resultat:
    """Ce que `convertir` a fait d'un fichier."""
    entree: str
    pages: list
    polices: dict = field(default_factory=dict)             # police demandée → police employée à sa place
    rapport: str | None = None                              # chemin du rapport JSON

    @property
    def complet(self) -> bool:
        """Vrai si chaque sortie demandée a été écrite, sans cellule manquante."""
        return not any(p.erreurs for p in self.pages)

    def en_dict(self) -> dict:
        """Le contenu du rapport JSON."""
        return {'entree': os.path.basename(self.entree),
                'pages': [{'page': p.nom, 'largeur': p.largeur, 'hauteur': p.hauteur,
                           'produits': [os.path.basename(f) for f in p.fichiers],
                           'avertissements': p.avertissements, 'erreurs': p.erreurs} for p in self.pages],
                'polices': self.polices}


def decrire(pages, entree: str = '') -> Resultat:
    """Le rapport de pages lues, sans rien écrire : dimensions, avertissements, erreurs, polices."""
    pages = list(pages)
    resultat = Resultat(entree, [PageEcrite(p.nom, p.largeur, p.hauteur, avertissements=p.avertissements,
                                            erreurs=p.erreurs) for p in pages])
    resultat.polices = _polices(pages[0]._mesureur) if pages else {}
    return resultat


def _formats(formats) -> tuple:
    """Formats demandés, depuis « svg,jpg » ou une suite de noms."""
    noms = formats.split(',') if isinstance(formats, str) else list(formats)
    noms = [str(n).strip().lower() for n in noms if str(n).strip()]
    if not noms:
        raise ValueError(f'formats : aucun — attendu : {", ".join(FORMATS)}')
    for nom in noms:
        _parmi('formats', nom, FORMATS)
    return tuple(noms)


def _radical(entree: str) -> str:
    """Nom des sorties : celui du fichier d'entrée, sans son suffixe draw.io."""
    nom = os.path.basename(entree)
    for suffixe in SUFFIXES:
        if nom.lower().endswith(suffixe) and len(nom) > len(suffixe):
            return nom[:-len(suffixe)]
    return os.path.splitext(nom)[0] or nom


def _ecrire(chemin: str, entree: str, contenu) -> None:
    if os.path.exists(chemin) and os.path.samefile(chemin, entree):
        raise ErreurSortie(f'{chemin} est le fichier d\'entrée : il n\'est pas écrasé, choisir un autre dossier de sortie')
    if isinstance(contenu, str):
        with open(chemin, 'w', encoding='utf-8', newline='\n') as f:
            f.write(contenu)
    else:
        with open(chemin, 'wb') as f:
            f.write(contenu)


def _polices(mesureur) -> dict:
    if mesureur is None:
        return {}
    return {f'{famille} {"gras " if gras else ""}{"italique" if italique else ""}'.strip(): employee
            for (famille, gras, italique), employee in mesureur.substitutions.items()}


def convertir(entree, sortie='sortie', *, page: int = 1, toutes_les_pages: bool = False, formats=FORMATS,
              texte: str = TEXTE_DEFAUT, theme: str = THEME_DEFAUT, echelle: float = ECHELLE_DEFAUT,
              qualite: int = QUALITE_DEFAUT, bibliotheque=None, suivi=None) -> Resultat:
    """Écrit dans le dossier `sortie` le SVG et le JPEG du fichier `entree`, et un rapport JSON.

    Une page : `NOM.svg`, `NOM.jpg` ; avec `toutes_les_pages`, des fichiers suffixés -1, -2…
    `suivi`, s'il est donné, est appelé avec chaque PageEcrite dès qu'elle l'est. Une sortie qui
    n'a pas pu être produite ne lève rien : elle est dans `erreurs`, et `Resultat.complet` est faux.
    """
    entree, sortie = os.fspath(entree), os.fspath(sortie)
    formats = _formats(formats)
    verifier_reglages(texte=texte, theme=theme, echelle=echelle, qualite=qualite)
    pages = lire_tout(entree, bibliotheque=bibliotheque) if toutes_les_pages else [
        lire(entree, page, bibliotheque=bibliotheque)]
    try:
        os.makedirs(sortie, exist_ok=True)
    except OSError as e:
        raise ErreurSortie(f'dossier de sortie {sortie} : création impossible ({e.strerror or e})') from None
    base = os.path.join(sortie, _radical(entree))
    resultat = decrire(pages, entree)
    for rang, (p, ecrite) in enumerate(zip(pages, resultat.pages), 1):
        base_page = f'{base}-{rang}' if toutes_les_pages else base
        for nom, produire in (('svg', lambda: p.svg(texte, theme)), ('jpg', lambda: p.jpeg(echelle, qualite))):
            if nom not in formats:
                continue
            try:
                _ecrire(f'{base_page}.{nom}', entree, produire())
                ecrite.fichiers.append(f'{base_page}.{nom}')
            except ErreurSortie as e:
                ecrite.erreurs.append(f'{nom} non produit : {e}')
            except OSError as e:
                ecrite.erreurs.append(f'{base_page}.{nom} : écriture impossible ({e.strerror or e})')
            except (ErreurLecture, RecursionError, MemoryError):
                raise
            except Exception as e:      # un défaut d'un écrivain ne prive pas des autres sorties
                if mode_strict():
                    raise
                ecrite.erreurs.append(f'{nom} non produit : erreur interne ({type(e).__name__} : {e})')
        if suivi:
            suivi(ecrite)
    resultat.polices = _polices(pages[0]._mesureur)      # après les écritures : le texte natif en ajoute
    try:
        _ecrire(base + '.rapport.json', entree, json.dumps(resultat.en_dict(), ensure_ascii=False, indent=2) + '\n')
        resultat.rapport = base + '.rapport.json'
    except OSError as e:
        raise ErreurSortie(f'{base}.rapport.json : écriture impossible ({e.strerror or e})') from None
    return resultat

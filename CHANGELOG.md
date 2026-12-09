# Journal des versions

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et le versionnement
sémantique. La version est celle de `d2i/__init__.py`, que `drawio2img --version` affiche.

## 1.2.0 — 2026-12-09

- **Licence : Apache 2.0 au lieu de MIT**, pour tout le projet. C'est la licence de mxGraph et de
  draw.io, dont une partie du code est portée : un seul texte s'applique désormais, et il ajoute
  une licence de brevet explicite. Les versions 1.0.0 et 1.1.0 restent disponibles sous MIT. Les
  ports de formes des bibliothèques de draw.io gardent en plus sa restriction.
- **Téléchargement de la bibliothèque derrière un proxy d'entreprise** : avec Python 3.13 et
  suivants, il échouait sur « Missing Authority Key Identifier » quand le proxy réémet les
  certificats. Le script vérifie désormais les certificats comme Python 3.10 à 3.12 : chaîne de
  confiance et nom d'hôte toujours exigés, sans le contrôle « strict » ajouté en 3.13. C'est un
  assouplissement délibéré de la vérification TLS ; le lot de gabarits reste contrôlé par son
  empreinte SHA-256. Après un refus de certificat, le message ne conseille plus `HTTPS_PROXY`
  mais d'installer l'autorité du proxy, ou de copier `bibliotheque/` depuis un autre poste.
- README : « draw.io ou ce programme ? » compare l'export de draw.io et ce convertisseur, et dit
  quand choisir l'un ou l'autre.

## 1.1.0 — 2026-12-04

- **Service HTTP local** (`drawio2img-service`) : un programme envoie un fichier draw.io et reçoit
  le SVG, le JPEG ou le rapport JSON. Éteint par défaut, boucle locale seulement ; jeton exigé pour
  l'ouvrir au réseau ; bornes propres (16 Mo, échelle 4, 25 millions de pixels, 4 demandes à la fois).
- **Lecture bornée en mémoire** : décompression et analyse par morceaux, sur un budget commun à
  toutes les pages (64 Mo, 200 000 balises) ; une page compressée ne se décompresse que si on la
  lit. Un fichier de 300 Ko pouvait demander 5 Go de mémoire, et 15 Go avec vingt pages.
- **Temps borné** : une page met en page un million de caractères de libellés au plus, et ses sauts
  de ligne s'arrêtent à dix millions d'essais (150 millions dans draw.io, deux minutes en Python) ;
  au-delà, le reste est rendu sans, et c'est dit. Un libellé de 16 Mo demandait 100 secondes et 2 Go.
- **Images embarquées** : seuls PNG, JPEG, GIF, WebP et BMP sont décodés pour le JPEG, sous
  25 millions de pixels. Une image de 30 Ko pouvait demander 1,3 Go ; un contenu d'un autre format
  (EPS, que Pillow confie à Ghostscript) était ouvert quel que soit le type déclaré.
- Vignettes, aperçu, guide de contribution et politique de sécurité ; installation du README
  éprouvée sous Linux, macOS et Windows en intégration continue.
- Le téléchargement de la bibliothèque de formes dit quoi faire quand il échoue (proxy, hors ligne).

## 1.0.0 — 2026-12-03

Première version publiée.

- Conversion d'un fichier `.drawio` (compressé ou non, une ou toutes les pages) en SVG et en JPEG,
  sans service tiers ni accès réseau.
- Formes, périmètres, routeurs d'arête, marqueurs, sauts de ligne et libellés portés des sources de
  draw.io 32.8.0 et de mxGraph ; bibliothèque de formes de draw.io lue en local.
- SVG à la manière de draw.io (thème adaptatif, libellés HTML) ou en texte natif ; JPEG
  suréchantillonné, rendu par bandes.
- Lecture des exports « modifiables » de draw.io (`.drawio.svg`, `.drawio.png`) en plus des
  `.drawio` et `.xml`.
- Utilisable en bibliothèque : `import d2i` (`lire`, `lire_tout`, `convertir`), sorties en mémoire,
  exceptions typées, aucun affichage.
- Une cellule ou un écrivain en défaut ne fait pas échouer la conversion : le reste est produit, le
  défaut est rapporté, le code de retour le dit.
- Outil de comparaison aux exports de draw.io (`comparer.py`).
- Entrées hostiles bornées et assainies ; limites connues dans `docs/LIMITES.md`.

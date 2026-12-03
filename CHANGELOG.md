# Journal des versions

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et le versionnement
sémantique. La version est celle de `d2i/__init__.py`, que `drawio2img --version` affiche.

## 1.1.0 — 2026-12-04

- **Service HTTP local** (`drawio2img-service`) : un programme envoie un fichier draw.io et reçoit
  le SVG, le JPEG ou le rapport JSON. Éteint par défaut, boucle locale seulement ; jeton exigé pour
  l'ouvrir au réseau ; bornes propres (16 Mo, échelle 4, 25 millions de pixels, 4 demandes à la fois).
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

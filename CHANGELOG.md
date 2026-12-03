# Journal des versions

Le format suit [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) et le versionnement
sémantique. La version est celle de `d2i/__init__.py`, que `drawio2img --version` affiche.

## 1.0.0 — 2026-12-03

Première version publiée.

- Conversion d'un fichier `.drawio` (compressé ou non, une ou toutes les pages) en SVG et en JPEG,
  sans service tiers ni accès réseau.
- Formes, périmètres, routeurs d'arête, marqueurs, sauts de ligne et libellés portés des sources de
  draw.io 32.8.0 et de mxGraph ; bibliothèque de formes de draw.io lue en local.
- SVG à la manière de draw.io (thème adaptatif, libellés HTML) ou en texte natif ; JPEG
  suréchantillonné, rendu par bandes.
- Outil de comparaison aux exports de draw.io (`comparer.py`).
- Entrées hostiles bornées et assainies ; limites connues dans `docs/LIMITES.md`.

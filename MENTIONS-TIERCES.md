# Mentions tierces et licences

Ce fichier dit d'où vient ce qui n'a pas été écrit pour ce projet, sous quelles conditions, et
comment ces conditions sont tenues. Il décrit un état de fait ; ce n'est pas un avis juridique.

## 1. Vue d'ensemble

| Partie | Licence | Où |
|---|---|---|
| Code écrit pour ce projet | Apache 2.0 | `LICENSE`, `LICENSES/Apache-2.0.txt` |
| Ports des sources de mxGraph et de draw.io | Apache 2.0, comme leur source | même texte ; chaque fonction portée nomme sa source (§2) |
| Ports de formes des bibliothèques de draw.io | Apache 2.0 **et** restriction de draw.io | fichiers dont l'en-tête ajoute `LicenseRef-drawio-formes` ; texte : `LICENSES/LicenseRef-drawio-formes.txt` |
| Bibliothèque de formes de draw.io | Apache 2.0 et la même restriction | **non distribuée** : téléchargée par `outils/telecharger_bibliotheque.py` |
| Pillow | MIT-CMU (HPND) | **non distribuée** : installée par `pip` |

Chaque fichier du dépôt déclare son auteur et sa licence, en en-tête ou dans `REUSE.toml`
(spécification [REUSE](https://reuse.software)) ; `reuse lint` le vérifie en intégration continue.

## 2. mxGraph et draw.io — code porté

Pour dessiner comme draw.io, ce projet réécrit en Python des règles lues dans ses sources :
périmètres, routage des arêtes, marqueurs, formes, interprète de gabarits, mise en place des
libellés, valeurs par défaut des styles.

- **mxGraph** — <https://github.com/jgraph/mxgraph>, commit
  `ff141aab158417bd866e2dfebd06c61d40773cd2`. Copyright (c) 2006-2015, JGraph Ltd ;
  Copyright (c) 2006-2015, Gaudenz Alder. Licence Apache 2.0.
- **draw.io** — <https://github.com/jgraph/drawio>, version 32.8.0, commit
  `87d742c0a2dd2b730fac6a19d1896434367b6dbd`. Copyright (c) 2006-2026, JGraph Holdings Ltd ;
  Copyright (c) 2006-2026, draw.io AG. Licence Apache 2.0.

Ni l'un ni l'autre dépôt ne contient de fichier `NOTICE`.

**Ce qui a été modifié** (Apache 2.0, article 4 b) : aucun fichier d'origine n'est repris tel
quel. Les fichiers qui portent du code de mxGraph ou de draw.io sont des réécritures en Python de fonctions
JavaScript, à l'échelle 1 et sans l'éditeur ; chaque fonction portée nomme sa source dans son
commentaire (« Port de mxGraphView.getFloatingTerminalPoint », par exemple), et les écarts voulus
avec la source y sont écrits. Les tests contiennent en outre des transcriptions de ces mêmes
fonctions, qui servent de témoins.

## 3. Bibliothèques de formes de draw.io — restriction supplémentaire

draw.io attache à ses jeux d'icônes et bibliothèques de formes (dossiers `stencils/` et `shapes/`
de son dépôt), **et à ce qui en dérive**, une restriction en plus de la licence Apache 2.0 : ils
ne peuvent pas servir de ressources logicielles dans des produits Atlassian ou distribués par la
place de marché Atlassian sans autorisation écrite. Les diagrammes exportés par un utilisateur ne
sont pas concernés. Le texte exact est dans `LICENSES/LicenseRef-drawio-formes.txt`.

Conséquences ici :

- trois fichiers du convertisseur portent des formes écrites en JavaScript dans `shapes/` (flèches
  `mxgraph.arrows2`, lien de communication, flux d'information, groupe AWS, marqueurs ER et SysML) :
  `d2i/formes.py`, `d2i/formes_arete.py`, `d2i/marqueurs.py`. Ils déclarent cette restriction, comme
  les fichiers de test qui transcrivent les mêmes sources ;
- la bibliothèque elle-même (`stencils.min.js`, images `img/lib/…`) **n'est pas dans ce dépôt**.
  `outils/telecharger_bibliotheque.py` la prend au dépôt officiel, au commit ci-dessus, vérifie
  l'empreinte du lot et pose à côté les deux textes de licence de draw.io. Elle reste soumise à ces
  licences chez qui la télécharge.

Les logos et marques représentés par ces formes (AWS, Azure, Cisco, etc.) appartiennent à leurs
détenteurs ; leur présence dans une bibliothèque ne donne aucun droit sur ces marques.

## 4. Dépendances

| Dépendance | Version | Licence | Distribuée ici ? |
|---|---|---|---|
| [Pillow](https://github.com/python-pillow/Pillow) | 11 ou plus (essais : 13.0) | MIT-CMU | non — installée par `pip` |

Les roues binaires de Pillow embarquent des bibliothèques compilées sous leurs propres licences
(libjpeg-turbo, zlib, FreeType, entre autres) : voir le fichier `LICENSE` de la roue installée. Ce
projet ne les redistribue pas.

Outil de contrôle, hors du programme : [reuse](https://reuse.software) (`.github/requirements-ci.txt`).

## 5. Polices

Aucune police n'est distribuée. Le texte est mesuré et dessiné avec les polices installées sur la
machine ; les substitutions faites sont écrites dans le rapport de conversion.

## 6. Marques et affiliation

Ce projet est indépendant de JGraph Ltd et de draw.io AG, qui ne l'ont ni approuvé ni soutenu.
« draw.io » et « mxGraph » sont cités pour désigner le format lu et les sources portées.

## 7. Vos diagrammes

Les fichiers que vous convertissez et les images produites sont les vôtres : ce programme n'y
ajoute aucune condition.

# drawio2svg-jpeg

Convertit un fichier **draw.io** (`.drawio`) en **SVG** et en **JPEG**, entièrement sur votre
machine : ni service en ligne, ni navigateur, ni draw.io installé. Une conversion n'ouvre aucune
connexion réseau.

```bash
drawio2img schema.drawio -o sortie
# sortie/schema.svg, sortie/schema.jpg, sortie/schema.rapport.json
```

Le programme relit le fichier comme le fait draw.io — formes, arêtes, routage, libellés — et
écrit un SVG de même structure que l'export de draw.io, puis un JPEG du même dessin. Sur un schéma
d'architecture réel de 90 cellules, comparé à l'export de draw.io : mêmes dimensions, 89 cellules
identiques, 1 non comparable (une image que l'export de référence désigne par un chemin local) et
aucun écart. Ce qui n'est pas rendu à l'identique est dit, pas masqué : [docs/LIMITES.md](docs/LIMITES.md).

## Installation

Il faut **Python 3.10 ou plus récent** et `git`. Une seule dépendance : [Pillow](https://python-pillow.org),
pour le JPEG et la mesure du texte.

```bash
git clone https://github.com/philippe-tressard/drawio2svg-jpeg.git
```

```bash
cd drawio2svg-jpeg
```

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

Sous Windows, la dernière commande est `.venv\Scripts\activate`.

```bash
python -m pip install -e .
```

```bash
python outils/telecharger_bibliotheque.py
```

La dernière commande télécharge **une fois** la bibliothèque de formes de draw.io (3,9 Mo : icônes
AWS, Azure, réseau, BPMN… environ 9 200 formes) dans `bibliotheque/`, depuis le dépôt officiel
`jgraph/drawio`, à une version épinglée et sous contrôle d'empreinte. C'est la seule étape qui
utilise le réseau. Sans elle, le convertisseur fonctionne ; une forme de bibliothèque est alors
remplacée par un rectangle, avec un avertissement. Cette bibliothèque n'est pas distribuée dans ce
dépôt : voir [Licences](#licences).

Pour vérifier l'installation :

```bash
drawio2img exemples/effets.drawio -o sortie
```

Sans installer la commande, `python drawio2img.py …` fait la même chose depuis le dossier du projet
(Pillow suffit : `python -m pip install pillow`).

## Utilisation

```bash
drawio2img FICHIER.drawio -o DOSSIER
```

| Option | Effet |
|---|---|
| `-o DOSSIER` | dossier de sortie (défaut : `sortie`) |
| `--page N` | page à convertir, à partir de 0 (défaut : la première) |
| `--toutes-les-pages` | convertit chaque page, dans des fichiers suffixés `-1`, `-2`… |
| `--formats svg,jpg` | formats à produire (défaut : les deux) |
| `--texte drawio\|natif` | libellés du SVG : comme draw.io (HTML embarqué, défaut) ou en `<text>`, lisible par tous les lecteurs de SVG |
| `--theme adaptatif\|clair` | couleurs du SVG : suivent le thème clair ou sombre comme draw.io (défaut), ou claires seulement |
| `--echelle E` | pixels par unité du diagramme pour le JPEG (défaut : 1) |
| `--qualite Q` | qualité du JPEG, de 1 à 95 (défaut : 92) |
| `--bibliotheque DOSSIER` | autre copie locale de la bibliothèque de formes |
| `--version` | version du programme |

Les fichiers compressés de draw.io (pages encodées) sont lus comme les autres.

**Ce qui sort.** `NOM.svg`, `NOM.jpg`, et `NOM.rapport.json` : dimensions de chaque page, fichiers
écrits, polices substituées et **avertissements** — tout ce que le programme n'a pas pu rendre
comme draw.io y figure, et s'affiche aussi à l'écran.

**Codes de retour.** `0` réussite ; `1` entrée illisible ; `2` une sortie demandée n'a pas pu être
produite (par exemple le JPEG sans Pillow, ou une image de plus de 400 millions de pixels).

### Comparer à un export de draw.io

`comparer.py` confronte une conversion aux exports faits par draw.io lui-même, cellule par cellule
pour le SVG et pixel par pixel pour le JPEG :

```bash
python comparer.py --svg sortie/F.svg --svg-ref F.drawio.svg --jpg sortie/F.jpg --jpg-ref F.jpg
```

Il rend `0` (conforme), `1` (écarts) ou `2` (INCONNU : une comparaison n'a pas pu s'exécuter). Un
contrôle qui ne peut pas s'exécuter n'y vaut jamais « conforme ».

## Comment ça marche

1. **Lecture** — le fichier est décodé (XML, pages compressées), les cellules, leurs styles et leur
   géométrie absolue sont reconstruits ; chaque nombre lu est borné.
2. **Composition** — chaque cellule est dessinée comme draw.io le ferait : forme du sommet,
   périmètre, routage de l'arête, marqueurs, sauts de ligne aux croisements, libellé mis en page
   avec les polices de la machine. Ces règles sont des **ports en Python des sources de draw.io et
   de mxGraph**, lues dans une copie locale.
3. **Scène** — le résultat est une liste de formes indépendante du format de sortie, calculée une
   seule fois.
4. **Deux écrivains** — l'un écrit le SVG (bibliothèque standard seule), l'autre peint le JPEG avec
   Pillow, suréchantillonné trois fois puis réduit, par bandes pour les grandes images.

Le détail, module par module : [docs/FONCTIONNEMENT.md](docs/FONCTIONNEMENT.md).

## Confidentialité et sécurité

- **Aucun réseau pendant une conversion.** Le code du convertisseur n'importe aucun module réseau ;
  un test le vérifie. Une image externe (`http://…`) n'est jamais chargée : elle est signalée.
- **Un fichier `.drawio` est une donnée non fiable.** Les libellés HTML sont réduits à une liste
  blanche de balises, d'attributs et de CSS ; couleurs, polices, liens et chemins d'image sont
  filtrés ; nombres, profondeur d'imbrication et taille d'image sont bornés. Des fichiers hostiles
  font partie des tests.

## Tests

```bash
python -m unittest discover -s tests
```

Les mêmes contrôles tournent en intégration continue, avec la conformité des licences (`reuse lint`) :
`sh outils/controles.sh`.

## Licences

- **Le code de ce projet est sous licence MIT** — [LICENSE](LICENSE), © 2026 Philippe TRESSARD.
- **Une partie de ce code est un port des sources de mxGraph et de draw.io**, publiées sous licence
  **Apache 2.0** : les fichiers concernés le disent dans leur en-tête et gardent les mentions de
  leurs auteurs. Trois d'entre eux portent en plus la restriction que draw.io attache à ses
  bibliothèques de formes (elles ne peuvent pas être intégrées à un produit Atlassian sans accord ;
  les diagrammes exportés ne sont pas concernés).
- **La bibliothèque de formes de draw.io n'est pas distribuée ici** : le script d'installation la
  prend à sa source, avec ses licences. Les logos et marques qu'elle représente appartiennent à
  leurs détenteurs.
- Chaque fichier déclare son auteur et sa licence ([REUSE](https://reuse.software)) ; le détail et
  les obligations : [MENTIONS-TIERCES.md](MENTIONS-TIERCES.md).

Ce projet est indépendant : il n'est ni affilié à JGraph Ltd ou à draw.io AG, ni approuvé par eux.
« draw.io » est cité pour désigner le format lu.

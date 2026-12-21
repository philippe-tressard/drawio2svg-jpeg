# Limites connues

Ce que le convertisseur ne rend pas comme draw.io, ou n'a pas pu vérifier. Quand une conversion
rencontre l'un de ces cas, elle l'écrit dans ses avertissements et dans son rapport, sauf mention
contraire.

## Ce qui a été vérifié, et comment

| Niveau | Ce qui en relève |
|---|---|
| **Comparé à un export de draw.io** | un schéma d'architecture réel de 90 cellules (export de draw.io 28.0.4) : dimensions, style de page, ordre d'empilement, 89 cellules identiques, 1 non comparable ; JPEG conforme aux seuils de `comparer.py` |
| **Comparé à une transcription des sources** | périmètres, routeurs, marqueurs, formes, formes d'arête, sauts de ligne, interprète de gabarits (les 9 236 formes de la bibliothèque) : voir `tests/` |
| **Les deux sorties comparées entre elles** | les quatre galeries de `exemples/` (arêtes, effets, formes d'arête, libellés) : le SVG affiché par un navigateur et le JPEG concordent ; cela prouve l'accord des deux écrivains, pas la fidélité à draw.io |
| **Non vérifié** | tout ce qui suit sous « Non rendu » et « Approché », le thème sombre du SVG, les versions de draw.io autres que 32.8.0 (sources lues) et 28.0.4 (export de référence) |

## Non rendu

- Rendu « croquis » (`sketch=1`, style comic), formules mathématiques (MathJax : laissées en texte).
- Ombre portée demandée pour toute la page ; ombres des formes d'arête.
- Images externes (`http://…`) : jamais chargées. Images `img/lib/…` absentes de `bibliotheque/`.
- Formes de bibliothèque écrites en JavaScript dans draw.io plutôt qu'en gabarit (une partie d'ArchiMate, de Cisco, de Kubernetes…) : remplacées par un rectangle, sauf celles qui sont portées (flèches `mxgraph.arrows2`, groupe AWS, liens de communication et flux d'information).
- Style d'arête `sequenceEdgeStyle` ; arêtes attachées à une autre arête ; copies multiples (`multiple=1`) et accroche aux points d'ancrage (`snapToPoint`).
- Indicateur d'étiquette (`indicatorShape`), effet de verre hors des rectangles.

## Approché

- **Texte** : mis en page avec les polices de la machine, pas avec celles du navigateur de l'auteur ; une police absente est remplacée par une police de mêmes proportions, et la coupure des lignes peut différer.
- **JPEG** : lissage et compression propres à Pillow ; il ne se compare à celui de draw.io qu'à un pixel près.
- Périmètres arrondis de certains polygones ; coins étendus des couloirs (`swimlane`) ; limite d'onglet des flèches pleines à coude aigu ; fondu `multiply` des liens de diagramme de Sankey ; déteinte de la forme `wire`.
- **SVG embarqués comme images** (dans le JPEG seulement ; le SVG produit les garde tels quels) : texte, filtres, masques, motifs et marqueurs ignorés ; opacité de groupe appliquée forme par forme ; dégradé sur un trait rendu en couleur unie ; un contour unique qui se recoupe est rempli en pair-impair.

## Bornes

| Borne | Valeur | Au-delà |
|---|---|---|
| Fichier lu, et tout ce qu'il porte une fois décompressé (toutes pages) | 64 Mo | erreur, code 1 |
| Balises XML d'un fichier (toutes pages) | 200 000 | erreur, code 1 |
| Image embarquée | PNG, JPEG, GIF, WebP ou BMP, de 25 millions de pixels au plus | non dessinée dans le JPEG, signalée (le SVG la garde telle quelle) |
| Libellés d'une page | 1 million de caractères mis en page | libellés suivants non rendus, signalé |
| Sauts de ligne d'une page | 10 millions d'essais de croisement, quelque 2 000 arêtes à sauts (draw.io : 150 millions) | arêtes suivantes peintes sans saut, signalé |
| Côté d'un JPEG | 65 535 pixels (limite du format) | erreur, code 2 : réduire `--echelle` |
| Surface d'un JPEG | 400 millions de pixels (1,2 Go de mémoire) | erreur, code 2 |
| Images embarquées gardées à la taille du rendu (une même image n'est traitée qu'une fois) | 128 Mo en plus de la toile ; au-delà, la plus anciennement servie est oubliée | recalculée à chaque occurrence |
| Texte dans le JPEG | 16 384 pixels de haut sur la toile | non dessiné, signalé |
| Balises HTML imbriquées dans un libellé | 120 | mises à plat |
| Motif de tirets | 100 000 périodes par tracé | tracé plein |
| Nombres lus d'un fichier | ±10⁷ | ramenés à la borne |
| SVG embarqué | 8 Mo, 20 000 formes, 200 000 segments | image non dessinée, signalée |

## Service HTTP

`drawio2img-service` ajoute ses propres bornes, plus basses que celles de la bibliothèque : ce n'est
plus l'auteur du programme appelant qui choisit ce qui est envoyé.

| Borne | Valeur | Au-delà |
|---|---|---|
| Fichier reçu | 16 Mo | refus `413`, avant d'en lire un octet |
| `echelle` | 4 | refus `400` |
| Surface d'un JPEG | 25 millions de pixels | refus `422` : réduire `echelle` |
| Pages décrites par `/rapport` | 100 | refus `422` |
| Demandes admises à la fois | 4 | refus `503`, à réessayer |
| Connexions ouvertes à la fois | 32 | fermées sans réponse |
| Envoi d'une demande | 30 secondes | refus `408` |

- **Pas de chiffrement** : ni TLS, ni HTTP/2. Hors de la machine, un relais TLS devant le service.
- **HTTP/1.0 et 1.1 seulement** : une demande sans version (HTTP/0.9) est refusée, `505`.
- **Une conversion à la fois** dans le processus, comme en bibliothèque : les demandes admises
  attendent leur tour. Pour du débit, lancer plusieurs services derrière un répartiteur.
- **Pas de délai sur la conversion elle-même** : une demande admise va à son terme, même si
  l'appelant est parti. Les bornes de la lecture (plus haut) limitent ce qu'elle peut coûter, sans
  le rendre négligeable : une page chargée de texte occupe la conversion 45 secondes en JPEG, un
  fichier de dizaines de milliers de formes à effets plusieurs minutes, et les autres demandes
  attendent pendant ce temps. Compter jusqu'à 500 Mo de mémoire par demande admise.
- Les 30 secondes valent pour le corps entier ; pour la ligne de requête et les en-têtes, c'est
  le délai de chaque lecture.
- **Un jeton unique**, sans comptes ni droits par appelant ; le changer demande de relancer le service.
- Une connexion par demande (pas de connexion gardée ouverte), et aucun appel depuis une page web.
- Le service ne reçoit pas de nom de fichier : dans un libellé, la variable `%filename%` vaut
  « fichier reçu ». Le reste de la sortie est celle de la commande, à l'octet près.
- Le journal porte l'adresse IP de l'appelant ; il va sur la sortie d'erreur, et le service ne
  l'écrit nulle part : sa conservation est le choix de qui le lance.
- Éprouvé par les tests sur la boucle locale ; pas sous charge, ni derrière un relais donné.

Ces bornes tiennent la mémoire qu'un fichier construit pour nuire peut coûter ; le temps, lui,
reste proportionnel à ce que le fichier contient. Mesuré sur un portable de 2026, pour une page :

- un fichier de 300 Ko fait pour se déployer en 240 Mo : refusé en une seconde, sous 130 Mo ;
- une image de 16 Mo encodée pour coûter cher à décoder : moins d'une seconde, 460 Mo ;
- 88 000 cellules nues : 2 secondes et 360 Mo en SVG ;
- une page au plafond de texte : 6 secondes et 150 Mo en SVG, 45 secondes et 430 Mo en JPEG ;
- les sauts de ligne : 7 secondes, plafond atteint ;
- des formes ombrées, translucides et en dégradé, en JPEG : 2,5 millisecondes pièce (4 000 formes,
  11 secondes et 400 Mo) — donc plusieurs minutes pour un fichier au plafond de balises, qui
  admet un peu moins de 100 000 cellules. C'est le coût le plus élevé relevé, et il n'a pas de
  plafond propre.

Ce sont des ordres de grandeur, pas des garanties : ils dépendent de la machine.

Le temps de rendu d'un JPEG croît avec la surface et le nombre de formes translucides ou en
dégradé : un SVG embarqué de 19 000 disques translucides demande une douzaine de secondes.

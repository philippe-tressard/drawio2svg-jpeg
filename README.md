<h1 align="center">drawio2svg-jpeg</h1>

<p align="center">
  <em>Convertit un fichier draw.io en SVG et en JPEG, entièrement sur votre machine.</em>
</p>

<p align="center">
  <a href="https://github.com/philippe-tressard/drawio2svg-jpeg/actions/workflows/ci.yml"><img src="https://github.com/philippe-tressard/drawio2svg-jpeg/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI" /></a>
  <a href="#licences"><img src="https://img.shields.io/badge/licence-Apache--2.0-blue.svg" alt="Licence Apache 2.0, celle de mxGraph et de draw.io" /></a>
  <a href="https://api.reuse.software/info/github.com/philippe-tressard/drawio2svg-jpeg"><img src="https://api.reuse.software/badge/github.com/philippe-tressard/drawio2svg-jpeg" alt="État REUSE : chaque fichier déclare son auteur et sa licence, vérifié par le service de REUSE" /></a>
  <img src="https://img.shields.io/badge/python-3.10+-3776ab.svg" alt="Python 3.10 ou plus récent" />
  <img src="https://img.shields.io/badge/plateformes-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey.svg" alt="Linux, macOS, Windows" />
  <img src="https://img.shields.io/badge/conversion-hors%20ligne-success.svg" alt="Aucune connexion réseau pendant une conversion" />
</p>

<p align="center">
  <img src="docs/images/apercu.jpg" width="760" alt="drawio2img lit schéma.drawio et écrit schéma.svg, schéma.jpg et rapport.json sur votre machine, avec les polices du poste et une bibliothèque de formes locale, sans aucune connexion à Internet" />
</p>

<p align="center">
  <sub>Ce schéma est <a href="exemples/apercu.drawio">exemples/apercu.drawio</a>, converti par le programme lui-même.</sub>
</p>

---

Convertit un fichier **draw.io** (`.drawio`) en **SVG** et en **JPEG**, entièrement sur votre
machine : ni service en ligne, ni navigateur, ni draw.io installé. Une conversion n'ouvre aucune
connexion réseau.

```bash
drawio2img schema.drawio -o sortie
# sortie/schema.svg, sortie/schema.jpg, sortie/schema.rapport.json
```

Le programme relit le fichier comme le fait draw.io — formes, arêtes, routage, libellés — et
écrit un SVG de même structure que l'export de draw.io, puis un JPEG du même dessin. Il
s'emploie en [ligne de commande](#utilisation), en [bibliothèque Python](#utiliser-comme-bibliothèque)
ou, entre deux programmes, en [service HTTP local](#utiliser-comme-service-http). Sur un schéma
d'architecture réel de 90 cellules, comparé à l'export de draw.io : mêmes dimensions, 89 cellules
identiques, 1 non comparable (une image que l'export de référence désigne par un chemin local) et
aucun écart. Ce qui n'est pas rendu à l'identique est dit, pas masqué : [docs/LIMITES.md](docs/LIMITES.md).

## draw.io ou ce programme ?

draw.io exporte lui-même en SVG, PNG, JPEG et PDF : par le menu *Fichier › Exporter en*, ou en
ligne de commande avec [draw.io Desktop](https://github.com/jgraph/drawio-desktop)
(`drawio --export --format svg …`). C'est l'éditeur lui-même, avec son navigateur embarqué, qui
dessine le schéma : le rendu est exact par construction. Ce programme répond à un autre besoin :
convertir là où draw.io ne s'installe pas, ou depuis un autre programme.

| | Export de draw.io | drawio2svg-jpeg |
|---|---|---|
| **Fidélité** | exacte : le moteur de l'éditeur | très proche ; le texte est mis en page avec les polices de la machine, et sa coupure peut différer |
| **Couverture** | tout : croquis, formules, formes écrites en JavaScript | sauf ce que liste [docs/LIMITES.md](docs/LIMITES.md) : croquis, formules, une partie des formes ArchiMate, Cisco ou Kubernetes (remplacées par un rectangle, avec un avertissement), `sequenceEdgeStyle` |
| **Formats** | SVG, PNG, JPEG, PDF | SVG et JPEG |
| **Installation** | l'application de bureau, sur chaque poste | Python et Pillow, plus la bibliothèque de formes (4 Mo, téléchargée une fois) |
| **Serveur, CI, poste verrouillé** | demande un affichage, réel ou virtuel, pour son navigateur | tourne tel quel ; éprouvé sous Linux, macOS et Windows |
| **Appel** | une application à lancer à chaque export | démarrage immédiat ; 88 000 cellules en 2 secondes en SVG |
| **Intégration** | ligne de commande | ligne de commande, bibliothèque Python, service HTTP, rapport JSON des écarts |
| **Fichiers venus d'ailleurs** | ouverts par un navigateur complet | lus sous bornes de mémoire, de taille et de temps, sans connexion réseau ; éprouvé sur des fichiers construits pour nuire |
| **SVG hors navigateur** | libellés HTML (`foreignObject`), que certains logiciels n'affichent pas | `--texte natif` écrit des `<text>` que tout lecteur de SVG affiche |
| **Évolution** | suit draw.io, maintenu par son éditeur | un portage : une nouveauté de draw.io n'y entre que si on l'y ajoute ; porté des sources de draw.io 32.8.0 |
| **Licence** | Apache 2.0 | Apache 2.0, la même ; la bibliothèque de formes garde en plus la restriction de draw.io |

**En bref :** si draw.io Desktop peut être installé et qu'il faut un rendu parfait ou un PDF,
son export suffit. Pour un poste où rien ne s'installe, une CI, un serveur, un programme Python,
des fichiers reçus de l'extérieur ou un SVG à ouvrir hors d'un navigateur, ce programme est fait
pour cela.

## Installation

Il faut **Python 3.10 ou plus récent** et `git`. Une seule dépendance : [Pillow](https://python-pillow.org),
pour le JPEG et la mesure du texte.

```bash
git clone https://github.com/philippe-tressard/drawio2svg-jpeg.git
```

```bash
cd drawio2svg-jpeg
```

Créez ensuite un environnement Python propre au projet, et activez-le. Sous **macOS et Linux** :

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

Sous **Windows**, dans l'invite de commandes (`cmd`) :

```bat
py -m venv .venv
```

```bat
.venv\Scripts\activate
```

Si `py` est absent, `python -m venv .venv` fait la même chose. PowerShell peut refuser le script
d'activation (politique d'exécution) : passez alors par l'invite de commandes.

Puis, sur tous les systèmes :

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
| `--page N` | numéro de la page à convertir, à partir de 1 (défaut : 1) |
| `--toutes-les-pages` | convertit chaque page, dans des fichiers suffixés `-1`, `-2`… |
| `--formats svg,jpg` | formats à produire (défaut : les deux) |
| `--texte drawio\|natif` | libellés du SVG : comme draw.io (HTML embarqué, défaut) ou en `<text>`, lisible par tous les lecteurs de SVG |
| `--theme adaptatif\|clair` | couleurs du SVG : suivent le thème clair ou sombre comme draw.io (défaut), ou claires seulement |
| `--echelle E` | pixels par unité du diagramme pour le JPEG (défaut : 1) |
| `--qualite Q` | qualité du JPEG, de 1 à 95 (défaut : 92) |
| `--bibliotheque DOSSIER` | autre copie locale de la bibliothèque de formes |
| `--version` | version du programme |

**Ce qui entre.** Un fichier `.drawio` ou `.xml`, compressé ou non, et les exports « modifiables »
de draw.io qui embarquent le diagramme : `.drawio.svg` et `.drawio.png`. Le fichier d'entrée n'est
jamais modifié ni écrasé.

**Ce qui sort.** `NOM.svg`, `NOM.jpg`, et `NOM.rapport.json` : dimensions de chaque page, fichiers
écrits, polices substituées et **avertissements** — tout ce que le programme n'a pas pu rendre
comme draw.io y figure, et s'affiche aussi à l'écran.

**Codes de retour.** `0` réussite ; `1` entrée illisible (fichier absent, pas un diagramme draw.io,
page inexistante) ; `2` option refusée, ou sortie demandée impossible ou incomplète (dossier de
sortie refusé, image de plus de 400 millions de pixels, cellule que le programme n'a pas su
dessiner) ; `3` erreur interne du programme. Dans tous les cas le message tient en une ligne et dit
quoi faire ; ce qui a pu être écrit l'est.

### Comparer à un export de draw.io

`comparer.py` confronte une conversion aux exports faits par draw.io lui-même, cellule par cellule
pour le SVG et pixel par pixel pour le JPEG :

```bash
python comparer.py --svg sortie/F.svg --svg-ref F.drawio.svg --jpg sortie/F.jpg --jpg-ref F.jpg
```

Il rend `0` (conforme), `1` (écarts) ou `2` (INCONNU : une comparaison n'a pas pu s'exécuter). Un
contrôle qui ne peut pas s'exécuter n'y vaut jamais « conforme ».

## Utiliser comme bibliothèque

Le même convertisseur s'appelle depuis un programme Python, sans passer par la ligne de commande :

```python
import d2i

page = d2i.lire('schema.drawio')                 # la première page ; d2i.lire_tout(…) les rend toutes
svg = page.svg()                                 # le SVG, en texte
image = page.image(echelle=2)                    # une image Pillow : à enregistrer dans le format voulu
image.save('schema.png')
octets = page.jpeg(qualite=90)                   # le JPEG, en octets
for avertissement in page.avertissements:        # ce qui n'est pas rendu comme draw.io
    print(avertissement)

resultat = d2i.convertir('schema.drawio', 'sortie', toutes_les_pages=True)    # écrit les fichiers, comme la commande
if not resultat.complet:
    print([erreur for p in resultat.pages for erreur in p.erreurs])
```

- `d2i.lire(source, page=1)` et `d2i.lire_tout(source)` acceptent un chemin, ou le **contenu** du
  fichier en octets (`nom='schema.drawio'` le nomme alors dans les messages). La scène d'une page se
  calcule une fois ; `svg()`, `image()` et `jpeg()` en sont des écritures.
- **Rien ne s'affiche, rien n'arrête votre programme.** Une entrée illisible lève
  `d2i.ErreurLecture`, une sortie impossible `d2i.ErreurSortie`, un réglage refusé `ValueError` :

```python
import d2i

try:
    d2i.lire('absent.drawio')
except d2i.ErreurLecture as erreur:
    print(erreur)                                # absent.drawio : fichier introuvable
```

- `d2i.convertir(…)` renvoie ce qu'il a écrit (`pages[i].fichiers`), les `avertissements` et les
  `erreurs` de chaque page ; `resultat.complet` dit si tout ce qui était demandé a été produit.
- **Un processus, une conversion à la fois** : les appels passent l'un après l'autre (un verrou les
  met en file). Pour convertir en parallèle, lancer plusieurs processus.
- La bibliothèque de formes se cherche dans `bibliotheque/`, à côté du code. Si le paquet est
  installé ailleurs que depuis son clone, la désigner par `bibliotheque='…'`, ou par la variable
  d'environnement `DRAWIO2IMG_BIBLIOTHEQUE`.

## Utiliser comme service HTTP

Pour un programme qui n'est pas écrit en Python, ou qui tourne sur une autre machine, le même
convertisseur se lance en service : on lui envoie le fichier, il renvoie l'image. Il est **éteint
tant qu'on ne le lance pas**, et n'écoute par défaut que la machine elle-même.

```bash
drawio2img-service
```

```bash
curl --data-binary @schema.drawio 'http://127.0.0.1:8765/convertir?format=svg' -o schema.svg
```

```bash
curl --data-binary @schema.drawio 'http://127.0.0.1:8765/convertir?format=jpg&echelle=2' -o schema.jpg
```

```bash
curl --data-binary @schema.drawio http://127.0.0.1:8765/rapport
```

| Route | Corps envoyé | Réponse |
|---|---|---|
| `GET /sante` | — | `{"etat": "ok"}` |
| `POST /convertir` | le fichier draw.io | l'image. Paramètres, tous facultatifs : `format` (`svg` ou `jpg`), `page`, `echelle` (4 au plus), `qualite`, `texte`, `theme` — les valeurs de la commande. L'en-tête `X-D2I-Avertissements` compte ce qui n'est pas rendu comme draw.io |
| `POST /rapport` | le fichier draw.io | le rapport JSON de toutes les pages : dimensions, avertissements, polices |

Un refus est toujours un JSON `{"erreur": "…"}` : `400` demande mal formée, `401` jeton absent ou
refusé, `403` appel non admis, `404` et `405` route ou méthode inconnue, `408` corps non reçu à
temps, `411` et `413` taille non annoncée ou trop grande, `422` fichier illisible ou image trop
grande, `500` défaut du programme (la conversion serait incomplète : rien n'est rendu), `501` et
`505` verbe ou version de HTTP que le service ne parle pas, `503` service occupé, à réessayer.

**L'ouvrir à d'autres machines** exige un jeton d'au moins 32 caractères, que chaque appelant
présente. Il se lit dans un fichier ou dans la variable `DRAWIO2IMG_JETON`, jamais sur la ligne de
commande :

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))" > jeton.txt
```

Sous Windows, lancez cette commande dans l'invite de commandes (`cmd`) : la redirection de
PowerShell 5 écrirait le fichier dans un encodage que le service refuse.

```bash
drawio2img-service --adresse 0.0.0.0 --fichier-jeton jeton.txt
```

```bash
curl -H "Authorization: Bearer $(cat jeton.txt)" --data-binary @schema.drawio 'http://SERVEUR:8765/convertir' -o schema.svg
```

- **Le service ne chiffre pas.** Hors de la machine, placez-le derrière un relais TLS (nginx,
  Caddy…) : sans cela, le jeton et les schémas circulent en clair sur le réseau. Derrière un
  relais, lancez-le tout de même avec un jeton : sans jeton, il ne répond qu'aux demandes adressées
  à la machine elle-même. Gardez le fichier du jeton lisible de vous seul (`chmod 600 jeton.txt`).
- Il ne convertit que le corps de la requête : aucun chemin de fichier ne vient du réseau, rien
  n'est écrit sur disque, et le journal (une ligne par demande, sur la sortie d'erreur) ne cite ni
  le contenu reçu ni le texte de la requête.
- Il n'est pas fait pour être appelé depuis une page web : il refuse tout appel portant un en-tête
  `Origin` et n'envoie aucun en-tête CORS.
- Bornes : 16 Mo par fichier, 4 demandes à la fois (les conversions passent l'une après l'autre),
  30 secondes pour envoyer le fichier. Une conversion admise va à son terme. Le détail : [docs/LIMITES.md](docs/LIMITES.md#service-http).

## En cas de souci

| Ce que vous voyez | Ce qu'il faut faire |
|---|---|
| `drawio2img : commande introuvable` | activer l'environnement (`source .venv/bin/activate`), ou lancer `python drawio2img.py …` depuis le dossier du projet |
| une icône remplacée par un rectangle, avec « bibliothèque de formes absente » | `python outils/telecharger_bibliotheque.py` |
| une icône remplacée par un rectangle, bibliothèque présente | forme que draw.io dessine en JavaScript, non portée : voir [docs/LIMITES.md](docs/LIMITES.md) |
| un texte coupé autrement que dans draw.io | la police demandée manque sur la machine : le rapport (`NOM.rapport.json`, clé `polices`) dit laquelle l'a remplacée |
| `écoute impossible` au lancement du service | le port est pris : en choisir un autre par `--port` |
| `ERREUR interne` | un défaut du programme : ouvrir un ticket sur le dépôt avec la commande lancée et, si possible, le fichier |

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

La ligne de commande (`drawio2img.py`) et le service HTTP (`drawio2img_service.py`) ne sont que
deux habillages de `d2i.conversion`, que la bibliothèque expose.

Le détail, module par module : [docs/FONCTIONNEMENT.md](docs/FONCTIONNEMENT.md).

## Confidentialité et sécurité

- **Aucun réseau pendant une conversion.** Le code du convertisseur n'importe que des modules d'une liste blanche
  (aucun réseau, aucun lancement de processus) ; un test le vérifie. Une image externe (`http://…`) n'est jamais chargée : elle est signalée.
- **Le service HTTP est facultatif, et fermé par défaut.** Seul `drawio2img_service.py` écoute le
  réseau, et seulement si on le lance. Sans jeton, il refuse d'écouter ailleurs que sur la boucle
  locale ; il ne reçoit que des octets à convertir, jamais un chemin ; ses routes sont une table
  fermée, et chaque refus est vérifié par un test.
- **Un fichier `.drawio` est une donnée non fiable.** Les libellés HTML sont réduits à une liste
  blanche de balises, d'attributs et de CSS ; couleurs, polices, liens et chemins d'image sont
  filtrés ; nombres, profondeur d'imbrication et taille d'image sont bornés ; la décompression et
  l'analyse se font sur un budget, pour qu'un petit fichier ne coûte pas des gigaoctets. Des
  fichiers hostiles font partie des tests.

## Tests

```bash
python -m unittest discover -s tests
```

Les mêmes contrôles tournent en intégration continue, avec la conformité des licences (`reuse lint`) :
`sh outils/controles.sh`.

## Contribuer

Un schéma mal converti, une idée, une correction : [CONTRIBUTING.md](CONTRIBUTING.md) dit comment
les signaler ou les proposer. Une faille de sécurité se signale en privé : [SECURITY.md](SECURITY.md).
L'historique des versions est dans [CHANGELOG.md](CHANGELOG.md).

## Licences

- **Le code de ce projet est sous licence Apache 2.0** — [LICENSE](LICENSE), © 2026 Philippe
  TRESSARD. Les versions 1.0.0 et 1.1.0 ont été publiées sous licence MIT.
- **Une partie de ce code est un port des sources de mxGraph et de draw.io**, publiées sous la même
  licence : chaque fonction portée nomme sa source, et [MENTIONS-TIERCES.md](MENTIONS-TIERCES.md)
  garde les mentions de leurs auteurs. Trois d'entre eux portent en plus la restriction que draw.io attache à ses
  bibliothèques de formes (elles ne peuvent pas être intégrées à un produit Atlassian sans accord ;
  les diagrammes exportés ne sont pas concernés).
- **La bibliothèque de formes de draw.io n'est pas distribuée ici** : le script d'installation la
  prend à sa source, avec ses licences. Les logos et marques qu'elle représente appartiennent à
  leurs détenteurs.
- Chaque fichier déclare son auteur et sa licence ([REUSE](https://reuse.software)) ; le détail et
  les obligations : [MENTIONS-TIERCES.md](MENTIONS-TIERCES.md).

Ce projet est indépendant : il n'est ni affilié à JGraph Ltd ou à draw.io AG, ni approuvé par eux.
« draw.io » est cité pour désigner le format lu.

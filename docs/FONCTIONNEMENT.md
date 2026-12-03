# Comment fonctionne le convertisseur

Un fichier `.drawio` ne contient pas un dessin : il contient des cellules (sommets et arêtes),
leur géométrie et un style par cellule (`shape=…;rounded=1;edgeStyle=…`). C'est l'éditeur de
draw.io qui calcule le dessin à l'ouverture. Convertir sans draw.io, c'est donc refaire ce calcul.

```
FICHIER.drawio ──▶ modèle ──▶ composition ──▶ scène ──┬──▶ sortie_svg  ──▶ .svg
   (XML, pages      (cellules,   (formes, arêtes,     │
    compressées)     styles)      libellés)           └──▶ sortie_jpeg ──▶ .jpg
```

La scène est calculée **une fois** ; les deux écrivains la lisent. Le SVG et le JPEG montrent donc
le même dessin par construction.

## 1. Lecture — `d2i/modele.py`, `d2i/styles.py`

- Le fichier est lu en XML ; une page compressée (base64 + deflate + encodage URL) est décodée. Un
  export « modifiable » de draw.io est ouvert de même : le diagramme d'un `.drawio.svg` est dans son
  attribut `content`, celui d'un `.drawio.png` dans un bloc de texte du PNG.
- Chaque `mxCell` devient une cellule : parent, géométrie, style analysé, valeur (libellé), et les
  variables de page (`%page%`, `%pagenumber%`, `%filename%`…).
- La géométrie relative est rendue absolue ; les cellules que les racines n'atteignent pas (parents
  qui se désignent en rond) sont écartées, comme dans draw.io.
- Tout nombre lu est ramené dans ±10⁷, et une valeur non finie vaut son défaut : la suite du calcul
  ne déborde jamais.
- Les valeurs par défaut des styles sont celles de draw.io.

## 2. Composition — `d2i/composition.py`

Les cellules sont parcourues dans l'ordre d'empilement de draw.io. Pour chacune :

| Étape | Modules | Source portée |
|---|---|---|
| Forme du sommet | `formes*.py`, `effets.py` | `mxShape` et ses dérivées, `Shapes.js` |
| Forme de bibliothèque (« gabarit ») | `gabarits.py`, `gabarits_lot.py` | `mxStencil`, `mxStencilRegistry` |
| Image du style, SVG embarqué | `formes.py`, `image_svg.py`, `chemin_svg.py`, `peinture_svg.py` | — (lecteur SVG écrit pour ce projet) |
| Extrémités de l'arête | `attaches.py`, `perimetres*.py` | `mxGraphView`, `mxPerimeter` |
| Route de l'arête | `routeurs.py`, `routeur_orth.py`, `routeur_segments.py` | `mxEdgeStyle` |
| Ligne, coins, sauts aux croisements | `ligne_arete.py` | `mxGraphView.updateLineJumps`, `mxConnector` |
| Formes d'arête (flèches pleines, lien, tuyau…) | `formes_arete*.py` | `mxArrowConnector`, `mxArrow`, `Shapes.js` |
| Marqueurs d'extrémité | `marqueurs.py` | `mxMarker` |
| Libellé : zone, ancrage, mise en page | `zones_libelle.py`, `libelles.py`, `texte.py`, `polices.py` | `mxText`, `getLabelBounds` |

Les règles portées le sont fonction par fonction, à l'échelle 1 ; le commentaire de chaque fonction
nomme sa source, ce qui permet de la confronter à l'original.

**Le texte.** Un navigateur met le texte en page avec ses propres polices ; ici, `polices.py`
cherche sur la machine la police demandée (ou une police de mêmes proportions : Arial, Liberation,
DejaVu…) et `texte.py` coupe les lignes avec ses mesures. Les libellés HTML sont lus par un
analyseur tolérant, puis réduits à une liste blanche de balises, d'attributs et de déclarations CSS.

## 3. Scène — `d2i/scene.py`

Une scène est un arbre de `Groupe` contenant des `Forme` (tracé en commandes `M L Q C Z`, fond,
trait, tirets, dégradé, opacités, transformation), des `ImageScene` et des `Libelle`. Elle porte
aussi les dimensions de la page et le journal des avertissements. Les calculs de géométrie communs
sont dans `scene.py` et `geometrie_plane.py`.

## 4. Écriture du SVG — `d2i/sortie_svg.py`

Bibliothèque standard seule. Le fichier reprend la structure de l'export de draw.io : un groupe par
cellule (`data-cell-id`), couleurs `light-dark()` pour suivre le thème, libellés en HTML dans un
`foreignObject` avec un texte de repli. `--texte natif` écrit à la place des `<text>` positionnés,
que tout lecteur de SVG affiche. `--theme clair` fige les couleurs claires.

## 5. Peinture du JPEG — `d2i/sortie_jpeg.py`, `d2i/peinture_matricielle.py`

Pillow ne lisse pas ses polygones : tout est peint sur une toile trois fois plus grande, réduite
ensuite par moyenne. Opacités, dégradés, ombres portées et libellés tournés se composent par
calques limités à leur zone. Une grande image est rendue par **bandes horizontales** qui se
recouvrent : la mémoire de travail ne dépend plus de la hauteur, et le résultat est le même qu'un
rendu d'un seul tenant (un test le vérifie). Le fichier est écrit en qualité 92, couleurs
sous-échantillonnées 4:2:0, comme l'export de draw.io.

## 6. Bibliothèque de formes

Un style comme `shape=mxgraph.aws4.lambda` ne décrit pas la forme : il la nomme. Son dessin est dans
la bibliothèque de draw.io (`stencils.min.js`), que `outils/telecharger_bibliotheque.py` installe
dans `bibliotheque/`. `gabarits_lot.py` décode ce lot à la demande ; `gabarits.py` interprète la
description XML de chaque forme. Une image `image=img/lib/…` est lue dans le même dossier. Rien
n'est jamais cherché sur le réseau : ce qui manque est signalé.

## 7. Garde-fous face à un fichier hostile

Lecture sur budget : décompression, décodage et analyse XML avancent par morceaux d'un mégaoctet,
et un seul compte d'octets et de balises vaut pour toutes les pages d'un fichier — une page
compressée ne se décompresse que si on la lit. Une page ne met en page qu'un million de caractères
de libellés, et ne dépense que dix millions d'essais de croisement pour ses sauts de ligne : au-delà,
le reste est rendu sans, et le journal le dit. Nombres bornés à la lecture ; profondeur d'imbrication suivie sans récursion à la lecture, et dans
un fil à grande pile ensuite ; au plus 120 balises HTML imbriquées ; listes blanches pour les
couleurs, les familles de police, les liens (`http`, `https`, `mailto`, ancres) et les chemins
d'image ; SVG embarqués lus sans entité externe, avec plafonds de taille, d'éléments et de
segments ; images matricielles embarquées ouvertes par une liste fermée de décodeurs, et décodées
seulement sous 25 millions de pixels ; image JPEG plafonnée à 65 535 pixels de côté et 400 millions
de pixels.

## 8. Enchaînement et filet de sécurité — `d2i/conversion.py`

`conversion.py` enchaîne lecture, composition et écriture ; `drawio2img.py` (la commande),
`import d2i` (la bibliothèque) et `drawio2img_service.py` (le service HTTP) passent tous par lui. Il porte aussi ce qui évite qu'un défaut
du programme coûte toute une conversion :

- une cellule que le programme ne sait pas dessiner est sautée, les autres sont dessinées, et la
  conversion le dit (« erreur » de la page, code de retour 2) ;
- un écrivain en défaut ne prive pas de l'autre sortie ;
- la commande ne montre jamais de trace d'exécution : un message d'une ligne et un code de retour.

Les tests et l'intégration continue posent `DRAWIO2IMG_STRICT=1` : ces défauts y remontent au lieu
d'être rapportés, pour qu'aucun ne passe pour un simple avertissement.

## 9. Service HTTP — `drawio2img_service.py`

Un habillage de plus, hors de `d2i/` : c'est le seul module qui écoute le réseau, avec la seule
bibliothèque standard (`http.server`). Il ne décide rien du dessin ; il décide **qui** est servi et
**quoi** est admis, dans cet ordre :

1. **La route** se cherche dans la table fermée `ROUTES` — chemin exact, méthode exacte.
2. **L'accès** se décide en un seul endroit, `Service.autoriser` : aucun appel venu d'une page web
   (en-tête `Origin`) ; sans jeton, seulement la boucle locale, en-tête `Host` compris (un site ne
   peut pas se faire passer pour le service en changeant de nom) ; avec jeton, comparaison en temps
   constant, pour toute route qui n'est pas publique. L'inconnu n'apprend pas quelles routes existent.
3. **Les réglages** se lisent contre une liste fermée de paramètres, forme écrite puis bornes
   (celles de `conversion.verifier_reglages`, plus le plafond d'échelle du service).
4. **La taille** annoncée se juge sur les en-têtes, puis la demande **prend une place** (sinon
   `503`), et alors seulement le corps est lu, dans un délai. « 100 Continue » ne part qu'ici.
5. **La conversion** reçoit les octets du corps — jamais un chemin, jamais un dossier de
   bibliothèque. Un dessin incomplet (`page.erreurs`) n'est pas rendu pour juste : `500`.

Au démarrage, l'adresse d'écoute est résolue une fois et jugée sur son adresse IP : hors boucle
locale sans jeton, le service ne démarre pas. Une réponse ne reprend aucun mot de la requête dans
ses en-têtes ; le journal ne cite que la route de la table, le statut et la taille. Un défaut du
programme donne `500` et une ligne de journal, jamais une trace d'exécution.

## 10. Vérifier une conversion

- `comparer.py` — compare à des exports faits par draw.io (voir le README).
- `tests/` — les règles portées sont confrontées à des transcriptions de leurs sources, des
  fichiers hostiles sont convertis, et la tenue du dépôt est contrôlée (taille des fichiers,
  duplication, absence de module réseau) ; `tests/test_service.py` parcourt la table des routes
  et chaque refus du service.

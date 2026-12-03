# CLAUDE.md — drawio2svg-jpeg

## ⚠️ Socle commun d'abord

Bonnes pratiques valables pour tous les projets : `~/.claude/standards/` (routage :
`~/.claude/CLAUDE.md` §1). Ce fichier ne contient que l'instanciation drawio2svg-jpeg.

## Stack et état

- **Quoi** : convertisseur local `.drawio` → SVG et JPEG, en ligne de commande. Python ≥ 3.10,
  bibliothèque standard + Pillow. Ni serveur, ni base, ni déploiement : la « livraison » est le
  dépôt lui-même (`philippe-tressard/drawio2svg-jpeg`, **privé** à sa création le 03/12/2026).
- **Version** : `d2i/__init__.py` (`__version__`), affichée par `drawio2img --version` ;
  `CHANGELOG.md` suit.
- **Lecture d'abord** : `README.md` (usage), `docs/FONCTIONNEMENT.md` (architecture, module par
  module), `docs/LIMITES.md` (ce qui n'est pas rendu ou pas vérifié), `MENTIONS-TIERCES.md` (licences).
- **Contrôles** : `sh outils/controles.sh` — la même liste pour le poste, le hook pre-commit
  (`--rapide`) et la CI. Pas de pré-flight : le projet n'a aucune action à risque hors du dépôt.

## Ce qui est propre à ce projet

1. **Aucun réseau pendant une conversion.** `d2i/`, `comparaison/`, `drawio2img.py` et
   `comparer.py` n'importent aucun module réseau ni `subprocess` (test de tenue). Seul
   `outils/telecharger_bibliotheque.py` télécharge, à l'installation.
2. **Fidélité = port des sources.** Une règle de dessin se lit dans les sources de draw.io et de
   mxGraph (version et commits : `MENTIONS-TIERCES.md` §2) et se porte fonction par fonction, le
   nom de la source dans le commentaire, avec un témoin dans `tests/`. Jamais « à l'œil ».
3. **Licences — décision de Philippe, 03/12/2026 : MIT.** Le code écrit ici est MIT ; un fichier
   qui porte du code de mxGraph ou de draw.io déclare `MIT AND Apache-2.0`, et s'il porte du code
   du dossier `shapes/` de draw.io, ajoute `LicenseRef-drawio-formes`. Un nouveau port prend
   l'en-tête de sa source, pas celui du voisin.
4. **Jamais dans le dépôt** : la bibliothèque de formes de draw.io (`bibliotheque/`, non
   redistribuée), un diagramme réel ou un export de référence (ils portent des noms, des chemins
   de poste, une architecture), une sortie de conversion. Le `.gitignore` est en liste blanche
   pour cela ; les exemples de `exemples/` sont dessinés pour le projet. Seule sortie admise :
   l'aperçu du README, `docs/images/apercu.jpg` — `exemples/apercu.drawio` converti avec
   `--echelle 2`, à régénérer quand son rendu change.
5. **Un fichier `.drawio` est une donnée hostile** : toute valeur qui en sort vers le SVG passe
   par une liste blanche (`styles.couleur_sure`, `styles.famille_sure`, `texte.css_sur`,
   `texte.lien_sur`), tout nombre par `styles.borner`. Un nouveau champ repris dans la sortie
   ajoute son cas à `tests/` avant d'être livré.
6. **Ce qui n'est pas rendu se dit** : un avertissement dans le journal de la conversion et une
   ligne dans `docs/LIMITES.md`. Une limite levée s'y retire dans le même commit.
7. **La commande n'est qu'un habillage** : toute conversion passe par `d2i/conversion.py`, que
   `import d2i` expose (`lire`, `lire_tout`, `convertir`). Rien dans `d2i/` n'affiche ni n'arrête le
   processus ; un défaut du programme se rapporte (`erreurs`), et remonte sous `DRAWIO2IMG_STRICT=1`,
   que les tests posent. L'exemple du README est exécuté par `tests/test_conversion.py`.
8. **Commits** : auteur à l'adresse *noreply* de GitHub, posée dans la configuration locale du
   clone ; hooks armés par `git config core.hooksPath .githooks && git config pull.ff only`.

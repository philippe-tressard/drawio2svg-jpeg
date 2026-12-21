# Contribuer

Merci de l'intérêt que vous portez à ce projet. Voici comment aider, du plus simple au plus engagé.

## Signaler un schéma mal converti

Ouvrez un [ticket](https://github.com/philippe-tressard/drawio2svg-jpeg/issues/new/choose) avec le modèle « Schéma mal converti ». Ce qui permet de
reproduire :

- la commande lancée et la version (`drawio2img --version`), votre système et votre version de Python ;
- le fichier `….rapport.json` écrit à côté des sorties : il liste les avertissements et les polices
  réellement employées ;
- un **schéma minimal** qui montre l'écart, et si possible l'export du même schéma par draw.io.

> ⚠️ **Ne joignez jamais un schéma confidentiel.** Un ticket est lisible par tous ceux qui ont accès
> au dépôt. Réduisez le schéma à la forme en cause, ou redessinez-la dans un fichier vide.

Avant d'écrire, un coup d'œil à [docs/LIMITES.md](docs/LIMITES.md) : ce qui n'est pas rendu à
l'identique y est déjà dit.

## Demander une évolution

Une fonction qui manque, un format de plus, un usage que l'outil ne permet pas : ouvrez un
[ticket](https://github.com/philippe-tressard/drawio2svg-jpeg/issues/new/choose) avec le modèle
« Demande d'évolution ». Décrivez le **besoin** et un exemple d'usage plutôt qu'une solution
technique. La demande est étudiée (intérêt, coût, effet sur les [limites](docs/LIMITES.md)) et la
décision est donnée dans le ticket : retenue, elle entre dans une prochaine version et le
[journal des versions](CHANGELOG.md) la mentionne ; écartée, la raison est dite.

## Proposer une modification

```bash
python -m pip install -e . -r .github/requirements-ci.txt
```

```bash
git config core.hooksPath .githooks && git config pull.ff only
```

```bash
sh outils/controles.sh
```

La dernière commande lance tous les contrôles du dépôt (tests, scripts, licences) ; l'intégration
continue lance exactement ce script, sous Linux, macOS et Windows. Les tests se répartissent sur
quatre processus (`outils/lancer_tests.py` ; `TESTS_PROCESSUS=1` pour un seul, par exemple pour lire une
trace). Une demande de fusion décrit le
comportement qui change et apporte le test qui le prouve.

Les règles du projet tiennent en neuf points, dans [CLAUDE.md](CLAUDE.md) (« Ce qui est propre à ce
projet ») : elles valent pour une personne comme pour un assistant. Ce qui surprend le plus : une
règle de dessin se **porte** depuis les sources de draw.io, elle ne s'ajuste pas à l'œil ; une
conversion n'ouvre **aucune** connexion réseau. Les tests de tenue refusent en outre un fichier
Python de plus de 500 lignes, une fonction recopiée (même dans un seul fichier) et tout import
hors de leur liste blanche de modules.
[docs/FONCTIONNEMENT.md](docs/FONCTIONNEMENT.md) décrit l'architecture, module par module.

## Licence des contributions

Une contribution est publiée sous la licence Apache 2.0 (article 5 de la licence), celle de tout
le projet, déclarée dans l'en-tête SPDX de chaque fichier : `Apache-2.0`, avec en plus
`LicenseRef-drawio-formes` pour un port de formes des bibliothèques de draw.io. Un nouveau fichier
porte son en-tête ; `reuse lint` le vérifie.
[MENTIONS-TIERCES.md](MENTIONS-TIERCES.md) explique pourquoi.

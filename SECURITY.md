# Sécurité

## Versions suivies

La dernière version publiée, c'est-à-dire la branche `main`.

## Signaler une faille

N'ouvrez pas de ticket public. Passez par le signalement privé de GitHub : onglet **Security** du
dépôt, puis **Report a vulnerability**. Décrivez le fichier d'entrée qui déclenche le problème et ce
que vous observez ; un fichier minimal vaut mieux qu'un schéma réel.

## Ce qui est une faille ici

Le programme lit des fichiers qui peuvent venir d'un tiers : un `.drawio`, les images SVG qu'il
embarque, une bibliothèque de formes. Sont des failles, et seront traitées comme telles :

- la lecture d'un fichier hors du schéma converti et de la bibliothèque de formes ;
- une connexion réseau pendant une conversion ;
- l'exécution de code tiré d'un fichier d'entrée, ou un contenu actif (script, lien `javascript:`)
  qui passe dans le SVG écrit ;
- une consommation sans borne de mémoire ou de temps sur un fichier construit pour cela.

Les protections en place sont décrites dans le [README](README.md#confidentialité-et-sécurité) ;
des fichiers hostiles font partie des tests.

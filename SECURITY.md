# Sécurité

## Versions suivies

La dernière version publiée, c'est-à-dire la branche `main`.

## Signaler une faille

N'ouvrez pas de ticket public qui décrit la faille. Passez par le signalement privé de GitHub :
onglet [**Security**](https://github.com/philippe-tressard/drawio2svg-jpeg/security) du dépôt, puis [**Report a vulnerability**](https://github.com/philippe-tressard/drawio2svg-jpeg/security/advisories/new)
(connexion à GitHub nécessaire). Décrivez-y le fichier d'entrée qui
déclenche le problème et ce que vous observez ; un fichier minimal vaut mieux qu'un schéma réel.

Si ce bouton n'apparaît pas, [ouvrez un ticket](https://github.com/philippe-tressard/drawio2svg-jpeg/issues/new) qui demande seulement un contact privé, sans rien
dire de la faille.

## Ce qui est une faille ici

Le programme lit des fichiers qui peuvent venir d'un tiers : un `.drawio`, les images SVG qu'il
embarque, une bibliothèque de formes. Sont des failles, et seront traitées comme telles :

- la lecture d'un fichier hors du schéma converti et de la bibliothèque de formes ;
- une connexion réseau pendant une conversion ;
- l'exécution de code tiré d'un fichier d'entrée, ou un contenu actif (script, lien `javascript:`)
  qui passe dans le SVG écrit ;
- une consommation sans borne de mémoire ou de temps sur un fichier construit pour cela ;
- pour le service HTTP (`drawio2img-service`) : une conversion obtenue sans le jeton quand il en
  faut un, une écoute hors de la boucle locale sans jeton, la lecture d'un fichier que la requête
  désigne, une réponse lisible par une page web, ou une trace d'exécution, un jeton ou un contenu
  reçu qui passe dans une réponse ou dans le journal.

N'en est pas une : le service ne chiffre pas ses échanges. C'est dit dans le README — hors de la
machine, il se place derrière un relais TLS.

Les protections en place sont décrites dans le [README](README.md#confidentialité-et-sécurité) ;
des fichiers hostiles font partie des tests.

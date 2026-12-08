#!/bin/bash
# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
#
# Rapport d'environnement injecté au démarrage de session : l'état VIVANT seulement
# (répertoire, dépôt et branche, hooks git, auteur des commits, bibliothèque de formes).
# Le projet, son étiquette, sa banque de mémoire et ses garde-fous, le hook global les
# affiche depuis ~/.claude/projets.json : ils ne sont pas recopiés ici.
set -uo pipefail

echo "── drawio2svg-jpeg — environnement"
echo "  Répertoire     : $(pwd)"
if git rev-parse --git-dir >/dev/null 2>&1; then
  distant=$(git remote get-url origin 2>/dev/null || echo "aucun distant")
  branche=$(git symbolic-ref --quiet --short HEAD || echo "HEAD détachée")
  echo "  Dépôt/branche  : $distant @ $branche"
  if [ "$(git config --get core.hooksPath || true)" = ".githooks" ]; then
    echo "  Hooks git      : armés (.githooks)"
  else
    echo "  ⚠️ Hooks git   : NON armés — git config core.hooksPath .githooks && git config pull.ff only"
  fi
  case "$(git config --local --get user.email || true)" in
    *@users.noreply.github.com) ;;
    *) echo "  ⚠️ Auteur git  : pas d'adresse noreply de GitHub dans la configuration LOCALE du clone" ;;
  esac
else
  echo "  Dépôt/branche  : INCONNU (pas un dépôt git)"
fi
if [ -f bibliotheque/stencils.min.js ]; then
  echo "  Bibliothèque   : présente (bibliotheque/, non versionnée)"
else
  echo "  ⚠️ Bibliothèque : ABSENTE — python outils/telecharger_bibliotheque.py ; les tests qui en dépendent sont sautés"
fi

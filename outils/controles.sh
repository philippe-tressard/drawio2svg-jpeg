#!/bin/sh
# SPDX-FileCopyrightText: 2026 Philippe TRESSARD
# SPDX-License-Identifier: Apache-2.0
#
# Les contrôles du dépôt, hors réseau. La CI et le hook pre-commit lancent CE script :
# la liste des contrôles n'existe qu'ici.
#
#   sh outils/controles.sh            tout : tests, syntaxe et modes des scripts, licences (OPTIONS_TESTS : options de unittest ; TESTS_PROCESSUS : nombre de processus)
#   sh outils/controles.sh --rapide   sans les tests longs (tenue du dépôt, outillage, fichiers publiés) : le pre-commit
#
# Sortie : 0 tout est juste ; 1 un écart ; 2 INCONNU — un contrôle n'a pas pu s'exécuter,
# et rien d'autre n'a échoué. Un contrôle qui ne s'exécute pas ne vaut jamais « juste ».
set -u
racine=$(cd "$(dirname "$0")/.." && pwd) || exit 2
cd "$racine" || exit 2
PYTHON=${PYTHON:-python3}
echec=0
inconnu=0

echo "── Tests"
if [ "${1:-}" = "--rapide" ]; then
    for motif in test_tenue.py test_outillage.py test_depot.py; do
        "$PYTHON" -B -m unittest discover -s tests -p "$motif" || echec=1
    done
else
    # lancer_tests.py répartit les tests sur plusieurs processus (TESTS_PROCESSUS=1 : un seul).
    # OPTIONS_TESTS : des options de unittest, mots séparés (la CI y met --durations sur un job).
    # shellcheck disable=SC2086
    "$PYTHON" -B outils/lancer_tests.py ${OPTIONS_TESTS:-} || echec=1
fi

echo "── Syntaxe des scripts shell"
for script in outils/*.sh .githooks/pre-commit; do
    sh -n "$script" || echec=1
done
bash -n .claude/env-report.sh || echec=1

echo "── Modes des fichiers versionnés"
if git rev-parse --git-dir >/dev/null 2>&1; then
    # Un fichier à shebang est exécutable (100755) dans l'index, et lui seul.
    ecarts=$(git ls-files -s | while read -r mode _objet _etage chemin; do
        [ -f "$chemin" ] || continue
        debut=$(head -c 2 "$chemin")
        if [ "$debut" = '#!' ] && [ "$mode" != 100755 ]; then echo "  $chemin : shebang, mais mode $mode"; fi
        if [ "$debut" != '#!' ] && [ "$mode" = 100755 ]; then echo "  $chemin : exécutable sans shebang"; fi
    done)
    if [ -n "$ecarts" ]; then echo "$ecarts"; echec=1; fi
else
    echo "  INCONNU : pas un dépôt git, modes non contrôlés" >&2
    inconnu=1
fi

echo "── Licences (REUSE)"
if "$PYTHON" -m reuse --version >/dev/null 2>&1; then
    "$PYTHON" -m reuse lint -q || { "$PYTHON" -m reuse lint; echec=1; }
elif command -v reuse >/dev/null 2>&1; then
    reuse lint -q || { reuse lint; echec=1; }
else
    echo "  INCONNU : reuse est absent (python -m pip install -r .github/requirements-ci.txt)" >&2
    inconnu=1
fi

echo "── Alerte d'échec de la CI branchée sur chaque job"
"$PYTHON" -B outils/signaler-echec-ci.py --verifier || echec=1

# Le nettoyage reste dans les dossiers du projet : une copie de travail voisine (.claude/worktrees),
# bibliotheque/ ou un environnement virtuel posé sous la racine ne sont pas à lui.
for dossier in d2i comparaison outils tests; do
    [ -d "$dossier" ] && find "$dossier" -name __pycache__ -type d -prune -exec rm -r {} + 2>/dev/null
done
if [ "$echec" -ne 0 ]; then echo "ÉCHEC"; exit 1; fi
if [ "$inconnu" -ne 0 ]; then echo "INCONNU : au moins un contrôle n'a pas pu s'exécuter"; exit 2; fi
echo "Tout est juste."

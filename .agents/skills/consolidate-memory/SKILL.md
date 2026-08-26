---
name: consolidate-memory
description: Audite et nettoie les registres mémoire durables du projet sans perdre les décisions valides. Use when the user demande de consolider/nettoyer la mémoire, en fin de session longue, ou avant un handoff important.
---

# Consolider la mémoire

## Sources

Lire `.claude/memory/MEMORY.md`, puis chaque registre qu'il référence. Ces fichiers sont la source
de vérité partagée entre agents ; ne pas créer de copie sous `.codex/`.

## Procédure

1. Classer chaque entrée :
   - **VALIDE** : confirmée, structurante, toujours vraie ; garder.
   - **OBSOLÈTE** : était vraie mais ne s'applique plus ; supprimer ou remplacer avec trace utile.
   - **DRIFT** : fausse dès l'origine ; supprimer.
   - **À VÉRIFIER** : contrôler contre le code, le git ou la documentation avant de trancher.
2. Vérifier qu'aucune entrée gardée n'en contredit une autre. Résoudre la contradiction et noter la
   décision dans le registre concerné.
3. Mettre à jour les registres concernés, puis l'index `MEMORY.md`. Ne jamais placer le contenu des
   registres directement dans l'index.
4. Ne jamais effacer une EDR historique valide parce que la décision a changé : ajouter un retour ou
   une nouvelle EDR qui la remplace.

## Rapport

Donner uniquement : nombre de VALIDE, OBSOLÈTE supprimées, DRIFT supprimées et À VÉRIFIER restantes.


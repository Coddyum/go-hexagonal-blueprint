---
name: commit-clean
description: Transforme des changements locaux en branche et commits atomiques Conventional Commits, puis pousse et ouvre une PR si demandé. Use only when the user demande explicitement de committer, nettoyer l'historique, pousser ou créer une PR.
---

# Commit clean

## Préconditions

- Cette skill autorise Git uniquement dans la portée explicitement demandée.
- Ne jamais inclure silencieusement des changements utilisateur non liés.
- Ne jamais modifier `git config`, utiliser `--no-verify`, ajouter `Co-Authored-By`, forcer un push,
  ou utiliser `git add .`.

## Procédure

1. Lire `git status --short`, les diffs staged/unstaged et l'historique récent. S'il n'y a rien,
   l'indiquer et s'arrêter.
2. Identifier les fichiers appartenant à la demande. Si des changements étrangers se chevauchent,
   demander une décision avant staging.
3. Créer une branche courte en kebab-case seulement si demandé ou nécessaire au push/à la PR.
4. Regrouper les fichiers en commits atomiques par changement logique, pas seulement par couche.
   Garder migration + schéma + query cohérents, mais ne jamais exécuter migration ni `sqlc generate`.
5. Stage chaque chemin explicitement, vérifier le diff staged, puis committer avec
   `type(scope): description` (`feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `perf`).
6. Pousser uniquement si demandé. Ouvrir une PR uniquement si demandé, avec contexte, changements,
   validations et points d'attention. Toute interaction distante peut nécessiter une approbation.
7. Résumer branche, commits, validations, statut du push et lien de PR.


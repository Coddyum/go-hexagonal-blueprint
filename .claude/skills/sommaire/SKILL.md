---
name: sommaire
description: Génère ou synchronise le bloc SOMMAIRE obligatoire des fichiers Go du projet. Use when un fichier Go avec au moins deux déclarations top-level est créé/modifié, quand le hook signale un sommaire manquant/désynchronisé, ou quand l'utilisateur demande un sommaire.
---

# Sommaire des fichiers Go

Lire d'abord `.claude/rules/file-sommaire.md` pour le format exact.

## Procédure

1. Résoudre la cible fichier/dossier. Exclure `internal/database/` et tout fichier généré `DO NOT EDIT`.
2. Lire chaque fichier et lister les déclarations top-level `func` et `type`; nommer une méthode
   `Type.Method`.
3. Avec moins de deux déclarations, retirer un éventuel bloc SOMMAIRE et s'arrêter pour ce fichier.
4. Avec au moins deux déclarations :
   - retirer l'ancien bloc avant de recalculer ;
   - écrire une description française courte fondée sur le corps réel, pas une paraphrase du nom ;
   - inclure exactement une ligne par déclaration ;
   - calculer les numéros de ligne après insertion du bloc ;
   - insérer le bloc immédiatement après `package` avec les marqueurs prescrits.
5. Exécuter `bash scripts/check-sommaire.sh <fichier>` pour chaque fichier modifié et corriger tout
   échec avant de terminer.

Ne jamais générer mécaniquement des descriptions vides de sens. Le script vérifie la structure ;
l'agent reste responsable de la qualité et de l'exactitude des résumés.


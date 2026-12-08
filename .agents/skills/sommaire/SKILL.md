---
name: sommaire
description: Génère ou synchronise le bloc SOMMAIRE obligatoire des fichiers Go du projet. Use when un fichier Go avec au moins deux déclarations top-level est créé/modifié, quand le hook signale un sommaire faux ou rappelle la description d'une déclaration modifiée, ou quand l'utilisateur demande un sommaire.
---

# Sommaire des fichiers Go

Lire d'abord `.claude/rules/file-sommaire.md` pour le format exact et ce que la garde refuse.

## Après avoir modifié une déclaration — le cas le plus fréquent

Le hook après édition cite la description de chaque déclaration que l'édition a changée. Pour chacune :

1. Relire la description contre le **nouveau** corps, pas contre le souvenir de l'ancien.
2. Si un lecteur qui la croit sans ouvrir le code se tromperait — nouveau cas refusé, nouvelle écriture,
   retour changé, champ renommé, effet ajouté ou retiré — la **réécrire maintenant**, dans la même
   foulée que le code. Une description « presque vraie » est fausse.
3. Si elle reste exacte mot pour mot, la laisser.

Ne jamais repousser cette relecture à « plus tard » ni à un passage d'ensemble : c'est elle qui empêche
le sommaire de mentir.

## Créer ou refaire un bloc

1. Résoudre la cible fichier/dossier. Exclure `internal/database/`, les `_test.go` et tout fichier
   généré `DO NOT EDIT`.
2. Lire chaque fichier **en entier** et lister les déclarations top-level `func` et `type` ; nommer une
   méthode `Type.Méthode` d'après le **type** du récepteur, jamais sa variable (`service.Cancel`, pas
   `svc.Cancel`).
3. Avec moins de deux déclarations, retirer un éventuel bloc SOMMAIRE et s'arrêter pour ce fichier.
4. Avec au moins deux déclarations :
   - écrire une description en français fondée sur le corps réel, pas une paraphrase du nom : ce que
     fait la déclaration, et au besoin le cas qu'un lecteur raterait (ce qu'elle refuse, ignore ou
     écrit en plus) ;
   - une longueur à la mesure de la déclaration : **80 caractères au plus jusqu'à 10 lignes, 160
     jusqu'à 30, 320 au-delà** (un plafond, pas un objectif) ; jamais de `|` ;
   - une ligne par déclaration, rien pour les blocs `const` / `var` ;
   - insérer le bloc juste après `package`, avec les marqueurs prescrits, des numéros provisoires ;
   - les vrais numéros et l'ordre du fichier sont écrits par le hook après l'édition (ou à la main :
     `./scripts/sync-sommaire-lines.sh <fichier>`), qui apparie chaque ligne par son nom.
5. Lancer `./scripts/check-sommaire.sh <fichier>` pour chaque fichier modifié et corriger tout échec
   avant de terminer.

Le script vérifie que le bloc **pointe** au bon endroit (noms, numéros, ordre, longueur) ; l'agent
reste responsable de la **vérité** des descriptions.

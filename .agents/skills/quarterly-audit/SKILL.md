---
name: quarterly-audit
description: Audite la doctrine, les instructions agent, les skills et la stack pour détecter leur dérive par rapport au code réel. Use when the user demande un audit trimestriel/des règles, environ tous les 90 jours, ou avant une consolidation de fin de trimestre.
---

# Audit trimestriel — agents, skills et doctrine

## Périmètre

- `AGENTS.md` et `CLAUDE.MD`
- `.agents/skills/*/SKILL.md` et les skills Claude-only encore présentes
- `.claude/rules/`
- `.codex/config.toml`, hooks et règles d'exécution
- `.claude/memory/DRIFT-LOG.md`
- versions déclarées contre `go.mod`, `Makefile` et le code réel

## Procédure

1. Pour chaque skill, vérifier mandat/déclencheur, périmètre de fichiers, critères de sortie et
   validité des sources citées. Si elle ne serait plus signée aujourd'hui, corriger ou supprimer.
2. Comparer la stack documentée à `go.mod`, au Makefile et aux intégrations réellement présentes.
3. Vérifier la symétrie comportementale Claude/Codex : mêmes interdictions critiques, mêmes tests,
   mêmes workflows DB, sans dupliquer la mémoire.
4. Lire `DRIFT-LOG.md` et décider pour chaque dérive : correction, promotion vers une skill/règle
   systémique, rétrogradation contextuelle ou maintien documenté.
5. Mettre à jour `DRIFT-LOG.md`, appliquer les corrections validées et fixer le prochain audit à
   +90 jours. Signaler toute modification d'un fichier critique ou d'une règle de sécurité.

## Rapport

- Skills auditées : N (OK / ajustées / supprimées)
- Instructions Claude/Codex : cohérentes ou écarts
- Stack : OK ou corrections
- Drift-log : promotions, rétrogradations, nouvelles dérives
- Prochain audit : YYYY-MM-DD


#!/usr/bin/env bash
# check-sommaire.sh
# Checks the // SOMMAIRE block of the .go files: present from 2 top-level declarations on, and every row
# of its table right — the name points at a real declaration (Type.Method for a method), the number is
# its line, the order follows the file, every declaration has its row, the description exists and fits
# the limit of its size (80 characters up to 10 lines, 160 up to 30, 320 above). Whether the description
# is still TRUE stays the agent's job (.claude/rules/file-sommaire.md).
#
# The check lives in scripts/sommaire.py; this entry point stays for make lint, the hooks and the docs.
#
# Usage:
#   ./scripts/check-sommaire.sh            every .go of the repository (make lint)
#   ./scripts/check-sommaire.sh <file>     one file (PostToolUse hook)
# Exit 2 (blocking) on the first wrong block, so it can serve as a hook.

exec python3 "$(dirname "${BASH_SOURCE[0]}")/sommaire.py" check "$@"

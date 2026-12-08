#!/usr/bin/env bash
# sync-sommaire-lines.sh
# Recomputes the « Ligne » column of // SOMMAIRE blocks, and puts the rows back in file order.
#
# Each row is matched to its declaration BY NAME, never by position: a row describing a const block once
# shifted every number below it, silently. A file whose rows and declarations do not pair up one to one —
# a row naming nothing, a declaration without a row, a declaration described twice — is reported and left
# untouched: writing a new description or dropping a row is the author's call, and a guessed number is
# worse than a stale one. A block that is already right is not rewritten, alignment included.
#
# The logic lives in scripts/sommaire.py; this entry point stays for the docs and habits that call it.
#
# Usage:
#   ./scripts/sync-sommaire-lines.sh            every .go of the repository
#   ./scripts/sync-sommaire-lines.sh <file>     one file
# Exit 1 when a file had to be left for a human.

exec python3 "$(dirname "${BASH_SOURCE[0]}")/sommaire.py" sync "$@"

#!/usr/bin/env bash
# Install the qwen4max-self-review skill for a DSH / Claude Code style harness.
set -euo pipefail

SKILL=qwen4max-self-review
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/skills/$SKILL"
DEST_HOME="${DSH_SKILLS_DIR:-$HOME/.agents/skills}"
CLAUDE_DIR="$HOME/.claude/skills"

[ -d "$SRC" ] || { echo "error: $SRC not found; run from the repo root" >&2; exit 1; }

mkdir -p "$DEST_HOME"
rm -rf "$DEST_HOME/$SKILL"
cp -R "$SRC" "$DEST_HOME/$SKILL"
echo "installed  $DEST_HOME/$SKILL"

if [ -d "$CLAUDE_DIR" ]; then
  rm -f "$CLAUDE_DIR/$SKILL"
  ln -s "../../.agents/skills/$SKILL" "$CLAUDE_DIR/$SKILL"
  echo "linked     $CLAUDE_DIR/$SKILL"
else
  echo "skipped    $CLAUDE_DIR not present"
fi

echo
echo "smoke test:"
python3 "$DEST_HOME/$SKILL/scripts/chunk.py" --help >/dev/null && echo "  chunk.py  ok"
python3 "$DEST_HOME/$SKILL/scripts/filter.py" --help >/dev/null && echo "  filter.py ok"
echo
echo "Start a new session for the skill to be discovered."

#!/usr/bin/env bash
# Link the tracker scripts into ~/.claude and register the status line.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
CL="$HOME/.claude"
mkdir -p "$CL"

for f in statusline.py limits-watch.py; do
  if [ -e "$CL/$f" ] && [ ! -L "$CL/$f" ]; then
    mv "$CL/$f" "$CL/$f.bak"
    echo "backed up existing $CL/$f -> $f.bak"
  fi
  ln -sfn "$DIR/$f" "$CL/$f"
  echo "linked $CL/$f -> $DIR/$f"
done

S="$CL/settings.json"
[ -f "$S" ] || echo '{}' > "$S"
cp "$S" "$S.bak"
jq '.statusLine = {type: "command", command: "python3 ~/.claude/statusline.py", padding: 0, refreshInterval: 10}' \
  "$S.bak" > "$S"
echo "statusLine set in $S (previous copy at settings.json.bak)"

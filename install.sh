#!/usr/bin/env bash
# Link the tracker scripts into ~/.claude, register the status line and the auto-open hook.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
CL="$HOME/.claude"
mkdir -p "$CL"

for f in statusline.py limits-watch.py open-usage-pane.sh; do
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
HOOK='nohup ~/.claude/open-usage-pane.sh >/dev/null 2>&1 &'
jq --arg hook "$HOOK" '
  .statusLine = {type: "command", command: "python3 ~/.claude/statusline.py", padding: 0, refreshInterval: 10}
  | .hooks.SessionStart = (
      [(.hooks.SessionStart // [])[] | select([.hooks[]?.command] | index($hook) | not)]
      + [{matcher: "startup", hooks: [{type: "command", command: $hook}]}])
' "$S.bak" > "$S"
echo "statusLine + SessionStart hook set in $S (previous copy at settings.json.bak)"

cat <<'EOF'

Optional: to also open the pane when you launch agent view, add this to ~/.bash_profile or ~/.zshrc:

  claude() {
    if [ "$1" = "agents" ] && [ -x ~/.claude/open-usage-pane.sh ]; then
      ( ~/.claude/open-usage-pane.sh & )
    fi
    command claude "$@"
  }
EOF

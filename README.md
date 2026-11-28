# claude-usage-tracker

Live Claude Code usage tracking in Claude Code's own visual style.

- **`statusline.py`**: the status line at the bottom of every Claude Code chat:
  `✻ model · ctx ▰▱▱ % · $cost · 5h ▰▱▱ % ↻ reset · 7d ▰▱▱ % ↻ reset`
- **`limits-watch.py`**: a live dashboard for a side terminal pane (e.g. next to `claude agents`):
  vertical segmented bars for the 5-hour and 7-day plan limits, with an elapsed-time marker (◂),
  reset countdowns, pace projection and a headline verdict. It adapts to narrow or short panes.

## How it works

Claude Code pipes a JSON payload to the status line command. `statusline.py` renders the line and
also merges the payload's `rate_limits` into `~/.claude/limits-shared.json` (newest wins: a later
reset time means a newer window, and a higher % within the same window is newer). Every chat shows
the newest numbers from that shared file, and `refreshInterval: 10` makes idle chats catch up.
`limits-watch.py` reads the same file.

Files written at runtime (in `~/.claude/`):
- `limits-shared.json`: newest limits across chats
- `statusline-last.json`: last raw payload, for debugging and adding fields
- `limits-history.jsonl`: usage samples (capped; not used by the current dashboard)

Colors: `<50%` terracotta, `50–80%` yellow, `≥80%` red. These are Claude Code's dark-theme RGB colors.

## Install

```bash
./install.sh
```

This symlinks the scripts into `~/.claude/`, sets `statusLine` and adds the auto-open
`SessionStart` hook in `~/.claude/settings.json` (the existing settings are backed up first). It also
prints an optional shell wrapper for `claude agents`. Needs `python3` and `jq`.

## Auto-open

- **`open-usage-pane.sh`** opens a narrow (30-column) iTerm2 split running the dashboard beside
  the chat, keeping focus on the chat.
- A `SessionStart` hook (matcher `startup`) runs it for every new chat, including agent-view
  background sessions.
- The optional `claude()` shell wrapper runs it when you open `claude agents`, which doesn't start a
  session by itself.
- No duplicates: it skips a tab that already shows a tracker. When it isn't run from an iTerm2 pane
  (for example background sessions), it only opens one if no tracker is running anywhere.
- It only works in iTerm2 and does nothing elsewhere. Set `CLAUDE_USAGE_PANE_COLS` to change the width.

## Use

- Status line: shows in every chat automatically (restart running chats to pick it up).
- Dashboard: split a terminal pane (iTerm2: Cmd+D) and run `python3 ~/.claude/limits-watch.py`.
  Ctrl+C quits. Tip: iTerm2 → Settings → Appearance → Dimming → untick "Dim inactive split panes".

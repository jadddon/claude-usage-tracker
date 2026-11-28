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

This symlinks both scripts into `~/.claude/` and sets `statusLine` in `~/.claude/settings.json`
(the existing settings are backed up first). Needs `python3` and `jq`.

## Use

- Status line: shows in every chat automatically (restart running chats to pick it up).
- Dashboard: split a terminal pane (iTerm2: Cmd+D) and run `python3 ~/.claude/limits-watch.py`.
  Ctrl+C quits. Tip: iTerm2 → Settings → Appearance → Dimming → untick "Dim inactive split panes".

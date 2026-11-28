#!/usr/bin/env bash
# Open a narrow iTerm2 split running the usage tracker next to the current Claude Code chat.
#
# Called by the SessionStart hook (new chats, incl. agent-view background sessions) and by the
# `claude agents` shell wrapper. Never prints to stdout: SessionStart stdout would go into context.
#  - From an iTerm2 pane (ITERM_SESSION_ID set): opens a tracker in that tab unless it has one.
#  - Elsewhere (background sessions, other terminals): opens one beside the frontmost iTerm2
#    pane, only if no tracker is running at all.
exec >/dev/null 2>&1

WIDTH="${CLAUDE_USAGE_PANE_COLS:-30}"
NAME="claude usage"
TRACKER="exec python3 ~/.claude/limits-watch.py"

pgrep -xq iTerm2 || exit 0                       # iTerm2 not running: nothing to do

# One opener at a time (several sessions can start at once in agent view).
LOCK="${TMPDIR:-/tmp}/claude-usage-pane.lock"
mkdir "$LOCK" 2>/dev/null || exit 0
trap 'rmdir "$LOCK"' EXIT

UUID="${ITERM_SESSION_ID#*:}"
if [ -z "${ITERM_SESSION_ID:-}" ]; then
  pgrep -qf "limits-watch.py" && exit 0          # not in iTerm2: one tracker anywhere is enough
  UUID=""
fi

# ttys that already run a tracker, e.g. "/dev/ttys004 /dev/ttys007" (matches iTerm2's `tty of session`).
TRACKER_TTYS="$(ps -axo tty=,command= | awk '/limits-watch\.py/ && !/awk/ && $1 != "??" {printf "/dev/%s ", $1}')"

osascript - "$UUID" "$WIDTH" "$NAME" "$TRACKER" "$TRACKER_TTYS" <<'EOF'
on run argv
  set targetId to item 1 of argv
  set paneWidth to (item 2 of argv) as integer
  set paneName to item 3 of argv
  set cmd to item 4 of argv
  set trackerTtys to item 5 of argv
  tell application "iTerm2"
    set target to missing value
    set targetTab to missing value
    if targetId is not "" then
      repeat with w in windows
        repeat with t in tabs of w
          repeat with s in sessions of t
            if (unique ID of s) is targetId then
              set target to s
              set targetTab to t
            end if
          end repeat
        end repeat
      end repeat
    end if
    if target is missing value then
      if (count of windows) is 0 then return
      set targetTab to current tab of current window
      set target to current session of targetTab
    end if
    -- skip if this tab already runs a tracker (by its tty, not by screen text: a chat
    -- that merely mentions "Claude usage" must not count as a tracker)
    repeat with s in sessions of targetTab
      set sTty to (tty of s)
      if sTty is not "" and trackerTtys contains (sTty & " ") then return
    end repeat
    tell target
      set newSession to (split vertically with default profile)
    end tell
    tell newSession
      set name to paneName
      write text cmd
      try
        set columns to paneWidth
      end try
    end tell
    -- keep focus on the chat, not the tracker
    tell target to select
  end tell
end run
EOF
sleep 1                                           # let the tracker start before releasing the lock

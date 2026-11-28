#!/usr/bin/env python3
"""Claude Code status line: model · context bar · cost · 5h/7d limit bars with reset timers.

On API billing (no plan limits in the payload) it shows today's spend across all chats instead,
logged to ~/.claude/spend.json for the dashboard's API mode.
"""
import json, os, sys, time

try:
    d = json.load(sys.stdin)
except Exception:
    print("statusline: bad input"); sys.exit(0)

# Keep the latest payload around for debugging/tweaking.
try:
    with open(os.path.expanduser("~/.claude/statusline-last.json"), "w") as f:
        json.dump(d, f, indent=2)
except Exception:
    pass

# --- ANSI styling ---
# Claude Code dark-theme palette (truecolor), matching ~/.claude/limits-watch.py
def rgb(r, g, b): return f"\033[38;2;{r};{g};{b}m"
R = "\033[0m"; B = "\033[1m"
CLAUDE = rgb(215, 119, 87)   # terracotta accent
TEXT, SECONDARY, INACTIVE, TRACK = rgb(255, 255, 255), rgb(153, 153, 153), rgb(102, 102, 102), rgb(68, 68, 68)
SUCCESS, WARNING, ERROR = rgb(78, 186, 101), rgb(255, 193, 7), rgb(255, 107, 128)
SEP = f" {INACTIVE}·{R} "

def k(n):
    n = int(n or 0)
    return f"{n/1_000_000:.1f}M" if n >= 1_000_000 else f"{n/1000:.0f}k" if n >= 1000 else str(n)

def color_for(p):
    return CLAUDE if p < 50 else WARNING if p < 80 else ERROR

def bar(p, width=8):
    p = max(0, min(100, p))
    filled = round(p / 100 * width)
    if p > 0 and filled == 0:
        filled = 1
    return f"{color_for(p)}{'▰' * filled}{TRACK}{'▱' * (width - filled)}{R}"

def until(ts):
    s = max(0, int(ts) - int(time.time()))
    dd, s = divmod(s, 86400); hh, s = divmod(s, 3600); mm = s // 60
    return f"{dd}d{hh}h" if dd else f"{hh}h{mm:02d}m" if hh else f"{mm}m"

model = (d.get("model") or {}).get("display_name") or "?"
cw = d.get("context_window") or {}
cost = (d.get("cost") or {}).get("total_cost_usd")

# Context in use: prefer payload, else last assistant usage in transcript.
ctx = None
cur = cw.get("current_usage")
if isinstance(cur, dict):
    ctx = sum(int(cur.get(x) or 0) for x in
              ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
tp = d.get("transcript_path")
if ctx is None and tp and os.path.exists(tp):
    last = None
    with open(tp) as f:
        for line in f:
            try:
                e = json.loads(line)
            except Exception:
                continue
            u = (e.get("message") or {}).get("usage")
            if isinstance(u, dict) and not e.get("isSidechain"):
                last = u
    if last:
        ctx = sum(int(last.get(x) or 0) for x in
                  ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))

size = cw.get("context_window_size") or 200_000
parts = [f"{CLAUDE}✻{R} {B}{TEXT}{model}{R}"]

if ctx is not None:
    pct = 100 * ctx / size
    parts.append(f"{SECONDARY}ctx{R} {bar(pct)} {color_for(pct)}{pct:.0f}%{R} {INACTIVE}{k(ctx)}/{k(size)}{R}")

if cost is not None:
    parts.append(f"{SECONDARY}${cost:.2f}{R}")

def sync_limits(own):
    """Merge this chat's rate limits into a shared file (newest wins) and return the newest.

    Usage within a window only rises, so no timestamp is needed: a later reset time means a
    newer window; within the same window (resets within 5 min) the higher % is newer.
    """
    path = os.path.expanduser("~/.claude/limits-shared.json")
    now = time.time()
    try:
        with open(path) as f:
            shared = json.load(f)
    except Exception:
        shared = {}
    # This chat's numbers count as freshly confirmed only if it was active in the last minute.
    active = False
    try:
        active = bool(tp) and now - os.path.getmtime(tp) < 60
    except Exception:
        pass
    changed = False
    for key in ("five_hour", "seven_day"):
        o, s = own.get(key), shared.get(key)
        if not isinstance(o, dict) or o.get("used_percentage") is None:
            continue
        if not isinstance(s, dict) or s.get("used_percentage") is None:
            newer = True
        else:
            ro, rs = float(o.get("resets_at") or 0), float(s.get("resets_at") or 0)
            newer = ro > rs + 300 if abs(ro - rs) > 300 else \
                float(o["used_percentage"]) > float(s["used_percentage"])
        if newer:
            shared[key] = {"used_percentage": o["used_percentage"], "resets_at": o.get("resets_at")}
            shared["changed_at"] = now
            changed = True
        if active and (newer or o.get("used_percentage") == shared[key]["used_percentage"]):
            shared["seen_at"] = now
            changed = True
    if changed:
        try:
            tmp = f"{path}.{os.getpid()}.tmp"
            with open(tmp, "w") as f:
                json.dump(shared, f)
            os.replace(tmp, path)  # atomic, so concurrent chats never read a half-written file
        except Exception:
            pass
    if changed and shared.get("changed_at") == now:
        log_history(shared, now)
    return shared

def log_history(shared, now):
    """Append a usage sample for the tracker's chart; keep ~8 days."""
    hp = os.path.expanduser("~/.claude/limits-history.jsonl")
    row = {"t": round(now)}
    for key in ("five_hour", "seven_day"):
        w = shared.get(key) or {}
        row[key] = [w.get("used_percentage"), w.get("resets_at")]
    try:
        with open(hp, "a") as f:
            f.write(json.dumps(row) + "\n")
        if os.path.getsize(hp) > 300_000:
            keep = [l for l in open(hp) if json.loads(l).get("t", 0) > now - 8 * 86400]
            tmp = f"{hp}.{os.getpid()}.tmp"
            with open(tmp, "w") as f:
                f.writelines(keep)
            os.replace(tmp, hp)
    except Exception:
        pass

def record_spend(session_id, total):
    """Add this chat's cost increase since its last refresh to today's bucket in spend.json.

    Each session's cost only grows, so the delta since we last saw it is new spend; a drop
    (a fresh session reusing an id) counts the new total. Keeps ~35 days of daily totals.
    """
    path = os.path.expanduser("~/.claude/spend.json")
    now = time.time()
    today = time.strftime("%Y-%m-%d", time.localtime(now))
    try:
        with open(path) as f:
            sp = json.load(f)
    except Exception:
        sp = {}
    sessions, days = sp.setdefault("sessions", {}), sp.setdefault("days", {})
    known = session_id in sessions
    prev = sessions.get(session_id, {}).get("cost", 0.0)
    if known and prev == total and now - sessions[session_id].get("seen", 0) < 3600:
        return days.get(today, 0.0)            # nothing new; skip the write
    delta = total - prev if total >= prev else total
    sessions[session_id] = {"cost": total, "seen": now}
    if delta > 0:
        days[today] = round(days.get(today, 0.0) + delta, 6)
    cutoff = now - 35 * 86400
    sp["sessions"] = {k: v for k, v in sessions.items() if v.get("seen", 0) > now - 8 * 86400}
    sp["days"] = {k: v for k, v in days.items()
                  if time.mktime(time.strptime(k, "%Y-%m-%d")) > cutoff}
    sp["updated_at"] = now
    try:
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w") as f:
            json.dump(sp, f)
        os.replace(tmp, path)
    except Exception:
        pass
    return sp["days"].get(today, 0.0)

today_spend = None
if cost is not None and d.get("session_id"):
    today_spend = record_spend(d["session_id"], float(cost))

own_limits = d.get("rate_limits") or {}
if not own_limits and today_spend is not None:
    # API billing (no plan limits): show today's spend across all chats instead.
    parts.append(f"{SECONDARY}today{R} {CLAUDE}${today_spend:.2f}{R}")

rl = sync_limits(own_limits) if own_limits else {}
for key, label in (("five_hour", "5h"), ("seven_day", "7d")):
    w = rl.get(key)
    if isinstance(w, dict) and w.get("used_percentage") is not None:
        reset = w.get("resets_at")
        if reset and reset <= time.time():
            parts.append(f"{SECONDARY}{label}{R} {bar(0, 6)} {SUCCESS}reset{R}")
            continue
        p = float(w["used_percentage"])
        s = f"{SECONDARY}{label}{R} {bar(p, 6)} {color_for(p)}{p:.0f}%{R}"
        if reset:
            s += f" {INACTIVE}↻ {until(reset)}{R}"
        parts.append(s)

print(SEP.join(parts))

#!/usr/bin/env python3
"""Live Claude usage-limit dashboard for a side terminal pane (e.g. next to `claude agents`).

Reads ~/.claude/limits-shared.json (newest limits across all chats, kept by statusline.py) and
draws each window as a vertical segmented bar in Claude Code's style (the status line's ▰▱ bars,
stood upright): segments fill bottom-up, turning yellow past 50% and red past 80%, and a white ◂
marks how much of the window's time has elapsed. Adapts to pane size.

Usage: python3 ~/.claude/limits-watch.py [refresh_seconds]   (Ctrl+C to quit)
"""
import json, os, re, shutil, sys, time

HOME = os.path.expanduser("~/.claude")
SHARED = f"{HOME}/limits-shared.json"
LAST = f"{HOME}/statusline-last.json"
SPEND = f"{HOME}/spend.json"          # daily spend across chats (API mode), kept by statusline.py
INTERVAL = float(sys.argv[1]) if len(sys.argv) > 1 else 0.25
WINDOWS = (("five_hour", "5-hour", "5h", 5 * 3600), ("seven_day", "7-day", "7d", 7 * 86400))

# ---- Claude Code dark-theme palette (truecolor), shared with statusline.py ----
def rgb(r, g, b): return f"\033[38;2;{r};{g};{b}m"
R, B, ITAL = "\033[0m", "\033[1m", "\033[3m"
CLAUDE = rgb(215, 119, 87)       # the terracotta accent
TEXT = rgb(255, 255, 255)
SECONDARY = rgb(153, 153, 153)
INACTIVE = rgb(102, 102, 102)
TRACK = rgb(58, 58, 58)
SUCCESS = rgb(78, 186, 101)
WARNING = rgb(255, 193, 7)
ERROR = rgb(255, 107, 128)
SPINNER = "·✢✳✶✻✽✻✶✳✢"
ANSI = re.compile(r"\033\[[0-9;?]*[A-Za-z]")

def vlen(s): return len(ANSI.sub("", s))
def level(p): return CLAUDE if p < 50 else WARNING if p < 80 else ERROR
def center(s, w): return " " * ((w - vlen(s)) // 2) + s + " " * (w - vlen(s) - (w - vlen(s)) // 2)

def fit(s, w):
    """Pad or cut an ANSI string to exactly w visible columns."""
    if vlen(s) <= w:
        return s + " " * (w - vlen(s))
    out, n = [], 0
    for tok in re.split(r"(\033\[[0-9;?]*[A-Za-z])", s):
        if tok and ANSI.fullmatch(tok):
            out.append(tok); continue
        take = tok[: max(0, w - 1 - n)]
        out.append(take); n += len(take)
        if n >= w - 1:
            break
    return "".join(out) + "…" + R

def dur(s, secs=False):
    s = max(0, int(s))
    d, s = divmod(s, 86400); h, s = divmod(s, 3600); m, sec = divmod(s, 60)
    if d: return f"{d}d {h}h"
    if h: return f"{h}h {m:02d}m"
    return f"{m}m {sec:02d}s" if secs else f"{m}m"

def ago(s):
    s = max(0, int(s))
    if s < 5: return "just now"
    if s < 60: return f"{s}s ago"
    if s < 3600: return f"{s // 60}m ago"
    if s < 86400: return f"{s // 3600}h ago"
    return f"{s // 86400}d ago"

# ---- data ----
def analyse(length, w, now):
    p = float(w.get("used_percentage") or 0)
    reset = float(w.get("resets_at") or 0)
    info = {"p": p, "reset": reset, "expired": bool(reset) and reset <= now}
    if info["expired"]:
        info["p"] = 0.0
    if not reset or info["expired"]:
        return info
    frac = max(0.0, min(1.0, 1 - (reset - now) / length))
    info.update(frac=frac, left=reset - now)
    if frac >= 0.03 and p > 0:
        info["proj"] = p / frac
        if info["proj"] >= 100:
            info["hit_in"] = (100 - p) / (p / (frac * length))
    return info

def verdict(infos):
    hits = [(i["hit_in"], s) for s, i in infos if "hit_in" in i]
    if hits:
        t, s = min(hits)
        return ERROR, "Slow down", f"{s} limit in {dur(t)}"
    tight = [(i["proj"], s) for s, i in infos if i.get("proj", 0) >= 80]
    if tight:
        pr, s = max(tight)
        return WARNING, "Getting close", f"{s} ~{pr:.0f}% by reset"
    if not infos:
        return INACTIVE, "Waiting", "no data yet"
    s, i = infos[0]
    return SUCCESS, "All clear", f"{100 - i['p']:.0f}% of {s} left"

# ---- vertical segmented bars ----
SEG_RGB = {"claude": (215, 119, 87), "warning": (255, 193, 7), "error": (255, 107, 128)}
TRACK_RGB = (58, 58, 58)

def seg_rgb(i, n):
    pos = (i + 0.5) / n * 100
    return SEG_RGB["claude" if pos < 50 else "warning" if pos < 80 else "error"]

def seg_color(i, n, amount=1.0):
    """Segment colour; amount < 1 fades it from the track colour (partially filled segment)."""
    c = seg_rgb(i, n)
    return rgb(*(round(t + (v - t) * amount) for v, t in zip(c, TRACK_RGB)))

def vbars(infos, n, bw, gap):
    """Columns of n stacked ▄ segments (bottom-up), with an elapsed ◂ marker. Returns rows."""
    columns = []
    cw = bw + 1                                   # bar + marker column
    for _, short, info in infos:
        p = info["p"]
        exact = max(0.0, min(1.0, p / 100)) * n
        full, rem = int(exact), exact - int(exact)
        mark = None
        if "frac" in info:
            mark = max(0, min(n - 1, round(info["frac"] * n) - 1))
        col = [center(f"{SECONDARY}{short}{R}", cw), center(f"{B}{level(p)}{p:.0f}%{R}", cw)]
        for i in range(n - 1, -1, -1):
            if i < full:                          # full segment: ▆ leaves a thin gap above
                cell = seg_color(i, n) + "▆" * bw
            elif i == full and rem > 0:           # partial top segment fades in as it fills
                cell = seg_color(i, n, 0.25 + 0.75 * rem) + "▆" * bw
            else:
                cell = TRACK + "▆" * bw
            col.append(cell + R + (TEXT + "◂" + R if i == mark else " "))
        columns.append(col)
    return [(" " * gap).join(c[r] for c in columns) for r in range(n + 2)]

def details(label, info):
    """Claude Code tool-call style: ● heading, ⎿ result lines."""
    p = info["p"]
    out = [f"{level(p)}●{R} {B}{TEXT}{label}{R} {level(p)}{p:.0f}%{R}"]
    sub = []
    if info["expired"]:
        sub = [f"{SUCCESS}just reset{R}", f"{SECONDARY}new % on next reply{R}"]
    else:
        if info.get("left") is not None:
            sub.append(f"{SECONDARY}resets in {R}{TEXT}{dur(info['left'], secs=info['left'] < 3600)}{R}")
            sub.append(f"{INACTIVE}{time.strftime('%a %H:%M', time.localtime(info['reset']))}{R}")
        if "hit_in" in info:
            sub.append(f"{ERROR}limit in {dur(info['hit_in'])}{R}")
        elif "proj" in info:
            sub.append(f"{WARNING if info['proj'] >= 80 else SECONDARY}~{info['proj']:.0f}% by reset{R}")
        if "frac" in info:
            sub.append(f"{TEXT}◂{R} {INACTIVE}{info['frac'] * 100:.0f}% elapsed{R}")
    for i, s in enumerate(sub):
        out.append(f"{INACTIVE}{'⎿' if i == 0 else ' '}{R}  {s}")
    return out

def compact(label, info, w):
    """Very short panes: the status line's horizontal ▰▱ bar."""
    p = info["p"]
    n = max(6, min(20, w - 12))
    filled = round(p / 100 * n) or (1 if p > 0 else 0)
    cells = "".join((seg_color(i, n) + "▰") if i < filled else (TRACK + "▱") for i in range(n))
    bits = [f"{SECONDARY}↻ {dur(info['left'])}{R}"] if info.get("left") is not None else []
    if "hit_in" in info: bits.append(f"{ERROR}limit {dur(info['hit_in'])}{R}")
    elif "proj" in info: bits.append(f"{SECONDARY}~{info['proj']:.0f}%{R}")
    return [f"{level(p)}●{R} {B}{TEXT}{label}{R}", f"{cells}{R} {level(p)}{p:.0f}%{R}", " ".join(bits)]

def header_box(w, vc, vword, vtext):
    """Rounded accent box like Claude Code's welcome banner."""
    iw = w - 4
    clock = time.strftime("%H:%M:%S")
    title = f"{CLAUDE}✻{R} {B}{TEXT}Claude usage{R}" if iw >= 20 else f"{CLAUDE}✻{R} {B}{TEXT}usage{R}"
    l1 = title + " " * max(1, iw - vlen(title) - len(clock)) + f"{INACTIVE}{clock}{R}" \
        if iw >= vlen(title) + 9 else title
    l2 = f"  {vc}●{R} {TEXT}{vword}{R}{SECONDARY} · {vtext}{R}" if iw >= 30 else f"  {vc}●{R} {SECONDARY}{vtext}{R}"
    return [f"{CLAUDE}╭{'─' * (w - 2)}╮{R}",
            f"{CLAUDE}│{R} {fit(l1, iw)} {CLAUDE}│{R}",
            f"{CLAUDE}│{R} {fit(l2, iw)} {CLAUDE}│{R}",
            f"{CLAUDE}╰{'─' * (w - 2)}╯{R}"]

# ---- screen ----
def render(tick=0):
    now = time.time()
    cols, lines_avail = shutil.get_terminal_size((48, 30))
    w = max(16, min(cols - 2, 60))
    pad = " " * max(0, (cols - w) // 2)

    rl, sp = load_json(SHARED), load_json(SPEND)
    seen = (rl or {}).get("seen_at") or (rl or {}).get("changed_at") or 0
    mode = os.environ.get("CLAUDE_USAGE_MODE", "auto").lower()
    if mode not in ("api", "plan"):
        mode = "plan" if rl and now - seen < 8 * 86400 else "api" if sp else None
    if mode is None or (mode == "plan" and not rl) or (mode == "api" and not sp):
        return [f"{CLAUDE}✻{R} {SECONDARY}No data yet — open a Claude Code chat.{R}"]
    model = ((load_json(LAST) or {}).get("model") or {}).get("display_name")
    if mode == "api":
        return render_api(now, sp, model, tick, w, pad, lines_avail)

    infos = [(lbl, short, analyse(length, rl[key], now)) for key, lbl, short, length in WINDOWS
             if isinstance(rl.get(key), dict) and rl[key].get("used_percentage") is not None]

    vc, vword, vtext = verdict([(s, i) for _, s, i in infos])
    out = [""] + header_box(w, vc, vword, vtext) + [""]

    # layout: bars on the left with details beside them, or details underneath when narrow
    k = max(1, len(infos))
    det = []
    for label, _, info in infos:
        det += details(label, info) + [""]
    det = det[:-1]
    det_w = 24
    bw = 6 if w >= 40 else 4
    gap = 2
    bars_w = k * (bw + 1) + (k - 1) * gap
    beside = w >= 1 + bars_w + 3 + det_w
    chrome = len(out) + 3 + 2                     # header + footer + bar labels
    room = lines_avail - chrome - (0 if beside else len(det) + 1)
    n = min(40, room) if room >= 5 else 0         # use the pane's full height

    if n == 0:                                    # too short for vertical bars
        for label, _, info in infos:
            out += compact(label, info, w) + [""]
    else:
        bars = vbars(infos, n, bw, gap)
        if beside:
            top = 2                               # line details up with the first segment
            for r in range(max(len(bars), top + len(det))):
                left = bars[r] if r < len(bars) else " " * bars_w
                right = det[r - top] if 0 <= r - top < len(det) else ""
                out.append(" " + fit(left, bars_w) + "   " + right)
        else:
            ind = " " * max(1, (w - bars_w) // 2)
            out += [ind + b for b in bars] + [""] + [" " + d for d in det]
        out.append("")

    out += footer(now - seen, model, tick, w)
    return [pad + fit(l, w) for l in out]

def footer(age, model, tick, w):
    """Claude Code's thinking spinner while a chat is live, else how stale the data is."""
    if age < 60:
        status = f"{CLAUDE}{SPINNER[tick % len(SPINNER)]}{R} {CLAUDE}live{R}{SECONDARY} · updated {ago(age)}{R}"
    else:
        col = WARNING if age >= 3600 else SECONDARY
        status = f"{INACTIVE}·{R} {col}idle · as of {ago(age)}{R}"
    if model and w >= 36:
        status += f"{INACTIVE} · {model}{R}"
    hint = f" {INACTIVE}{ITAL}ctrl+c to exit{R}" if age < 600 or w < 36 \
        else f" {INACTIVE}{ITAL}no chat active — updates on next reply{R}"
    return [" " + status, hint]

def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return None

# ---- API mode: spend instead of plan limits ----
DIM_CLAUDE = (150, 86, 66)

def money(v):
    return f"${v:,.2f}" if v < 1000 else f"${v / 1000:.1f}k"

def render_api(now, sp, model, tick, w, pad, lines_avail):
    days = sp.get("days") or {}
    keys = [time.strftime("%Y-%m-%d", time.localtime(now - (6 - i) * 86400)) for i in range(7)]
    vals = [float(days.get(k, 0.0)) for k in keys]
    today, week = vals[-1], sum(vals)
    try:
        budget = float(os.environ.get("CLAUDE_DAILY_BUDGET", "") or 0) or None
    except ValueError:
        budget = None

    # headline
    if budget:
        p = today / budget * 100
        if p >= 100:
            vc, vword, vtext = ERROR, "Over budget", f"{money(today)} of {money(budget)} today"
        elif p >= 80:
            vc, vword, vtext = WARNING, "Getting close", f"{money(today)} of {money(budget)} today"
        else:
            vc, vword, vtext = SUCCESS, "Under budget", f"{money(budget - today)} left today"
    else:
        vc, vword, vtext = CLAUDE, "API spend", f"{money(today)} today"
    out = [""] + header_box(w, vc, vword, vtext) + [""]

    # details, in Claude Code's tool-call style
    det = [f"{CLAUDE}●{R} {B}{TEXT}API spend{R}"]
    sub = [f"{SECONDARY}today {R}{B}{TEXT}{money(today)}{R}",
           f"{SECONDARY}7 days {R}{TEXT}{money(week)}{R}",
           f"{INACTIVE}avg {money(week / 7)}/day{R}"]
    if budget:
        left = budget - today
        sub.append(f"{SUCCESS if left > 0.2 * budget else WARNING}{money(left)} left today{R}" if left >= 0
                   else f"{ERROR}over by {money(-left)}{R}")
        sub.append(f"{TEXT}◂{R} {INACTIVE}budget {money(budget)}/day{R}")
    else:
        sub.append(f"{INACTIVE}set CLAUDE_DAILY_BUDGET{R}")
        sub.append(f"{INACTIVE}for a budget line{R}")
    det += [f"{INACTIVE}{'⎿' if i == 0 else ' '}{R}  {s}" for i, s in enumerate(sub)]

    # 7-day spend chart: vertical segmented bars, today on the right
    gap, det_w = 1, 21
    width_of = lambda b: 7 * b + 6 * gap + 1      # + budget marker column
    fits = [b for b in (3, 2) if w >= 1 + width_of(b) + 2 + det_w]
    beside = bool(fits)                           # widest bars that still leave room for details
    bw = fits[0] if fits else (3 if w >= 30 else 2 if w >= 22 else 1)
    bars_w = width_of(bw)
    chrome = len(out) + 3 + 1                     # header + footer + day labels
    room = lines_avail - chrome - (0 if beside else len(det) + 1)
    n = min(30, room) if room >= 5 else 0

    if n == 0:                                    # too short: one horizontal ▰▱ line
        ref = budget or max(vals) or 1
        cells = 16
        filled = round(min(1, today / ref) * cells) or (1 if today > 0 else 0)
        line = "".join((CLAUDE if (not budget or i / cells < 0.5) else WARNING if i / cells < 0.8 else ERROR)
                       + "▰" if i < filled else TRACK + "▱" for i in range(cells))
        out += [line + R + f" {CLAUDE}{money(today)}{R}", ""] + det + [""]
    else:
        top = max([v for v in vals] + [budget or 0]) * (1.0 if budget else 1.15) or 1.0
        mark = max(0, min(n - 1, round(budget / top * n) - 1)) if budget else None
        rows = []
        for r in range(n - 1, -1, -1):
            cells = []
            for d, v in enumerate(vals):
                exact = v / top * n
                full, rem = int(exact), exact - int(exact)
                if budget:
                    f = ((r + 0.5) / n * top) / budget
                    c = SEG_RGB["claude" if f < 0.5 else "warning" if f < 0.8 else "error"]
                else:
                    c = SEG_RGB["claude"] if d == 6 else DIM_CLAUDE
                if r < full:
                    cells.append(rgb(*c) + "▆" * bw)
                elif r == full and rem > 0:
                    amt = 0.25 + 0.75 * rem
                    cells.append(rgb(*(round(t + (x - t) * amt) for x, t in zip(c, TRACK_RGB))) + "▆" * bw)
                else:
                    cells.append(TRACK + "▆" * bw)
            row = (R + " " * gap).join(cells) + R
            rows.append(row + (TEXT + "◂" + R if r == mark else " "))
        labels = []
        for d, k in enumerate(keys):
            ch = time.strftime("%a", time.strptime(k, "%Y-%m-%d"))[: max(1, min(3, bw))]
            labels.append(center(f"{B}{TEXT}{ch}{R}" if d == 6 else f"{INACTIVE}{ch}{R}", bw))
        rows.append((" " * gap).join(labels))
        if beside:
            top_off = max(0, (len(rows) - len(det)) // 2)
            for i in range(max(len(rows), top_off + len(det))):
                left = rows[i] if i < len(rows) else ""
                right = det[i - top_off] if 0 <= i - top_off < len(det) else ""
                out.append(" " + fit(left, bars_w) + "  " + right)
        else:
            ind = " " * max(1, (w - bars_w) // 2)
            out += [ind + x for x in rows] + [""] + [" " + x for x in det]
        out.append("")

    out += footer(now - (sp.get("updated_at") or 0), model, tick, w)
    return [pad + fit(l, w) for l in out]

def main():
    sys.stdout.write("\033[?1049h\033[?25l")  # alt screen, hide cursor
    tick = 0
    try:
        while True:
            frame = "\033[H" + "".join(l + "\033[K\n" for l in render(tick)) + "\033[J"
            sys.stdout.write(frame)
            sys.stdout.flush()
            tick += 1
            time.sleep(INTERVAL)
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\033[?25h\033[?1049l")
        sys.stdout.flush()

if __name__ == "__main__":
    main()

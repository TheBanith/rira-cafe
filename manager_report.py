#!/usr/bin/env python3
# Daily / weekly manager sales report for Rira Cafe.
# Modes (argv): "daily"  -> vs-last-week delta (#1) + peak-hour heat (#3)
#                          + anomaly ping (#6, silent unless weird)
#               "weekly" -> this week (Sat->Fri, Friday=week end) total vs last
#                          week + Unicode bar chart of daily revenue
# Fetches from closed_orders (UTC). Tehran = UTC+3:30. Sends Telegram if
# TG_BOT_TOKEN + TG_CHAT_ID set; always writes a log file.
import os, sys, json, datetime
from database import SessionLocal, ClosedOrder

TG_TOKEN = os.environ.get("TG_BOT_TOKEN", "")
TG_CHAT = os.environ.get("TG_CHAT_ID", "")
OFFSET = datetime.timedelta(hours=3, minutes=30)  # Tehran
LOGDIR = "/opt/cafe-order-router/logs"
DOW = ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"]  # iran_dow index (Sat=0)

MODE = sys.argv[1] if len(sys.argv) > 1 else "daily"


def tg(text):
    if not (TG_TOKEN and TG_CHAT):
        return
    try:
        import urllib.request, urllib.parse
        url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
        data = urllib.parse.urlencode({"chat_id": TG_CHAT, "text": text,
                                        "parse_mode": "Markdown"}).encode()
        urllib.request.urlopen(
            urllib.request.Request(url, data=data, method="POST"), timeout=30)
    except Exception as e:
        log(f"[tg err] {e}")


def log(msg):
    os.makedirs(LOGDIR, exist_ok=True)
    now = datetime.datetime.now(datetime.timezone.utc) + OFFSET
    with open(LOGDIR + "/manager_report.log", "a", encoding="utf-8") as f:
        f.write(f"{now:%Y-%m-%d %H:%M} {msg}\n")
    print(msg)


def utc_bounds(tehran_date):
    """Return (utc_start, utc_end) covering one Tehran day."""
    tea_start = datetime.datetime(tehran_date.year, tehran_date.month, tehran_date.day)
    utc_start = tea_start - OFFSET
    return utc_start, utc_start + datetime.timedelta(days=1)


def rows_in(utc_start, utc_end):
    s = SessionLocal()
    rows = s.query(ClosedOrder).filter(
        ClosedOrder.closed_at >= utc_start, ClosedOrder.closed_at < utc_end).all()
    s.close()
    return rows


def revenue(rows):
    return sum((r.total_price or 0) for r in rows)


def peak_hours(rows):
    buckets = {i: 0.0 for i in range(0, 24, 2)}
    for r in rows:
        t = (r.closed_at + OFFSET)
        buckets[(t.hour // 2) * 2] += (r.total_price or 0)
    top = sorted(buckets.items(), key=lambda x: -x[1])[:3]
    return [(f"{b:02d}:00-{(b+2)%24:02d}:00", round(v)) for b, v in top if v > 0]


def bar_chart(days, values):
    mx = max(values) if any(values) else 1
    out = []
    for d, v in zip(days, values):
        n = int(round(v / mx * 10)) if mx else 0
        out.append(f"{d} |{'█'*n}{' '*(10-n)} {int(v):>7,}")
    return "\n".join(out)


def daily():
    today = (datetime.datetime.now(datetime.timezone.utc) + OFFSET).date()
    y = today - datetime.timedelta(days=1)
    ys, ye = utc_bounds(y)
    rows = rows_in(ys, ye)
    rev = revenue(rows)

    # #1 vs same day last week
    ls, le = utc_bounds(y - datetime.timedelta(days=7))
    rev_lw = revenue(rows_in(ls, le))
    delta = ((rev - rev_lw) / rev_lw * 100) if rev_lw else 0

    # #3 peak-hour heat (yesterday)
    peaks = peak_hours(rows)

    # #6 anomaly: yesterday vs mean of prior 7 days (y-8 .. y-2)
    base = []
    for k in range(2, 9):
        bs, be = utc_bounds(y - datetime.timedelta(days=k))
        base.append(revenue(rows_in(bs, be)))
    avg7 = sum(base) / len(base) if base else 0
    dev = (abs(rev - avg7) / avg7) if avg7 else 0
    anomaly = dev >= 0.40

    lines = [f"📈 Manager daily — {y} (Tehran)",
             f"Revenue: {int(rev):,} تومان",
             f"vs last week same day: {int(rev_lw):,} ({delta:+.0f}%)",
             f"Peak hours: " + (", ".join(f"{w} {v:,}" for w, v in peaks) or "no sales")]
    if anomaly:
        lines.insert(0, f"⚠️ ANOMALY: yesterday {dev*100:.0f}% off 7-day avg ({int(avg7):,})")
    msg = "\n".join(lines)
    log(msg)
    tg(msg)  # manager digest sent daily; anomaly flagged when present


def weekly():
    today = (datetime.datetime.now(datetime.timezone.utc) + OFFSET).date()
    iran_dow = (today.weekday() + 2) % 7  # Sat=0 .. Fri=6
    ws = today - datetime.timedelta(days=iran_dow)  # Saturday start
    wss, wse = utc_bounds(ws)
    lss, lse = utc_bounds(ws - datetime.timedelta(days=7))

    this_rows = rows_in(wss, wse)
    last_rows = rows_in(lss, lse)
    this_total = revenue(this_rows)
    last_total = revenue(last_rows)
    delta = ((this_total - last_total) / last_total * 100) if last_total else 0

    # daily chart, Sat..Fri order
    days_vals = []
    for i in range(7):
        d = ws + datetime.timedelta(days=i)
        bs, be = utc_bounds(d)
        days_vals.append(revenue(rows_in(bs, be)))

    chart = bar_chart(DOW, days_vals)
    lines = [f"🗓️ Weekly report — week {ws} to {ws+datetime.timedelta(days=6)} (Sat–Fri)",
             f"This week:  {int(this_total):,} تومان",
             f"Last week:  {int(last_total):,} تومان  ({delta:+.0f}%)",
             "", "Daily revenue (Sat→Fri):", chart]
    msg = "\n".join(lines)
    log(msg)
    tg(msg)


if __name__ == "__main__":
    if MODE == "weekly":
        weekly()
    else:
        daily()

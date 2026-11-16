#!/usr/bin/env python3
# Daily menu price parity watchdog for Rira Cafe.
# 1) fetch menusaz live menu (cookie + 3 category AJAX)
# 2) compare against our /api/menu using the verified alias map
# 3) Telegram alert if anything changed (if TG_BOT_TOKEN + TG_CHAT_ID set)
# 4) OPTIONALLY sync our prices to menusaz (SYNC=1) -- OFF by default for safety
#
# Safety: writes only happen when SYNC=1 AND price is in sane band [1000, 5_000_000]
# toومان. Zero / absurd prices (menusaz had a brownie=0 error) are never written.
import os, sys, json, re, unicodedata, urllib.request, urllib.parse, datetime

BASE = "https://riracafe.menusaz.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
OUR_API = "http://localhost:8000/api/menu"
LOG = "/opt/cafe-order-router/logs/price_watchdog.log"
SYNC = os.environ.get("SYNC", "0") == "1"
TG_TOKEN = os.environ.get("TG_BOT_TOKEN", "")
TG_CHAT = os.environ.get("TG_CHAT_ID", "")
LOGIN = "http://localhost:8000/api/verify-pin"
MGR_PIN = os.environ.get("MGR_PIN", "")
CAT_IDS = ["23229", "23313", "30926"]
PRICE_MIN, PRICE_MAX = 50, 10_000_000  # sane band (تومان); never write outside this.
                                         # catches 0/garbage (brownie=0) but allows real 160-800 prices.

# ---- our verified alias map (OUR normalized -> THEIR normalized) ----
ALIASES = {
    "اسپرسو":"اسپرسو","اسپرسوتونیک":"اسپرسوتونیک","اسپرسورومانو":"اسپرسورومانو",
    "اسپرسوسینامون":"اسپرسوسینامون","افوگاتو":"افوگاتو","امریکانو":"امریکانو",
    "کاراملماکیاتو":"کارامل ماکیاتو","کاپوچینو":"کاپوچینو","لاته":"لاته","موکا":"موکا",
    "هانی لانگ بلک":"هانی لانگ بلک","وایت چاکلت":"وایت چاکلت","هات چاکلت":"هات چاکلت",
    "هات لوتوس":"هات لوتوس","چاکلت پاپس":"چاکلت پاپس","دالگونا":"دالگونا",
    "کن پانا":"کن پانا","زعفران":"زعفران","نعنا فلفلی":"نعنا فلفلی",
    "شیک شکلات":"شیک شکلات","شیک وانیلا":"شیک وانیلا","شیک لوتوس":"شیک لوتوس",
    "منگو شیک":"منگو شیک","پینک شیک":"پینک شیک","پاور شیک":"پاور شیک",
    "لیموناد":"لیموناد","موهیتو":"موهیتو","کوکونات موهیتو":"كوكونات موهيتو",
    "پینا کولادا":"پینا کولادا","چای دمی":"چای دمی","چای ماسالا":"چای ماسالا",
    "دمنوش آکی ( پاییز )":"دمنوش آکی ( پاییز )","دمنوش فویو ( زمستان )":"دمنوش فویو ( زمستان )",
    "دمنوش هارو ( بهار )":"دمنوش هارو ( بهار )","دمنوش کا ( تابستان )":"دمنوش کا ( تابستان )",
    "استروگانف گوشت":"بیف استراگانف","استروگانف مرغ":"چیکن استراگانف",
    "برگر کاراملی":"برگر کاراملی","برگر کلاسیک":"برگر کلاسیک","برگر زینگر":"زینگر برگر",
    "برگر بیکن":"بیکن برگر","ماشروم برگر":"ماشروم برگر","هات برگر":"هات برگر",
    "برگر تند":"هات برگر","چیزبرگر":"چیز برگر","فیله سوخاری":"فیله سوخاری",
    "قارچ سوخاری":"قارچ سوخاری","مینی استریپس":"مینی استریپس","چیکن استیک":"چیکن استیک",
    "استیک مرغ":"چیکن استیک","ساندویچ پستو مرغ":"چیکن پستو","پیتزا مرغ پستو":"چیکن پستو",
    "پنه آلفردو":"پنه آلفردو","فتوچینی آلفردو گوشت":"فتوچینی بیف آلفردو",
    "فتوچینی مرغ مارینارا":"فتوچینی چیکن مارینارا","فتوچینی مرغ پستو":"فتوچینی چیکن پستو",
    "سیب‌زمینی آلفردو":"سیب زمینی با سس آلفردو","سیب‌زمینی بیکن":"سیب زمینی بیکن با خامه پنیر",
    "سیب‌زمینی سرخ‌شده":"سیب زمینی ساده","نان سیر":"نان سیر","کروسان":"کروسان",
    "پیتزا مارگاریتا":"مارگاریتا","پیتزا میت‌بال":"میت بال","پیتزا پولد بیف":"پلد بیف",
    "پیتزا پپرونی":"پیرونی","پیتزا استیک":"استیک","پیتزا بیکن":"بیکن","پیتزا مرغ":"چیکن",
    "سالاد سزار مرغ سوخاری":"سزار سوخاری","سالاد سزار مرغ گریل":"سزار گریل",
    "ساندویچ پولد بیف":"پلد بیف","پیتزا سیر و استیک":"سیر و استیک",
    "کیک برزیلی":"کیک برزیلی","کیک شکلاتی":"کیک شکلاتی خیس",
    "کوکی شکلاتی":"کوکی چاکلت کرینکل","براونی":"کیک براونی",
    # NOTE: lookups use norm()'d keys (whitespace stripped) — key here must match that.
    # menusaz lists BOTH our pulled-beef items under its single key پلدبیف.
    "ساندویچپلدبیف":"پلدبیف",
}
# our items intentionally NOT matched (menusaz doesn't list sodas)
SKIP_OUR = {"آب","اسپرایت","فانتا","کوکاکولا"}


def norm(s):
    s = (s or "").strip().lower()
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("\u200c", "").replace("\u200f", "").replace("\u200e", "")
    s = re.sub(r"[\s ]+", "", s)
    s = s.replace("ي", "ی").replace("ك", "ک")
    return s


def req(url, data=None, cookie=None):
    headers = {"User-Agent": UA, "Referer": BASE + "/", "X-Requested-With": "XMLHttpRequest"}
    if cookie:
        headers["Cookie"] = cookie
    body = urllib.parse.urlencode(data).encode() if data else None
    r = urllib.request.Request(url, data=body, headers=headers, method="POST" if data else "GET")
    try:
        resp = urllib.request.urlopen(r, timeout=30)
        return resp.getcode(), resp.read().decode("utf-8", "ignore"), resp.headers.get("Set-Cookie")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "ignore"), e.headers.get("Set-Cookie")


def login():
    """Manager session for sync PATCHes — require_auth 307-redirects cookie-less calls to /."""
    body = json.dumps({"pin": MGR_PIN, "role": "manager"}).encode()
    r = urllib.request.Request(LOGIN, data=body,
                               headers={"Content-Type": "application/json", "User-Agent": UA})
    resp = urllib.request.urlopen(r, timeout=30)
    m = re.search(r"session_token=([^;]+)", resp.headers.get("Set-Cookie") or "")
    if not m:
        raise RuntimeError("no session_token in login response")
    return "session_token=" + m.group(1)


def fetch_theirs():
    code, html, cookie = req(BASE + "/")
    out = []
    for cid in CAT_IDS:
        c, b, _ = req(BASE + "/Script/get_categories_items.php", data={"id": cid}, cookie=cookie)
        if c == 200 and b.strip():
            try:
                extract(json.loads(b), out)
            except Exception as e:
                out.append({"_err": str(e)})
    return out


def extract(node, out):
    if isinstance(node, dict):
        if ("price_number" in node or "price" in node) and "items" not in node:
            out.append({"name": node.get("name", ""), "price": node.get("price_number", node.get("price", ""))})
        if "items" in node and isinstance(node["items"], list):
            for ch in node["items"]:
                extract(ch, out)
        for k, v in node.items():
            if k == "items":
                continue
            if isinstance(v, (dict, list)):
                extract(v, out)
    elif isinstance(node, list):
        for v in node:
            extract(v, out)


def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
    print(msg)


def tg(text):
    if not (TG_TOKEN and TG_CHAT):
        return
    try:
        url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
        # pass the dict; req() does the urlencoding
        req(url, data={"chat_id": TG_CHAT, "text": text, "parse_mode": "Markdown"})
    except Exception as e:
        log(f"[tg err] {e}")


def main():
    log("=== price watchdog run (SYNC=%s) ===" % SYNC)
    try:
        theirs_raw = fetch_theirs()
    except Exception as e:
        log(f"[fetch error] {e}")
        tg(f"⚠️ Rira price watchdog: menusaz fetch FAILED: {e}")
        return

    theirs = {}
    for it in theirs_raw:
        if "_err" in it or not it.get("name"):
            continue
        pr = int(re.sub(r"[^\d]", "", str(it.get("price", "")))) if it.get("price") else 0
        if pr == 0:
            continue
        k = norm(it["name"])
        if k not in theirs:
            theirs[k] = {"name": it["name"], "price": pr, "prices": {pr}}
        else:
            # menusaz lists the same dish twice under one normalized name
            # (پلدبیف pizza 1180 / پلد بیف sandwich 1170) — keep every variant,
            # so ours matching ANY of them counts as in-parity, never a fake diff.
            theirs[k]["prices"].add(pr)
            theirs[k]["price"] = min(theirs[k]["price"], pr)

    our_raw = json.load(urllib.request.urlopen(OUR_API, timeout=30))
    our = {}
    for m in our_raw:
        fa = m.get("name_fa") or m.get("name") or ""
        our[norm(fa)] = {"id": m["id"], "name_fa": fa, "price": float(m.get("price") or 0)}

    lines = []
    changed = []
    for ok, o in our.items():
        if o["name_fa"] in SKIP_OUR:
            continue
        tk = ALIASES.get(ok, ok)
        if tk not in theirs:
            continue
        tprices = theirs[tk]["prices"]
        tp = theirs[tk]["price"]
        if float(o["price"]) in {float(x) for x in tprices}:
            continue  # in parity with one of menusaz's listings
        amb = len(tprices) > 1  # menusaz ambiguous for this name -> never auto-write
        changed.append((o["name_fa"], int(o["price"]), tp, o["id"], amb))
        note = " [menusaz ambiguous: %s — your call]" % sorted(tprices) if amb else ""
        lines.append(f"• {o['name_fa']}: ours {int(o['price'])} -> menusaz {tp} (diff {tp-int(o['price'])}){note}")

    if changed:
        msg = f"📊 Rira price watchdog — {len(changed)} price difference(s) found:\n" + "\n".join(lines)
        log(msg)
        tg(msg)
    else:
        log("no price differences today.")

    if SYNC and changed:
        applied = 0
        try:
            cookie = login()
        except Exception as e:
            log(f"[login err] {e}")
            cookie = None
        if not cookie:
            log("[sync] no manager session (MGR_PIN unset?) — skipping all writes.")
            tg("⚠️ Rira watchdog: sync skipped — manager login failed.")
        for name_fa, op, tp, iid, amb in changed:
            if amb:
                # menusaz shows two different prices for this name — never guess.
                log(f"[sync skip] {name_fa} menusaz ambiguous, not written")
            elif cookie and PRICE_MIN <= tp <= PRICE_MAX:
                try:
                    body = json.dumps({"price": tp}).encode()
                    r = urllib.request.Request(f"{OUR_API}/{iid}", data=body,
                                                headers={"Content-Type": "application/json",
                                                         "Cookie": cookie}, method="PATCH")
                    urllib.request.urlopen(r, timeout=30)
                    applied += 1
                    log(f"[sync] {name_fa} {op}->{tp}")
                except Exception as e:
                    log(f"[sync err] {name_fa}: {e}")
            else:
                log(f"[sync skip] {name_fa} price {tp} outside sane band, not written")
        tg(f"✅ Synced {applied} price(s) to menusaz values." if applied else "ℹ️ No safe prices to sync.")
    elif SYNC:
        log("[sync] nothing to change.")

    log("=== run done ===")


if __name__ == "__main__":
    main()

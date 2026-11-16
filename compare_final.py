#!/usr/bin/env python3
# Rebuild comparison with user-confirmed near-match pairs merged.
import urllib.request, json, re, unicodedata

def norm(s):
    s = (s or "").strip().lower()
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("\u200c", "").replace("\u200f", "").replace("\u200e", "")  # ZWNJ/LRM/RLM
    s = re.sub(r"[\s ]+", "", s)
    s = s.replace("ي", "ی").replace("ك", "ک")
    return s

# OUR menu
raw_our = json.load(urllib.request.urlopen("http://localhost:8000/api/menu"))
our = {}
for m in raw_our:
    fa = m.get("name_fa") or m.get("name") or ""
    our[norm(fa)] = {"name_fa": fa, "price": float(m.get("price") or 0)}

# THEIR menu
with open("/tmp/menusaz_raw.json", encoding="utf-8") as f:
    raw_theirs = json.load(f)
theirs = {}
for it in raw_theirs:
    nm = it.get("name", "")
    pr = it.get("price", "")
    prn = int(re.sub(r"[^\d]", "", str(pr))) if pr else 0
    if prn == 0:   # skip zero-price errors (e.g. کیک براونی=0)
        continue
    k = norm(nm)
    # ponytail: menusaz has duplicate names w/ diff prices (e.g. چیکن پستو 890/950).
    # Keep the LOWER as base menu price; upgrade to per-item disambiguation if needed.
    if k not in theirs or prn < theirs[k]["price"]:
        theirs[k] = {"name": nm, "price": prn}

# User-confirmed alias map: OUR normalized key -> THEIR normalized key
# (left = our name_fa, right = their name). Both already normalized below.
ALIASES = {
    "استروگانفگوشت": "بیفاستراگانف",
    "استروگانفمرغ": "چیکناستراگانف",
    "برگرزینگر": "زینگربرگر",
    "برگربیکن": "بیکنبرگر",
    "سالادسزارمرغسوخاری": "سزارسوخاری",
    "سالادسزارمرغگریل": "سزارگریل",
    "سیبزمینیآلفردو": "سیبزمینیباسسآلفردو",
    "سیبزمینیبیکن": "سیبزمینیبیکنباخامهپنیر",
    "سیبزمینیسرخشده": "سیبزمینیساده",
    "فتوچینیآلفردوگوشت": "فتوچینیبیفآلفردو",
    "فتوچینیمرغمارینارا": "فتوچینیچیکنمارینارا",
    "فتوچینیمرغپستو": "فتوچینیچیکنپستو",
    "پیتزامارگاریتا": "مارگاریتا",
    "پیتزامیتبال": "میتبال",
    "پیتزاپولدبیف": "پلدبیف",
    "پیتزاپپرونی": "پیرونی",
    "استیکمرغ": "چیکناستیک",
    "ساندویچپستومرغ": "چیکنپستو",
    "براونی": "کیکبراونی",
    "کیکشکلاتی": "کیکشکلاتیخیس",
    "پیتزاسیرواستیک": "سیرواستیک",
    "کوکیشکلاتی": "کوکیچاکلتکرینکل",
    "ساندویچپولدبیف": "پلدبیف",
    "پیتزامرغپستو": "چیکنپستو",
    "برگرتند": "هاتبرگر",
    # A-F mappings user gave (OUR pizza/plain item -> THEIR plain item):
    "پیتزااستیک": "استیک",
    "پیتزابیکن": "بیکن",
    "پیتزامرغ": "چیکن",
    "هاتبرگر": "هاتبرگر",
}

# Build effective THEIR lookup by merging aliases into OUR keys
matched = []
for ok in list(our):
    tk = ALIASES.get(ok)
    if tk and tk in theirs:
        op = our[ok]["price"]
        tp = theirs[tk]["price"]
        matched.append((our[ok]["name_fa"], ok, tk, op, tp))
    elif ok in theirs:
        op = our[ok]["price"]
        tp = theirs[ok]["price"]
        matched.append((our[ok]["name_fa"], ok, ok, op, tp))

print(f"TOTAL MATCHED (incl. aliases): {len(matched)}\n")
print(f"{'name_fa':<28}{'OUR':>8}{'THEIR':>8}{'diff':>8}{'O/T':>7}")
matched.sort(key=lambda x: abs(x[3]-x[4]), reverse=True)
for name, ok, tk, op, tp in matched:
    diff = op - tp
    r = (op/tp) if tp else 0
    flag = "  <-- CHECK" if abs(diff) >= 50 else ""
    print(f"{name[:26]:<28}{op:>8.0f}{tp:>8}{diff:>+8.0f}{r:>7.2f}{flag}")

# Items only in OURS: not matched above AND (no alias OR alias target missing)
matched_oks = {x[1] for x in matched}
our_only = [k for k in our if k not in matched_oks]
print(f"\nONLY IN OURS ({len(our_only)}):")
for k in sorted(our_only):
    print("  +", our[k]["name_fa"][:36], int(our[k]["price"]))

their_only = [k for k in theirs if k not in set(ALIASES.values()) and k not in our]
print(f"\nONLY IN THEIRS ({len(their_only)}):")
for k in sorted(their_only):
    print("  -", theirs[k]["name"][:36], theirs[k]["price"])

#!/usr/bin/env python3
# Push router prices into the static menu site (menu.riracafe.ir) and deploy.
#
# Chain: menusaz -> (VPS cron 09:00, price_watchdog.py SYNC=1) -> router API
#        -> (this job, 09:30) -> menu-data.js -> wrangler deploy
#
# Does three things: (1) updates prices on existing items, (2) appends NEW
# router items (added from the manager dashboard) to the matching category.
# Without (2), a new dish shows on rira.leroi.lol/online but never on the site.
# (3) description + image follow the dashboard (router is source of truth;
# empty router image leaves the local photo alone).
#
# Prints a human-readable summary on stdout; the Hermes cron job delivers it to Telegram.
# --dry-run: show what would change, touch nothing.
import json, os, re, subprocess, sys, unicodedata, urllib.request

SITE = "/opt/cafe-order-router/cafe-rira"
MENU_JS = os.path.join(SITE, "menu-data.js")
INDEX = os.path.join(SITE, "index.html")
API = "https://rira.leroi.lol/api/menu"
ROUTER_IMG_BASE = "https://rira.leroi.lol/static/menu-images/"
PRICE_MIN, PRICE_MAX = 50, 10_000_000  # same sane band as price_watchdog.py

# The local SOCKS proxy breaks both the API fetch and wrangler; hermes cron may
# inherit it from the desktop session, so drop it here for the whole process.
for _k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
    os.environ.pop(_k, None)
WRANGLER = "/usr/bin/wrangler"


def norm(s):
    s = unicodedata.normalize("NFKC", (s or "").strip().lower())
    s = s.replace("\u200c", "").replace("\u200f", "").replace("\u200e", "")
    s = re.sub(r"[\s ]+", "", s)
    return s.replace("ي", "ی").replace("ك", "ک")


def fetch_menu():
    """Full router menu: {norm(name_fa): full item dict}."""
    with urllib.request.urlopen(urllib.request.Request(API, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        out = {}
        for m in json.load(r):
            k = norm(m.get("name_fa") or m.get("name"))
            if k:
                out[k] = m
        return out


def bump_version(path, name):
    """Increment ?v=N for one asset so Cloudflare cannot serve the cached copy."""
    html = open(path, encoding="utf-8").read()
    m = re.search(re.escape(name) + r"\?v=(\d+)", html)
    if not m:
        return None
    new = int(m.group(1)) + 1
    html = html[:m.start()] + f"{name}?v={new}" + html[m.end():]
    open(path, "w", encoding="utf-8", newline="").write(html)
    return new


def deploy():
    env = {k: v for k, v in os.environ.items()}
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):  # local SOCKS proxy breaks wrangler
        env.pop(k, None)
    # use default wrangler config dir (auth lives there); do not point at empty temp dir
    cmd = [WRANGLER, "deploy"]
    r = subprocess.run(cmd, cwd=SITE, env=env, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:  # .cmd via CreateProcess can be flaky; retry through the shell
        r = subprocess.run(" ".join(cmd), shell=True, cwd=SITE, env=env,
                           capture_output=True, text=True, timeout=600)
    return r.returncode == 0, (r.stdout + r.stderr).strip().splitlines()[-1] if (r.stdout or r.stderr) else ""


# Router (category, subcategory) -> static-site category name.
# Derived 2026-10-05 by matching every dual-listed item; each router
# subcategory lands in exactly one site category. Unmapped -> "سایر".
CAT_MAP = {
    ("drink", "Coffee & Hot Drinks"): "قهوه و نوشیدنی گرم",
    ("drink", "Desserts"): "دسر",
    ("drink", "Milkshakes"): "میلک شیک",
    ("drink", "Mocktails"): "نوشیدنی سرد",
    ("drink", "Persian Sharbat"): "شربت",
    ("drink", "Soft Drinks"): "سایر",
    ("drink", "Tea & Herbal Tea"): "چای و دمنوش",
    ("food", "Appetizers"): "پیش غذا",
    ("food", "Burgers"): "برگر",
    ("food", "Fried Items"): "استیک و سوخاری",
    ("food", "Pasta"): "پاستا",
    ("food", "Pizza"): "پیتزا",
    ("food", "Salads"): "سالاد",
    ("food", "Sandwiches"): "ساندویچ",
}

SKIP_NEW = {"آب", "اسپرایت", "فانتا", "کوکاکولا"}  # sodas live only on the router

FALLBACK_CAT = "سایر"  # misses land here instead of vanishing


def img_url(img):
    """Dashboard uploads are bare filenames -> absolute URL; menusaz URLs pass through."""
    img = (img or "").strip()
    if img and not img.startswith(("http://", "https://", "/")):
        img = ROUTER_IMG_BASE + img
    return img


def to_site_item(m):
    """Router item -> menu-data.js item shape."""
    return {
        "n": m.get("name_fa") or m.get("name") or "",
        "en": m.get("name") or "",
        "p": int(float(m.get("price") or 0)),
        "d": m.get("description") or "",
        "img": img_url(m.get("image")),
    }


def main():
    dry = "--dry-run" in sys.argv  # read here, never at import: setting
    # argv after import silently disables the guard
    menu = fetch_menu()
    raw = open(MENU_JS, encoding="utf-8").read()
    blob = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])

    cats = {}  # site category name -> items list
    for sec in blob["sections"]:
        for cat in sec["categories"]:
            cats.setdefault(cat["name"], cat["items"])

    changed, skipped, added = [], [], []
    have = set()
    for sec in blob["sections"]:
        for cat in sec["categories"]:
            for it in cat["items"]:
                k = norm(it.get("n", ""))
                have.add(k)
                mitem = menu.get(k, {})
                np = float(mitem.get("price") or 0)
                if not np:            # soda not listed on menusaz: leave as-is
                    continue
                if not (PRICE_MIN <= np <= PRICE_MAX):
                    skipped.append(f"{it['n']}={np}")
                    continue
                if float(it.get("p", 0)) != np:
                    changed.append(f"{it['n']}: {it.get('p')} -> {int(np)}")
                    it["p"] = int(np)
                rd = mitem.get("description") or ""  # desc follows the dashboard
                if it.get("d", "") != rd:
                    changed.append(f"{it['n']}: desc updated")
                    it["d"] = rd
                ri = img_url(mitem.get("image"))  # dashboard image, when set
                if ri and it.get("img", "") != ri:
                    changed.append(f"{it['n']}: image updated")
                    it["img"] = ri

    for k, m in menu.items():
        fa = m.get("name_fa") or m.get("name") or ""
        if k in have or fa in SKIP_NEW or not (PRICE_MIN <= float(m.get("price") or 0) <= PRICE_MAX):
            continue
        target = CAT_MAP.get((m.get("category"), m.get("subcategory")), FALLBACK_CAT)
        if target not in cats:  # misspelled map value guard: default, don't crash
            target = FALLBACK_CAT
        cats.setdefault(target, []).append(to_site_item(m))
        added.append(f"{fa} -> {target}")
    # Keep the original sections and category order; cats points at their item lists.

    # touched = price edits OR new items
    if not changed and not added:
        # quiet on no-op: hermes cron delivers stdout, so silence = "nothing to do"
        # and the job does not ping Telegram every day with an empty report.
        return

    if changed:
        print(f"price sync vs {API}: {len(changed)} change(s)")
        for c in changed:
            print(f"  {c}")
    if added:
        print(f"new item(s) from manager dashboard: {len(added)}")
        for a in added:
            print(f"  + {a}")
    for s in skipped:
        print(f"  [skip bad price] {s}")

    if dry:
        print("--dry-run: no files written, no deploy.")
        return

    open(MENU_JS, "w", encoding="utf-8", newline="").write(
        "var MENU_DATA = " + json.dumps(blob, ensure_ascii=False, separators=(", ", ": ")) + ";\n")
    ver = bump_version(INDEX, "menu-data.js")
    ok, tail = deploy()
    print(f"deploy {'OK' if ok else 'FAILED'} (menu-data.js -> v{ver})")
    if tail:
        print(f"  {tail}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

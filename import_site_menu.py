"""One-shot import: public site menu-data.js -> menu_items + site settings.

- fills name_fa / subcategory / description / image (only when empty; DB price wins)
- tags breakfast items subcategory='صبحانه' (site generator hides them; POS unaffected)
- adds site items missing from DB, reports price differences
- stores site_layout (section/category/order) + site_featured in site_settings
Run: venv/bin/python import_site_menu.py /tmp/menu-data.js
"""
import json
import re
import sys
from database import SessionLocal, MenuItem, SiteSettings

ICONS = {
    "cafe": "https://riracafe.menusaz.com/Media_folder/4518/1762619683_AF_IMG_1703332453.png",
    "restaurant": "https://riracafe.menusaz.com/Media_folder/4518/1762619703_AF_IMG_1703332449.png",
}
ITEM_RE = re.compile(
    r'\{ n: "((?:[^"\\]|\\.)*)", en: "((?:[^"\\]|\\.)*)", p: (\d+), '
    r'd: "((?:[^"\\]|\\.)*)", img: "((?:[^"\\]|\\.)*)"(?:, s: 1)? \}'
)

def parse(path):
    sections, cur_sec, cur_cat = [], None, None
    for line in open(path, encoding="utf-8"):
        m = re.search(r'\{ id: "([a-z]+)", title: "([^"]+)", icon: "([^"]*)", categories: \[', line)
        if m:
            cur_sec = {"id": m.group(1), "title": m.group(2), "icon": m.group(3), "categories": []}
            sections.append(cur_sec)
            continue
        m = re.search(r'\{ name: "([^"]+)", items: \[', line)
        if m and cur_sec is not None:
            cur_cat = {"name": m.group(1), "items": []}
            cur_sec["categories"].append(cur_cat)
            continue
        m = ITEM_RE.search(line)
        if m and cur_cat is not None:
            cur_cat["items"].append({
                "n": m.group(1), "en": m.group(2).strip(), "p": int(m.group(3)),
                "d": m.group(4), "img": m.group(5), "s": 1 if ", s: 1" in line else 0,
            })
    return sections

def norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip().lower()

def main(path):
    sections = parse(path)
    db = SessionLocal()
    report = {"matched": 0, "added": [], "breakfast_tagged": 0, "breakfast_missing": [],
              "db_not_in_site": [], "price_diffs": [], "layout_sections": []}
    layout = {"sections": []}
    featured = set()
    site_seen = set()

    for sec in sections:
        is_breakfast = sec["id"] == "breakfast"
        if not is_breakfast:
            layout["sections"].append({
                "id": sec["id"], "title": sec["title"], "icon": sec["icon"],
                "categories": [{"name": c["name"], "items": [i["en"] for i in c["items"]]}
                               for c in sec["categories"]],
            })
            report["layout_sections"].append(f"{sec['id']}({len(sec['categories'])} cats)")
        for cat in sec["categories"]:
            for it in cat["items"]:
                site_seen.add(norm(it["en"]))
                if it["s"]:
                    featured.add(it["en"])
                row = db.query(MenuItem).filter(MenuItem.name.ilike(it["en"])).first()
                if row is None:  # case/whitespace-tolerant fallback
                    row = next((r for r in db.query(MenuItem).all() if norm(r.name) == norm(it["en"])), None)
                if is_breakfast:
                    if row:
                        row.subcategory = "صبحانه"
                        report["breakfast_tagged"] += 1
                    else:
                        report["breakfast_missing"].append(it["en"])
                    continue
                if row is None:
                    new = MenuItem(name=it["en"], name_fa=it["n"],
                                   category="drink" if sec["id"] == "cafe" else "food",
                                   subcategory=cat["name"], price=it["p"],
                                   is_active=True, image=it["img"], description=it["d"])
                    db.add(new)
                    report["added"].append(it["en"])
                else:
                    if not (row.name_fa or "").strip():
                        row.name_fa = it["n"]
                    if not (row.subcategory or "").strip():
                        row.subcategory = cat["name"]
                    if not (row.description or "").strip() and it["d"]:
                        row.description = it["d"]
                    if not (row.image or "").strip() and it["img"]:
                        row.image = it["img"]
                    if row.subcategory != "صبحانه" and abs((row.price or 0) - it["p"]) >= 1:
                        report["price_diffs"].append(f"{row.name}: DB {row.price} vs site {it['p']}")
                    report["matched"] += 1

    # breakfast rows that live in DB but not on the site
    for r in db.query(MenuItem).all():
        if norm(r.name) not in site_seen and (r.subcategory or "") == "صبحانه":
            pass  # already tagged or missing from both — nothing to do
    for r in db.query(MenuItem).all():
        if norm(r.name) not in site_seen and (r.subcategory or "") != "صبحانه":
            report["db_not_in_site"].append(r.name)

    for key, val in (("site_layout", json.dumps(layout, ensure_ascii=False)),
                     ("site_featured", json.dumps(sorted(featured), ensure_ascii=False))):
        row = db.query(SiteSettings).filter(SiteSettings.key == key).first()
        if row:
            row.value = val
        else:
            db.add(SiteSettings(key=key, value=val))
    db.commit()
    db.close()
    print(json.dumps(report, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main(sys.argv[1])

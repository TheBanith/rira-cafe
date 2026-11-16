"""Merge pass v2: undo duplicate inserts, adopt site names/prices as truth, rebuild layout.

- site (Sep 12) is the newer menu -> site price & names WIN for matched items
- PAIRS maps a site name to the DB row it duplicates (explicit, no fuzzy guessing)
- EN_OVERRIDES keeps DB spelling where it is clearly correct
Run: venv/bin/python fix_import.py /tmp/menu-data.js
"""
import json
from import_site_menu import parse, norm, SessionLocal, MenuItem, SiteSettings

# site_en -> existing DB row that must absorb it (the 18 rows run #1 inserted)
PAIRS = {
    "Dalgona coffee": "Dalgona", "Romano Espresso": "Espresso Romano",
    "Caffè Americano": "Americano", "Con Pana": "Con Panna",
    "Caffè Latte": "Latte", "Caffè Mocha": "Mocha",
    "Chocolate Milkshake": "Chocolate Shake", "Lotus Biscoff Milkshake": "Lotus Shake",
    "Mango Milkshake": "Mango Shake", "Vanilla Milkshake": "Vanilla Shake",
    "Power Milkshake": "Power Shake", "Pink Milkshake": "Pink Shake",
    "Aki | 秋": "Autumn Tea", "Fuyu | 冬": "Winter Tea",
    "Haru | 春": "Spring Tea", "Natsu | 夏": "Summer Tea",
    "Chocolate Crinkle Cookie": "Chocolate Cookie Crinkle", "Brownie Cake": "Brownie",
}
EN_OVERRIDES = {"Con Pana": "Con Panna"}   # keep correct DB spelling

def main(path):
    sections = parse(path)
    db = SessionLocal()
    rep = {"deleted_strays": [], "renamed": [], "price_set": [], "added": [], "final_count": 0}

    # site item lookup (first occurrence wins; section id kept for category)
    site_items, featured, layout = {}, set(), {"sections": []}
    for sec in sections:
        if sec["id"] != "breakfast":
            layout["sections"].append({
                "id": sec["id"], "title": sec["title"], "icon": sec["icon"],
                "categories": [{"name": c["name"],
                                "items": [EN_OVERRIDES.get(i["en"], i["en"]) for i in c["items"]]}
                               for c in sec["categories"]],
            })
        for cat in sec["categories"]:
            if sec["id"] == "breakfast":
                continue
            for it in cat["items"]:
                if it["en"] not in site_items:
                    site_items[it["en"]] = {**it, "section": sec["id"], "cat": cat["name"]}
                if it["s"]:
                    featured.add(EN_OVERRIDES.get(it["en"], it["en"]))

    by_name = {}
    for r in db.query(MenuItem).all():
        by_name.setdefault(norm(r.name), r)

    for en, it in site_items.items():
        target_en = EN_OVERRIDES.get(en, en)
        row = by_name.get(norm(en)) or by_name.get(norm(target_en))
        stray = None
        if en in PAIRS and norm(en) != norm(PAIRS[en]):
            stray = by_name.get(norm(en))
            keep = by_name.get(norm(PAIRS[en]))
            if stray is not None and keep is not None and stray.id != keep.id:
                db.delete(stray)
                rep["deleted_strays"].append(en)
                by_name.pop(norm(en), None)
                row = keep
        if row is None:
            row = MenuItem(name=target_en, name_fa=it["n"],
                           category="drink" if it["section"] == "cafe" else "food",
                           subcategory=it["cat"], price=it["p"], is_active=True,
                           image=it["img"], description=it["d"])
            db.add(row)
            rep["added"].append(target_en)
            by_name[norm(target_en)] = row
            continue
        if row.name != target_en:
            rep["renamed"].append(f"{row.name} -> {target_en}")
            row.name = target_en
        if not (row.name_fa or "").strip():
            row.name_fa = it["n"]
        if not (row.subcategory or "").strip():
            row.subcategory = it["cat"]
        if not (row.description or "").strip() and it["d"]:
            row.description = it["d"]
        if not (row.image or "").strip() and it["img"]:
            row.image = it["img"]
        if row.price != it["p"]:
            rep["price_set"].append(f"{target_en}: {row.price} -> {it['p']}")
            row.price = it["p"]

    for key, val in (("site_layout", json.dumps(layout, ensure_ascii=False)),
                     ("site_featured", json.dumps(sorted(featured), ensure_ascii=False))):
        srow = db.query(SiteSettings).filter(SiteSettings.key == key).first()
        if srow:
            srow.value = val
        else:
            db.add(SiteSettings(key=key, value=val))
    db.commit()
    rep["final_count"] = db.query(MenuItem).count()
    db.close()
    print(json.dumps(rep, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    import sys
    main(sys.argv[1])

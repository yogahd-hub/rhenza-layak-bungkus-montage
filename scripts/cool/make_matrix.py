#!/usr/bin/env python3
"""Cool Parfum Rhenza: daftar klip -> matrix job GitHub Actions.

Masukan:
  --lsjson   hasil `rclone lsjson -R --hash --files-only` folder interview
  --kol      ID file Drive KOL dipisah koma (urutan = KOL1, KOL2, ...)
Keluaran (stdout): JSON list {key, group, label, name, id, talent}

- Interview dikelompokkan per folder pertanyaan ("Q1 - Mundur" -> Q01_Mundur).
- Duplikat (md5 sama) dibuang; yang dipakai file pertama menurut urutan nama.
"""
import argparse
import json
import re
import sys

VIDEO = re.compile(r"\.(mov|mp4|m4v|mkv|avi|mts|3gp|webm)$", re.I)
TALENT_FIX = {"angelija": "Angelika"}


def natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def group_key(folder):
    m = re.match(r"\s*Q\s*(\d+)\s*-\s*(.+)", folder)
    if not m:
        return re.sub(r"[^A-Za-z0-9]+", "_", folder).strip("_") or "Lain"
    topic = re.sub(r"[^A-Za-z0-9]+", "_", m.group(2)).strip("_")
    return f"Q{int(m.group(1)):02d}_{topic}"


def talent(name):
    head = name.split("_")[0]
    if head.upper().startswith("IMG") or head.lower().startswith("ssstik"):
        return "?"
    return TALENT_FIX.get(head.lower(), head.capitalize())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lsjson", required=True)
    ap.add_argument("--kol", default="")
    a = ap.parse_args()

    items = json.load(open(a.lsjson))
    seen, rows = {}, []
    for it in sorted(items, key=lambda x: natural(x["Path"])):
        if it.get("IsDir") or not VIDEO.search(it["Name"]):
            continue
        md5 = ((it.get("Hashes") or {}).get("md5") or "").lower()
        if md5 and md5 in seen:
            print(f"[dedupe] {it['Path']} == {seen[md5]} (dilewati)", file=sys.stderr)
            continue
        if md5:
            seen[md5] = it["Path"]
        folder = it["Path"].split("/")[0] if "/" in it["Path"] else "Lain"
        rows.append({"group": group_key(folder), "name": it["Name"],
                     "id": it["ID"], "talent": talent(it["Name"])})

    rows.sort(key=lambda r: (natural(r["group"]), natural(r["name"])))
    out, count = [], {}
    for r in rows:
        count[r["group"]] = count.get(r["group"], 0) + 1
        n = count[r["group"]]
        q = r["group"].split("_")[0]
        out.append({**r, "key": f"{r['group'].split('_')[0]}-{n:02d}",
                    "label": f"{q} {r['talent']}"})

    for i, fid in enumerate([x.strip() for x in a.kol.split(",") if x.strip()], 1):
        out.append({"group": "KOL", "name": f"KOL{i}", "id": fid, "talent": f"KOL{i}",
                    "key": f"KOL-{i:02d}", "label": f"KOL {i}"})

    print(f"[matrix] {len(out)} klip", file=sys.stderr)
    json.dump(out, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()

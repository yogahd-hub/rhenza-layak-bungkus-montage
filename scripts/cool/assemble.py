#!/usr/bin/env python3
"""Cool Parfum Rhenza: gabungkan klip bersubtitle -> montage per kelompok.

Masukan  : <in-dir>/<key>/{<key>.mp4, <key>.srt, <key>.json, meta.json}
Keluaran :
  <final>/per_video/<group>/<key> <label>.mp4 + .srt
  <final>/montage/<group>.mp4 (720p, subtitle terbakar) + <group>_540p.mp4 + <group>.srt
  <repo-out>/index.csv, srt/<group>.srt, transkrip.json, kontak/kontak_NN.jpg
"""
import argparse
import csv
import json
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

CARD = 0.5
NORM = Path(__file__).resolve().parents[1] / "normalize.sh"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def dur(p):
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(p)], text=True).strip())


def ts(t):
    ms = max(0, int(round(t * 1000)))
    h, ms = divmod(ms, 3_600_000); m, ms = divmod(ms, 60_000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def mmss(t):
    return f"{int(t // 60):02d}:{t % 60:04.1f}"


def contact(clips, out_dir):
    """3 frame per klip (15/50/85%), 8 klip per lembar."""
    out_dir.mkdir(parents=True, exist_ok=True)
    font = ImageFont.truetype(FONT, 22)
    tw, th, lab = 180, 320, 34
    for sheet, i in enumerate(range(0, len(clips), 8), 1):
        part = clips[i:i + 8]
        img = Image.new("RGB", (tw * 3 * 2 + 10, (th + lab) * ((len(part) + 1) // 2)), "white")
        for j, c in enumerate(part):
            x0 = (j % 2) * (tw * 3 + 10); y0 = (j // 2) * (th + lab)
            d = c["dur"]
            for k, f in enumerate((0.15, 0.5, 0.85)):
                tmp = out_dir / "_f.jpg"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{d * f:.2f}", "-i", str(c["mp4"]),
                                "-frames:v", "1", "-vf", f"scale={tw}:{th}", str(tmp)], check=True)
                img.paste(Image.open(tmp), (x0 + k * tw, y0 + lab))
            ImageDraw.Draw(img).text((x0 + 6, y0 + 5), f"{c['key']}  {c['name'][:34]}",
                                     fill="black", font=font)
        img.save(out_dir / f"kontak_{sheet:02d}.jpg", quality=80)
    (out_dir / "_f.jpg").unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-dir", required=True)
    ap.add_argument("--final", required=True)
    ap.add_argument("--repo-out", required=True)
    a = ap.parse_args()

    final, rout = Path(a.final), Path(a.repo_out)
    (rout / "srt").mkdir(parents=True, exist_ok=True)
    work = Path("work_cards"); work.mkdir(exist_ok=True)

    clips = []
    for meta in sorted(Path(a.in_dir).glob("*/meta.json")):
        m = json.loads(meta.read_text())
        d = meta.parent
        mp4 = d / f"{m['key']}.mp4"
        if not mp4.exists():
            print(f"[assemble] HILANG: {m['key']} {m['name']}")
            continue
        m["mp4"] = mp4; m["dur"] = dur(mp4)
        m["sub"] = json.loads((d / f"{m['key']}.json").read_text())
        m["srt"] = d / f"{m['key']}.srt"
        clips.append(m)

    groups = {}
    for c in clips:
        groups.setdefault(c["group"], []).append(c)

    rows, allcues = [], []
    for g, items in sorted(groups.items(), key=lambda kv: (kv[0] == "KOL", kv[0])):
        # salinan per video
        pv = final / "per_video" / g; pv.mkdir(parents=True, exist_ok=True)
        for c in items:
            base = f"{c['key']} {c['label']}"
            shutil.copy(c["mp4"], pv / f"{base}.mp4")
            shutil.copy(c["srt"], pv / f"{base}.srt")

        # montage: kartu + klip
        lst, t, srt, n = [], 0.0, [], 0
        for c in items:
            card = work / f"{c['key']}_card.mp4"
            subprocess.run(["bash", str(NORM), "card", str(card), c["key"], c["label"], str(CARD)], check=True)
            cd = dur(card)
            lst += [card, c["mp4"]]
            t += cd
            start = t
            for q in c["sub"]["cues"]:
                n += 1
                body = q["text"] if q["id"] == q["text"] else f"{q['text']}\n{q['id']}"
                srt.append(f"{n}\n{ts(start + q['start'])} --> {ts(start + q['end'])}\n{body}\n")
                allcues.append({"group": g, "key": c["key"], "talent": c["talent"],
                                "start": round(start + q["start"], 2), "end": round(start + q["end"], 2),
                                "text": q["text"], "id": q["id"]})
            t += c["dur"]
            rows.append({"group": g, "key": c["key"], "talent": c["talent"], "file_asli": c["name"],
                         "drive_id": c["id"], "bahasa": c["sub"]["lang"],
                         "mulai_di_montage": mmss(start), "selesai_di_montage": mmss(start + c["dur"]),
                         "durasi_detik": round(c["dur"], 1)})

        md = final / "montage"; md.mkdir(parents=True, exist_ok=True)
        concat = work / f"{g}.txt"
        concat.write_text("".join(f"file '{p.resolve()}'\n" for p in lst))
        mp4 = md / f"{g}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
                        "-c", "copy", "-movflags", "+faststart", str(mp4)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp4), "-vf", "scale=540:960",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-c:a", "aac", "-b:a", "64k",
                        "-movflags", "+faststart", str(md / f"{g}_540p.mp4")], check=True)
        (md / f"{g}.srt").write_text("\n".join(srt), encoding="utf-8")
        shutil.copy(md / f"{g}.srt", rout / "srt" / f"{g}.srt")
        print(f"[assemble] {g}: {len(items)} klip, {mmss(dur(mp4))}, "
              f"{mp4.stat().st_size / 1e6:.0f} MB (540p {(md / f'{g}_540p.mp4').stat().st_size / 1e6:.0f} MB)")

    with open(rout / "index.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    (rout / "transkrip.json").write_text(json.dumps(allcues, ensure_ascii=False, indent=0), encoding="utf-8")
    contact(clips, rout / "kontak")
    print(f"[assemble] selesai: {len(clips)} klip, {len(groups)} montage")


if __name__ == "__main__":
    main()

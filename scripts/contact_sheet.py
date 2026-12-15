"""Ambil 3 foto per klip dari montage_partNN_540p.mp4 (pakai output/index.csv),
beri label nomor + nama file, lalu susun jadi lembar kontak (10 klip per gambar)."""
import csv, subprocess, sys, os
from PIL import Image, ImageDraw, ImageFont

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
W, H = 160, 284

def sec(t):
    h, m, s = t.split(":"); return int(h) * 3600 + int(m) * 60 + float(s)

rows = list(csv.DictReader(open("output/index.csv")))
tiles = []
for r in rows:
    part = r["part"]; a, b = sec(r["start_di_part"]), sec(r["end_di_part"])
    video = f"{src}/montage_part{part}_540p.mp4"
    frames = []
    for k, t in enumerate([a + (b - a) * f for f in (0.2, 0.5, 0.8)]):
        p = f"/tmp/f_{r['no']}_{k}.jpg"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", video,
                        "-frames:v", "1", "-vf", f"scale={W}:{H}", p], check=True)
        frames.append(Image.open(p).convert("RGB").resize((W, H)))
    row = Image.new("RGB", (W * 3 + 330, H), "white")
    for k, im in enumerate(frames):
        row.paste(im, (k * W, 0))
    d = ImageDraw.Draw(row)
    d.text((W * 3 + 10, 20), f"Video {r['no']}", fill="black", font=font)
    d.text((W * 3 + 10, 50), r["file_asli"][:28], fill="black", font=font)
    d.text((W * 3 + 10, 80), f"part {part}", fill="gray", font=font)
    d.text((W * 3 + 10, 110), f"{r['start_di_part'][3:11]}-{r['end_di_part'][3:11]}", fill="gray", font=font)
    tiles.append(row)

for i in range(0, len(tiles), 10):
    chunk = tiles[i:i + 10]
    sheet = Image.new("RGB", (chunk[0].width, H * len(chunk)), "white")
    for j, t in enumerate(chunk):
        sheet.paste(t, (0, j * H))
    sheet.save(f"{out}/kontak_{i // 10 + 1:02d}.jpg", quality=80)
    print("saved", f"{out}/kontak_{i // 10 + 1:02d}.jpg")

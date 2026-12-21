#!/usr/bin/env python3
"""Render preview master dari daftar potongan montage.
  python scripts/cool/preview.py previews/M001.txt m out/M001.mp4
File potongan: satu baris per potongan -> <nama_montage> <mulai_detik> <selesai_detik>
"""
import subprocess, sys
from pathlib import Path
spec, mdir, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
parts = []
for ln in Path(spec).read_text().splitlines():
    ln = ln.split("#")[0].strip()
    if ln:
        f, s, e = ln.split()
        parts.append((mdir / f"{f}.mp4", float(s), float(e)))
args, fl = [], []
for i, (f, s, e) in enumerate(parts):
    args += ["-ss", f"{s:.2f}", "-t", f"{e - s:.2f}", "-i", str(f)]
    fl.append(f"[{i}:v]setpts=PTS-STARTPTS,fps=30,format=yuv420p[v{i}];[{i}:a]asetpts=PTS-STARTPTS,aresample=48000[a{i}]")
cat = "".join(f"[v{i}][a{i}]" for i in range(len(parts)))
fc = ";".join(fl) + f";{cat}concat=n={len(parts)}:v=1:a=1[v][a]"
out.parent.mkdir(parents=True, exist_ok=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart", str(out)], check=True)
print(out, sum(e - s for _, s, e in parts), "detik")

#!/usr/bin/env python3
"""Transkrip + terjemahan satu klip -> SRT, ASS (untuk dibakar) dan JSON.

  python scripts/cool/subtitle.py --src audio.wav --key Q01-01 --lang en --out-dir sub

--lang en   : ucapan Inggris -> subtitle 2 baris (Inggris putih + Indonesia kuning)
--lang id   : ucapan Indonesia -> subtitle 1 baris
--lang auto : dideteksi whisper; id/ms/jw/su dianggap Indonesia
Terjemahan EN->ID memakai Helsinki-NLP/opus-mt-en-id (CPU, offline setelah unduh).
"""
import argparse
import json
import os
import re
from pathlib import Path

INDO = {"id", "ms", "jw", "su"}
MAX_WORDS = 14
MAX_SEC = 6.0


def ts_srt(t):
    ms = max(0, int(round(t * 1000)))
    h, ms = divmod(ms, 3_600_000); m, ms = divmod(ms, 60_000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def ts_ass(t):
    cs = max(0, int(round(t * 100)))
    h, cs = divmod(cs, 360_000); m, cs = divmod(cs, 6000); s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def chunk(segments):
    """Pecah segmen panjang memakai timestamp kata: berhenti di akhir kalimat,
    atau bila sudah MAX_WORDS kata / MAX_SEC detik."""
    out = []
    for seg in segments:
        words = [w for w in (seg.words or []) if w.word.strip()]
        if not words:
            if seg.text.strip():
                out.append((seg.start, seg.end, seg.text.strip()))
            continue
        cur = []
        for i, w in enumerate(words):
            cur.append(w)
            end_sentence = re.search(r"[.?!]$", w.word.strip())
            nxt_gap = words[i + 1].start - w.end if i + 1 < len(words) else 0
            too_long = len(cur) >= MAX_WORDS or (w.end - cur[0].start) >= MAX_SEC
            if (end_sentence and len(cur) >= 3) or too_long or nxt_gap > 0.8 or i == len(words) - 1:
                text = "".join(x.word for x in cur).strip()
                out.append((cur[0].start, cur[-1].end, text))
                cur = []
    return [(s, max(e, s + 0.3), t) for s, e, t in out if t]


def translate(texts):
    if not texts:
        return []
    from transformers import MarianMTModel, MarianTokenizer
    name = "Helsinki-NLP/opus-mt-en-id"
    tok = MarianTokenizer.from_pretrained(name)
    try:
        mdl = MarianMTModel.from_pretrained(name)
    except Exception as e:  # checkpoint lama (non-zip) ditolak torch>=2.6 weights_only
        print(f"[sub] muat model biasa gagal ({type(e).__name__}), pakai torch.load manual", flush=True)
        import torch
        from huggingface_hub import hf_hub_download
        from transformers import MarianConfig
        mdl = MarianMTModel(MarianConfig.from_pretrained(name))
        sd = torch.load(hf_hub_download(name, "pytorch_model.bin"), map_location="cpu", weights_only=False)
        missing, unexpected = mdl.load_state_dict(sd, strict=False)
        print(f"[sub] missing={len(missing)} unexpected={len(unexpected)}", flush=True)
        mdl.tie_weights()
    mdl.eval()
    res = []
    for i in range(0, len(texts), 16):
        batch = tok(texts[i:i + 16], return_tensors="pt", padding=True, truncation=True)
        gen = mdl.generate(**batch, num_beams=4, max_new_tokens=128)
        res += tok.batch_decode(gen, skip_special_tokens=True)
    return res


ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,DejaVu Sans,38,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,3,1,2,50,50,300,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ass_text(s):
    return s.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--lang", default="auto")
    ap.add_argument("--model", default=os.environ.get("WHISPER_MODEL", "medium"))
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args()

    from faster_whisper import WhisperModel
    model = WhisperModel(a.model, device="cpu", compute_type="int8",
                         cpu_threads=os.cpu_count() or 4)
    segs, info = model.transcribe(
        a.src, language=None if a.lang == "auto" else a.lang, vad_filter=True,
        beam_size=5, word_timestamps=True, condition_on_previous_text=False)
    segs = list(segs)
    lang = info.language if a.lang == "auto" else a.lang
    indo = lang in INDO
    print(f"[sub] {a.key}: bahasa={lang} (p={info.language_probability:.2f}), "
          f"durasi={info.duration:.1f}s, {len(segs)} segmen", flush=True)

    cues = chunk(segs)
    trans = [None] * len(cues) if indo else translate([c[2] for c in cues])

    out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    srt, ass, js = [], [ASS_HEAD], []
    for i, ((s, e, t), tr) in enumerate(zip(cues, trans), 1):
        body = t if indo else f"{t}\n{tr}"
        srt.append(f"{i}\n{ts_srt(s)} --> {ts_srt(e)}\n{body}\n")
        if indo:
            txt = ass_text(t)
        else:
            txt = (r"{\fs30\b0}" + ass_text(t) + r"\N{\fs38\b1\c&H0000FFFF&}" + ass_text(tr))
        ass.append(f"Dialogue: 0,{ts_ass(s)},{ts_ass(e)},Sub,,0,0,0,,{txt}\n")
        js.append({"start": round(s, 3), "end": round(e, 3), "text": t, "id": tr if tr else t})
    (out / f"{a.key}.srt").write_text("\n".join(srt), encoding="utf-8")
    (out / f"{a.key}.ass").write_text("".join(ass), encoding="utf-8")
    (out / f"{a.key}.json").write_text(json.dumps(
        {"key": a.key, "lang": lang, "duration": info.duration, "cues": js},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[sub] {a.key}: {len(cues)} cue ditulis", flush=True)


if __name__ == "__main__":
    main()

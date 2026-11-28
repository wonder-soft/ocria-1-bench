#!/usr/bin/env python3
"""Tesseract baseline on the same pages (jpn; jpn_vert with psm 5 for vertical)."""
import argparse, json, os, subprocess, time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--data", default="ocr/data/synth")
ap.add_argument("--out", required=True)
ap.add_argument("--tessdata", default=os.path.expanduser("~/.cache/tessdata"))
a = ap.parse_args()
env = {**os.environ, "TESSDATA_PREFIX": a.tessdata}
rows = []
for f in sorted(Path(a.data).glob("*.png")):
    vert = f.stem.startswith("vertical")
    cmd = ["tesseract", str(f), "-", "-l", "jpn_vert" if vert else "jpn", "--psm", "5" if vert else "6"]
    t = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    rows.append({"id": f.stem, "task": "transcribe", "output": r.stdout, "seconds": time.time() - t})
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
Path(a.out).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
print(f"{len(rows)} pages")

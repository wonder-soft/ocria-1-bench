#!/usr/bin/env python3
"""Send synthetic pages to an OCRia-1 vLLM server, exactly as the model card says:
system prompt = the model repo's prompt.txt (unmodified), one image, no user text,
temperature 0, max_tokens 24576, thinking off.

prompt.txt is fetched at run time at a pinned revision into ocr/vendor/ (git-ignored):
it ships under the OCRia-1 license, so it is not redistributed from this repo.

    python3 -I ocr/run_ocria.py --base-url http://localhost:8000/v1 \
        --data ocr/data/synth --out results/ocria-c1.jsonl --concurrency 1
"""
import argparse, base64, json, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REV = "489f5fa8f63858545368b9aff44256bbea6e46bc"  # model repo revision measured
PROMPT_URL = f"https://huggingface.co/llamaindex/OCRia-1/resolve/{REV}/prompt.txt"


def get_prompt():
    p = Path(__file__).parent / "vendor" / f"prompt-{REV[:8]}.txt"
    if not p.exists():
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(urllib.request.urlopen(PROMPT_URL, timeout=60).read())
    return p.read_text()


def call(base, model, prompt, png, timeout):
    b64 = base64.b64encode(png.read_bytes()).decode()
    body = {"model": model, "temperature": 0.0, "max_tokens": 24576,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "system", "content": prompt},
                         {"role": "user", "content": [{"type": "image_url",
                          "image_url": {"url": f"data:image/png;base64,{b64}"}}]}]}
    req = urllib.request.Request(base + "/chat/completions", json.dumps(body).encode(),
                                 {"content-type": "application/json", "user-agent": "ocria-bench/0.1"})
    t = time.time()
    try:
        r = json.load(urllib.request.urlopen(req, timeout=timeout))
        c = r["choices"][0]
        return {"output": c["message"]["content"], "finish": c["finish_reason"],
                "completion_tokens": r["usage"]["completion_tokens"],
                "prompt_tokens": r["usage"]["prompt_tokens"], "seconds": time.time() - t}
    except Exception as e:  # recorded, never silently dropped
        return {"output": None, "error": repr(e)[:300], "seconds": time.time() - t}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--model", default="ocria-1")
    ap.add_argument("--data", default="ocr/data/synth")
    ap.add_argument("--out", required=True)
    ap.add_argument("--concurrency", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=600)
    a = ap.parse_args()
    prompt = get_prompt()
    files = sorted(Path(a.data).glob("*.png"))
    t0 = time.time()
    with ThreadPoolExecutor(a.concurrency) as ex:
        res = list(ex.map(lambda f: {"id": f.stem, "task": "transcribe",
                                     **call(a.base_url, a.model, prompt, f, a.timeout)}, files))
    wall = time.time() - t0
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w") as fh:
        for r in res:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    ok = [r for r in res if r["output"] is not None]
    toks = sum(r.get("completion_tokens", 0) for r in ok)
    print(f"pages={len(res)} ok={len(ok)} wall={wall:.1f}s pages/s={len(res)/wall:.2f} "
          f"out_tokens={toks} tok/s={toks/wall:.0f}", file=sys.stderr)


if __name__ == "__main__":
    main()

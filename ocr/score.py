#!/usr/bin/env python3
"""Score transcripts against ground truth.

CER        edit distance / gold length, after stripping markdown/HTML decoration,
           NFKC and removing whitespace. Lower is better.
table F1   (pages with tables) multiset F1 of cell texts; cells are parsed from
           HTML <table> (what OCRia-1 emits) or markdown pipe tables.
field      share of scalar fields (amounts, dates, ids, names) present in output.
Pages whose output is None (request error) count as CER 1.0 and are reported.

    python3 -I ocr/score.py --gold ocr/data/synth --pred results/ocria-c1.jsonl [--json out.json]
"""
import argparse, json, re, statistics, unicodedata
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path


def strip_fence(s):
    """Remove only the outer ```markdown fence. The model card's own snippet
    (r"```markdown\n(.*?)(?:\n```|$)") stops at the FIRST inner fence and so
    truncates any page that contains a code block."""
    s = re.sub(r"^\s*```markdown\n", "", s)
    return re.sub(r"\n```\s*$", "", s)


class Cells(HTMLParser):
    def __init__(self):
        super().__init__(); self.cells, self.cur = [], None
    def handle_starttag(self, tag, attrs):
        if tag in ("td", "th"): self.cur = []
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cur is not None:
            self.cells.append("".join(self.cur)); self.cur = None
    def handle_data(self, d):
        if self.cur is not None: self.cur.append(d)


def norm(s):
    s = unicodedata.normalize("NFKC", s or "")
    return re.sub(r"\s+", "", s)


def pred_cells(md):
    p = Cells(); p.feed(md)
    cells = p.cells
    if not cells:  # markdown pipe table fallback
        for line in md.splitlines():
            if line.strip().startswith("|") and not re.match(r"^\s*\|[\s:|-]+\|\s*$", line):
                cells += [c for c in line.strip().strip("|").split("|")]
    return [norm(re.sub(r"<[^>]+>", "", c)) for c in cells if norm(c)]


def plain(md):
    md = re.sub(r"!\[[^\]]*\]", "", md)  # image placeholders ![label: description] are not page text
    md = re.sub(r"</(td|th|tr|p|div|li)>|<br\s*/?>", "\n", md)
    md = re.sub(r"<[^>]+>", "", md)
    lines = []
    for l in md.splitlines():
        l = re.sub(r"^[\s\-\*•・>#]+", "", l)
        l = re.sub(r"[`*_~|\\\[\]#]|^\s*-{3,}", "", l)
        lines.append(l)
    return norm("".join(lines))


def edit_distance(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def recall(pred, gold):
    if not gold: return None
    return sum((Counter(pred) & Counter(gold)).values()) / len(gold)


def f1(pred, gold):
    if not gold: return None
    inter = sum((Counter(pred) & Counter(gold)).values())
    if not inter: return 0.0
    p, r = inter / len(pred), inter / len(gold)
    return 2 * p * r / (p + r)


def field_ok(v, out_plain):
    s = re.sub(r"[,¥円]", "", out_plain)
    return (str(v) in s) if isinstance(v, int) else (norm(str(v)) in out_plain)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", required=True); ap.add_argument("--pred", required=True)
    ap.add_argument("--json")
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.pred)]
    cer_g, f1_g, rec_g, fld = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    per_page = []
    errors = 0
    for r in rows:
        g = json.loads((Path(a.gold) / f"{r['id']}.json").read_text())
        key = (g["kind"], g["params"]["degrade"])
        if r.get("output") is None:
            errors += 1; cer_g[key].append(1.0); continue
        md = strip_fence(r["output"])
        gt = plain(g["text"]); pr = plain(md)
        c = edit_distance(pr, gt) / max(1, len(gt))
        cer_g[key].append(c); per_page.append((r["id"], round(c, 4)))
        if g["cells"]:
            pc, gc = pred_cells(md), [norm(x) for x in g["cells"]]
            f1_g[key].append(f1(pc, gc)); rec_g[key].append(recall(pc, gc))
        for k, v in g["fields"].items():
            fld[key].append(field_ok(v, pr))
    secs = [r["seconds"] for r in rows if r.get("seconds") is not None]
    out = {"rows": len(rows), "errors": errors, "median_seconds": statistics.median(secs) if secs else None,
           "cer": {}, "table_recall": {}, "table_f1": {}, "field": {},
           "worst_pages": sorted(per_page, key=lambda x: -x[1])[:8],
           "median_cer": round(statistics.median(c for _, c in per_page), 4)}
    def agg(d, by):  # by 'kind' or 'degrade' or 'all'
        res = defaultdict(list)
        for (kind, lvl), v in d.items():
            res["ALL" if by == "all" else (kind if by == "kind" else f"d{lvl}")] += v
        return {k: round(statistics.mean(v), 4) for k, v in sorted(res.items())}
    for name, d in (("cer", cer_g), ("table_recall", rec_g), ("table_f1", f1_g), ("field", fld)):
        out[name] = {by: agg(d, by) for by in ("all", "kind", "degrade")}
    print(f"rows={out['rows']} errors={errors} median_seconds={out['median_seconds']}")
    print("median page CER", out["median_cer"], " worst:", out["worst_pages"])
    for name in ("cer", "table_recall", "table_f1", "field"):
        print(f"\n{name}  ({'lower' if name == 'cer' else 'higher'} is better)")
        for by in ("all", "kind", "degrade"):
            print(f"  by {by:<7}", out[name][by])
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

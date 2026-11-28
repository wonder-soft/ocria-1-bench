#!/usr/bin/env python3
"""Generate synthetic Japanese business documents with exact ground truth.

Every name, address, amount and item is invented; the prose is public domain
(Aozora Bunko). Nothing here comes from a real document, so the generator and its output
can be shared freely.

Output per sample:
  <out>/<id>.png    the rendered page
  <out>/<id>.json   {"id", "kind", "text", "cells", "fields", "params"}
    text    reading-order transcript (what a perfect OCR returns)
    cells   table cells, one entry per (merged) cell, row-major
    fields  scalar values that must appear in the output (amounts, dates, ids)

Kinds:
  invoice    header + line-item table + totals
  estimate   table with merged cells (rowspan / colspan) and a notes block
  ledger     dense 28-row table (long output; throughput and truncation)
  form       labelled fields with checkboxes
  memo       Japanese prose mixed with English terms, a bullet list, a code line
  vertical   tategaki prose in columns, right to left

Fonts: pass OFL fonts (Noto Sans JP / Noto Serif JP). Do not commit images
rendered with a proprietary system font.

    python3 -I ocr/gen_synthetic.py --font ocr/fonts/NotoSansJP.ttf \
        --font-serif ocr/fonts/NotoSerifJP.ttf --out ocr/data/synth --per-cell 2
"""
import argparse
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Deliberately generic placeholder names. Do not add real organisations.
COMPANIES = ["サンプル商事株式会社", "架空工業株式会社", "例示システム合同会社",
             "テスト物産株式会社", "モデル精機株式会社", "ダミー電子株式会社"]
PEOPLE = ["山田 太郎", "佐藤 花子", "鈴木 一郎", "高橋 次郎", "田中 三恵"]
ITEMS = [("ステンレスボルト M8×30", 120), ("六角ナット M8", 35), ("平ワッシャー 8mm", 12),
         ("配線ダクト 2m", 1850), ("端子台 12極", 2400), ("保守作業費（半日）", 45000),
         ("設計レビュー費", 80000), ("ケーブル LAN Cat6 5m", 980), ("梱包・送料", 1500),
         ("電源ユニット 24V", 6800), ("制御盤 小型", 38000), ("取付金具 セット", 2200)]
TASKS = ["要件定義", "画面設計", "API 実装", "結合テスト", "データ移行", "運用手順書作成",
         "性能試験", "セキュリティ確認"]
# Public domain (Natsume Soseki, Aozora Bunko).
PROSE = ("吾輩は猫である。名前はまだ無い。どこで生れたかとんと見当がつかぬ。"
         "何でも薄暗いじめじめした所でニャーニャー泣いていた事だけは記憶している。"
         "吾輩はここで始めて人間というものを見た。しかもあとで聞くとそれは書生という"
         "人間中で一番獰悪な種族であったそうだ。")
DIGITS_KANJI = str.maketrans("0123456789", "〇一二三四五六七八九")
W, H = 1240, 1754  # A4 at 150 dpi


def yen(n):
    return f"¥{n:,}"


def load(font_path, size):
    f = ImageFont.truetype(font_path, size)
    try:  # variable font: pin Regular
        f.set_variation_by_axes([400])
    except Exception:
        pass
    return f


class Page:
    """A page that records every string it draws, in reading order."""

    def __init__(self, font_path):
        self.img = Image.new("RGB", (W, H), "white")
        self.d = ImageDraw.Draw(self.img)
        self.font_path = font_path
        self.lines, self.cells = [], []

    def font(self, size):
        return load(self.font_path, size)

    def text(self, xy, s, size=26, table=False):
        self.d.text(xy, s, fill="black", font=self.font(size))
        self.lines.append(s)
        if table:
            self.cells.append(s)

    def merged(self, box, s, size=26):
        """Draw a cell box with centred text."""
        x0, y0, x1, y1 = box
        self.d.rectangle(box, outline="black")
        f = self.font(size)
        w = self.d.textlength(s, font=f)
        self.d.text(((x0 + x1 - w) / 2, (y0 + y1) / 2 - size * 0.65), s, fill="black", font=f)
        self.lines.append(s)
        self.cells.append(s)


def make_invoice(rng, font_path, serif):
    p = Page(font_path)
    buyer, seller = rng.sample(COMPANIES, 2)
    no = f"INV-{rng.randint(2026000, 2026999)}"
    date = f"2026年{rng.randint(1, 12)}月{rng.randint(1, 28)}日"
    p.text((W // 2 - 110, 80), "請求書", 56)
    p.text((80, 200), f"{buyer} 御中")
    p.text((800, 200), f"請求番号 {no}")
    p.text((800, 240), f"発行日 {date}")
    p.text((800, 300), seller)
    p.text((800, 340), f"担当 {rng.choice(PEOPLE)}")
    rows = rng.sample(ITEMS, rng.randint(3, 7))
    y = 460
    cols = [80, 640, 800, 960]
    p.d.rectangle([70, y - 10, W - 70, y + 40], outline="black")
    for x, h in zip(cols, ["品目", "数量", "単価", "金額"]):
        p.text((x, y), h, table=True)
    subtotal, items = 0, []
    for name, price in rows:
        y += 56
        qty = rng.randint(1, 50)
        amt = qty * price
        subtotal += amt
        items.append({"name": name, "qty": qty, "unit_price": price, "amount": amt})
        p.d.line([70, y - 10, W - 70, y - 10], fill="gray")
        for x, s in zip(cols, [name, str(qty), yen(price), yen(amt)]):
            p.text((x, y), s, table=True)
    tax = subtotal // 10
    total = subtotal + tax
    y += 100
    for label, v in [("小計", subtotal), ("消費税(10%)", tax), ("合計", total)]:
        p.text((800, y), f"{label} {yen(v)}")
        y += 44
    fields = {"invoice_no": no, "issue_date": date, "buyer": buyer, "seller": seller,
              "subtotal": subtotal, "tax": tax, "total": total}
    return p, fields


def make_estimate(rng, font_path, serif):
    """Merged cells: a category column spanning rows, a colspan note row."""
    p = Page(font_path)
    client = rng.choice(COMPANIES)
    no = f"EST-{rng.randint(100, 999)}"
    p.text((W // 2 - 110, 80), "御見積書", 56)
    p.text((80, 200), f"{client} 御中")
    p.text((800, 200), f"見積番号 {no}")
    x = [80, 330, 780, 940, 1160]
    y = 420
    rh = 62
    heads = ["区分", "作業内容", "人日", "金額"]
    xs = [(x[0], x[1]), (x[1], x[2]), (x[2], x[3]), (x[3], x[4])]
    for (a, b), h in zip(xs, heads):
        p.merged((a, y, b, y + rh), h)
    y += rh
    total = 0
    fields = {"estimate_no": no, "client": client}
    for cat in rng.sample(["設計", "開発", "検証"], rng.randint(2, 3)):
        n = rng.randint(2, 3)
        top = y
        sub = []
        for t in rng.sample(TASKS, n):
            days = rng.randint(1, 20)
            amt = days * 60000
            total += amt
            sub.append((t, days, amt))
        # category cell spans n rows
        p.merged((xs[0][0], top, xs[0][1], top + rh * n), cat)
        for t, days, amt in sub:
            p.merged((xs[1][0], y, xs[1][1], y + rh), t)
            p.merged((xs[2][0], y, xs[2][1], y + rh), str(days))
            p.merged((xs[3][0], y, xs[3][1], y + rh), yen(amt))
            y += rh
    # colspan row
    p.merged((x[0], y, x[3], y + rh), "合計（税抜）")
    p.merged((x[3], y, x[4], y + rh), yen(total))
    fields["total"] = total
    y += rh + 70
    p.text((80, y), "備考")
    p.text((80, y + 44), "・納期は発注後 6週間 を目安とします。")
    p.text((80, y + 88), "・有効期限は発行日から 30日 です。")
    return p, fields


def make_ledger(rng, font_path, serif):
    p = Page(font_path)
    p.text((80, 70), "月次 部品出庫台帳", 44)
    cols = [80, 220, 700, 880, 1040]
    y = 170
    for x, h in zip(cols, ["No.", "品名", "数量", "出庫日", "棚番"]):
        p.text((x, y), h, 24, table=True)
    p.d.line([70, y + 38, W - 70, y + 38], fill="black")
    fields = {}
    for i in range(1, 29):
        y += 52
        name, _ = rng.choice(ITEMS)
        row = [f"{i:03d}", name, str(rng.randint(1, 99)),
               f"11/{rng.randint(1, 28):02d}", f"{rng.choice('ABCD')}-{rng.randint(1, 9)}-{rng.randint(1, 20):02d}"]
        for x, s in zip(cols, row):
            p.text((x, y), s, 24, table=True)
    return p, fields


def make_form(rng, font_path, serif):
    p = Page(font_path)
    p.text((W // 2 - 220, 80), "利用申請書", 52)
    fields = {}
    name = rng.choice(PEOPLE)
    dept = rng.choice(["開発部", "営業部", "総務部", "品質管理部"])
    date = f"2026年{rng.randint(1, 12)}月{rng.randint(1, 28)}日"
    y = 240
    for label, val in [("申請日", date), ("氏名", name), ("所属", dept)]:
        p.text((100, y), f"{label}：{val}", 30)
        y += 70
    fields.update({"date": date, "name": name, "dept": dept})
    y += 30
    p.text((100, y), "利用目的（該当するものにチェック）", 30)
    y += 70
    f = p.font(30)
    for opt in ["検証環境の利用", "本番データの参照", "外部ツールの導入", "その他"]:
        checked = rng.random() < 0.5
        box = "[x]" if checked else "[ ]"
        p.d.rectangle([110, y + 4, 142, y + 36], outline="black", width=2)
        if checked:
            p.d.line([114, y + 20, 124, y + 33, 140, y + 7], fill="black", width=4)
        p.d.text((165, y), opt, fill="black", font=f)
        p.lines.append(f"{box} {opt}")
        y += 70
    y += 30
    p.text((100, y), f"承認者印：", 30)
    p.d.ellipse([300, y - 20, 380, y + 60], outline="red", width=3)
    return p, fields


def make_memo(rng, font_path, serif):
    p = Page(font_path)
    ver = f"v{rng.randint(1, 5)}.{rng.randint(0, 9)}.{rng.randint(0, 9)}"
    p.text((100, 90), f"リリースメモ（API {ver}）", 44)
    y = 220
    paras = [
        f"今回のリリースでは認証まわりの Timeout を 30秒 から {rng.choice([10, 15, 20])}秒 に短縮しました。",
        f"Cache の有効期限は {rng.choice([5, 10, 30])}分 です。障害時は Rollback 手順書を参照してください。",
    ]
    for s in paras:
        p.text((100, y), s, 28)
        y += 70
    y += 20
    p.text((100, y), "変更点", 32)
    y += 64
    f = p.font(28)
    for b in ["Retry の上限回数を見直し", "ログ出力に Request ID を追加", "古い /v1/users を非推奨化"]:
        p.d.text((130, y), "•  " + b, fill="black", font=f)
        p.lines.append(b)
        y += 56
    y += 30
    cmd = f"curl -H 'X-Trace: {rng.randint(1000, 9999)}' https://api.example.com/v1/health"
    p.d.rectangle([100, y, W - 100, y + 70], outline="gray")
    p.d.text((120, y + 18), cmd, fill="black", font=load(font_path, 24))
    p.lines.append(cmd)
    return p, {"version": ver}


def make_vertical(rng, font_path, serif):
    p = Page(serif or font_path)
    size = 40
    f = p.font(size)
    start = rng.randint(0, 20)
    body = PROSE[start:] + f"昭和{rng.randint(1, 60)}年{rng.randint(1, 12)}月記。".translate(DIGITS_KANJI)
    per_col = (H - 240) // (size + 6)
    cols = [body[i:i + per_col] for i in range(0, len(body), per_col)]
    x = W - 140
    for col in cols:
        for j, ch in enumerate(col):
            p.d.text((x, 120 + j * (size + 6)), ch, fill="black", font=f)
        x -= size + 30
    p.lines = ["".join(cols)]
    return p, {}


KINDS = {"invoice": make_invoice, "estimate": make_estimate, "ledger": make_ledger,
         "form": make_form, "memo": make_memo, "vertical": make_vertical}


def degrade(rng, img, level):
    """0 = clean. 1..3 = scanner-ish: rotation, blur, noise; 3 also downsamples."""
    if level == 0:
        return img
    img = img.rotate(rng.uniform(-0.6, 0.6) * level, expand=False, fillcolor="white")
    if level == 3:
        img = img.resize((img.width * 2 // 3, img.height * 2 // 3), Image.BILINEAR)
    img = img.filter(ImageFilter.GaussianBlur(0.4 * level))
    px = img.load()
    for _ in range(3000 * level):
        x, y = rng.randrange(img.width), rng.randrange(img.height)
        g = rng.randint(120, 200)
        px[x, y] = (g, g, g)
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--font", required=True, help="OFL sans font (Noto Sans JP)")
    ap.add_argument("--font-serif", help="OFL serif font for vertical prose (Noto Serif JP)")
    ap.add_argument("--out", default="ocr/data/synth")
    ap.add_argument("--per-cell", type=int, default=2, help="samples per (kind, degrade level)")
    ap.add_argument("--seed", type=int, default=20261128)
    ap.add_argument("--kinds", default=",".join(KINDS), help="comma-separated subset of kinds")
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(a.seed)
    n = 0
    for kind, fn in KINDS.items():
        if kind not in a.kinds.split(","):
            continue
        for level in range(4):
            for k in range(a.per_cell):
                page, fields = fn(rng, a.font, a.font_serif)
                img = degrade(rng, page.img, level)
                sid = f"{kind}-d{level}-{k:02d}"
                img.save(out / f"{sid}.png")
                (out / f"{sid}.json").write_text(json.dumps(
                    {"id": sid, "kind": kind, "text": "\n".join(page.lines),
                     "cells": page.cells, "fields": fields,
                     "params": {"seed": a.seed, "degrade": level}},
                    ensure_ascii=False, indent=1))
                n += 1
    print(f"wrote {n} samples to {out}")


if __name__ == "__main__":
    main()

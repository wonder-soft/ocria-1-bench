# ocria-1-bench

[`llamaindex/OCRia-1`](https://huggingface.co/llamaindex/OCRia-1)（Qwen3.5-4B をファインチューンした 4B の文書 OCR VLM）は、
**日本語の業務帳票**を実務の候補にできる精度で読めるか。モデルカードの公開ベンチマークは英語・フランス語が中心なので、
正解つきの合成帳票で日本語の精度を測ります。

> **第1回計測（RTX 5090 1枚、2026-11-28）。** レポート: [`docs/reports/2026-11-28-first-pass-rtx5090.ja.md`](docs/reports/2026-11-28-first-pass-rtx5090.ja.md)
>
> - 横書きの帳票（請求書・見積書・台帳・申請書・技術メモ）は CER 1.5% 以下、表のセル再現率 99.9%（結合セルも正しい）、金額・日付・番号は 100% 一致。Tesseract は CER 24% で表構造を出せない。
> - **縦書きが弱点。** 32枚中10枚で、文字はそろっているのに列の読み順が崩れた（Tesseract の縦書きモデルは同じ32枚で CER 3.5%）。
> - 速度は並列度 1 で 0.23 ページ/秒、16 で 2.2 ページ/秒（HTTP プロキシ経由）。
> - モデルカード記載の fence 除去スニペットは、コードブロックを含むページの出力を切り捨てる。

## 何を測るか

| | |
|---|---|
| ページ | `ocr/gen_synthetic.py` が生成（A4・150 dpi、Noto フォント）。請求書、見積書（結合セル）、台帳（28行の表）、申請書（チェックボックス・押印）、技術メモ（日英混在・箇条書き・コード行）、縦書き × 劣化 4段階（クリーン → 傾き・ぼかし・ノイズ・縮小） |
| 指標 | CER（markdown/HTML の装飾を除いて比較）、表のセル再現率・F1（HTML `<table>` を解析）、金額・日付・番号の一致、レイテンシとスループット |
| 比較対象 | 同じページに対する Tesseract 5（`jpn` / `jpn_vert`、tessdata_best） |
| 推論 | vLLM v0.34.0。リクエストはモデルカードのまま（`prompt.txt` を system、画像1枚、user テキストなし、temperature 0、max_tokens 24576、thinking off） |

ページの内容（社名・氏名・金額・住所）はすべて架空です。実在の文書は使っていません。

## 再現手順

```bash
# 1. データ生成（Noto Sans JP / Noto Serif JP は OFL。ocr/fonts/ に置く）
python3 -I ocr/gen_synthetic.py --font ocr/fonts/NotoSansJP.ttf --font-serif ocr/fonts/NotoSerifJP.ttf \
    --out ocr/data/synth --per-cell 2

# 2. サーバー起動（CUDA 12.8 以上・VRAM 24GB 以上の GPU、Docker）
serving/serve_vllm.sh

# 3. 推論と採点
python3 -I ocr/run_ocria.py --base-url http://localhost:8000/v1 --data ocr/data/synth \
    --out results/ocria-c1.jsonl --concurrency 1
python3 -I ocr/score.py --gold ocr/data/synth --pred results/ocria-c1.jsonl

# 4. 比較用の Tesseract（jpn / jpn_vert の traineddata が必要）
python3 -I ocr/baseline_tesseract.py --out results/tesseract.jsonl
```

リバースプロキシ越しに呼ぶ場合、Python 標準の User-Agent が 403 で拒否されることがあります。`run_ocria.py` は独自の User-Agent を付けます。

## モデルのライセンス（ベンチマーク以外で使う前に）

OCRia-1 は独自の *OCRia-1 Model and Code License*（AI Pubs Open RAIL-M の改変）で、オープンソースのライセンスではありません。
評価・ベンチマークと結果の公開は許可されています。事業用途は、前年の売上または調達額が各 200万ドルを超える組織では不可で、
LlamaIndex の製品と競合する文書解析・OCR サービスは規模を問わず不可です。出力を使って別のモデルを学習できるのは研究目的に限られます。
条文と読み解きは [`docs/model-license.ja.md`](docs/model-license.ja.md)。法的助言ではありません。

このリポジトリは、モデルの重み、モデル付属の `prompt.txt`、`ocria_grounding/` のコードを**再配布しません**。
`prompt.txt` は実行時に、固定したリビジョンで `ocr/vendor/` にダウンロードします（Git 管理外）。

## ライセンス

このリポジトリのコードとドキュメントは [Apache License 2.0](LICENSE) です。上記のモデルのライセンスとは別です。

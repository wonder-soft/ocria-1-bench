#!/usr/bin/env bash
# OCRia-1 を vLLM（OpenAI 互換 API）で起動する。CUDA 12.8 以上・VRAM 24GB 以上の GPU を想定。
# vllm/vllm-openai イメージは nvcc を含む（OCRia-1 のカーネルのコンパイルに必要）。
set -euo pipefail
docker run --rm --gpus all --ipc=host -p 8000:8000 \
  -v "$HOME/.cache/huggingface:/root/.cache/huggingface" \
  vllm/vllm-openai:v0.34.0 \
  llamaindex/OCRia-1 --served-model-name ocria-1 --max-model-len 32768 \
  --host 0.0.0.0 --port 8000

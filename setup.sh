#!/bin/sh
# Linux x86_64 only. Downloads official pinned upstream binary and model; no package installation.
set -eu
cd "$(dirname "$0")"
fetch() {
  url=$1; name=$2; sha=$3
  if [ ! -f "$name" ]; then
    curl -fL --retry 3 --connect-timeout 20 --max-time 300 "$url" -o "$name.part"
    printf '%s  %s\n' "$sha" "$name.part" | sha256sum -c -
    mv "$name.part" "$name"
  fi
  printf '%s  %s\n' "$sha" "$name" | sha256sum -c -
}
fetch 'https://github.com/ggml-org/llama.cpp/releases/download/b13368/llama-b13368-bin-ubuntu-x64.tar.gz' runtime.tar.gz 20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83
fetch 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf?download=true' model.gguf 74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db
# Fresh project directory expected. Do not overwrite pre-existing runtime tree.
if [ ! -d runtime ]; then mkdir runtime; tar -xzf runtime.tar.gz -C runtime; fi
printf "%s  %s\n" 83e9fb9dc312deff07f9fc13b8d1d1bba6c0f4831e0120f48ce020832ab2b006 runtime/llama-b13368/llama-server | sha256sum -c -
runtime/llama-b13368/llama-server --version

# IMPULSE 0.2 source provenance and pre-run hardening

The approved source-only archive `IMPULSE-0.2-windows-harness.zip` was 12,434 bytes, SHA-256 `2b59299e7d92d8288baef05652484c2192d9917f59e8f81fc9c71987c7183da1`. Its seven file digests are recorded below. The MIT license, preregistration, corpus, and original seven tests are unchanged. Only the harness, launcher, documentation and new validation/export code are modified before the first Windows run.

Changes: exact official asset size/checksum bounds; HTTPS-only redirects; bounded fresh extraction; no raw server logs or generated response text retained; no inherited credential environment; bounded SSE and structured output; matching exact paired blocks, stable token sequences **and stop reasons**; no equivalent speed claim when parity fails; four-file validated Windows export. Request framing, prompt corpus, random seed/order, model/runtime, four mode flags, CPU settings, timings and DEV choice threshold remain as preregistered. The additional validation overhead and removal of log writes mean this is a hardened revision, not the original byte-for-byte harness. No Windows inference result is claimed before full execution. Synthetic tests validate engineering, not inference performance.

Official metadata verified without fetching model/runtime payloads: llama.cpp release [b13368](https://github.com/ggml-org/llama.cpp/releases/tag/b13368), commit `7b923e60af99239b876f33c192b736623ab573cf`, MIT; Windows CPU x64 archive 27,446,602 bytes, SHA-256 `6ddc1b22f4d41c191097cb1474e6ccc64d76f006c2b178cb04c61e64cddc103f`; Linux CPU x64 archive 24,501,903 bytes, SHA-256 `20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83`. Official [Qwen model](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF), Apache-2.0, revision `9217f5db79a29953eb74d5343926648285ec7e67`, Q4_K_M file 491,400,032 bytes, SHA-256 `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`. No third-party weights or binaries are distributed here.

Original archive file hashes:

```
95ef35bdbaf9d11c8b4f49185379faeab8dd895a8bdc18f721abbcc8eb1b4ff3  LICENSE
0d42c5cd931d6a8dab0f15aaf5f2d1f1cff3cd5eff61dc20e15cb42f5182cc9e  PREREGISTRATION.md
354063619c8a5dbfd0f1d6682bafae013e9c6ecd5cc53c247a5ac557e29a18b3  README.md
9a897e2ea0dee735a6368d4e1d1e07403bb8c7789d43b30549dc73a09383b8cd  corpus.json
a7530a97a843433fe49bc5ced680e2a8533b4006bdb534d802584182d96819d4  reproduce.py
62b827a5f7c29373eedc0b1d5cdf38e4b0ada73cc0a0653d9bf81925d19c9ebc  test_warmbench.py
1d221a68ccb5465f4a7bd3f76073138a55caa38ab7fa2c10056a56f9618a724b  warmbench.py
```

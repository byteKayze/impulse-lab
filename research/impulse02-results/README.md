# IMPULSE 0.2 — Windows evidence (review snapshot, not release)

Exact 288 structured trial rows from the standard CPU-only Windows Server 2025 runner, [run 52527103843](https://github.com/byteKayze/impulse-lab/actions/runs/52527103843), job 162510838966, source `3a4d4318f6b8c7247578f5f3f4cb326a19c9bf41`. All 14 source-only tests, actual inference and validated export completed successfully. No models or runtime archives are included.

Four files in `windows/` (meta.json, frozen_policy.json, summary.json, trials.jsonl) match the exact raw byte lengths/SHA-256 from the job log. The bounded exporter was independently rerun against those files using CRLF versions of the pinned source; raw hashes and all replay values match. The physical corpus/harness hashes on Windows differ from LF solely due to CRLF checkout. `independent-replay.json` is a separately computed analysis, not a new inference run.

Use `sha256sum -c SHA256SUMS` from this folder, then:
```sh
python3 compare_replay.py windows ../impulse02/corpus.json
```
The fixed Linux mapping was recorded before the Windows results. Transfer and Windows DEV choice are separate counterfactual full-block replays, not live routing. Windows strongest parity-preserving fixed is simple, both policies are slightly slower than it. All modes preserve 12/12 stable token streams + stop types; 7 EOS, 5 capped at 64 tokens; these are not answer quality tests. Results do not transfer to unrelated CPU/model. Independent team replay of the exact Windows evidence confirmed the results. See [combined Russian report and both raw datasets](RESULTS.md). This branch is a research snapshot, not an optimizer release.

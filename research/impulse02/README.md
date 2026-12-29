# IMPULSE 0.2 warm-history reproduction
Experimental follow-up, not a released product or claim of novelty. Requires Python 3.12+ on Windows x64 or Linux x64 and approximately 1 GB of download/extraction space. No dependency installation; no extra draft model. Model and runtime downloaded from official pinned URLs only and verified before execution.
## Run
Windows (PowerShell):
```powershell
py -3.12 -m unittest -v test_warmbench.py test_hardening.py
py -3.12 reproduce.py --out windows-results --runs 3 --threads 4 --tokens 64
```
Linux:
```sh
python3 -m unittest -v test_warmbench.py test_hardening.py
python3 reproduce.py --out linux-results --runs 3 --threads 4 --tokens 64
```
Use a new (nonexistent) output directory for each run. Allow network HTTPS access to official GitHub releases and Hugging Face model storage. A run downloads ~0.5 GB on first use; thereafter archive/model bytes are revalidated and executables extracted fresh. The runner forces CPU (GPU layers=0), uses an allowlisted child environment (no inherited cloud credentials), binds loopback and uses per-server ephemeral authentication. It discards server stdout/stderr and generated response text. The four results contain recorded token IDs, stop reasons and numeric timing/working-set data, with bounded CPU/OS and reproducibility fields only. Exact token-stream parity and matching stop reasons are required; at the output cap this means prefix parity, not full-answer quality. Aggregate equivalent-speed claims are suppressed if any selected category diverges. The initial source-only ZIP had 7/7 local harness unit tests passing; the hardened Windows exporter has additional local synthetic tests. Actual Windows inference is unverified until the first complete measured run.
Read PREREGISTRATION.md for the frozen selection, corpus, and warm-history definitions. Compare only under same OS/CPU; avoid parallel heavy jobs. No model/runtime binaries, raw server logs, keys or generated response text may be exported. For the fixed Windows CI run (4 threads, 3 repeats, 64 tokens, 288 requests), run `python export_ci.py windows-results` only after successful inference. It revalidates the ordered 288-row grid, exact pins, all four allowlisted result files, and recomputed DEV policy/summary before emitting bounded gzip+base64 records with byte counts and SHA-256. Do not publish a partial export. The transfer replay mapping supplied by the team before Windows results (copy/edit → simple, JSON → mod-dense, explain → mod-default) is a separate offline analysis, never used to choose Windows DEV policy or alter these measurements. See [provenance and hardening](PROVENANCE.md).

# IMPULSE 0.2 warm-history reproduction
Experimental follow-up, not a released product or claim of novelty. Requires Python 3.12+ on Windows x64 or Linux x64 and approximately 1 GB of download/extraction space. No dependency installation; no extra draft model. Model and runtime downloaded from official pinned URLs only and verified before execution.
## Run
Windows (PowerShell):
```powershell
py -3.12 -m unittest -v test_warmbench.py
py -3.12 reproduce.py --out windows-results --runs 3 --threads 4 --tokens 64
```
Linux:
```sh
python3 -m unittest -v test_warmbench.py
python3 reproduce.py --out linux-results --runs 3 --threads 4 --tokens 64
```
Use a new (nonexistent) output directory for each run. Allow network HTTPS access to official GitHub releases and Hugging Face model storage. A run downloads ~0.5 GB on first use; thereafter archive/model bytes are revalidated and executables extracted fresh. The runner forces CPU (GPU layers=0), clears LLAMA_ARG_* env variables, binds loopback and uses per-server ephemeral authentication. No user prompts, cloud API keys or telemetry. The experiment reports exact greedy token sequence parity and refuses aggregate equivalent-speed claims if any selected category diverges. Current source-only ZIP has Linux harness tests passing; actual Windows execution remains pending, so do not claim Windows parity or performance.
Read PREREGISTRATION.md for the frozen selection, corpus, and warm-history definitions. Compare only under same OS/CPU; avoid parallel heavy jobs. Logs contain local paths; before sharing logs redact path and credentials. Do not upload models/runtimes or publish any result unless validated.

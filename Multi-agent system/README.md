# Incident Analyst

Local Python CLI multi-agent system for IT incident analysis and evidence-grounded postmortem generation.

- **Repository URL:** https://github.com/P-a-r-a-d-i-s-e/modern-technologies-for-developing-digital-products
- **Runtime:** Python 3.11 + LangGraph + local Ollama (`http://127.0.0.1:11434`)
- **UI:** None (CLI-only)
- **Cloud / Paid APIs:** None

## Key Architecture & Constraints

- **Three LLM Agents:** Investigator (`qwen3:0.6b`), Cross-Family Verifier (`granite3.3:2b`), and Postmortem Agent (`qwen3:0.6b`).
- **Deterministic Triage:** Performed by transparent Python rules (`src/incident_analyst/triage/rules.py`) without an LLM.
- **Evidence Grounding:** Every factual claim must reference an `[EV-XXXX]` identifier verified against the Evidence Registry. Unknowns are preserved as `Unknown`, `Not provided`, or `Not established`.
- **Single-Model Residency:** Sequential inference with `MODEL_KEEP_ALIVE=0` and `MODEL_CONTEXT_SIZE=2048` designed for CPU-first 8 GB RAM workstations.

## System Requirements (Windows 10 Pro Target)

- Python 3.11+
- Ollama for Windows requires **Windows 10 22H2 or newer** (`docs/windows.mdx`). Check `winver` before installing Ollama.
- Note: Microsoft Windows 10 reached end of support on October 14, 2025; avoid running real production logs or secrets on unpatched hosts.
- Target reference hardware: Intel Core i3-6100U (2C/4T), 8 GB RAM, GeForce 940MX (2 GB VRAM, optional). CPU-first execution is expected to take tens of seconds to minutes per run depending on model size.

## Windows PowerShell Quick Start

1. Clone the repository or extract `incident-analyst-github.zip` and open PowerShell inside the project root folder (`modern-technologies-for-developing-digital-products/`).
2. Create a virtual environment and install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
```

Or run the helper script:

```powershell
.\scripts\install.ps1
```

3. Verify the offline environment and run the test suite (no Ollama or models required):

```powershell
incident-analyst doctor
incident-analyst demo --offline
incident-analyst observability report
pytest -v
ruff check src tests
```

4. Pull local open-weight models via Ollama (one at a time; weights are never bundled in GitHub/ZIP):

```powershell
ollama pull qwen3:0.6b
ollama pull granite3.3:2b
ollama pull smollm2:1.7b
```

Or run `.\scripts\pull_models.ps1`.

5. Run live local analysis, evaluation, memory search, and PDF generation:

```powershell
incident-analyst models list
incident-analyst models benchmark
incident-analyst analyze .\data\samples\incident-001
incident-analyst eval
incident-analyst memory list
incident-analyst memory search "PoolExhaustedError"
incident-analyst observability report
incident-analyst report build
```

## CLI Command Reference

```text
incident-analyst --help
incident-analyst doctor
incident-analyst models list
incident-analyst models benchmark
incident-analyst demo --offline
incident-analyst analyze <incident_directory>
incident-analyst eval
incident-analyst memory list
incident-analyst memory search <query>
incident-analyst observability report
incident-analyst report build
```

Note: `analyze` never silently falls back to mock outputs if Ollama is unavailable.

## Documentation & Architecture

- Architecture Overview: `docs/architecture/overview.md`
- Architecture & C4/Sequence Diagrams: `docs/diagrams/source/` and `docs/diagrams/rendered/`
- Research Notes & ADRs: `docs/research/`

## GitHub Quick Start (Pushing Local Changes)

```powershell
git init
git add .
git commit -m "Initial commit: Incident Analyst CLI"
git branch -M main
git remote add origin https://github.com/P-a-r-a-d-i-s-e/modern-technologies-for-developing-digital-products.git
git push -u origin main
```

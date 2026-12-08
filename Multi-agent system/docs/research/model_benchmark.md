# Local LLM Selection and Benchmark Results

## 1. Candidate Models (Verified Apache-2.0 Licenses)

| Family | Ollama Tag | On-Disk Size (`ollama list`) | License | Role Candidate | Language Notes |
|---|---|---|---|---|---|
| Qwen3 | `qwen3:0.6b` | `522 MB` | Apache-2.0 | Investigator & Postmortem | Multilingual (EN/RU) |
| IBM Granite 3.3 | `granite3.3:2b` | `1.5 GB` | Apache-2.0 | Cross-family Verifier | 12 official languages |
| SmolLM2 | `smollm2:1.7b` | `1.8 GB` | Apache-2.0 | Benchmark candidate | Model card specifies English primary |

Sources verified on 2026-12-02:
- https://ollama.com/library/qwen3:0.6b
- https://ollama.com/library/granite3.3:2b
- https://ollama.com/library/smollm2:1.7b
- https://huggingface.co/Qwen/Qwen3-0.6B
- https://huggingface.co/HuggingFaceTB/SmolLM2-1.7B

## 2. Routing Design

- Investigator uses `qwen3:0.6b` (`qwen` family) with top-level `"think": false` and Pydantic JSON Schema.
- Verification Agent uses `granite3.3:2b` (`granite` family). `ModelRouter.validate_cross_family()` raises `ValueError` if Investigator and Verifier share a family.
- Postmortem Agent reuses `qwen3:0.6b` to minimize model swap thrashing on 8 GB RAM.
- Context window: `num_ctx=2048` (`MODEL_CONTEXT_SIZE=2048`), `keep_alive=0`, `temperature=0.1`.

## 3. Live Local Benchmark Results (Windows 10 Pro 22H2, i3-6100U, 8 GB RAM, Ollama 0.40.19)

Captured on 2026-12-02 via `incident-analyst models benchmark` sequentially across all 10 cases in `data/eval/cases/`:

| Model | Status | Valid JSON | Avg Latency (ms) | Min / Max Latency (ms) | Avg Prompt / Eval Tokens | Qualitative Note on Sparse/Ambiguous Cases |
|---|---|---|---|---|---|---|
| `qwen3:0.6b` | COMPLETED | 10/10 (100%) | 11,170.91 ms | 10,015.5 / 12,275.3 | 189.5 / 24.8 | Reported `unknown` on `case-05`, `case-06`, `case-08`, `case-09` |
| `granite3.3:2b` | COMPLETED | 10/10 (100%) | 17,291.02 ms | 14,107.9 / 22,642.3 | 193.2 / 27.8 | Reported `unknown internal error` (`case-05`) and `No identified issue` (`case-09`) |
| `smollm2:1.7b` | COMPLETED | 10/10 (100%) | 15,447.52 ms | 13,279.2 / 21,176.8 | 202.7 / 19.8 | Hallucinated `"Normal operation"` on `case-09-insufficient-evidence` |

## 4. Live 10-Case Workflow Eval Summary (`incident-analyst eval`)

- **Host:** Intel Core i3-6100U (2C/4T @ 2.30 GHz), 8053 MB RAM, Windows 10 Pro 22H2 (Build 19045.6456), GeForce 940MX (`nvidia-smi` telemetry active).
- **Aggregates (2026-12-02T13:47:04Z):** `9/10` cases `COMPLETED`, `1` `BLOCKED` (`case-04-resource-oom` hit Ollama HTTP `500 Internal Server Error` on `qwen3:0.6b` after 2 attempts), `0` failed.
- `root_cause_accuracy`: `1.0` (9/9), `severity_accuracy`: `0.8889` (8/9), `postmortem_completeness_rate`: `0.7778` (7/9), `avg_evidence_grounding_rate`: `0.8889`, `retry_rate`: `0.7778` (7/9), `avg_latency_ms`: `244,144.48 ms` (~4.07 min/case).

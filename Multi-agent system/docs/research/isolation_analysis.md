# Execution Isolation Research and Verification

## 1. Threat Model
Incident logs and Markdown context files are untrusted inputs that may contain prompt injections, malformed JSON/CSV payloads, symlink escapes, or embedded secrets. Agents must not obtain shell execution, arbitrary filesystem write access, or outbound network access.

## 2. Evaluated Isolation Options

| Option | Isolation Boundary | Windows 10 Pro (8 GB RAM) Feasibility | Assessment |
|---|---|---|---|
| Standard Docker Container | Linux namespaces / cgroups (shared kernel; Docker Desktop VM on Windows) | Moderate RAM overhead (1.5-3 GB for WSL2/Hyper-V backend) | **Insufficient alone:** shared kernel under container breakout; flagged as non-answer by itself in SoW |
| Docker Sandboxes | MicroVM-backed isolated agent sandboxes | Heavy for 8 GB host when combined with local LLM | Good security boundary; resource-heavy alongside Ollama |
| Windows Sandbox (`.wsb`) | Lightweight Hyper-V disposable VM (`Containers-DisposableClientVM`) | Requires Windows 10 Pro/Enterprise Build 18305+, Intel VT-x enabled in BIOS, >=4 GB RAM (8 GB recommended) | Viable **only for offline demo / ingestion testing**; running parallel Ollama inference + Sandbox VM causes severe RAM pressure on 8 GB |
| Hyper-V VM | Full guest OS virtualization | 2-4 GB static/dynamic guest RAM | Strong boundary, too heavy for simultaneous local LLM on 8 GB host |
| Separate Windows User + NTFS ACL | OS discretionary access control | Zero extra RAM overhead | Practical host hardening: read-only ACL on input, write-only on `reports/` |
| Restricted Python Process + Tool Boundary | In-process path confinement, no `shell`/`eval`/`exec`, secret redaction | Zero overhead | Baseline enforcement inside `incident-analyst`, **not an OS-level sandbox** |
| gVisor (`runsc`) | User-space syscall interception kernel | Linux-only | Strong container sandbox; note AI Studio build environment runs inside Linux gVisor |
| Kata Containers / Firecracker / Microsandbox / K8s Agent Sandbox | Hardware-virtualized MicroVMs | Linux KVM / Kubernetes required | Ideal for cloud/Linux multi-tenant servers, not native Windows 10 desktop |
| E2B / OpenSandbox / Google AX | Hosted or orchestrated sandbox APIs | E2B cloud conflicts with offline/free constraint; OpenSandbox/AX target server clusters | Evaluated and rejected for offline single-workstation CLI |

## 3. Windows 10 Lifecycle and Verification Status
- Microsoft Windows 10 reached end of support on **October 14, 2025** (final feature update: **22H2**). Do not process sensitive production logs or live credentials on unpatched hosts without Extended Security Updates (ESU).
- **Windows Sandbox Live Verification Status:** `BLOCKED` in the Linux AI Studio build container (no Windows Hyper-V/Sandbox host present).
- Provided artifact: `sandbox/incident_analyst_offline.wsb` and `scripts/run_sandbox_demo.ps1` (disables vGPU and networking, maps repo read-only, caps sandbox at 2048 MB RAM for offline mock demo validation).
- **Important Honesty Note:** Path validation (`is_relative_to`, symlink rejection) inside `tools/files.py` is **application-level confinement**, not an OS-level sandbox.

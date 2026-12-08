from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def _load_jsonl_for_trace(path: Path, trace_id: str) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    items: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("trace_id") == trace_id or not trace_id:
            items.append(rec)
    return items


def render_observability_charts(
    *,
    run_data: dict[str, Any],
    spans_path: Path,
    output_dir: Path,
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    is_mock = bool(run_data.get("is_mock"))
    tag = " [OFFLINE MOCK DEMO]" if is_mock else " [LOCAL RUN]"
    generated: list[Path] = []

    calls = run_data.get("model_calls", [])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.5))
    if calls:
        labels = [
            f"{c['role']}\n{str(c['model_name']).replace(' [OFFLINE MOCK]', '')}"
            + ("\n[MOCK]" if c.get("is_mock") else "")
            for c in calls
        ]
        latencies = [float(c["latency_ms"]) for c in calls]
        prompt_tokens = [int(c["prompt_tokens"]) if c.get("prompt_tokens") is not None else 0 for c in calls]
        eval_tokens = [int(c["eval_tokens"]) if c.get("eval_tokens") is not None else 0 for c in calls]
        totals = [
            int(c["total_tokens"]) if c.get("total_tokens") is not None else p + e
            for c, p, e in zip(calls, prompt_tokens, eval_tokens, strict=True)
        ]

        bars1 = ax1.bar(labels, latencies, color="#2563eb")
        ax1.set_title(f"Model Call Latency (ms){tag}")
        ax1.set_ylabel("Latency (ms)")
        ax1.tick_params(axis="x", labelsize=8)
        for bar, val in zip(bars1, latencies, strict=True):
            ax1.text(
                bar.get_x() + bar.get_width() / 2.0,
                bar.get_height(),
                f"{val:.0f} ms",
                ha="center",
                va="bottom",
                fontsize=7.5,
            )

        ax2.bar(labels, prompt_tokens, color="#0f766e", label="Prompt tokens")
        ax2.bar(labels, eval_tokens, bottom=prompt_tokens, color="#14b8a6", label="Eval tokens")
        ax2.set_title(f"Token Usage (0 = N/A in mock){tag}")
        ax2.set_ylabel("Tokens")
        ax2.tick_params(axis="x", labelsize=8)
        if totals and max(totals) > 0:
            ax2.set_ylim(0, max(totals) * 1.25)
        ax2.legend(loc="upper right", fontsize=8)
        for idx, tot in enumerate(totals):
            ax2.text(idx, tot, f"{tot}", ha="center", va="bottom", fontsize=7.5)
    else:
        ax1.text(0.5, 0.5, "No model calls recorded", ha="center", va="center")
        ax2.text(0.5, 0.5, "No token telemetry", ha="center", va="center")
    plt.tight_layout()
    p1 = output_dir / "token_latency.png"
    plt.savefig(p1, dpi=150)
    plt.close(fig)
    generated.append(p1)

    resources = run_data.get("resources", [])
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    if resources:
        steps = list(range(1, len(resources) + 1))
        cpu_vals = [float(r["cpu_percent"]) for r in resources]
        ram_vals = [float(r["ram_percent"]) for r in resources]
        rss_vals = [float(r["process_rss_mb"]) for r in resources]
        ax.plot(steps, cpu_vals, marker="o", label="CPU %")
        ax.plot(steps, ram_vals, marker="s", label="System RAM %")
        gpu_utils = [
            float(r["gpu_utilization_percent"])
            for r in resources
            if r.get("gpu_utilization_percent") is not None
        ]
        if len(gpu_utils) == len(steps):
            ax.plot(steps, gpu_utils, marker="^", label="GPU %")

        ax.set_xlabel("Sample Index")
        ax.set_ylabel("Percent (%)")
        last_res = resources[-1]
        gpu_note = last_res.get("gpu_status", "Not available")
        if last_res.get("gpu_utilization_percent") is not None:
            gpu_mem = last_res.get("gpu_memory_used_mb")
            mem_txt = f", VRAM={gpu_mem:.0f} MB" if gpu_mem is not None else ""
            gpu_note = f"{gpu_note} (util={last_res['gpu_utilization_percent']:.1f}%{mem_txt})"
        ax.set_title(
            f"CPU, RAM & GPU Usage{tag}\nRSS(end)={rss_vals[-1]:.1f} MB | GPU: {gpu_note}",
            fontsize=9,
        )
        ax.legend(loc="best")
        ax.grid(True, linestyle="--", alpha=0.4)
    else:
        ax.text(0.5, 0.5, "No resource snapshots recorded", ha="center", va="center")
    plt.tight_layout()
    p2 = output_dir / "resources.png"
    plt.savefig(p2, dpi=150)
    plt.close(fig)
    generated.append(p2)

    trajectory = run_data.get("trajectory", [])
    fig, ax = plt.subplots(figsize=(9, 4.5))
    if trajectory:
        nodes = [f"{s['step_index']}. {s['node']}" for s in trajectory]
        durs = [float(s["duration_ms"]) for s in trajectory]
        colors = ["#16a34a" if s["status"] == "ok" else "#dc2626" for s in trajectory]
        y_pos = list(range(len(nodes)))
        bars = ax.barh(y_pos, durs, color=colors)
        ax.set_yticks(y_pos)
        ax.set_yticklabels(nodes, fontsize=8)
        ax.invert_yaxis()
        ax.set_xlabel("Duration (ms)")
        ax.set_title(f"Agent Trajectory{tag}")
        for bar, dur in zip(bars, durs, strict=True):
            ax.text(bar.get_width(), bar.get_y() + bar.get_height() / 2.0, f" {dur:.1f} ms", va="center", fontsize=7.5)
    else:
        ax.text(0.5, 0.5, "No trajectory recorded", ha="center", va="center")
    plt.tight_layout()
    p3 = output_dir / "trajectory.png"
    plt.savefig(p3, dpi=150)
    plt.close(fig)
    generated.append(p3)

    spans = _load_jsonl_for_trace(spans_path, str(run_data.get("trace_id", "")))
    fig, ax = plt.subplots(figsize=(9, 4.5))
    if spans:
        min_start = min(int(s["start_ns"]) for s in spans)
        names = [str(s["name"]) for s in spans]
        offsets = [(int(s["start_ns"]) - min_start) / 1e6 for s in spans]
        widths = [max(float(s["duration_ms"]), 0.2) for s in spans]
        durs = [float(s["duration_ms"]) for s in spans]
        y_pos = list(range(len(names)))
        ax.barh(y_pos, widths, left=offsets, color="#7c3aed")
        ax.set_yticks(y_pos)
        ax.set_yticklabels(names, fontsize=8)
        ax.invert_yaxis()
        ax.set_xlabel("Offset from Trace Start (ms)")
        ax.set_title(f"OpenTelemetry Trace Waterfall{tag}")
        for idx, (off, w, d) in enumerate(zip(offsets, widths, durs, strict=True)):
            ax.text(off + w, idx, f" {d:.1f} ms", va="center", fontsize=7.5)
    else:
        ax.text(0.5, 0.5, "No spans recorded", ha="center", va="center")
    plt.tight_layout()
    p4 = output_dir / "trace_waterfall.png"
    plt.savefig(p4, dpi=150)
    plt.close(fig)
    generated.append(p4)

    return generated


def format_observability_dashboard(
    *,
    run_data: dict[str, Any],
    spans_path: Path,
    events_path: Path,
    alerts_path: Path,
) -> str:
    trace_id = str(run_data.get("trace_id", ""))
    mode = "OFFLINE MOCK DEMO" if run_data.get("is_mock") else "LOCAL RUN"
    lines: list[str] = [
        f"=== OBSERVABILITY DASHBOARD ({mode}) ===",
        (
            f"Run ID: {run_data.get('run_id')} | Incident: {run_data.get('incident_id')} | "
            f"Trace ID: {trace_id}"
        ),
        (
            f"Verification: {run_data.get('verification_status')} | "
            f"Validation valid: {bool(run_data.get('validation_valid'))} | "
            f"Retries: {run_data.get('retry_count')} | Duration: {run_data.get('duration_ms')} ms"
        ),
        "",
        "[1] Model Calls (Token Usage & Latency):",
    ]
    calls = run_data.get("model_calls", [])
    if calls:
        for c in calls:
            pt = c.get("prompt_tokens")
            et = c.get("eval_tokens")
            tt = c.get("total_tokens")
            lines.append(
                f"  - {c['role']:12s} | {c['model_name']:24s} | "
                f"prompt={pt if pt is not None else 'N/A'} eval={et if et is not None else 'N/A'} "
                f"total={tt if tt is not None else 'N/A'} | latency={float(c['latency_ms']):.1f} ms"
            )
    else:
        lines.append("  (none)")

    lines.append("")
    lines.append("[2] Host Resource Snapshots (CPU / RAM / GPU):")
    resources = run_data.get("resources", [])
    if resources:
        for idx, r in enumerate(resources, start=1):
            gpu_u = r.get("gpu_utilization_percent")
            gpu_m = r.get("gpu_memory_used_mb")
            gpu_txt = (
                f"util={gpu_u}% mem={gpu_m} MB"
                if gpu_u is not None
                else str(r.get("gpu_status", "Not available"))
            )
            lines.append(
                f"  - step {idx}: CPU={r['cpu_percent']}% | "
                f"RAM={r['ram_used_mb']:.0f}/{r['ram_total_mb']:.0f} MB ({r['ram_percent']}%) | "
                f"RSS={r['process_rss_mb']:.1f} MB | DiskFree={r['disk_free_gb']:.1f} GB | GPU: {gpu_txt}"
            )
    else:
        lines.append("  (none)")

    spans = _load_jsonl_for_trace(spans_path, trace_id)
    lines.append("")
    lines.append(f"[3] OpenTelemetry Spans ({len(spans)}):")
    for s in spans:
        lines.append(
            f"  - {s['name']:22s} | span_id={s['span_id']} | "
            f"duration={s['duration_ms']} ms | status={s['status']}"
        )

    events = _load_jsonl_for_trace(events_path, trace_id)
    lines.append("")
    lines.append(f"[4] Structured Events ({len(events)}):")
    for ev in events:
        lines.append(
            f"  - {ev.get('timestamp_utc')} | {ev.get('level')} | "
            f"{ev.get('event')} | {json.dumps(ev.get('details', {}), ensure_ascii=False)}"
        )

    alerts = _load_jsonl_for_trace(alerts_path, trace_id)
    lines.append("")
    lines.append(f"[5] Alerts ({len(alerts)}):")
    if alerts:
        for al in alerts:
            lines.append(
                f"  - {al.get('timestamp_utc')} | {al.get('severity')} | "
                f"{al.get('code')}: {al.get('message')}"
            )
    else:
        lines.append("  (none)")

    return "\n".join(lines)


def export_observability_html(
    *,
    run_data: dict[str, Any],
    spans_path: Path,
    events_path: Path,
    alerts_path: Path,
    output_dir: Path,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    trace_id = str(run_data.get("trace_id", ""))
    is_mock = bool(run_data.get("is_mock"))
    mode_badge = "OFFLINE MOCK DEMO" if is_mock else "LIVE LOCAL RUN"

    calls = run_data.get("model_calls", [])
    resources = run_data.get("resources", [])
    spans = _load_jsonl_for_trace(spans_path, trace_id)
    events = _load_jsonl_for_trace(events_path, trace_id)
    alerts = _load_jsonl_for_trace(alerts_path, trace_id)

    def _td(val: Any) -> str:
        return f"<td>{html.escape(str(val))}</td>"

    calls_rows = "\n".join(
        "<tr>"
        + _td(c.get("role"))
        + _td(c.get("model_name"))
        + _td(c.get("prompt_tokens") if c.get("prompt_tokens") is not None else "N/A")
        + _td(c.get("eval_tokens") if c.get("eval_tokens") is not None else "N/A")
        + _td(c.get("total_tokens") if c.get("total_tokens") is not None else "N/A")
        + _td(f"{float(c.get('latency_ms', 0.0)):.1f}")
        + "</tr>"
        for c in calls
    ) or "<tr><td colspan='6'>No model calls</td></tr>"

    res_rows = "\n".join(
        "<tr>"
        + _td(idx)
        + _td(f"{r.get('cpu_percent')}%")
        + _td(f"{r.get('ram_used_mb'):.0f} / {r.get('ram_total_mb'):.0f} MB ({r.get('ram_percent')}%)")
        + _td(f"{r.get('process_rss_mb'):.1f} MB")
        + _td(f"{r.get('disk_free_gb'):.1f} GB")
        + _td(
            f"{r.get('gpu_utilization_percent')}% / {r.get('gpu_memory_used_mb')} MB"
            if r.get("gpu_utilization_percent") is not None
            else r.get("gpu_status", "Not available")
        )
        + "</tr>"
        for idx, r in enumerate(resources, start=1)
    ) or "<tr><td colspan='6'>No resource snapshots</td></tr>"

    span_rows = "\n".join(
        "<tr>"
        + _td(s.get("name"))
        + _td(s.get("span_id"))
        + _td(s.get("duration_ms"))
        + _td(s.get("status"))
        + "</tr>"
        for s in spans
    ) or "<tr><td colspan='4'>No spans recorded</td></tr>"

    event_rows = "\n".join(
        "<tr>"
        + _td(ev.get("timestamp_utc"))
        + _td(ev.get("level"))
        + _td(ev.get("event"))
        + _td(json.dumps(ev.get("details", {}), ensure_ascii=False))
        + "</tr>"
        for ev in events
    ) or "<tr><td colspan='4'>No events recorded</td></tr>"

    alert_rows = "\n".join(
        "<tr>"
        + _td(al.get("timestamp_utc"))
        + _td(al.get("severity"))
        + _td(al.get("code"))
        + _td(al.get("message"))
        + "</tr>"
        for al in alerts
    ) or "<tr><td colspan='4'>No alerts triggered</td></tr>"

    badge_bg = "#fef3c7" if is_mock else "#dcfce7"
    badge_fg = "#92400e" if is_mock else "#166534"

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Incident Analyst Observability Dashboard ({html.escape(mode_badge)})</title>
<style>
  body {{
    font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    margin: 24px; background: #f8fafc; color: #0f172a;
  }}
  h1, h2 {{ margin: 0 0 12px; }}
  .meta {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px 18px; margin-bottom: 20px; }}
  .badge {{
    display: inline-block; padding: 3px 8px; border-radius: 4px;
    font-weight: 600; font-size: 12px; background: {badge_bg}; color: {badge_fg};
  }}
  .grid {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr));
    gap: 16px; margin-bottom: 24px;
  }}
  .card {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; }}
  .card img {{ width: 100%; height: auto; display: block; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; margin-bottom: 20px; font-size: 13px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 7px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #e2e8f0; }}
</style>
</head>
<body>
  <h1>Incident Analyst — Local Observability Dashboard <span class="badge">{html.escape(mode_badge)}</span></h1>
  <div class="meta">
    <strong>Run ID:</strong> {html.escape(str(run_data.get('run_id')))} |
    <strong>Incident:</strong> {html.escape(str(run_data.get('incident_id')))} |
    <strong>Trace ID:</strong> <code>{html.escape(trace_id)}</code><br/>
    <strong>Verification:</strong> {html.escape(str(run_data.get('verification_status')))} |
    <strong>Validation Valid:</strong> {html.escape(str(bool(run_data.get('validation_valid'))))} |
    <strong>Retries:</strong> {html.escape(str(run_data.get('retry_count')))} |
    <strong>Total Duration:</strong> {html.escape(str(run_data.get('duration_ms')))} ms
  </div>

  <div class="grid">
    <div class="card">
      <h3>Token Usage &amp; Latency</h3>
      <img src="token_latency.png" alt="Token Usage and Latency"/>
    </div>
    <div class="card">
      <h3>CPU, RAM &amp; GPU Usage</h3>
      <img src="resources.png" alt="CPU RAM GPU Usage"/>
    </div>
    <div class="card">
      <h3>Agent Trajectory</h3>
      <img src="trajectory.png" alt="Agent Trajectory"/>
    </div>
    <div class="card">
      <h3>OpenTelemetry Trace Waterfall</h3>
      <img src="trace_waterfall.png" alt="Trace Waterfall"/>
    </div>
  </div>

  <h2>Model Calls (Token Usage &amp; Latency)</h2>
  <table>
    <thead>
      <tr>
        <th>Role</th><th>Model</th><th>Prompt Tokens</th>
        <th>Eval Tokens</th><th>Total Tokens</th><th>Latency (ms)</th>
      </tr>
    </thead>
    <tbody>{calls_rows}</tbody>
  </table>

  <h2>Host Resource Snapshots (CPU / RAM / Disk / GPU)</h2>
  <table>
    <thead><tr><th>Step</th><th>CPU</th><th>RAM</th><th>Process RSS</th><th>Disk Free</th><th>GPU</th></tr></thead>
    <tbody>{res_rows}</tbody>
  </table>

  <h2>OpenTelemetry Spans</h2>
  <table>
    <thead><tr><th>Span Name</th><th>Span ID</th><th>Duration (ms)</th><th>Status</th></tr></thead>
    <tbody>{span_rows}</tbody>
  </table>

  <h2>Structured Logs</h2>
  <table>
    <thead><tr><th>Timestamp (UTC)</th><th>Level</th><th>Event</th><th>Details</th></tr></thead>
    <tbody>{event_rows}</tbody>
  </table>

  <h2>Alerts</h2>
  <table>
    <thead><tr><th>Timestamp (UTC)</th><th>Severity</th><th>Code</th><th>Message</th></tr></thead>
    <tbody>{alert_rows}</tbody>
  </table>
</body>
</html>
"""
    html_path = output_dir / "observability_dashboard.html"
    html_path.write_text(doc, encoding="utf-8")
    return html_path

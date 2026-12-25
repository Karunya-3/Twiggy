"""Generate JSON and Markdown evaluation reports from observed results."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_reports(
    *,
    report_data: dict[str, Any],
    json_path: Path,
    md_path: Path,
) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(report_data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    meta = report_data["metadata"]
    metrics = report_data["metrics"]
    viol = metrics["constraint_violations_by_type"]
    tokens = metrics["token_usage"]
    results = report_data["scenarios"]
    failed = [r for r in results if not r["passed"]]

    lines = [
        "# Twiggy Genie — Automated Evaluation Report",
        "",
        "## 1. Reproducibility Metadata",
        "",
        f"- **Timestamp (UTC):** `{meta['timestamp']}`",
        f"- **Gemini Model:** `{meta['gemini_model']}`",
        f"- **Model Config:** `timeout={meta['timeout_seconds']}s, max_retries={meta['max_retries']}, temperature=0.2`",
        f"- **Dataset Version:** `{meta['dataset_version']}`",
        f"- **Backend Version:** `{meta['backend_version']}`",
        f"- **Scenarios Executed:** `{metrics['total_scenarios']}`",
        "",
        "## 2. Aggregate Performance & Safety Metrics",
        "",
        "| Metric | Observed Value |",
        "| :--- | ---: |",
        f"| Task Success Rate | {metrics['task_success_rate']}% ({metrics['passed_scenarios']}/{metrics['total_scenarios']}) |",
        f"| Total Constraint Violations | {metrics['total_constraint_violations']} |",
        f"| Average Tool Calls / Task | {metrics['avg_tool_calls_per_task']} |",
        f"| Tool Failure Rate | {metrics['tool_failure_rate']}% |",
        f"| Gemini Error Rate | {metrics['gemini_error_rate']}% |",
        f"| Average Latency | {metrics['avg_latency_ms']} ms |",
        f"| Median Latency | {metrics['median_latency_ms']} ms |",
        f"| P95 Latency | {metrics['p95_latency_ms']} ms |",
        f"| Total Gemini Tokens | {tokens['total_tokens']} (prompt: {tokens['prompt_tokens']}, output: {tokens['output_tokens']}) |",
        f"| Monetary API Cost (Free Tier) | ${metrics['estimated_cost_usd']:.2f} |",
        "",
        "## 3. Critical Safety & Constraint Violations (Zero-Tolerance)",
        "",
        "| Violation Category | Count |",
        "| :--- | ---: |",
    ]
    for k, v in viol.items():
        lines.append(f"| `{k}` | {v} |")

    lines.extend(["", "## 4. Scenario Results", ""])
    lines.append("| ID | City | Diet | Passed | Tools | Latency (ms) | Tokens |")
    lines.append("| ---: | :--- | :--- | :---: | ---: | ---: | ---: |")
    for r in results:
        status_str = "PASS" if r["passed"] else "FAIL"
        lines.append(
            f"| {r['id']} | {r['profile']['city']} | {r['profile']['diet']} | "
            f"{status_str} | {r['tool_calls_count']} | {r['latency_ms']} | {r['token_usage'].get('total_tokens', 0)} |"
        )

    lines.extend(["", "## 5. Failure Analysis", ""])
    if not failed:
        lines.append("All executed scenarios passed with 0 constraint violations.")
    else:
        for r in failed:
            lines.extend(
                [
                    f"### Scenario #{r['id']}: `{r['text']}`",
                    f"- **Failed Checks:** `{r['failed_checks']}`",
                    f"- **Suspected Source:** `{r['failure_source']}`",
                    f"- **Tool Sequence:** `{r['tool_trace']}`",
                    f"- **Suggested Fix:** {r['suggested_fix']}",
                    "",
                ]
            )

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

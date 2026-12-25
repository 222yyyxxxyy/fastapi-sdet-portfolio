"""把诊断结果渲染为 GitHub Actions 步骤摘要可用的 Markdown。"""

import re


CHANGE_LABELS = {
    "new_failures": "新增失败",
    "persistent_failures": "持续失败",
    "recovered": "恢复",
    "added": "新增用例",
    "removed": "移除或缺失用例",
}
EVIDENCE_LABELS = {"screenshot": "截图", "trace": "Trace", "server_log": "应用日志"}


def code(value: str) -> str:
    value = " ".join(value.splitlines())
    fence = "`" * (max(map(len, re.findall(r"`+", value)), default=0) + 1)
    return f"{fence} {value} {fence}" if fence != "`" else f"`{value}`"


def counts_line(label: str, counts: dict) -> str:
    return (
        f"- {label}共 {counts['total']} 条，通过 {counts['passed']}，"
        f"失败 {counts['failed']}，错误 {counts['error']}，跳过 {counts['skipped']}。"
    )


def make_summary(result: dict) -> str:
    lines = ["## 回归增量摘要", "", counts_line("本次", result["current"]["counts"])]
    changes = result["changes"]
    if changes is None:
        lines.append("- 无可比基线，本轮只统计执行结果。")
    else:
        for key in ("new_failures", "persistent_failures", "recovered"):
            entries = changes[key]
            preview = "、".join(code(entry) for entry in entries[:3])
            if len(entries) > 3:
                preview += " 等，完整清单见 qa-diagnostics 的 triage.json"
            lines.append(f"- **{CHANGE_LABELS[key]} {len(entries)}**" + (f" · {preview}" if preview else ""))
    lines.extend(
        f"- {code(warning)}" for warning in result["warnings"]
    )
    return "\n".join(lines) + "\n"


def make_markdown(result: dict) -> str:
    current = result["current"]
    baseline = result["baseline"]
    lines = ["# CI 测试失败诊断", "", counts_line("本次", current["counts"])]
    lines.append("- 本次报告 " + "、".join(map(code, current["reports"])))
    if baseline is None:
        lines.extend(("", "首次分析（无基线），仅展示本轮摘要。"))
    else:
        lines.append(counts_line("上次", baseline["counts"]))
        lines.append("- 上次报告 " + "、".join(map(code, baseline["reports"])))

    if result["warnings"]:
        lines.extend(("", "## 警告", ""))
        lines.extend(f"- {code(message)}" for message in result["warnings"])

    changes = result["changes"]
    if changes is not None:
        lines.extend(("", "## 状态变化", ""))
        for key, label in CHANGE_LABELS.items():
            entries = changes[key]
            lines.append(f"- {label} {len(entries)} 条")
            lines.extend(f"  - {code(identifier)}" for identifier in entries)

    if current["skipped"]:
        lines.extend(("", "## 本次跳过", ""))
        lines.extend(f"- {code(identifier)}" for identifier in current["skipped"])

    failures = [case for case in current["cases"] if "hint" in case]
    if failures:
        lines.extend(("", "## 失败排查线索", ""))
        for case in failures:
            hint = case["hint"]
            status = "错误" if case["status"] == "error" else "失败"
            lines.append(f"- {code(case['id'])}（{status} / {hint['category']}）{code(hint['message'])}")
            lines.extend(
                f"  - {EVIDENCE_LABELS[item['kind']]} {code(item['path'])}"
                for item in case["evidence"]
            )

    linked_paths = {item["path"] for case in failures for item in case["evidence"]}
    other_evidence = [item for item in current["evidence"] if item["path"] not in linked_paths]
    if other_evidence:
        lines.extend(("", "## 本轮证据文件", ""))
        lines.extend(
            f"- {EVIDENCE_LABELS[item['kind']]} {code(item['path'])}"
            for item in other_evidence
        )
    return "\n".join(lines) + "\n"

"""比较两轮用例状态并从失败信息中提取排查线索。"""

import re
from collections import Counter
from pathlib import Path

from .reports import FAILURE_STATUSES, Case, Evidence, RunReport, Status, display_path, load_run


FAILURE_RULES = (
    ("环境", re.compile(
        r"connection refused|connectionrefusederror|winerror\s*10061|"
        r"could not connect to server|connection to server[^\n]*failed|"
        r"(?:psycopg\w*|sqlalchemy)(?:\.\w+)*\.(?:operationalerror|interfaceerror)|"
        r"database [^\n]*(?:does not exist|unavailable|is starting up)|"
        r"password authentication failed|"
        r"browser(?:type)?[. ]launch|failed to launch (?:the )?browser|"
        r"executable doesn't exist|playwright install|target page, context or browser has been closed|"
        r"连接被拒绝|数据库连接失败|浏览器启动失败", re.I,
    )),
    ("断言", re.compile(r"\bAssertionError\b|^\s*(?:E\s+)?assert\b|断言失败", re.I | re.M)),
    ("超时", re.compile(
        r"\b\w*Timeout(?:Error|Exception)?\b(?=\s*:|\s*$)|"
        r"\btimed out\b|\btimeout\s+\S+\s+exceeded\b|"
        r"\bdeadline exceeded\b|超时", re.I | re.M,
    )),
)


def failure_hint(case: Case) -> dict:
    summary = next((line.strip() for line in case.message.splitlines() if line.strip()), "")
    for text in (case.exception_type, summary, case.details, case.message):
        for label, pattern in FAILURE_RULES:
            if match := pattern.search(text):
                return {"category": label, "message": (summary or match.group())[:300]}
    last_detail = next((line.strip() for line in reversed(case.details.splitlines()) if line.strip()), "")
    message = summary or case.exception_type or last_detail or "报告未提供失败信息"
    return {"category": "未知", "message": message[:300]}


def evidence_data(evidence: tuple[Evidence, ...]) -> list[dict]:
    return [{"kind": item.kind, "path": display_path(item.path)} for item in evidence]


def describe_run(run: RunReport) -> dict:
    counts = Counter(case.status for case in run.cases.values())
    return {
        "reports": [display_path(path) for path in run.paths],
        "counts": {"total": len(run.cases), **{status.value: counts[status] for status in Status}},
        "skipped": [identifier for identifier, case in run.cases.items() if case.status == Status.SKIPPED],
        "evidence": evidence_data(run.evidence),
    }


def compare(current: RunReport, previous: RunReport, warnings: list[str]) -> dict:
    added = current.cases.keys() - previous.cases.keys()
    removed = previous.cases.keys() - current.cases.keys()
    if added or removed:
        warnings.append(
            f"用例范围不同：本次 {len(current.cases)} 条，上次 {len(previous.cases)} 条。"
            f"新增 {len(added)} 条，移除或缺失 {len(removed)} 条。"
            "改名也会按新增与移除显示，缺失用例不计为恢复。"
        )
    if current.scopes and previous.scopes and current.scopes != previous.scopes:
        current_scope = "、".join(f"{env}/{suite}" for env, suite in sorted(current.scopes))
        previous_scope = "、".join(f"{env}/{suite}" for env, suite in sorted(previous.scopes))
        warnings.append(f"运行环境或套件不同：本次 {current_scope}，上次 {previous_scope}。")
    failing = {item for item, case in current.cases.items() if case.status in FAILURE_STATUSES}
    previously_failing = {
        item for item, case in previous.cases.items() if case.status in FAILURE_STATUSES
    }
    return {
        "new_failures": sorted(failing - previously_failing),
        "persistent_failures": sorted(failing & previously_failing),
        "recovered": sorted(
            item for item in previously_failing & current.cases.keys()
            if current.cases[item].status == Status.PASSED
        ),
        "added": sorted(added),
        "removed": sorted(removed),
    }


def analyze(current_inputs: list[Path], baseline_inputs: list[Path] | None) -> dict:
    current = load_run(current_inputs)
    baseline = load_run(baseline_inputs) if baseline_inputs is not None else None
    warnings = [f"本次报告：{message}" for message in current.warnings]
    changes = None
    if baseline is not None:
        warnings.extend(f"上次报告：{message}" for message in baseline.warnings)
        changes = compare(current, baseline, warnings)

    cases = []
    for case in current.cases.values():
        item = {
            "id": case.identifier,
            "status": case.status.value,
            "report": display_path(case.report),
            "evidence": evidence_data(case.evidence),
        }
        if case.status in FAILURE_STATUSES:
            item["hint"] = failure_hint(case)
        cases.append(item)
    return {
        "current": {**describe_run(current), "cases": cases},
        "baseline": describe_run(baseline) if baseline is not None else None,
        "changes": changes,
        "warnings": warnings,
    }

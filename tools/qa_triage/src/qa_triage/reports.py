"""读取 JUnit 报告，并按项目约定查找证据。"""

import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path


class ReportError(ValueError):
    """输入无法作为一轮报告读取。"""


class Status(StrEnum):
    PASSED = "passed"
    SKIPPED = "skipped"
    FAILED = "failed"
    ERROR = "error"


STATUS_PRIORITY = (Status.ERROR, Status.FAILED, Status.SKIPPED, Status.PASSED)
FAILURE_STATUSES = {Status.ERROR, Status.FAILED}
EVIDENCE_PROPERTIES = {
    "playwright_screenshot": "screenshot",
    "playwright_trace": "trace",
}
RUN_DIRECTORY = re.compile(r"\d{8}T\d{9}-(local|ci)-([a-z0-9-]+)")


@dataclass(frozen=True, order=True)
class Evidence:
    kind: str
    path: Path


@dataclass(frozen=True)
class Case:
    identifier: str
    status: Status
    report: Path
    message: str
    exception_type: str
    details: str
    evidence: tuple[Evidence, ...]


@dataclass(frozen=True)
class RunReport:
    paths: tuple[Path, ...]
    cases: dict[str, Case]
    evidence: tuple[Evidence, ...]
    warnings: list[str]

    @property
    def scopes(self) -> set[tuple[str, str]]:
        return {
            match.groups()
            for path in self.paths
            if (match := RUN_DIRECTORY.fullmatch(path.parent.name))
        }


def display_path(path: Path) -> str:
    cwd = Path.cwd()
    return (path.relative_to(cwd) if path.is_relative_to(cwd) else path).as_posix()


def report_paths(inputs: Iterable[Path], warnings: list[str]) -> tuple[Path, ...]:
    paths = set()
    for entry in inputs:
        if entry.is_dir():
            candidates = sorted(
                path for path in entry.iterdir()
                if path.is_file() and path.suffix.lower() == ".xml"
            )
            if not candidates:
                raise ReportError(f"目录没有 XML 报告：{entry}")
        elif entry.is_file():
            candidates = [entry]
        else:
            raise ReportError(f"报告路径不存在或无法读取：{entry}")
        for candidate in candidates:
            resolved = candidate.resolve()
            if resolved in paths:
                warnings.append(f"报告路径重复，已只读取一次：{display_path(resolved)}")
            paths.add(resolved)
    return tuple(sorted(paths))


def tag(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def property_evidence(element: ET.Element, run_dir: Path) -> tuple[Evidence, ...]:
    evidence = set()
    playwright_dir = run_dir / "playwright"
    for properties in element:
        if tag(properties) != "properties":
            continue
        for prop in properties:
            kind = EVIDENCE_PROPERTIES.get(prop.get("name"))
            value = prop.get("value", prop.text or "").strip()
            if tag(prop) != "property" or not kind or not value:
                continue
            path = Path(value.replace("\\", "/"))
            candidates = [run_dir / path, path]
            directory = (run_dir.name, "playwright")
            for index in range(len(path.parts) - 2):
                if path.parts[index:index + 2] == directory:
                    candidates.append(run_dir.joinpath(*path.parts[index + 1:]))
            for candidate in candidates:
                try:
                    resolved = candidate.resolve()
                    if resolved.is_relative_to(playwright_dir) and resolved.is_file():
                        evidence.add(Evidence(kind, resolved))
                        break
                except (OSError, ValueError, RuntimeError):
                    # 证据属性可能来自其他机器，仍可汇总本轮已有文件。
                    continue
    return tuple(sorted(evidence))


def run_evidence(run_dir: Path) -> set[Evidence]:
    found = set()
    server_log = run_dir / "server.log"
    if server_log.is_file() and server_log.resolve().is_relative_to(run_dir):
        found.add(Evidence("server_log", server_log.resolve()))
    playwright_dir = run_dir / "playwright"
    for pattern, kind in (("*.png", "screenshot"), ("trace.zip", "trace")):
        found.update(
            Evidence(kind, path.resolve())
            for path in playwright_dir.rglob(pattern)
            if path.is_file() and path.resolve().is_relative_to(playwright_dir)
        )
    return found


def read_cases(path: Path, warnings: list[str]) -> list[Case]:
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, LookupError, ValueError) as exc:
        raise ReportError(f"XML 格式错误：{display_path(path)}（{exc}）") from exc
    if tag(root) not in {"testsuite", "testsuites"}:
        raise ReportError(f"JUnit 根元素应为 testsuite 或 testsuites：{display_path(path)}")

    cases = []
    statuses = {"error": Status.ERROR, "failure": Status.FAILED, "skipped": Status.SKIPPED}
    for element in root.iter():
        if tag(element) != "testcase":
            continue
        name = element.get("name")
        if not name or not name.strip():
            raise ReportError(f"第 {len(cases) + 1} 条 testcase 缺少 name：{display_path(path)}")
        classname = element.get("classname", "")
        if not classname:
            warnings.append(f"{display_path(path)} 中的 {name} 缺少 classname，按 ::{name} 记录。")
        outcomes = [(statuses[tag(child)], child) for child in element if tag(child) in statuses]
        status, outcome = min(
            outcomes, key=lambda result: STATUS_PRIORITY.index(result[0]),
            default=(Status.PASSED, None),
        )
        cases.append(Case(
            identifier=f"{classname}::{name}",
            status=status,
            report=path,
            message=outcome.get("message", "") if outcome is not None else "",
            exception_type=outcome.get("type", "") if outcome is not None else "",
            details="".join(outcome.itertext()) if outcome is not None else "",
            evidence=property_evidence(element, path.parent),
        ))
    if not cases:
        warnings.append(f"空报告：{display_path(path)} 没有 testcase，汇总计 0 条。")
    return cases


def load_run(inputs: Iterable[Path]) -> RunReport:
    warnings: list[str] = []
    paths = report_paths(inputs, warnings)
    by_id: dict[str, list[Case]] = defaultdict(list)
    for path in paths:
        for case in read_cases(path, warnings):
            by_id[case.identifier].append(case)

    cases = {}
    for identifier, entries in sorted(by_id.items()):
        selected = min(entries, key=lambda case: STATUS_PRIORITY.index(case.status))
        if len(entries) > 1:
            statuses = "、".join(sorted({case.status for case in entries}))
            sources = "、".join(sorted({display_path(case.report) for case in entries}))
            conflict = "，结果冲突" if len({case.status for case in entries}) > 1 else ""
            warnings.append(
                f"重复用例{conflict}：{identifier} 出现 {len(entries)} 次"
                f"（{statuses}，报告 {sources}），按 {selected.status} 计 1 条。"
            )
            selected = replace(
                selected,
                evidence=tuple(sorted({item for case in entries for item in case.evidence})),
            )
        cases[identifier] = selected
    evidence = {item for parent in {path.parent for path in paths} for item in run_evidence(parent)}
    return RunReport(paths, cases, tuple(sorted(evidence)), warnings)

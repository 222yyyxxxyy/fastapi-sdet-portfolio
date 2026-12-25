"""生成供 CI 上传的回归诊断，并校验所下载基线的可比性。"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from qa_triage.analysis import failure_hint
from qa_triage.reports import load_run, read_cases, tag


REPORTS = ("api.xml", "ui.xml")
CONFIG_FILES = ("pytest.ini", "requirements-qa.txt", "environment.yml", ".github/workflows/qa.yml")
CASE_ID = re.compile(r"qa_tests\.test_(api|ui|drill)::test_[a-z0-9_]+(?:\[[a-z0-9_-]+\])?")
FAILURE_MESSAGES = {"环境": "连接被拒绝或测试环境异常", "断言": "断言失败", "超时": "超时"}
ACCESS = re.compile(r'INFO:\s+127\.0\.0\.1:\d+ - "(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS) '
                    r'([^ ?"]+)(?:\?[^ "]*)? HTTP/1\.[01]" ([1-5]\d\d)(?:\s|$)')
ROUTES = re.compile(r"/(?:login|items|docs|api/v1/(?:login/access-token|utils/health-check/|"
                    r"users/(?:signup|me)|items/(?:[0-9a-f-]{36})?))?")
TRACE_MEMBER = re.compile(r"(?:\d+-)?trace\.trace|trace-\d+\.trace")
TRACE_METHODS = {
    "newPage", "goto", "reload", "fill", "click", "expect", "press", "selectOption",
    "waitForSelector", "waitForURL", "setInputFiles", "close", "screenshot",
}


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def stage_junit(source: Path, destination: Path) -> None:
    original = ET.parse(source).getroot()
    cases = iter(read_cases(source, []))
    tests = ET.Element("testsuite", name=source.stem)
    statuses = Counter()
    for index, element in enumerate((node for node in original.iter() if tag(node) == "testcase"), 1):
        case = next(cases)
        if CASE_ID.fullmatch(case.identifier):
            classname, name = case.identifier.split("::", 1)
        else:
            # pytest uses a different identifier format for collection errors.
            classname, name = "qa_ci.redacted", f"{source.stem}_{index}"
        attributes = {"classname": classname, "name": name}
        if re.fullmatch(r"\d{1,6}(?:\.\d{1,9})?", element.get("time", "")):
            attributes["time"] = element.get("time")
        result = ET.SubElement(tests, "testcase", attributes)
        statuses[case.status] += 1
        if case.status in {"failed", "error"}:
            label = failure_hint(case)["category"]
            ET.SubElement(result, "failure" if case.status == "failed" else "error",
                          message=FAILURE_MESSAGES.get(label, "测试执行异常"))
        elif case.status == "skipped":
            ET.SubElement(result, "skipped")
    tests.attrib.update(tests=str(sum(statuses.values())), failures=str(statuses["failed"]),
                        errors=str(statuses["error"]), skipped=str(statuses["skipped"]))
    ET.ElementTree(tests).write(destination, encoding="utf-8", xml_declaration=True)


def stage_log(source: Path, destination: Path) -> None:
    omitted = 0
    kept = []
    for line in source.read_text(encoding="utf-8", errors="replace").splitlines():
        match = ACCESS.fullmatch(line)
        if match:
            method, route, status = match.groups()
            if not ROUTES.fullmatch(route):
                route = "/[redacted]"
            elif re.fullmatch(r"/api/v1/items/[0-9a-f-]{36}", route):
                route = "/api/v1/items/{id}"
            kept.append(f"{method} {route} {status}")
        else:
            omitted += 1
    destination.write_text(
        "\n".join([f"服务访问日志，省略 {omitted} 行", *kept, ""]), encoding="utf-8"
    )


def safe_trace_data(lines: list[bytes]):
    pending = {}
    for line in lines:
        event = json.loads(line)
        match event.get("type"):
            case "context-options":
                yield {
                    "type": "context-options", "version": event["version"],
                    "origin": "library", "browserName": "chromium",
                    "monotonicTime": event["monotonicTime"], "wallTime": event["wallTime"],
                    "options": {}, "sdkLanguage": "python",
                }
            case "before":
                name = event.get("method")
                action = name if name in TRACE_METHODS else "browserAction"
                pending[event["callId"]] = f"call@{len(pending) + 1}"
                yield {"type": "before", "callId": pending[event["callId"]],
                       "startTime": event["startTime"], "method": action, "class": "Browser",
                       "title": action, "params": {}}
            case "after" if event["callId"] in pending:
                result = {"type": "after", "callId": pending[event["callId"]],
                          "endTime": event["endTime"]}
                if event.get("error"):
                    result["error"] = {"name": "Error", "message": "Action failed"}
                yield result


def stage_trace(source: Path, destination: Path) -> None:
    with ZipFile(source) as original:
        members = [name for name in original.namelist() if TRACE_MEMBER.fullmatch(name)]
        if not members:
            raise ValueError("trace 没有可识别的动作成员")
        with ZipFile(destination, "w") as sanitized:
            for index, name in enumerate(members):
                events = list(safe_trace_data(original.read(name).splitlines()))
                for event in events:
                    for key in {"version", "monotonicTime", "wallTime", "startTime", "endTime"} & event.keys():
                        if type(event[key]) not in {float, int}:
                            raise ValueError("trace 含无效时间或版本")
                prefix = f"{index}-trace" if len(members) > 1 else "trace"
                sanitized.writestr(f"{prefix}.trace", "".join(json.dumps(event) + "\n" for event in events))
                sanitized.writestr(f"{prefix}.network", "")


def stage_artifacts(raw: Path, publish: Path) -> tuple[list[Path], list[str]]:
    publish.mkdir(parents=True)
    current = []
    errors = []
    for name in REPORTS:
        source = raw / name
        if source.is_file():
            try:
                stage_junit(source, publish / name)
                current.append(publish / name)
            except (ET.ParseError, ValueError, OSError) as exc:
                errors.append(f"{name} 无法处理（{type(exc).__name__}）")
    if (raw / "server.log").is_file():
        stage_log(raw / "server.log", publish / "server.log")
    browser = raw / "playwright"
    folders = sorted({path.parent for name in ("layout.png", "trace.zip")
                      for path in browser.rglob(name) if path.is_file()})
    for index, folder in enumerate(folders, 1):
        target = publish / "playwright" / f"failure-{index:02d}"
        target.mkdir(parents=True)
        if (folder / "layout.png").is_file():
            shutil.copyfile(folder / "layout.png", target / "layout.png")
        if (folder / "trace.zip").is_file():
            try:
                stage_trace(folder / "trace.zip", target / "trace.zip")
            except (BadZipFile, OSError, ValueError, KeyError, TypeError) as exc:
                (target / "trace.zip").unlink(missing_ok=True)
                errors.append(f"trace {index} 无法处理（{type(exc).__name__}）")
    return current, errors


def config_key() -> str:
    digest = hashlib.sha256()
    for filename in CONFIG_FILES:
        digest.update(filename.encode())
        digest.update(Path(filename).read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def full_run(raw: Path, reports: list[Path]) -> bool:
    def finished(name):
        status = raw / (Path(name).stem + ".exit")
        return status.is_file() and status.read_text(encoding="utf-8").strip() in {"0", "1"}

    return tuple(path.name for path in reports) == REPORTS and all(finished(name) for name in REPORTS)


def comparable_baseline(history: Path, current: list[Path]) -> list[Path]:
    try:
        if json.loads((history / "config.json").read_text(encoding="utf-8")) != {"config": config_key()}:
            return []
        baseline = [history / path.name for path in current]
        # Re-validate the downloaded JUnit before including it in a public diagnosis.
        for new, old in zip(current, baseline, strict=True):
            current_cases = load_run([new]).cases
            old_cases = load_run([old]).cases
            if (not current_cases or current_cases.keys() != old_cases.keys()
                    or any(case.status in {"failed", "error"} for case in old_cases.values())):
                return []
        return baseline
    except (OSError, ValueError):
        return []


def diagnose(raw: Path, publish: Path, history: Path) -> int:
    current, errors = stage_artifacts(raw, publish)
    markdown, output = publish / "triage.md", publish / "triage.json"
    if not current:
        message = "未生成可分析的 JUnit 报告，请检查构建、服务启动与 pytest 步骤。"
        markdown.write_text(f"## 回归诊断\n\n{message}\n", encoding="utf-8")
        write_json(output, {"current": None, "baseline": None, "message": message})
        return 2
    baseline = comparable_baseline(history, current) if full_run(raw, current) else []
    command = ["qa-triage", "--current", *map(str, current),
               "--markdown", str(markdown), "--json", str(output)]
    if baseline:
        command += ["--baseline", *map(str, baseline)]
    code = subprocess.call(command)
    if code:
        return code
    if errors:
        with markdown.open("a", encoding="utf-8") as stream:
            stream.write("\n## 产物收集问题\n\n" + "\n".join(f"- {error}" for error in errors) + "\n")
    return 2 if errors else 0


def collect_baseline(publish: Path, destination: Path) -> int:
    if any(not (publish / name).is_file() for name in REPORTS):
        return 2
    destination.mkdir(parents=True)
    for name in REPORTS:
        shutil.copyfile(publish / name, destination / name)
    write_json(destination / "config.json", {"config": config_key()})
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    triage = commands.add_parser("triage")
    for name in ("raw", "publish", "history"):
        triage.add_argument(name, type=Path)
    baseline = commands.add_parser("baseline")
    for name in ("publish", "destination"):
        baseline.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.command == "triage":
        return diagnose(args.raw, args.publish, args.history)
    return collect_baseline(args.publish, args.destination)


if __name__ == "__main__":
    raise SystemExit(main())

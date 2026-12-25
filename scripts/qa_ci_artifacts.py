"""生成供 CI 上传的回归诊断，并校验所下载基线的可比性。"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from qa_triage.analysis import failure_hint
from qa_triage.reports import load_run, read_cases, tag


REPORTS = ("api.xml", "ui.xml")
ALLURE_CATEGORIES = Path("qa_tests/allure_categories.json")
CONFIG_FILES = ("pytest.ini", "requirements-qa.txt", "environment.yml", ".github/workflows/qa.yml",
                ALLURE_CATEGORIES.as_posix())
PARAMETER_ID = (r"(?:missing|empty|(?:over-)?max-(?:title|description)-(?:create|update)|"
                r"first-page|offset-page|partial-last-page|out-of-range|chromium)")
TEST_NAME = rf"test_[a-z0-9_]{{1,100}}(?:\[{PARAMETER_ID}\])?"
CASE_ID = re.compile(rf"qa_tests\.test_(api|ui|drill)::{TEST_NAME}")
FAILURE_MESSAGES = {"环境": "连接被拒绝或测试环境异常", "断言": "断言失败", "超时": "超时"}
ACCESS = re.compile(r'INFO:\s+127\.0\.0\.1:\d+ - "(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS) '
                    r'([^ ?"]+)(?:\?[^ "]*)? HTTP/1\.[01]" ([1-5]\d\d)(?: [^\r\n]*)?')
ROUTES = re.compile(r"/(?:login|items|docs|api/v1/(?:login/access-token|utils/health-check/|"
                    r"users/(?:signup|me)|items/(?:[0-9a-f-]{36})?))?")
TRACE_MEMBER = re.compile(r"(?:\d+-)?trace\.trace|trace-\d+\.trace")
TRACE_METHODS = {
    "newPage", "goto", "reload", "fill", "click", "expect", "press", "selectOption",
    "waitForSelector", "waitForURL", "setInputFiles", "close", "screenshot",
}
UUID = r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"
ALLURE_JSON = re.compile(rf"({UUID})-(result|container)\.json")
ALLURE_ATTACHMENT = re.compile(rf"{UUID}-attachment\.(png|txt|log|zip)")
ALLURE_STATUSES = {"passed", "failed", "broken", "skipped", "unknown"}
ALLURE_LABELS = {
    "feature": {"API 与数据库回归", "浏览器回归", "故障演练"},
    "story": {"认证与权限", "条目持久化", "输入校验", "分页与数据隔离", "登录与会话", "条目操作", "浏览器断言与证据"},
    "tag": {"api", "ui", "drill"}, "parentSuite": {"qa_tests"},
    "suite": {"test_api", "test_ui", "test_drill"}, "framework": {"pytest"}, "language": {"cpython3"},
    "package": {"qa_tests.test_api", "qa_tests.test_ui", "qa_tests.test_drill"},
}
ALLURE_PARAMETERS = {
    "browser_name": {"'chromium'"}, "method": {"'POST'", "'PUT'"},
    "field": {"'title'", "'description'"}, "length": {"255", "256"},
    "skip": {"0", "1", "2", "4"}, "limit": {"2"}, "expected_size": {"0", "1", "2"},
    "payload": {"{}", "{'title': ''}"},
}
ALLURE_ENVIRONMENT = {
    "Python": r"3\.\d{1,2}\.\d{1,3}", "OS": r"Linux|Windows",
    "BaseURL": r"http://127\.0\.0\.1:8031", "Suite": r"regression|drill",
}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def write_json(path: Path, data: dict | list) -> None:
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
    buffer = BytesIO()
    with ZipFile(source) as original:
        members = [name for name in original.namelist() if TRACE_MEMBER.fullmatch(name)]
        if not members:
            raise ValueError("trace 没有可识别的动作成员")
        with ZipFile(buffer, "w") as sanitized:
            for index, name in enumerate(members):
                events = list(safe_trace_data(original.read(name).splitlines()))
                for event in events:
                    for key in {"version", "monotonicTime", "wallTime", "startTime", "endTime"} & event.keys():
                        if type(event[key]) not in {float, int}:
                            raise ValueError("trace 含无效时间或版本")
                prefix = f"{index}-trace" if len(members) > 1 else "trace"
                sanitized.writestr(f"{prefix}.trace", "".join(json.dumps(event) + "\n" for event in events))
                sanitized.writestr(f"{prefix}.network", "")
    destination.write_bytes(buffer.getvalue())


def layout_png(source: Path) -> bytes:
    """保留浏览器布局截图的像素块，移除 PNG 文本和其他附加元数据。"""
    stream = BytesIO(source.read_bytes())
    if stream.read(8) != PNG_SIGNATURE:
        raise ValueError("无效 PNG 签名")
    image = bytearray(PNG_SIGNATURE)
    while header := stream.read(8):
        size = int.from_bytes(header[:4], "big")
        kind = header[4:]
        chunk = stream.read(size + 4)
        if len(header) != 8 or len(chunk) != size + 4:
            break
        if kind in {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}:
            image.extend(header + chunk)
        if kind == b"IEND" and size == 0:
            return bytes(image)
    raise ValueError("PNG 缺少结束块")


def integer_fields(data: dict, keys) -> dict:
    return {key: data[key] for key in keys if type(data.get(key)) is int and 0 <= data[key] < 2**53}


def stage_allure_attachment(attachment: dict, source: Path, target: Path, layouts: set[bytes]) -> dict | None:
    match = ALLURE_ATTACHMENT.fullmatch(attachment.get("source", ""))
    if not match:
        return None
    filename = match[0]
    original, staged = source / filename, target / filename
    if not original.is_file():
        return None
    match match[1]:
        case "png" if attachment.get("name") == "layout.png" and original.read_bytes() in layouts:
            staged.write_bytes(layout_png(original))
            name, mime = "layout.png", "image/png"
        case "zip":
            stage_trace(original, staged)
            name, mime = "trace.zip", "application/zip"
        case "txt" | "log":
            stage_log(original, staged)
            name, mime = "脱敏文本 / 日志", "text/plain"
        case _:
            return None
    return {"name": name, "source": filename, "type": mime}


def allure_status(data: dict, categories: list[dict]) -> dict:
    status = data.get("status")
    if status not in ALLURE_STATUSES:
        return {}
    result = {"status": status}
    if status in {"failed", "broken"}:
        message = data.get("statusDetails", {}).get("message", "")
        category = next((item["name"] for item in categories if status in item["matchedStatuses"]
                         and re.fullmatch(item["messageRegex"], message)), "环境 / 基础设施异常")
        result["statusDetails"] = {"message": category}
    return result


def stage_allure(raw: Path, target: Path, layouts: set[bytes], errors: list[str]) -> None:
    source = raw / "allure-results"
    target.mkdir()
    shutil.copyfile(ALLURE_CATEGORIES, target / "categories.json")
    categories = json.loads(ALLURE_CATEGORIES.read_text(encoding="utf-8"))
    environment = source / "environment.properties"
    if environment.is_file():
        lines = []
        for line in environment.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("=")
            if key in ALLURE_ENVIRONMENT and re.fullmatch(ALLURE_ENVIRONMENT[key], value):
                lines.append(f"{key}={value}\n")
        (target / environment.name).write_text("".join(lines), encoding="utf-8")
    executor = {"name": "GitHub Actions", "type": "github", "reportName": "CI regression"}
    number = os.environ.get("GITHUB_RUN_NUMBER", "")
    if re.fullmatch(r"\d{1,9}", number, flags=re.ASCII):
        executor.update(buildOrder=int(number), reportName=f"CI regression #{number}")
    write_json(target / "executor.json", executor)

    def stage_node(node: dict) -> dict:
        staged = integer_fields(node, ("start", "stop")) | allure_status(node, categories)
        attachments = []
        for attachment in node.get("attachments", []):
            try:
                sanitized = stage_allure_attachment(attachment, source, target, layouts)
                if sanitized:
                    attachments.append(sanitized)
            except (BadZipFile, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                errors.append(f"Allure 附件无法处理（{type(exc).__name__}）")
        if attachments:
            staged["attachments"] = attachments
        if node.get("steps"):
            staged["steps"] = [{"name": "测试步骤", **stage_node(step)} for step in node["steps"]]
        return staged

    for path in sorted(source.glob("*.json")):
        match = ALLURE_JSON.fullmatch(path.name)
        if not match or not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            safe = {"uuid": match[1], **stage_node(data)}
            if match[2] == "result":
                name, full_name = data.get("name", ""), data.get("fullName", "")
                safe["name"] = name if re.fullmatch(TEST_NAME, name) else "已脱敏用例"
                if re.fullmatch(rf"qa_tests\.test_(api|ui|drill)#{TEST_NAME}", full_name):
                    safe["fullName"] = full_name
                for key in ("historyId", "testCaseId"):
                    if re.fullmatch(r"[a-f0-9]{32}", data.get(key, "")):
                        safe[key] = data[key]
                safe["labels"] = [label for label in data.get("labels", [])
                                  if set(label) == {"name", "value"}
                                  and label["value"] in ALLURE_LABELS.get(label["name"], ())]
                safe["parameters"] = [param for param in data.get("parameters", [])
                                      if set(param) == {"name", "value"}
                                      and param["value"] in ALLURE_PARAMETERS.get(param["name"], ())]
            else:
                safe["children"] = [child for child in data.get("children", []) if re.fullmatch(UUID, child)]
                for phase in ("befores", "afters"):
                    safe[phase] = [{"name": "pytest fixture", **stage_node(node)} for node in data.get(phase, [])]
            write_json(target / path.name, safe)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            errors.append(f"Allure {match[2]} JSON 无法处理（{type(exc).__name__}）")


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
    layouts = set()
    folders = sorted({path.parent for name in ("layout.png", "trace.zip")
                      for path in browser.rglob(name) if path.is_file()})
    for index, folder in enumerate(folders, 1):
        target = publish / "playwright" / f"failure-{index:02d}"
        target.mkdir(parents=True)
        if (folder / "layout.png").is_file():
            try:
                original = folder / "layout.png"
                (target / "layout.png").write_bytes(layout_png(original))
                layouts.add(original.read_bytes())
            except (OSError, ValueError) as exc:
                errors.append(f"截图 {index} 无法处理（{type(exc).__name__}）")
        if (folder / "trace.zip").is_file():
            try:
                stage_trace(folder / "trace.zip", target / "trace.zip")
            except (BadZipFile, OSError, ValueError, KeyError, TypeError) as exc:
                (target / "trace.zip").unlink(missing_ok=True)
                errors.append(f"trace {index} 无法处理（{type(exc).__name__}）")
    stage_allure(raw, publish / "allure-results", layouts, errors)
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


def stage_allure_history(source: Path, target: Path) -> None:
    categories = json.loads(ALLURE_CATEGORIES.read_text(encoding="utf-8"))
    statistics = ALLURE_STATUSES | {"total"}
    trend_fields = {
        "history-trend.json": statistics, "duration-trend.json": {"duration"},
        "retry-trend.json": {"run", "retry"},
        "categories-trend.json": {category["name"] for category in categories},
    }
    payloads = {}
    for filename, fields in trend_fields.items():
        rows = json.loads((source / filename).read_text(encoding="utf-8"))
        payloads[filename] = [
            {"reportName": f"CI regression #{row['buildOrder']}" if "buildOrder" in row else "CI regression",
             **integer_fields(row, ("buildOrder",)), "data": integer_fields(row["data"], fields)}
            for row in rows[:20] if type(row.get("buildOrder", 0)) is int
        ]
    items = json.loads((source / "history.json").read_text(encoding="utf-8"))
    payloads["history.json"] = {
        key: {"statistic": integer_fields(value["statistic"], statistics), "items": [
            {"uid": item["uid"], "status": item["status"],
             "time": integer_fields(item["time"], ("start", "stop", "duration"))}
            for item in value["items"][:20] if re.fullmatch(r"[a-f0-9]{16}", item["uid"])
            and item["status"] in ALLURE_STATUSES
        ]}
        for key, value in items.items() if re.fullmatch(r"[a-f0-9]{32}", key)
    }
    target.mkdir()
    for name, data in payloads.items():
        write_json(target / name, data)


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
               "--markdown", str(markdown), "--json", str(output), "--summary"]
    if baseline:
        safe_baseline = publish / "baseline-junit"
        safe_baseline.mkdir()
        for path in baseline:
            stage_junit(path, safe_baseline / path.name)
        command += ["--baseline", *(str(safe_baseline / path.name) for path in baseline),
                    "--fail-on-new-failure"]
        try:
            stage_allure_history(history / "allure-history", publish / "allure-results" / "history")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            errors.append(f"Allure 历史无法继承（{type(exc).__name__}）")
    code = subprocess.call(command)
    if errors and markdown.is_file():
        with markdown.open("a", encoding="utf-8") as stream:
            stream.write("\n## 产物收集问题\n\n" + "\n".join(f"- {error}" for error in errors) + "\n")
    return code or (2 if errors else 0)


def collect_baseline(publish: Path, report: Path, destination: Path) -> int:
    if (any(not (publish / name).is_file() for name in REPORTS)
            or not (report / "history" / "history-trend.json").is_file()):
        return 2
    destination.mkdir(parents=True)
    for name in REPORTS:
        shutil.copyfile(publish / name, destination / name)
    write_json(destination / "config.json", {"config": config_key()})
    shutil.copytree(report / "history", destination / "allure-history")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    triage = commands.add_parser("triage")
    for name in ("raw", "publish", "history"):
        triage.add_argument(name, type=Path)
    baseline = commands.add_parser("baseline")
    for name in ("publish", "report", "destination"):
        baseline.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.command == "triage":
        return diagnose(args.raw, args.publish, args.history)
    return collect_baseline(args.publish, args.report, args.destination)


if __name__ == "__main__":
    raise SystemExit(main())

"""qa-triage 命令行入口。"""

import argparse
import json
import sys
from pathlib import Path

from .analysis import analyze
from .markdown import make_markdown, make_summary
from .reports import ReportError


def write_output(destination: str, content: str) -> None:
    if destination == "-":
        sys.stdout.write(content)
    else:
        Path(destination).write_text(content, encoding="utf-8", newline="\n")


def verify_destinations(result: dict, destinations: list[str]) -> None:
    paths = [Path(value).resolve() for value in destinations if value != "-"]
    if len(paths) != len(set(paths)):
        raise ReportError("Markdown 和 JSON 必须使用不同的输出文件。")
    inputs = set()
    for run in (result["current"], result["baseline"]):
        if run is not None:
            inputs.update(Path(path).resolve() for path in run["reports"])
            inputs.update(Path(item["path"]).resolve() for item in run["evidence"])
    if inputs.intersection(paths):
        raise ReportError("输出文件与输入报告或证据文件同路径。")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="qa-triage",
        description="比较 JUnit，输出 CI 失败变化摘要与门禁。",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--current", nargs="+", type=Path, required=True, metavar="路径",
        help="本次报告的一个或多个 XML 文件或目录。",
    )
    parser.add_argument(
        "--baseline", nargs="+", type=Path, metavar="路径",
        help="可选的上次报告，接受一个或多个 XML 文件或目录。",
    )
    parser.add_argument("--markdown", metavar="路径", help="Markdown 输出，默认写入标准输出。")
    parser.add_argument("--summary", action="store_true", help="输出面向 CI Step Summary 的精简 Markdown。")
    parser.add_argument("--json", metavar="路径", help="JSON 输出，使用 - 可写入标准输出。")
    parser.add_argument(
        "--fail-on-new-failure", action="store_true",
        help="需要基线。生成报告后，如果有新增失败则返回 1。",
    )
    args = parser.parse_args(argv)
    if args.fail_on_new_failure and args.baseline is None:
        parser.error("--fail-on-new-failure 需要 --baseline。")
    if args.markdown == args.json == "-":
        parser.error("Markdown 和 JSON 不能同时写入标准输出。")

    markdown = args.markdown if args.markdown is not None else (None if args.json == "-" else "-")
    try:
        result = analyze(args.current, args.baseline)
        verify_destinations(result, [value for value in (markdown, args.json) if value is not None])
        if markdown is not None:
            render = make_summary if args.summary else make_markdown
            write_output(markdown, render(result))
        if args.json is not None:
            write_output(args.json, json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    except (OSError, ReportError, UnicodeError) as exc:
        print(f"qa-triage 错误：{exc}", file=sys.stderr)
        return 2
    return int(args.fail_on_new_failure and bool(result["changes"]["new_failures"]))

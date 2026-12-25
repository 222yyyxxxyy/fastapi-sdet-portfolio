"""为本地回归归档选择可比报告并调用 qa-triage。"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from qa_triage.reports import ReportError, load_run


RUN_ID = re.compile(r"(\d{8}T\d{9})-(local|ci)-([a-z0-9-]+)")
ROOT = Path("artifacts/runs")


def read_config(run: Path) -> tuple | None:
    try:
        meta = json.loads((run / "meta.json").read_text(encoding="utf-8-sig"))
        match = RUN_ID.fullmatch(run.name)
        if not match or meta["run_id"] != run.name or meta["complete"] is not True:
            return None
        _, environment, suite = match.groups()
        if (environment, suite) != (meta["environment"], meta["suite"]):
            return None
        steps = {"api": "api", "ui": "ui"} if suite == "regression" else {"ui": "drill"}
        if environment != "local" or suite not in {"regression", "drill"}:
            return None
        if [command["suite"] for command in meta["commands"]] != list(steps):
            return None
        scopes = []
        for command in meta["commands"]:
            name = command["suite"]
            report = run / f"{name}.xml"
            expected = f"python -m pytest -m {steps[name]}"
            if name == "ui":
                expected += " --browser chromium"
            expected += f" --junitxml={report.as_posix()}"
            if name == "ui":
                screenshot = ("off" if meta["environment_variables"].get("QA_MASK_SCREENSHOTS") == 1
                              else "only-on-failure")
                expected += (f" --output={(run / 'playwright').as_posix()}"
                             f" --tracing=retain-on-failure --screenshot={screenshot}")
            allure_option = f" --alluredir={(run / 'allure-results').as_posix()}"
            if command["command"] not in (expected, expected + allure_option) or command["exit_code"] not in (0, 1):
                return None
            cases = load_run([report]).cases.keys()
            if not cases:
                return None
            scopes.append(frozenset(cases))

        pytest_config = meta.get("pytest_config")
        if not pytest_config:
            # 旧记录没有快照，以该提交中的 pytest.ini 为依据。
            commit = meta["git_commit"]
            if not re.fullmatch(r"[0-9a-f]{40}", commit):
                return None
            config = subprocess.run(
                ["git", "show", f"{commit}:pytest.ini"], capture_output=True, check=True
            ).stdout
            pytest_config = hashlib.sha256(config.replace(b"\r\n", b"\n")).hexdigest()
        return (
            environment, suite, meta["conda_environment"], meta["python_version"],
            meta["base_url"], meta["environment_variables"]["QA_ENABLE_DRILL"],
            pytest_config.lower(), tuple(scopes),
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError):
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id", nargs="?")
    args = parser.parse_args()
    runs = sorted(
        (path for path in ROOT.glob("*") if path.is_dir() and RUN_ID.fullmatch(path.name)),
        reverse=True,
    )
    current = ROOT / args.run_id if args.run_id else next(iter(runs), None)
    if current not in runs:
        parser.error("没有找到指定的运行目录，或尚未运行回归。")
    reports = [path for name in ("api.xml", "ui.xml") if (path := current / name).is_file()]
    if not reports:
        parser.error(f"{current.as_posix()} 没有 API 或 UI JUnit 报告。")
    config = read_config(current)
    baseline = next(
        (path for path in runs if path.name.split("-")[0] < current.name.split("-")[0]
         and config is not None and read_config(path) == config), None,
    )
    print(f"当前运行 {current.name}；基线 {baseline.name if baseline else '无可比基线'}",
          flush=True)
    command = ["qa-triage", "--current", *map(str, reports)]
    if baseline:
        command += ["--baseline", *(str(baseline / path.name) for path in reports)]
    command += ["--markdown", str(current / "triage.md"), "--json", str(current / "triage.json")]
    return subprocess.call(command)


if __name__ == "__main__":
    raise SystemExit(main())
